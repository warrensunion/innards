import loadMujoco from '@mujoco/mujoco'

/** The part of twin.json the viewer reads. docs/SPEC.md has the whole format. */
export interface Twin {
  schema: string
  name: string
  model: string
  input: string
  shafts: { name: string; joint: string; visible: boolean; position: [number, number] }[]
  gears: Gear[]
  probability: { mechanism: number; group: number; group_size: number; none_of_these: number }
  alternatives: { probability: number; group: number; couplings: Coupling[] }[]
  assumed: string[]
}
export interface Gear {
  shaft: string
  teeth: number
  internal: boolean
  pitch_radius: number
  face: number
  z: number
  coupling: number
}
export interface Coupling {
  type: string
  a: string
  b: string
  teeth_a?: number
  teeth_b?: number
}

export interface Geom {
  body: number
  type: number
  group: number
  size: number[]
  pos: number[]
  quat: number[]
  rgba: number[]
}

/** The twin's physics: MuJoCo compiled to WebAssembly, driven by one crank. */
export class Sim {
  private constructor(
    private mj: any,
    private model: any,
    private data: any,
    private address: Map<string, number>,
    readonly bodyOf: Map<string, number>,
  ) {}

  static async load(xml: string, joints: string[]): Promise<Sim> {
    const mj: any = await loadMujoco()
    const model = mj.MjModel.from_xml_string(xml)
    const data = new mj.MjData(model)
    const JOINT = mj.mjtObj.mjOBJ_JOINT.value ?? mj.mjtObj.mjOBJ_JOINT
    const address = new Map<string, number>()
    const bodyOf = new Map<string, number>()
    for (const name of joints) {
      const id = mj.mj_name2id(model, JOINT, name)
      if (id < 0) throw new Error(`twin.xml has no joint called ${name}`)
      address.set(name, model.jnt_qposadr[id])
      bodyOf.set(name, model.jnt_bodyid[id])
    }
    return new Sim(mj, model, data, address, bodyOf)
  }

  /** Advance by some seconds of real time with the hand pushing towards a crank speed in rad/s. */
  advance(seconds: number, handSpeed: number): void {
    this.data.ctrl[0] = handSpeed
    const steps = Math.min(100, Math.round(seconds / this.model.opt.timestep))
    for (let i = 0; i < steps; i++) this.mj.mj_step(this.model, this.data)
  }

  angle(joint: string): number {
    return this.data.qpos[this.address.get(joint)!]
  }

  speed(joint: string): number {
    return this.data.qvel[this.address.get(joint)!] // every joint is a hinge, so qpos and qvel line up
  }

  geoms(): Geom[] {
    const m = this.model
    const take = (a: any, i: number, n: number): number[] => Array.from(a.slice(i * n, i * n + n))
    return Array.from({ length: m.ngeom }, (_, i) => ({
      body: m.geom_bodyid[i],
      type: m.geom_type[i],
      group: m.geom_group[i],
      size: take(m.geom_size, i, 3),
      pos: take(m.geom_pos, i, 3),
      quat: take(m.geom_quat, i, 4),
      rgba: take(m.geom_rgba, i, 4),
    }))
  }
}
