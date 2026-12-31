<script setup lang="ts">
// Interactive 3D model of the mosaic, lit like a product photo.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { BASE_HEIGHT, BASE_STUDS, baseplateGeometry, bareStudGeometry, plastic, plateGeometry } from './pieces'
import { studioEnvironment } from './studio'
import type { Cell, Mosaic } from './types'

const props = defineProps<{ mosaic: Mosaic; exploded: boolean; label: string }>()
const emit = defineEmits<{ unsupported: []; restored: []; away: [boolean]; close: [boolean] }>()

const APART = 3 // how far the baseplates move away in the exploded view, in studs
const BASEPLATE_GREY = new THREE.Color(0x969696)

const host = ref<HTMLDivElement | null>(null)

let renderer: THREE.WebGLRenderer | null = null
let controls: OrbitControls | null = null
let observer: ResizeObserver | null = null
let model: THREE.Group | null = null
let environment: THREE.WebGLRenderTarget | null = null
let frame = 0
interface Flight { start: number; target: THREE.Vector3; from: THREE.Spherical; to: THREE.Spherical }
let flight: Flight | null = null
let homeDistance = 1
let coasting = false // a trackpad may keep sending wheel events after the button was pressed
let lastWheel = 0
let away = false // has the user left the starting point?
let close = false // near enough for one finger to slide along the mosaic
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)')
const touch = matchMedia('(pointer: coarse)').matches

let separation = 0 // 0: assembled, 1: exploded
let separationTime = 0 // when it last changed

const scene = new THREE.Scene()
const camera = new THREE.PerspectiveCamera(30, 1, 1, 2000)
const sun = new THREE.DirectionalLight(0xfff8f0, 1.2)

// Shared by every model, so that moving the crop only rebuilds the instances
const shapes = {
  plate: plateGeometry(1, 1),
  across: plateGeometry(2, 1),
  down: plateGeometry(1, 2),
  bareStud: bareStudGeometry(),
  base: baseplateGeometry(),
}
const pieceMaterial = plastic({ vertexColors: true })
const baseEdgeMaterial = plastic({ color: BASEPLATE_GREY })
// Only seen through the joints between plates, where hardly any light reaches
const baseTopMaterial = new THREE.MeshBasicMaterial({ color: 0x0c0c0d })
const floorMaterial = new THREE.ShadowMaterial({ opacity: 0.22 })

interface Item { x: number; z: number; color: THREE.Color }

/** Stable pseudo-random number in [-1, 1]: the same piece never moves between updates. */
function jitter(x: number, z: number, salt: number) {
  const v = Math.sin(x * 127.1 + z * 311.7 + salt * 74.7) * 43758.5453
  return (v - Math.floor(v)) * 2 - 1
}

function pieces(geometry: THREE.BufferGeometry, items: Item[]) {
  const mesh = new THREE.InstancedMesh(geometry, pieceMaterial, items.length)
  const dummy = new THREE.Object3D()
  const color = new THREE.Color()
  items.forEach(({ x, z, color: base }, i) => {
    // Hand-placed parts are never perfectly level: each catches the light differently
    dummy.position.set(x, 0, z)
    dummy.rotation.set(
      jitter(x, z, 1) * 0.012, jitter(x, z, 2) * 0.008, jitter(x, z, 3) * 0.012,
    )
    dummy.updateMatrix()
    mesh.setMatrixAt(i, dummy.matrix)
    mesh.setColorAt(i, color.copy(base).multiplyScalar(1 + jitter(x, z, 4) * 0.025))
  })
  mesh.castShadow = mesh.receiveShadow = true
  mesh.computeBoundingSphere()
  return mesh
}

