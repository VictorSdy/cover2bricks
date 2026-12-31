// Geometry of real LEGO parts. One unit is one stud pitch (8 mm).
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'

const mm = 1 / 8

export const BASE_STUDS = 32
export const PLATE_HEIGHT = 3.2 * mm
export const BASE_HEIGHT = 1.3 * mm
const PLAY = 0.2 * mm // a part is 0.2 mm narrower than its pitch
const EDGE = 0.18 * mm // moulded edges are slightly rounded
const STUD_EDGE = 0.3 * mm
const STUD_RADIUS = 2.4 * mm
const STUD_HEIGHT = 1.7 * mm
// A 64x64 mosaic has 4096 studs: keep them lighter on phones
const STUD_SEGMENTS = matchMedia('(pointer: coarse)').matches ? 14 : 24

/** Darken the bottom of a shape, where neighbouring parts block the light. */
function withOcclusion(geometry: THREE.BufferGeometry, bottom: number, height: number, darkest: number) {
  const position = geometry.getAttribute('position')
  const shade = new Float32Array(position.count * 3)
  for (let i = 0; i < position.count; i++) {
    const level = THREE.MathUtils.clamp((position.getY(i) - bottom) / height, 0, 1)
    shade.fill(THREE.MathUtils.lerp(darkest, 1, level), i * 3, i * 3 + 3)
  }
  geometry.setAttribute('color', new THREE.BufferAttribute(shade, 3))
  return geometry
}

/** One stud whose foot is at y = 0. */
function studGeometry() {
  const profile = [[STUD_RADIUS, 0]]
  for (let i = 0; i <= 3; i++) {
    const angle = (i / 3) * (Math.PI / 2)
    profile.push([
      STUD_RADIUS - STUD_EDGE + STUD_EDGE * Math.cos(angle),
      STUD_HEIGHT - STUD_EDGE + STUD_EDGE * Math.sin(angle),
    ])
  }
  profile.push([0, STUD_HEIGHT])
  const lathe = new THREE.LatheGeometry(profile.map(([x, y]) => new THREE.Vector2(x, y)), STUD_SEGMENTS)
  return withOcclusion(lathe.toNonIndexed(), 0, STUD_HEIGHT * 0.5, 0.72)
}

/** A plate of w x d studs, resting on y = 0 and centred on the origin. */
export function plateGeometry(w: number, d: number) {
  const body = new RoundedBoxGeometry(w - PLAY, PLATE_HEIGHT, d - PLAY, 1, EDGE)
  body.translate(0, PLATE_HEIGHT / 2, 0)
  body.clearGroups()
  withOcclusion(body, 0, PLATE_HEIGHT, 0.45)

  const parts: THREE.BufferGeometry[] = [body]
  for (let x = 0; x < w; x++) {
    for (let z = 0; z < d; z++) {
      parts.push(studGeometry().translate(x + 0.5 - w / 2, PLATE_HEIGHT, z + 0.5 - d / 2))
    }
  }
  const merged = mergeGeometries(parts)
  parts.forEach(p => p.dispose())
  return merged
}

/** An uncovered stud of the baseplate, with the surface around it. */
export function bareStudGeometry() {
  const floor = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2).translate(0, 0.002, 0).toNonIndexed()
  const parts = [withOcclusion(floor, 0, 0.001, 1), studGeometry()]
  const merged = mergeGeometries(parts)
  parts.forEach(p => p.dispose())
  return merged
}

/** 32x32 baseplate: a thin sheet with rounded corners, its top at y = 0. */
export function baseplateGeometry() {
  const half = BASE_STUDS / 2 - PLAY / 2
  const r = 0.5
  const outline = new THREE.Shape()
  outline.absarc(half - r, half - r, r, 0, Math.PI / 2)
  outline.absarc(r - half, half - r, r, Math.PI / 2, Math.PI)
  outline.absarc(r - half, r - half, r, Math.PI, Math.PI * 1.5)
  outline.absarc(half - r, r - half, r, Math.PI * 1.5, Math.PI * 2)
  return new THREE.ExtrudeGeometry(outline, { depth: BASE_HEIGHT, bevelEnabled: false })
    .rotateX(Math.PI / 2)
}

/** Glossy ABS plastic. */
export function plastic(options: THREE.MeshPhysicalMaterialParameters = {}) {
  return new THREE.MeshPhysicalMaterial({ roughness: 0.16, ior: 1.54, ...options })
}
