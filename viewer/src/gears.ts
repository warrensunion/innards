import * as THREE from 'three'
import type { Gear, Twin } from './twin'

/** Angle to turn each gear by so that its teeth sit in its partner's gaps when every shaft is at zero. */
export function meshPhase(gear: Gear, twin: Twin): number {
  const [a, b] = twin.gears.filter((g) => g.coupling === gear.coupling)
  const at = (g: Gear) => twin.shafts.find((s) => s.name === g.shaft)!.position
  const [ax, ay] = at(a)
  const [bx, by] = at(b)
  const towards = Math.atan2(by - ay, bx - ax)
  const internal = a.internal || b.internal
  const contact = internal ? towards + Math.PI : towards
  if (gear === a) return contact
  return (internal ? contact : contact + Math.PI) + Math.PI / b.teeth
}

/** A spur gear with straight-sided teeth: close enough to look at, since the physics uses constraints. */
export function gearGeometry(gear: Gear): THREE.ExtrudeGeometry {
  const { teeth, pitch_radius: pitch, face, internal } = gear
  const module = (2 * pitch) / teeth
  const root = pitch - 1.2 * module
  const tip = pitch + 0.95 * module
  const outline: THREE.Vector2[] = []
  for (let i = 0; i < teeth; i++) {
    const middle = (i * 2 * Math.PI) / teeth
    const width = Math.PI / teeth
    for (const [r, w] of [[root, -0.62], [tip, -0.26], [tip, 0.26], [root, 0.62]]) {
      outline.push(new THREE.Vector2().setFromPolar(r, middle + w * width))
    }
  }
  let shape: THREE.Shape
  if (internal) {
    shape = new THREE.Shape().absarc(0, 0, pitch + 4 * module, 0, 2 * Math.PI)
    shape.holes.push(new THREE.Path(outline))
  } else {
    shape = new THREE.Shape(outline)
    shape.holes.push(new THREE.Path().absarc(0, 0, Math.min(root * 0.25, 0.003), 0, 2 * Math.PI, true))
  }
  return new THREE.ExtrudeGeometry(shape, { depth: face, bevelEnabled: false, curveSegments: 48 }).translate(0, 0, -face / 2)
}

declare module 'three' {
  interface Vector2 {
    setFromPolar(r: number, angle: number): this
  }
}
THREE.Vector2.prototype.setFromPolar = function (r: number, angle: number) {
  return this.set(r * Math.cos(angle), r * Math.sin(angle))
}