function buildModel({ matrix, palette, connectors }: Mosaic): THREE.Group {
  const n = matrix.length
  const colors = palette.map(rgb => new THREE.Color(`rgb(${rgb.join()})`))
  const at = ([row, col]: Cell): Item => ({
    x: col + 0.5 - n / 2,
    z: row + 0.5 - n / 2,
    color: colors[matrix[row][col]],
  })
  const group = new THREE.Group()
  const bridged = new Set(connectors.flat().map(([row, col]) => row * n + col))

  for (let r0 = 0; r0 < n; r0 += BASE_STUDS) {
    for (let c0 = 0; c0 < n; c0 += BASE_STUDS) {
      const base = new THREE.Mesh(shapes.base, [baseTopMaterial, baseEdgeMaterial])
      base.position.set(c0 + (BASE_STUDS - n) / 2, 0, r0 + (BASE_STUDS - n) / 2)
      base.castShadow = base.receiveShadow = true

      const plates: Item[] = []
      const bareStuds: Item[] = [] // baseplate studs seen where a 1x2 plate will go
      for (let row = r0; row < r0 + BASE_STUDS; row++) {
        for (let col = c0; col < c0 + BASE_STUDS; col++) {
          const item = at([row, col])
          if (bridged.has(row * n + col)) bareStuds.push({ ...item, color: BASEPLATE_GREY })
          else plates.push(item)
        }
      }
      const board = new THREE.Group()
      board.add(base, pieces(shapes.plate, plates))
      if (bareStuds.length) board.add(pieces(shapes.bareStud, bareStuds))
      board.userData.away = n > BASE_STUDS
        ? new THREE.Vector3(c0 ? APART : -APART, 0, r0 ? APART : -APART)
        : new THREE.Vector3()
      group.add(board)
    }
  }

  if (connectors.length) {
    const middle = ([a, b]: [Cell, Cell]): Item => {
      const [p, q] = [at(a), at(b)]
      return { x: (p.x + q.x) / 2, z: (p.z + q.z) / 2, color: p.color }
    }
    const joints = new THREE.Group()
    joints.add(
      pieces(shapes.across, connectors.filter(([a, b]) => a[0] === b[0]).map(middle)),
      pieces(shapes.down, connectors.filter(([a, b]) => a[1] === b[1]).map(middle)),
    )
    joints.userData.away = new THREE.Vector3(0, APART * 1.5, 0)
    group.add(joints)
  }
  return group
}

function disposeModel() {
  model?.traverse(node => {
    if (node instanceof THREE.InstancedMesh) node.dispose()
  })
  model?.removeFromParent()
}

/** Ask for a new image. Nothing is drawn while the view is idle, to spare the battery. */
function invalidate() {
  frame ||= requestAnimationFrame(draw)
}

function placeBoards() {
  for (const part of model?.children ?? []) {
    part.position.copy(part.userData.away).multiplyScalar(separation)
  }
  renderer!.shadowMap.needsUpdate = true
}

function draw() {
  frame = 0
  const goal = props.exploded ? 1 : 0
  if (separation !== goal) {
    // By elapsed time, not by image: takes as long on a slow computer
    const now = performance.now()
    separation += (goal - separation) * (1 - Math.exp((separationTime - now) / 110))
    separationTime = now
    if (reducedMotion.matches || Math.abs(goal - separation) < 0.002) separation = goal
    placeBoards()
    invalidate()
  }
  if (flight) {
    fly(flight)
  } else {
    applyTwist()
    controls!.update() // fires "change", hence another frame, until the motion settles
    keepOnMosaic()
    // A mere tap does not count as moving
    if (camera.position.distanceTo(homePosition()) > homeDistance * 0.005) setAway(true)
  }
  adaptGestures()
  renderer!.render(scene, camera)
}

/** Starting point of the camera: three-quarter view that just fits the whole mosaic. */
function homePosition() {
  const half = props.mosaic.matrix.length / 2 + (props.exploded ? APART : 0)
  // The same angle everywhere, full screen included: only the distance adapts to the frame
  const direction = new THREE.Vector3(-0.3, 0.8, 0.62).normalize()
  const right = new THREE.Vector3(0, 1, 0).cross(direction).normalize()
  const up = direction.clone().cross(right)
  const slope = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))

  let distance = 0
  for (const [x, z] of [[-half, -half], [half, -half], [-half, half], [half, half]]) {
    const corner = new THREE.Vector3(x, 0, z)
    const across = Math.abs(corner.dot(right)) / (slope * camera.aspect * 0.92)
    const along = Math.abs(corner.dot(up)) / (slope * 0.8) // more room, for the buttons
    distance = Math.max(distance, corner.dot(direction) + Math.max(across, along))
  }
  return direction.multiplyScalar(distance)
}

function updateLimits() {
  homeDistance = homePosition().length()
  controls!.minDistance = 8 // studs
  controls!.maxDistance = homeDistance * 1.15
  camera.near = 1
  camera.far = homeDistance * 6
  camera.updateProjectionMatrix()
}

/** Forget what is left of the last gesture: an update without damping uses it up. */
function stopMotion() {
  twist.pending = 0
  controls!.enableDamping = false
  controls!.update()
  controls!.enableDamping = true
}

function goHome() {
  stopMotion()
  updateLimits()
  flight = null
  controls!.target.set(0, 0, 0)
  camera.position.copy(homePosition())
  setAway(false)
  invalidate()
}

function setAway(value: boolean) {
  if (away === value) return
  away = value
  emit('away', value)
}

