import * as T from './vendor/three/index.js'

// One WebGL context per page. Each stage keeps a 2D copy of its last frame.
// A model is shared even when multiple lessons show different light settings.
const models = new Map()
const stages = new Set()
let renderer, dust, dustReady, flare, environment, occlusion
function init() {
  if (renderer) return
  const canvas = document.createElement('canvas')
  const context = canvas.getContext('webgl2', { antialias: true, alpha: false })
  if (!context) return
  renderer = new T.WebGLRenderer({ canvas, context, antialias: true })
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFShadowMap
  canvas.addEventListener('webglcontextrestored', () => stages.forEach((stage) => stage.draw()))
  dustReady = new Promise((resolve) => {
    dust = new T.TextureLoader().load(
      '/textures/dust.webp',
      () => {
        resolve()
        stages.forEach((stage) => stage.draw())
      },
      undefined,
      () => resolve(),
    )
  })
  const glow = document.createElement('canvas')
  glow.width = glow.height = 128
  const ctx = glow.getContext('2d')
  const grad = ctx.createRadialGradient(64, 64, 0, 64, 64, 64)
  for (const [r, a] of [
    [0, 1],
    [0.045, 0.88],
    [0.135, 0.36],
    [0.32, 0.12],
    [0.7, 0.024],
    [1, 0],
  ])
    grad.addColorStop(r, 'rgba(255,255,255,' + a + ')')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 128, 128)
  flare = new T.CanvasTexture(glow)
  const contact = document.createElement('canvas')
  contact.width = contact.height = 128
  const shadow = contact.getContext('2d')
  const penumbra = shadow.createRadialGradient(64, 64, 0, 64, 64, 64)
  for (const [r, a] of [
    [0, 0.96],
    [0.52, 0.83],
    [0.86, 0.19],
    [1, 0],
  ])
    penumbra.addColorStop(r, 'rgba(0,0,0,' + a + ')')
  shadow.fillStyle = penumbra
  shadow.fillRect(0, 0, 128, 128)
  occlusion = new T.CanvasTexture(contact)
  // A cool horizon and warm streaks of window light for specular reflections.
  const env = document.createElement('canvas')
  env.width = 1024
  env.height = 512
  const studio = env.getContext('2d')
  const horizon = studio.createLinearGradient(0, 0, 0, 512)
  for (const [h, c] of [
    [0, '#13233b'],
    [0.32, '#7897c6'],
    [0.42, '#c4e2ff'],
    [0.49, '#24354d'],
    [1, '#090b10'],
  ])
    horizon.addColorStop(h, c)
  studio.fillStyle = horizon
  studio.fillRect(0, 0, 1024, 512)
  for (let i = 0; i < 29; i++) {
    studio.fillStyle = '#182034'
    studio.fillRect(35 * i, 158 + 50 * Math.sin(i * 21), 29, 101)
    studio.fillStyle = '#ffe8b8'
    studio.fillRect(35 * i + 5, 201 + 18 * Math.cos(i * 21), 13, 22)
  }
  environment = new T.CanvasTexture(env)
  environment.mapping = T.EquirectangularReflectionMapping
  environment.colorSpace = T.SRGBColorSpace
}

