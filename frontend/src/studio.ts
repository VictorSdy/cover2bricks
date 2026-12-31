// Photo studio seen in the reflections: a neutral room with a few softboxes.
import * as THREE from 'three'

const SOFTBOXES: { size: [number, number]; at: [number, number, number]; power: number }[] = [
  { size: [14, 5], at: [-3, 7, -9], power: 6 }, // large window behind the mosaic
  { size: [4, 9], at: [-9, 4, 2], power: 7 }, // side strip, draws the edge of the studs
  { size: [5, 5], at: [5, 9, 3], power: 2 }, // overhead fill
]

/** Render the studio into an environment map. */
export function studioEnvironment(renderer: THREE.WebGLRenderer) {
  const studio = new THREE.Scene()
  const add = (geometry: THREE.BufferGeometry, level: number, side: THREE.Side) => {
    const material = new THREE.MeshBasicMaterial({ side })
    material.color.setScalar(level)
    const mesh = new THREE.Mesh(geometry, material)
    studio.add(mesh)
    return mesh
  }
  add(new THREE.SphereGeometry(20, 32, 16), 0.3, THREE.BackSide)
  for (const { size, at, power } of SOFTBOXES) {
    const box = add(new THREE.PlaneGeometry(...size), power, THREE.DoubleSide)
    box.position.set(...at)
    box.lookAt(0, 0, 0)
  }

  const generator = new THREE.PMREMGenerator(renderer)
  const target = generator.fromScene(studio, 0.015)
  generator.dispose()
  studio.traverse(node => {
    if (!(node instanceof THREE.Mesh)) return
    node.geometry.dispose()
    node.material.dispose()
  })
  return target
}