/** Glide back to the starting point. */
function recenter() {
  if (!controls) return
  stopMotion()
  updateLimits()
  coasting = true
  flight = {
    // Reduced motion: a flight that started long ago arrives at once
    start: reducedMotion.matches ? -Infinity : performance.now(),
    target: controls.target.clone(),
    from: new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target)),
    to: new THREE.Spherical().setFromVector3(homePosition()),
  }
  invalidate()
}
defineExpose({ recenter })

function fly({ start, target, from, to }: Flight) {
  const t = Math.min(1, (performance.now() - start) / 450)
  if (t === 1) return goHome()
  const k = 1 - (1 - t) ** 3
  const { lerp } = THREE.MathUtils
  controls!.target.copy(target).multiplyScalar(1 - k)
  camera.position
    .setFromSphericalCoords(
      lerp(from.radius, to.radius, k), lerp(from.phi, to.phi, k), lerp(from.theta, to.theta, k),
    )
    .add(controls!.target)
  camera.lookAt(controls!.target)
  invalidate()
}

/** Without this, the end of a trackpad swipe would stop the way back half done. */
function onWheel(e: WheelEvent) {
  coasting &&= !!flight || e.timeStamp - lastWheel < 250
  lastWheel = e.timeStamp
  if (!coasting) return
  e.preventDefault()
  e.stopPropagation()
}

// Twisting two fingers turns the mosaic, which OrbitControls does not offer
const fingers = new Map<number, THREE.Vector2>()
const TWIST_START = 0.14 // radians: below, it is only an unsteady pinch
let twist = { last: 0, total: 0, pending: 0 }

function fingerAngle() {
  const [a, b] = [...fingers.values()]
  return Math.atan2(b.y - a.y, b.x - a.x)
}

function onPointerDown(e: PointerEvent) {
  if (e.pointerType !== 'touch') return
  fingers.set(e.pointerId, new THREE.Vector2(e.clientX, e.clientY))
  if (fingers.size === 2) twist = { last: fingerAngle(), total: 0, pending: 0 }
}

function onPointerMove(e: PointerEvent) {
  const finger = fingers.get(e.pointerId)
  if (!finger) return
  finger.set(e.clientX, e.clientY)
  if (fingers.size !== 2) return
  const angle = fingerAngle()
  const step = Math.atan2(Math.sin(angle - twist.last), Math.cos(angle - twist.last))
  twist.last = angle
  twist.total += step
  if (Math.abs(twist.total) < TWIST_START) return
  twist.pending += step
  invalidate()
}

function onPointerEnd(e: PointerEvent) {
  fingers.delete(e.pointerId)
}

function applyTwist() {
  if (!twist.pending) return
  camera.position
    .sub(controls!.target)
    .applyAxisAngle(camera.up, twist.pending)
    .add(controls!.target)
  twist.pending = 0
}

/** Rotation speed, and what one finger does: turn the whole, or slide along when close. */
function adaptGestures() {
  const { clientWidth: w, clientHeight: h } = renderer!.domElement
  const closeness = camera.position.distanceTo(controls!.target) / homeDistance
  // On touch, a swipe across the short side turns by about 130 degrees at any size
  controls!.rotateSpeed = touch
    ? (0.36 * h) / Math.min(w, h)
    : 0.8 * THREE.MathUtils.clamp(closeness, 0.3, 1)
  const now = closeness < 0.72
  if (now === close) return
  close = now
  controls!.touches.ONE = close ? THREE.TOUCH.PAN : THREE.TOUCH.ROTATE
  emit('close', close)
}

/**
 * Keep the view on the mosaic: the closer the camera, the further it may move from the
 * centre. Zooming out therefore always brings the whole mosaic back to the middle.
 */
function keepOnMosaic() {
  const { target } = controls!
  const zoom = 1 - camera.position.distanceTo(target) / homeDistance
  const reach = (props.mosaic.matrix.length / 2) * THREE.MathUtils.clamp(zoom * 1.4, 0, 1)
  const allowed = new THREE.Vector3(
    THREE.MathUtils.clamp(target.x, -reach, reach), 0, THREE.MathUtils.clamp(target.z, -reach, reach),
  )
  camera.position.add(allowed).sub(target)
  target.copy(allowed)
}

/** Fit the shadow map to the mosaic, exploded view included. */
function placeSun() {
  const n = props.mosaic.matrix.length
  const reach = n * 0.75 + APART * 2
  sun.position.set(-0.75, 1, -0.45).setLength(n * 2)
  Object.assign(sun.shadow.camera, {
    left: -reach, right: reach, top: reach, bottom: -reach, near: n * 0.5, far: n * 4,
  })
  sun.shadow.camera.updateProjectionMatrix()
}

