import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { gearGeometry, meshPhase } from './gears'
import { Sim, type Coupling, type Geom, type Twin } from './twin'

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T
const CASE = 1 // geom groups written by the exporter
const HIDDEN = 3

async function start(): Promise<void> {
  const get = async (path: string) => {
    const reply = await fetch(`./run/${path}`)
    if (!reply.ok) throw new Error(`${path}: ${reply.status}`)
    return reply
  }
  const twin: Twin = await (await get('twin.json')).json()
  if (twin.schema !== 'replicore.twin/1') throw new Error(`can't read a twin of type ${twin.schema}`)
  const sim = await Sim.load(await (await get(twin.model)).text(), twin.shafts.map((s) => s.joint))
  describe(twin)
  run(twin, sim)
  $('status').remove()
}

function run(twin: Twin, sim: Sim): void {
  const stage = $('stage')
  const renderer = new THREE.WebGLRenderer({ antialias: true })
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  stage.append(renderer.domElement)
  const scene = new THREE.Scene()
  scene.background = new THREE.Color('#15171b')
  scene.add(new THREE.HemisphereLight('#ffffff', '#5b6070', 1.8))
  const sun = new THREE.DirectionalLight('#ffffff', 2.2)
  sun.position.set(-1, 2, 3)
  scene.add(sun)

  // MuJoCo works in metres; a twin a few centimetres across is awkward for cameras, so draw it 20 times bigger.
  const world = new THREE.Group()
  world.scale.setScalar(20)
  scene.add(world)

  const bodies = new Map<number, THREE.Group>()
  const shafts = twin.shafts.map((s) => {
    const group = new THREE.Group()
    group.position.set(s.position[0], s.position[1], 0)
    world.add(group)
    bodies.set(sim.bodyOf.get(s.joint)!, group)
    return { ...s, group }
  })
  const caseParts: THREE.MeshStandardMaterial[] = []
  for (const g of sim.geoms()) {
    if (g.group === HIDDEN || g.type === 0) continue // gears are drawn with teeth below; the room isn't needed
    const mesh = primitive(g)
    if (!mesh) continue
    if (g.group === CASE) caseParts.push(mesh.material as THREE.MeshStandardMaterial)
    ;(bodies.get(g.body) ?? world).add(mesh)
  }
  const brass = ['#d9a441', '#b8c0cc', '#c97b4a', '#8fb08c']
  for (const gear of twin.gears) {
    const material = new THREE.MeshStandardMaterial({ color: brass[gear.coupling % 4], metalness: 0.5, roughness: 0.45 })
    const mesh = new THREE.Mesh(gearGeometry(gear), material)
    mesh.position.z = gear.z
    mesh.rotation.z = meshPhase(gear, twin)
    shafts.find((s) => s.name === gear.shaft)!.group.add(mesh)
  }

  const box = new THREE.Box3().setFromObject(world)
  const centre = box.getCenter(new THREE.Vector3())
  const size = box.getSize(new THREE.Vector3())
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 200)
  const distance = Math.max(size.x, size.y) * 1.9
  camera.position.copy(centre).add(new THREE.Vector3(-0.28, 0.35, 0.95).multiplyScalar(distance))
  const orbit = new OrbitControls(camera, renderer.domElement)
  orbit.target.copy(centre)
  const resize = () => {
    renderer.setSize(stage.clientWidth, stage.clientHeight)
    camera.aspect = stage.clientWidth / stage.clientHeight
    camera.updateProjectionMatrix()
  }
  new ResizeObserver(resize).observe(stage)
  resize()

  const xray = $<HTMLInputElement>('xray')
  const applyXray = () => {
    for (const m of caseParts) {
      m.opacity = 1 - Number(xray.value) * 0.92
      m.transparent = m.opacity < 1
      m.depthWrite = !m.transparent
    }
  }
  xray.addEventListener('input', applyXray)
  applyXray()

  const crank = shafts.find((s) => s.name === twin.input)!
  const hand = handOn(crank.group, camera, renderer.domElement, orbit)
  const slider = $<HTMLInputElement>('speed')
  const cells = shafts.map((s) => {
    const row = $<HTMLTableElement>('shafts').insertRow()
    row.insertCell().textContent = s.visible ? s.name : `${s.name} (hidden)`
    return row.insertCell()
  })

  let last = performance.now()
  renderer.setAnimationLoop((now) => {
    const seconds = Math.min(0.1, (now - last) / 1000)
    last = now
    const wanted = Number(slider.value)
    $('speed-text').textContent = `${wanted.toFixed(2)} turns/s`
    const pull = hand.pull()
    sim.advance(seconds, pull === null ? wanted * 2 * Math.PI : THREE.MathUtils.clamp(pull * 15, -25, 25))
    shafts.forEach((s, i) => {
      s.group.rotation.z = sim.angle(s.joint)
      cells[i].textContent = `${(sim.speed(s.joint) / 2 / Math.PI).toFixed(2)} turns/s`
    })
    orbit.update()
    renderer.render(scene, camera)
  })
  Object.assign(window, { replicore: { sim, twin } }) // for tests and the console
}