function nightSky() {
  return new T.Mesh(
    new T.SphereGeometry(165, 48, 32),
    new T.ShaderMaterial({
      side: T.BackSide,
      depthWrite: false,
      uniforms: { galaxy: { value: dust }, glow: { value: 0 }, scatter: { value: new T.Color() } },
      vertexShader: `
      varying vec3 dir;
      void main(){
        dir=position;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
      fragmentShader: `
      varying vec3 dir;
      uniform sampler2D galaxy;
      uniform vec3 scatter;
      uniform float glow;
      float hash(vec2 p){
        vec3 h=fract(p.xyx*vec3(.1031,.103,.0973));
        h+=dot(h,h.yzx+33.33);
        return fract((h.x+h.y)*h.z);
      }
      float stars(vec2 sky, float freq){
        vec2 uv=sky*freq;
        vec2 cell=floor(uv);
        float mag=pow(hash(cell+3.),6.);
        float r=length(fract(uv)-.18-.64*vec2(hash(cell),hash(cell+7.)));
        float size=max(fwidth(uv.y)*.55,.032);
        return mag*(1.-smoothstep(.0,size*(1.+mag),r))*step(.74,hash(cell+13.));
      }
      void main(){
        vec3 d=normalize(dir);
        vec2 q=vec2(atan(d.x,-d.z),asin(d.y));
        float horizon=exp(-abs(d.y)*5.);
        vec3 col=vec3(.013,.034,.098)+vec3(.21,.29,.38)*horizon;
        vec3 band=texture2D(galaxy,vec2(.5+.38*sin(q.x),.16+.83*d.y)).rgb;
        float dots=stars(q,85.)+stars(q+1.7,202.)*.8;
        col+=(band*1.22+vec3(.89,.96,1.)*dots)*max(.0,1.-1.25*glow);
        col+=scatter*glow*(.24+.39*horizon);
        gl_FragColor=vec4(col,1.);
      }`,
    }),
  )
}
const lighting = {
  street: [[2.09, 5.18, 0], [2.09, 2.99, 0], 126],
  car: [[0.59, 0.64, 2.51], [0.59, 0.605, 2.51], 38],
  room: [[0.24, 2.14, -0.26], [3.126, 1.14, -1.51], 14],
  phone: [[-0.46, 1.04, -0.36], null, 0.38],
  tv: [[1.24, 1.58, -1.92], [1.24, 1.58, -1.92], 13],
  clutter: [[0, 3.65, -4.02], [-0.35, 3.38, -2.47], 97],
}
async function world(id) {
  const { scene: model } = await new T.GLTFLoader().loadAsync('/models/' + id + '.glb')
  const scene = new T.Scene()
  const camera = model.getObjectByName('View')
  const sky = nightSky()
  const indoor = ['room', 'phone', 'tv'].includes(id)
  const moon = new T.DirectionalLight(0x94bfff, indoor ? 0.42 : 1.29)
  moon.position.set(-6, 9, 3)
  const ambient = new T.HemisphereLight(0xb1caff, 0x695455, indoor ? 0.58 : 0.89)
  scene.add(model, sky, moon, ambient)
  scene.environment = environment
  scene.environmentIntensity = indoor ? 0.14 : 0.36
  function contact(x, z, w, d, y = 0.009) {
    const shadow = new T.Mesh(
      new T.PlaneGeometry(w, d),
      new T.MeshBasicMaterial({
        map: occlusion,
        transparent: true,
        depthWrite: false,
      }),
    )
    shadow.position.set(x, y, z)
    shadow.rotation.x = -Math.PI / 2
    scene.add(shadow)
  }
  if (id === 'car' || id === 'street') {
    const { x, z } = model.getObjectByName('Touring').position
    contact(x, z, 3.28, 6.41)
    for (const dx of [-0.87, 0.87]) for (const dz of [-1.43, 1.43]) contact(x + dx, z + dz, 0.88, 1.26)
    for (const tree of model.children.filter((o) => o.children.length && /^(Grove|Maple)/.test(o.name))) {
      const { x, z } = tree.position
      contact(x, z, 2.4, 2.4, x > 0 && id === 'street' ? 0.123 : 0.011)
    }
  }
  if (id === 'room') contact(1.39, -0.94, 3.39, 3.5, 0.027)
  if (id === 'tv') contact(0.19, 0.38, 1.86, 1.39, 0.028)
  scene.fog = new T.FogExp2(0x36466b, indoor ? 0.008 : 0.026)
  const groups = ['FIXTURE_PRIMARY', 'FIXTURE_ALT'].map((name) => model.getObjectByName(name))
  const sources = [],
    covers = []
  let shade
  model.traverse((o) => {
    if (!o.isMesh) return
    if (o.name === 'Shade') {
      o.material = o.material.clone()
      shade = o.material
    }
    if (o.name === 'Pane') {
      o.material = o.material.clone()
      o.material.transparent = true
      o.material.opacity = 0.145
      o.material.depthWrite = false
      return
    }
    if (o.name.startsWith('EMISSIVE_SOURCE')) sources.push(o)
    else if (o.name.startsWith('DIFFUSE_COVER')) {
      o.material.transparent = true
      o.material.depthWrite = false
      covers.push(o)
    } else {
      o.receiveShadow = true
      o.castShadow = !['leaf', 'window', 'glass'].includes(o.material.name)
    }
  })
  const [primary, alt, power] = lighting[id]
  const lamps = Array.from({ length: id === 'car' ? 2 : 1 }, (_, i) => {
    const spot = new T.SpotLight()
    spot.castShadow = true
    spot.shadow.mapSize.set(512, 512)
    spot.shadow.bias = -0.0004
    spot.shadow.normalBias = id === 'phone' ? 0.002 : 0.018
    spot.shadow.camera.near = 0.015
    const wash = new T.PointLight()
    const halo = new T.Sprite(
      new T.SpriteMaterial({
        map: flare,
        blending: T.AdditiveBlending,
        depthWrite: false,
        transparent: true,
      }),
    )
    // Light scattered by the thin mist between the fixture and the lit surface.
    const beam = new T.Mesh(
      new T.CylinderGeometry(0.046, 1, 1, 40, 1, true),
      new T.ShaderMaterial({
        transparent: true,
        blending: T.AdditiveBlending,
        depthWrite: false,
        uniforms: { tint: { value: new T.Color() }, strength: { value: 0 } },
        vertexShader: `varying float axial;
        varying vec3 eye, normalV;
        void main(){
          vec4 p=modelViewMatrix*vec4(position,1.);
          normalV=normalMatrix*normal;
          axial=uv.y;
          eye=-p.xyz;
          gl_Position=projectionMatrix*p;
        }`,
        fragmentShader: `uniform vec3 tint;
        uniform float strength;
        varying float axial;
        varying vec3 eye, normalV;
        void main(){
          float edge=abs(dot(normalize(eye),normalize(normalV)));
          gl_FragColor=vec4(tint,strength*pow(axial,2.)*smoothstep(0.,.48,edge));
        }`,
      }),
    )
    scene.add(spot, spot.target, wash, halo, beam)
    return { spot, wash, halo, beam, i }
  })
  const signs =
    id === 'clutter'
      ? [0x40eaff, 0xff4224, 0xffb634].map((c, i) => {
          const light = new T.PointLight(c)
          light.position.set((i - 1) * 7, 3.43, -3.94)
          scene.add(light)
          return light
        })
      : []
  function paint(s, view) {
    const shielded = s.shield < 1
    const color = new T.Color(s.hex)
    if (!s.redMode && s.kelvin > 4000) color.lerp(new T.Color(0xafd7ff), s.blueFactor * 0.49)
    if (!s.redMode && s.fixtureId === 'cinema') color.lerp(new T.Color(0xffbb7a), 0.5)
    const level = (0.04 + 0.96 * s.bright) * (s.fixtureId === 'cinema' ? 0.39 : 1)
    const spill = s.redMode ? 0 : s.skyglow
    sky.position.copy(view.position)
    sky.material.uniforms.scatter.value.copy(color).lerp(new T.Color(0x9eb8ff), s.blueFactor * 0.46)
    sky.material.uniforms.glow.value = spill
    if (groups[0]) groups[0].visible = !shielded
    if (groups[1]) groups[1].visible = shielded
    if (shade) shade.emissive.copy(color).multiplyScalar(level * 1.4)
    for (const o of sources) {
      o.material.emissive.copy(color)
      o.material.emissiveIntensity = level * (o.material.emissiveMap ? 1.81 : 6) * (1 - 0.44 * s.diffuse)
    }
    for (const o of covers) {
      o.visible = s.diffuse > 0
      o.material.opacity =
        s.diffuse * (o.material.name === 'frost' && ['phone', 'tv'].includes(id) ? 0.31 : 0.84)
      o.material.color.copy(color)
      o.material.emissive.copy(color).multiplyScalar(level * 0.72)
    }
    signs.forEach((light) => (light.intensity = shielded ? 0 : level * 46))
    for (const { spot, wash, halo, beam, i } of lamps) {
      spot.position.fromArray(shielded ? alt : primary)
      if (i) spot.position.x *= -1
      spot.target.position.copy(spot.position)
      spot.target.position.y = 0.01
      if (id === 'car') spot.target.position.z += shielded ? 2.6 : 11
      if (id === 'tv' || id === 'phone') spot.target.position.z += id === 'tv' ? 3 : 0.32
      spot.angle = (id === 'car' ? (shielded ? 0.22 : 0.33) : shielded ? 0.76 : 1.09) + 0.29 * s.diffuse
      spot.penumbra = 0.26 + 0.73 * s.diffuse
      beam.visible = !indoor
      if (beam.visible) {
        const direction = spot.target.position.clone().sub(spot.position)
        const length = Math.min(direction.length, 7)
        const radius = length * Math.tan(spot.angle * 0.66)
        direction.normalize()
        beam.position.copy(spot.position).addScaledVector(direction, length / 2)
        beam.scale.set(radius, length, radius)
        beam.quaternion.setFromUnitVectors(new T.Vector3(0, -1, 0), direction)
        beam.material.uniforms.tint.value.copy(color)
        beam.material.uniforms.strength.value = level * (shielded ? 0.056 : 0.19) * (1 - 0.77 * s.diffuse)
      }
      spot.color.copy(color)
      spot.intensity = power * level * (1 - 0.33 * s.diffuse)
      wash.position.copy(spot.position)
      wash.intensity = power * level * (shielded ? 0.012 : id === 'car' ? 0.028 : id === 'tv' ? 0.11 : 0.44)
      if (id === 'tv') wash.position.z += 0.64
      wash.color.copy(color)
      halo.position.copy(spot.position)
      halo.material.color.copy(color)
      halo.material.opacity =
        level *
        (shielded ? 0.13 : id === 'tv' || id === 'phone' ? 0.074 : id === 'clutter' ? 0.19 : 0.84) *
        (1 - 0.62 * s.diffuse)
      halo.scale.setScalar(
        { street: 3.7, room: 1.3, car: 2.36, phone: 0.49, tv: 3, clutter: 4 }[id] * (1 + 0.63 * s.diffuse),
      )
    }
    renderer.render(scene, view)
  }
  return { camera, paint }
}

export function viewer(frame, hero = false) {
  frame.replaceChildren()
  frame.dataset.stageState = 'loading'
  const poster = new Image()
  poster.className = 'stage-poster'
  poster.width = 960
  poster.height = 540
  poster.alt = ''
  if (hero) poster.hidden = true
  const canvas = document.createElement('canvas')
  canvas.className = 'stage-canvas'
  const ctx = canvas.getContext('2d', { alpha: false })
  canvas.tabIndex = 0
  canvas.setAttribute(
    'aria-label',
    '3D night scene. Drag or press arrow keys to orbit, plus and minus to zoom, Home to reset.',
  )
  const loader = document.createElement('div')
  loader.className = 'stage-loader'
  loader.setAttribute('role', 'status')
  loader.setAttribute('aria-live', 'polite')
  loader.innerHTML =
    '<span class="stage-spinner" aria-hidden="true"></span><span>' +
    (hero ? 'Loading night sky…' : 'Loading 3D scene…') +
    '</span>'
  frame.append(poster, canvas, loader)
  let visible = false,
    sceneId,
    state,
    active,
    pending,
    controls,
    camera,
    raf
  function draw() {
    if (!active || !visible || raf) return
    raf = requestAnimationFrame(() => {
      raf = null
      if (!visible || !active) return
      const dpr = Math.min(devicePixelRatio, 1.65, 1800 / Math.max(1, frame.clientWidth))
      const w = Math.round(frame.clientWidth * dpr),
        h = Math.round(frame.clientHeight * dpr)
      if (!w || !h) return
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w
        canvas.height = h
      }
      const aspect = w / h
      if (Math.abs(camera.aspect - aspect) > 0.001) {
        camera.aspect = aspect
        camera.updateProjectionMatrix()
      }
      if (renderer.domElement.width !== w || renderer.domElement.height !== h) renderer.setSize(w, h, false)
      active.paint(state, camera)
      ctx.drawImage(renderer.domElement, 0, 0)
      canvas.dataset.scene = sceneId
      canvas.dataset.lumens = state.lumens ?? ''
      canvas.dataset.kelvin = state.kelvin
      canvas.dataset.diffuse = state.diffuse
      canvas.dataset.fixture = state.fixtureId
      canvas.dataset.color = state.hex
      frame.dataset.stageState = 'ready'
    })
  }
  async function activate() {
    if (!visible || !sceneId) return
    if (active) return draw()
    if (pending?.id === sceneId) return
    frame.dataset.stageState = 'loading'
    init()
    if (!renderer) {
      poster.hidden = false
      frame.dataset.stageState = 'fallback'
      return
    }
    const id = sceneId
    if (!models.has(id)) models.set(id, world(id))
    const request = (pending = { id })
    let loaded
    try {
      ;[loaded] = await Promise.all([models.get(id), dustReady])
    } catch (error) {
      models.delete(id)
      if (pending === request) {
        pending = null
        poster.hidden = false
        poster.alt = '3D model unavailable. Showing a still of the ' + id + ' lesson.'
        frame.dataset.stageState = 'fallback'
      }
      console.warn('Unable to load lighting model', error)
      return
    }
    if (pending !== request || !frame.isConnected) return
    pending = null
    active = loaded
    camera = active.camera.clone()
    controls = new T.OrbitControls(camera, canvas)
    controls.enablePan = false
    controls.rotateSpeed = 0.24
    controls.target.fromArray(camera.userData.focus)
    if (hero) {
      camera.position.set(-1.05, 6.75, 7.2)
      controls.target.set(-1.1, 6.85, -5.2)
      camera.fov = 49
    }
    if (frame.clientWidth && frame.clientHeight) {
      camera.aspect = frame.clientWidth / frame.clientHeight
    }
    camera.updateProjectionMatrix()
    controls.update()
    const a = controls.getAzimuthalAngle(),
      p = controls.getPolarAngle(),
      d = controls.getDistance()
    controls.minAzimuthAngle = a - 0.51
    controls.maxAzimuthAngle = a + 0.51
    controls.minPolarAngle = p - 0.37
    controls.maxPolarAngle = p + 0.31
    controls.minDistance = 0.57 * d
    controls.maxDistance = 1.31 * d
    // Keep unmodified wheel gestures available to the article.
    controls.enableZoom = false
    canvas.onwheel = (e) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      if (e.deltaY < 0) controls.dollyIn(0.94)
      else controls.dollyOut(0.94)
      controls.update()
    }
    controls.saveState()
    controls.addEventListener('change', draw)
    canvas.onkeydown = (e) => {
      const actions = {
        ArrowLeft: () => controls.rotateLeft(0.055),
        ArrowRight: () => controls.rotateLeft(-0.055),
        ArrowUp: () => controls.rotateUp(0.055),
        ArrowDown: () => controls.rotateUp(-0.055),
        '+': () => controls.dollyIn(0.9),
        '=': () => controls.dollyIn(0.9),
        '-': () => controls.dollyOut(0.9),
        Home: () => controls.reset(),
      }
      if (Object.hasOwn(actions, e.key)) {
        e.preventDefault()
        actions[e.key]()
        controls.update()
      }
    }
    draw()
  }
  const observer = new IntersectionObserver(
    ([entry]) => {
      visible = entry.isIntersecting
      if (visible) activate()
    },
    { rootMargin: '120px' },
  )
  observer.observe(frame)
  const resize = new ResizeObserver(draw)
  resize.observe(frame)
  const stage = {
    draw,
    update(id, s) {
      if (id !== sceneId) {
        sceneId = id
        active = null
        pending = null
        controls?.dispose()
        if (!hero) poster.src = '/textures/thumb-' + id + '.jpg'
        frame.dataset.stageState = 'loading'
        delete canvas.dataset.scene
      }
      state = { ...s }
      activate()
    },
    destroy() {
      pending = null
      observer.disconnect()
      resize.disconnect()
      controls?.dispose()
      stages.delete(stage)
      cancelAnimationFrame(raf)
    },
  }
  stages.add(stage)
  return stage
}
export function hero(frame) {
  const stage = viewer(frame, true)
  const slider = document.getElementById('skyglow')
  slider.oninput = () =>
    stage.update('street', {
      fixtureId: 'cobra',
      hex: '#ffce97',
      kelvin: 2900,
      bright: 0.22 + slider.value * 0.0078,
      shield: 1,
      diffuse: 0.25,
      blueFactor: 0.27,
      skyglow: slider.value / 100,
    })
  slider.oninput()
}