function showMosaic() {
  disposeModel()
  model = buildModel(props.mosaic)
  scene.add(model)
  placeBoards()
  invalidate()
}

function setupScene(r: THREE.WebGLRenderer) {
  r.setPixelRatio(Math.min(devicePixelRatio, 2))
  r.toneMapping = THREE.NeutralToneMapping // made for products: keeps colours true
  r.shadowMap.enabled = true
  r.shadowMap.type = THREE.PCFShadowMap
  r.shadowMap.autoUpdate = false // only when pieces move, not when the camera does

  environment = studioEnvironment(r)
  scene.environment = environment.texture

  const detail = matchMedia('(pointer: coarse)').matches ? 2048 : 4096
  sun.castShadow = true
  sun.shadow.mapSize.setScalar(Math.min(detail, r.capabilities.maxTextureSize))
  sun.shadow.normalBias = 0.03
  sun.shadow.radius = 6

  const floor = new THREE.Mesh(new THREE.PlaneGeometry(1000, 1000), floorMaterial)
  floor.rotation.x = -Math.PI / 2
  floor.position.y = -BASE_HEIGHT
  floor.receiveShadow = true
  scene.add(sun, floor)
}

/** Some phones never give the context back by themselves: also check on return to the page. */
function onContextBack(e: Event) {
  const lost = renderer?.getContext().isContextLost()
  if (e.type === 'webglcontextrestored' || (lost && !document.hidden)) emit('restored')
}

onMounted(() => {
  const el = host.value!
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  } catch {
    emit('unsupported')
    return
  }
  const { canvas } = renderer.getContext()
  el.append(canvas as HTMLCanvasElement)
  // Phones drop the graphics context of background tabs; start afresh when it is back
  canvas.addEventListener('webglcontextrestored', onContextBack)
  document.addEventListener('visibilitychange', onContextBack)
  setupScene(renderer)

  const surface = renderer.domElement
  el.addEventListener('wheel', onWheel, { capture: true, passive: false }) // before OrbitControls
  surface.addEventListener('pointerdown', onPointerDown)
  surface.addEventListener('pointermove', onPointerMove)
  surface.addEventListener('pointerup', onPointerEnd)
  surface.addEventListener('pointercancel', onPointerEnd)
  controls = new OrbitControls(camera, surface)
  controls.enableDamping = true
  controls.dampingFactor = 0.15 // settles quickly, even at a low frame rate
  // Never upside down nor from behind: the picture always stays readable
  controls.maxPolarAngle = Math.PI * 0.37
  controls.minAzimuthAngle = -Math.PI * 0.4
  controls.maxAzimuthAngle = Math.PI * 0.4
  controls.zoomToCursor = true // zoom where the fingers or the mouse are
  controls.screenSpacePanning = false // slide along the mosaic
  controls.addEventListener('change', invalidate)
  // Touched on its way back: arrive at once, so that the new gesture starts from a known view
  controls.addEventListener('start', () => { if (flight) goHome() })

  const resize = () => {
    if (!el.clientWidth) return
    camera.aspect = el.clientWidth / el.clientHeight
    renderer!.setSize(el.clientWidth, el.clientHeight)
    if (!away) return goHome()
    // Same viewpoint at the same relative zoom in the new frame
    const before = homeDistance
    updateLimits()
    camera.position.sub(controls!.target).multiplyScalar(homeDistance / before).add(controls!.target)
    invalidate()
  }
  separation = props.exploded ? 1 : 0
  placeSun()
  resize()
  showMosaic()
  observer = new ResizeObserver(resize)
  observer.observe(el)
})

watch(() => props.mosaic, (now, before) => {
  if (!renderer) return
  if (now.matrix.length !== before.matrix.length) {
    placeSun()
    goHome()
  }
  showMosaic()
})
watch(() => props.exploded, () => {
  if (!renderer) return
  separationTime = performance.now()
  updateLimits()
  if (away) invalidate()
  else recenter() // the frame grows or shrinks with the mosaic
})

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
  controls?.dispose()
  disposeModel()
  Object.values(shapes).forEach(s => s.dispose())
  for (const material of [pieceMaterial, baseTopMaterial, baseEdgeMaterial, floorMaterial]) material.dispose()
  environment?.dispose()
  sun.dispose()
  document.removeEventListener('visibilitychange', onContextBack)
  if (renderer) {
    renderer.domElement.removeEventListener('webglcontextrestored', onContextBack)
    renderer.dispose()
    renderer.forceContextLoss() // phones only allow a few contexts at once
  }
})
</script>

<template>
  <div ref="host" class="view-3d" role="img" :aria-label="label"></div>
</template>