/** Lets the pointer grab a part and swing it round its shaft. pull() is how far the pointer is ahead, in radians. */
function handOn(part: THREE.Group, camera: THREE.Camera, canvas: HTMLCanvasElement, orbit: OrbitControls) {
  const ray = new THREE.Raycaster()
  const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1))
  let grabbed = false
  let offset = 0
  const pointer = new THREE.Vector3() // where it is in the world; the part turns underneath it
  const angleOnPart = () => {
    const at = part.worldToLocal(pointer.clone())
    return Math.atan2(at.y, at.x)
  }
  const aim = (e: PointerEvent) => {
    const r = canvas.getBoundingClientRect()
    const x = ((e.clientX - r.left) / r.width) * 2 - 1
    ray.setFromCamera(new THREE.Vector2(x, 1 - ((e.clientY - r.top) / r.height) * 2), camera)
    ray.ray.intersectPlane(plane, pointer)
  }
  canvas.addEventListener('pointerdown', (e) => {
    aim(e)
    if (!ray.intersectObject(part).length) return
    grabbed = true
    offset = angleOnPart()
    orbit.enabled = false
    canvas.setPointerCapture(e.pointerId)
  }, { capture: true })
  canvas.addEventListener('pointermove', (e) => grabbed && aim(e))
  for (const end of ['pointerup', 'pointercancel'] as const) {
    canvas.addEventListener(end, () => {
      grabbed = false
      orbit.enabled = true
    })
  }
  return {
    pull(): number | null {
      if (!grabbed) return null
      const ahead = angleOnPart() - offset
      return Math.atan2(Math.sin(ahead), Math.cos(ahead))
    },
  }
}

function primitive(g: Geom): THREE.Mesh | null {
  const [x, y, z] = g.size
  let shape: THREE.BufferGeometry
  if (g.type === 5) shape = new THREE.CylinderGeometry(x, x, 2 * y, 48).rotateX(Math.PI / 2)
  else if (g.type === 6) shape = new THREE.BoxGeometry(2 * x, 2 * y, 2 * z)
  else return null
  const [r, gr, b] = g.rgba
  const color = new THREE.Color().setRGB(r, gr, b, THREE.SRGBColorSpace)
  const mesh = new THREE.Mesh(shape, new THREE.MeshStandardMaterial({ color, roughness: 0.6 }))
  mesh.position.set(g.pos[0], g.pos[1], g.pos[2])
  mesh.quaternion.set(g.quat[1], g.quat[2], g.quat[3], g.quat[0])
  return mesh
}

function describe(twin: Twin): void {
  const percent = (p: number) => (p > 0.995 ? 'over 99%' : p < 0.005 ? 'under 1%' : `${Math.round(p * 100)}%`)
  const p = twin.probability
  $('name').textContent = twin.name
  $('answer').textContent = teeth(twin.gears.length ? (twin.alternatives[0]?.couplings ?? []) : [])
  $('sure').textContent =
    p.group_size > 1
      ? `${percent(p.mechanism)} likely. It is one of ${p.group_size} that look and sound the same from outside, ${percent(p.group)} together.`
      : `${percent(p.mechanism)} likely`
  for (const other of twin.alternatives.slice(1, 7)) {
    const row = $<HTMLTableElement>('others').insertRow()
    row.insertCell().textContent = teeth(other.couplings)
    row.insertCell().textContent = percent(other.probability)
  }
  $('assumed').textContent = `Not measured yet, so assumed: ${twin.assumed.join(', ')}.`
}

function teeth(couplings: Coupling[]): string {
  return couplings.map((c) => `${c.a} ${c.teeth_a} : ${c.teeth_b} ${c.b}`).join(', ')
}

start().catch((error) => {
  $('status').textContent = `Couldn't load the twin. ${error instanceof Error ? error.message : error}`
  console.error(error)
})
