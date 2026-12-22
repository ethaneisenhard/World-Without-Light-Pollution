import { scenes } from './worlds.js'
import { viewer, hero } from './scene-viewer.js'
// Deep-red "night vision" light — not a Kelvin temperature (it's monochromatic).
var RED = { r: 255, g: 42, b: 22 }

// ── Color science ────────────────────────────────────────────────────────

function clamp01(v) {
  return Math.max(0, Math.min(1, v))
}

/** Tanner Helland approximation: Kelvin → sRGB. */
function kelvinToRgb(k) {
  var t = k / 100
  var r, g, b
  if (t <= 66) r = 255
  else r = 329.698727446 * Math.pow(t - 60, -0.1332047592)
  if (t <= 66) g = 99.4708025861 * Math.log(t) - 161.1195681661
  else g = 288.1221695283 * Math.pow(t - 60, -0.0755148492)
  if (t >= 66) b = 255
  else if (t <= 19) b = 0
  else b = 138.5177312231 * Math.log(t - 10) - 305.0447927307
  return {
    r: Math.round(clamp01(r / 255) * 255),
    g: Math.round(clamp01(g / 255) * 255),
    b: Math.round(clamp01(b / 255) * 255),
  }
}

function rgbHex(c) {
  return (
    '#' +
    [c.r, c.g, c.b]
      .map(function (v) {
        return ('0' + v.toString(16)).slice(-2)
      })
      .join('')
  )
}

function fmtLumens(v) {
  return Number(v).toLocaleString('en-US') + ' lm'
}

function fmtKelvin(v) {
  return Number(v).toLocaleString('en-US') + ' K'
}

function fmtDiffuse(v) {
  if (v < 20) return 'Bare / direct'
  if (v < 55) return 'Partly covered'
  return 'Frosted cover'
}

// ── Derived state ────────────────────────────────────────────────────────

function makeState(scene, lumens, kelvin, fixtureId, redMode, diffuse) {
  var t = clamp01((lumens - scene.lumens.min) / (scene.lumens.max - scene.lumens.min))
  var color = redMode ? RED : kelvinToRgb(kelvin)
  var bright = Math.pow(t, 0.55)
  var blueFactor = redMode ? 0 : clamp01((kelvin - 3000) / 3500)
  var shield = shieldFor(scene, fixtureId)
  var d = clamp01(diffuse)
  // Blue-rich light scatters more → more skyglow; shielding cuts uplight.
  // A downward cover also takes the spear out of the beam — less punchy scatter.
  var skyglow = redMode ? 0 : clamp01(bright * (0.3 + 0.7 * blueFactor) * shield * (1 - 0.22 * d))
  return {
    lumens: lumens,
    kelvin: kelvin,
    fixtureId: fixtureId,
    redMode: redMode,
    diffuse: d,
    t: t,
    bright: bright,
    blueFactor: blueFactor,
    shield: shield,
    skyglow: skyglow,
    starOpacity: clamp01(1 - skyglow * 1.15),
    color: color,

    hex: rgbHex(color),
  }
}

function shieldFor(scene, fixtureId) {
  for (var i = 0; i < scene.fixtures.length; i++) {
    if (scene.fixtures[i].id === fixtureId) return scene.fixtures[i].shield
  }
  return 1
}

function computeVerdict(s) {
  if (s.redMode)
    return {
      tone: 'good',
      label: 'Red light',
      note: 'Zero blue — preserves night vision, wildlife-safe, no glare.',
    }
  if (s.diffuse >= 0.65 && s.t < 0.75)
    return {
      tone: 'good',
      label: 'Soft cover',
      note: 'Same lumens, no spear — a frosted cover turns glare into a pool.',
    }
  if (s.diffuse < 0.18 && s.t >= 0.55)
    return {
      tone: 'warn',
      label: 'Bare bulb',
      note: 'A direct beam. A cover turns the same lumens into a pool.',
    }
  if (s.kelvin <= 3000 && s.t < 0.55)
    return { tone: 'good', label: 'Warm & modest', note: 'Kind to the sky — the right light, aimed down.' }
  if (s.kelvin <= 3000)
    return {
      tone: 'warn',
      label: 'Warm and bright',
      note: 'Lovely color. A little less would be enough when the street is empty.',
    }
  if (s.kelvin >= 5000 && s.t >= 0.5)
    return {
      tone: 'warn',
      label: 'Cool and bright',
      note: 'Warmer and a bit lower would be easier on eyes and on the sky.',
    }
  if (s.kelvin >= 4000)
    return { tone: 'warn', label: 'Cool white', note: 'Under 3000K keeps more of the night.' }
  return { tone: 'warn', label: 'Almost there', note: 'Aim it down, ease it after hours.' }
}

var MARKS = [
  {
    id: 'stars',
    label: 'Stars',
    tip: 'Night sky you can still see. Skyglow washes these out.',
  },
  {
    id: 'sky',
    label: 'Skyglow',
    tip: 'Lumens that missed the ground and scattered into the air. This is light pollution.',
  },
  {
    id: 'source',
    label: 'Fixture',
    tip: 'Lumens — total light this fixture emits, in every direction.',
  },
  {
    id: 'pool',
    label: 'Ground pool',
    tip: 'Lux — light that actually landed. This is the only light that helps you see.',
  },
  {
    id: 'beam',
    label: 'Glare',
    tip: 'Direct light is a spear (high candela). A cover spreads it — same lumens, less punch.',
  },
  {
    id: 'spill',
    label: 'Light spill',
    tip: 'Indoor light leaking outside. A shade keeps the night where it belongs.',
  },
]

var KEY = [
  { id: 'lumens', term: 'Lumens', mean: 'How much light the fixture emits — not how well you can see.' },
  { id: 'lux', term: 'Lux', mean: 'Light that actually lands (the pool on the ground).' },
  { id: 'kelvin', term: 'Kelvin', mean: 'Color. Above 3000K = more blue = more skyglow.' },
  { id: 'shield', term: 'Shielding', mean: 'Same lumens, different aim. Down = useful. Up = waste.' },
  {
    id: 'diffuse',
    term: 'Diffusion',
    mean: 'A cover spreads the same lumens. Direct = a harsh spear. Diffuse = a soft pool.',
  },
  { id: 'skyglow', term: 'Skyglow', mean: 'Wasted light that steals the stars.' },
]

// ── Mount ────────────────────────────────────────────────────────────────

function mount(host) {
  if (!host || host.getAttribute('data-nl-mounted')) return
  host.setAttribute('data-nl-mounted', '1')

  var compact = host.getAttribute('data-nl-compact') === '1'
  var lockSceneId = host.dataset.nlScene || new URLSearchParams(location.search).get('scene')
  var lockFixture = host.getAttribute('data-nl-fixture') || ''
  var startLumens = host.getAttribute('data-nl-lumens')
  var startKelvin = host.getAttribute('data-nl-kelvin')
  var startRed = host.getAttribute('data-nl-red') === '1'
  var startDiffuse = host.getAttribute('data-nl-diffuse')
  var controlSet = (host.getAttribute('data-nl-controls') || 'lumens,kelvin,fixture,red,diffuse').split(',')

  host.innerHTML = ''
  var root = document.createElement('div')
  root.className = compact ? 'nl-lab nl-lab--compact' : 'nl-lab'

  var tabs = document.createElement('div')
  tabs.className = 'nl-lab__tabs'
  tabs.setAttribute('role', 'tablist')

  var teach = document.createElement('p')
  teach.className = 'nl-lab__teach'

  var stage = document.createElement('div')
  stage.className = 'nl-lab__stage'

  var sceneWrap = document.createElement('div')
  sceneWrap.className = 'nl-lab__scene'
  const frame = document.createElement('div')
  frame.className = 'nl-lab__frame'
  sceneWrap.append(frame)
  const preview = viewer(frame)
  var marksLayer = document.createElement('div')
  marksLayer.className = 'nl-lab__marks'
  marksLayer.setAttribute('aria-label', 'What you are looking at')
  var markLive = {}
  const prefix = host.dataset.nlEmbed || 'full'
  MARKS.forEach(function (m) {
    var wrap = document.createElement('div')
    wrap.className = 'nl-lab__mark nl-lab__mark--' + m.id
    wrap.setAttribute('data-nl-mark', m.id)
    var btn = document.createElement('button')
    btn.type = 'button'
    btn.className = 'nl-lab__mark-btn'
    btn.setAttribute('aria-expanded', 'false')
    btn.setAttribute('aria-describedby', prefix + '-tip-' + m.id)
    var live = document.createElement('span')
    live.className = 'nl-lab__mark-label'
    live.textContent = m.label
    btn.innerHTML = '<span class="nl-lab__mark-i" aria-hidden="true">i</span> '
    btn.appendChild(live)
    var tip = document.createElement('span')
    tip.className = 'nl-lab__tip'
    tip.id = prefix + '-tip-' + m.id
    tip.setAttribute('role', 'tooltip')
    tip.textContent = m.tip
    btn.addEventListener('click', function (ev) {
      ev.stopPropagation()
      var open = !wrap.classList.contains('is-open')
      marksLayer.querySelectorAll('.nl-lab__mark.is-open').forEach(function (n) {
        n.classList.remove('is-open')
        var b = n.querySelector('.nl-lab__mark-btn')
        if (b) b.setAttribute('aria-expanded', 'false')
      })
      wrap.classList.toggle('is-open', open)
      btn.setAttribute('aria-expanded', open ? 'true' : 'false')
    })
    wrap.append(btn, tip)
    marksLayer.appendChild(wrap)
    markLive[m.id] = live
  })
  sceneWrap.appendChild(marksLayer)
  if (!compact) {
    const hint = document.createElement('small')
    hint.textContent = 'Drag or use arrow keys to look around. Press + or − to zoom and Home to reset.'
    sceneWrap.append(hint)
  }
  function closeMarks() {
    marksLayer.querySelectorAll('.nl-lab__mark.is-open').forEach(function (n) {
      n.classList.remove('is-open')
      var b = n.querySelector('.nl-lab__mark-btn')
      if (b) b.setAttribute('aria-expanded', 'false')
    })
  }

  sceneWrap.addEventListener('click', closeMarks)
  sceneWrap.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeMarks()
  })
  var panel = document.createElement('div')
  panel.className = 'nl-lab__panel'

  var readout = document.createElement('div')
  readout.className = 'nl-lab__readout'
  var chip = document.createElement('span')
  chip.className = 'nl-lab__chip'
  chip.setAttribute('aria-hidden', 'true')
  var lumValue = document.createElement('span')
  lumValue.className = 'nl-lab__value'
  var kelValue = document.createElement('span')
  kelValue.className = 'nl-lab__value'
  readout.append(chip, lumValue, kelValue)

  function infoBtn(tipText) {
    var wrap = document.createElement('span')
    wrap.className = 'nl-lab__info'
    var btn = document.createElement('button')
    btn.type = 'button'
    btn.className = 'nl-lab__info-btn'
    btn.setAttribute('aria-label', tipText)
    btn.textContent = 'i'
    var tip = document.createElement('span')
    tip.className = 'nl-lab__info-tip'
    tip.setAttribute('role', 'tooltip')
    tip.textContent = tipText
    wrap.append(btn, tip)
    return wrap
  }

  function makeField(labelText, tipText, min, max, value) {
    var field = document.createElement('div')
    field.className = 'nl-lab__field'
    var label = document.createElement('label')
    label.className = 'nl-lab__label'
    var name = document.createElement('span')
    name.className = 'nl-lab__label-name'
    name.append(document.createTextNode(labelText + ' '), infoBtn(tipText))
    var val = document.createElement('b')
    val.setAttribute('data-v', '')
    label.append(name, val)
    var range = document.createElement('input')
    range.type = 'range'
    range.setAttribute('aria-label', labelText)
    range.className = 'nl-lab__range'
    range.min = String(min)
    range.max = String(max)
    range.step = '1'
    range.value = String(value)
    field.append(label, range)
    return { field: field, range: range, valueNode: val }
  }

  var lumField = makeField(
    'Lumens',
    'Total light the fixture emits. More lumens does not mean you can see better — it often means more glare.',
    0,
    0,
    0,
  )
  var kelField = makeField(
    'Kelvin',
    'Color temperature. Warm amber is under 3000K. Cool blue-white above 4000K scatters farther and drives skyglow.',
    0,
    0,
    0,
  )

  var fixtureRow = document.createElement('div')
  fixtureRow.className = 'nl-lab__segrow'
  var fixtureLabel = document.createElement('div')
  fixtureLabel.className = 'nl-lab__seglabel'
  var fixtureName = document.createElement('span')
  fixtureName.className = 'nl-lab__label-name'
  fixtureName.append(
    document.createTextNode('Fixture / shielding '),
    infoBtn('Same lumens, different aim. A shield points light at the ground instead of the sky.'),
  )
  fixtureLabel.appendChild(fixtureName)
  var fixtureSeg = document.createElement('div')
  fixtureSeg.className = 'nl-lab__seg'
  fixtureRow.append(fixtureLabel, fixtureSeg)

  var diffField = makeField(
    'Cover / diffusion',
    'Bare bulb = a harsh spear of light. A frosted cover spreads the same lumens into a soft pool — less glare, same seeing.',
    0,
    100,
    0,
  )

  var colorRow = document.createElement('div')
  colorRow.className = 'nl-lab__segrow'
  var colorLabel = document.createElement('div')
  colorLabel.className = 'nl-lab__seglabel'
  var colorName = document.createElement('span')
  colorName.className = 'nl-lab__label-name'
  colorName.append(
    document.createTextNode('White or red '),
    infoBtn('White uses Kelvin. Red is deep red — no blue, so night vision stays.'),
  )
  colorLabel.appendChild(colorName)
  var colorSeg = document.createElement('div')
  colorSeg.className = 'nl-lab__seg nl-lab__seg--pair'
  colorSeg.setAttribute('role', 'group')
  colorSeg.setAttribute('aria-label', 'White or red')

  function makeColorBtn(id, label, extraClass) {
    var b = document.createElement('button')
    b.type = 'button'
    b.className = 'nl-lab__segbtn' + (extraClass ? ' ' + extraClass : '')
    b.setAttribute('aria-pressed', 'false')
    var dot = document.createElement('span')
    dot.className = 'nl-lab__dot' + (id === 'red' ? '' : ' nl-lab__dot--white')
    b.append(dot, document.createTextNode(label))
    b.addEventListener('click', function () {
      redMode = id === 'red'
      syncColorBtns()
      render()
    })
    return b
  }
  var whiteBtn = makeColorBtn('white', 'White')
  var redBtn = makeColorBtn('red', 'Red night light', 'nl-lab__segbtn--red')
  colorSeg.append(whiteBtn, redBtn)
  colorRow.append(colorLabel, colorSeg)

  function syncColorBtns() {
    whiteBtn.setAttribute('aria-pressed', redMode ? 'false' : 'true')
    redBtn.setAttribute('aria-pressed', redMode ? 'true' : 'false')
  }

  var meter = document.createElement('div')
  meter.className = 'nl-lab__meter'
  meter.innerHTML =
    '<div class="nl-lab__meter-label"><span>Skyglow</span><span data-v>0%</span></div>' +
    '<div class="nl-lab__meter-bar"><span class="nl-lab__meter-fill"></span></div>'
  var meterValue = meter.querySelector('[data-v]')
  var meterFill = meter.querySelector('.nl-lab__meter-fill')

  var presets = document.createElement('div')
  presets.className = 'nl-lab__presets'

  var verdict = document.createElement('div')
  verdict.className = 'nl-lab__verdict'
  verdict.innerHTML = '<div class="nl-lab__verdict-label"></div><div class="nl-lab__verdict-note"></div>'
  var verdictLabel = verdict.querySelector('.nl-lab__verdict-label')
  var verdictNote = verdict.querySelector('.nl-lab__verdict-note')

  var key = document.createElement('div')
  key.className = 'nl-lab__key'
  key.setAttribute('aria-label', 'Lighting terms')
  var keyTitle = document.createElement('p')
  keyTitle.className = 'nl-lab__key-title'
  keyTitle.textContent = 'Lumens, lux, Kelvin'
  var keyGrid = document.createElement('dl')
  keyGrid.className = 'nl-lab__key-grid'
  KEY.forEach(function (item) {
    var row = document.createElement('div')
    row.className = 'nl-lab__key-item nl-lab__key-item--' + item.id
    var dt = document.createElement('dt')
    dt.textContent = item.term
    var dd = document.createElement('dd')
    dd.textContent = item.mean
    row.append(dt, dd)
    keyGrid.appendChild(row)
  })
  key.append(keyTitle, keyGrid)

  panel.append(
    readout,
    lumField.field,
    kelField.field,
    fixtureRow,
    diffField.field,
    colorRow,
    meter,
    presets,
    verdict,
  )
  stage.append(sceneWrap, panel)
  verdict.setAttribute('aria-live', 'polite')
  root.append(tabs, teach, stage, key)
  host.appendChild(root)

  var activeIndex = 0
  if (lockSceneId) {
    for (var si = 0; si < scenes.length; si++) {
      if (scenes[si].id === lockSceneId) {
        activeIndex = si
        break
      }
    }
  }
  var fixtureId = scenes[0].defaultFixture
  var redMode = false

  function currentScene() {
    return scenes[activeIndex]
  }

  function renderSceneTabs() {
    tabs.innerHTML = ''
    scenes.forEach(function (scene, i) {
      var b = document.createElement('button')
      b.type = 'button'
      b.className = 'nl-lab__tab'
      b.setAttribute('role', 'tab')
      b.tabIndex = i === activeIndex ? 0 : -1
      b.addEventListener('keydown', (e) => {
        const direction = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
        if (!direction) return
        e.preventDefault()
        tabs.children[(activeIndex + direction + scenes.length) % scenes.length].click()
      })
      b.setAttribute('aria-selected', i === activeIndex ? 'true' : 'false')
      b.textContent = scene.label
      b.addEventListener('click', function () {
        if (activeIndex === i) return
        history.replaceState(null, '', '?scene=' + scene.id)
        activeIndex = i
        applyScene()
        tabs.children[i].focus({ preventScroll: true })
      })
      tabs.appendChild(b)
    })
  }

  function renderFixtures() {
    fixtureSeg.innerHTML = ''
    var scene = currentScene()
    fixtureRow.hidden = scene.fixtures.length < 2 || (compact && !controlSet.includes('fixture'))
    scene.fixtures.forEach(function (f) {
      var b = document.createElement('button')
      b.type = 'button'
      b.className = 'nl-lab__segbtn'
      b.setAttribute('aria-pressed', f.id === fixtureId ? 'true' : 'false')
      b.textContent = f.label
      b.addEventListener('click', function () {
        fixtureId = f.id
        sceneWrap.setAttribute('data-nl-fixture', f.id)
        for (const option of fixtureSeg.children) option.setAttribute('aria-pressed', String(option === b))
        render()
      })
      fixtureSeg.appendChild(b)
    })
    if (compact) {
      colorRow.hidden = controlSet.indexOf('red') < 0
    } else {
      colorRow.hidden = !scene.redSupport
    }
  }

  function renderPresets() {
    presets.innerHTML = ''
    currentScene().presets.forEach(function (p) {
      var b = document.createElement('button')
      b.type = 'button'
      b.className = 'nl-lab__preset'
      b.textContent = p.label
      b.addEventListener('click', function () {
        lumField.range.value = String(p.lumens)
        kelField.range.value = String(p.kelvin)
        diffField.range.value = String(p.diffuse != null ? p.diffuse : 0)
        redMode = !!p.red
        fixtureId = p.fixture || currentScene().defaultFixture
        sceneWrap.dataset.nlFixture = fixtureId
        renderFixtures()
        syncColorBtns()
        render()
      })
      presets.appendChild(b)
    })
  }

  function applyScene() {
    closeMarks()
    var scene = currentScene()
    lumField.range.min = String(scene.lumens.min)
    lumField.range.max = String(scene.lumens.max)
    lumField.range.value = startLumens || String(scene.lumens.value)
    kelField.range.min = String(scene.kelvin.min)
    kelField.range.max = String(scene.kelvin.max)
    kelField.range.value = startKelvin || String(scene.kelvin.value)
    fixtureId = lockFixture || scene.defaultFixture
    sceneWrap.setAttribute('data-nl-fixture', fixtureId)
    redMode = startRed
    syncColorBtns()
    meter.querySelector('.nl-lab__meter-label span').textContent = scene.meterLabel
    teach.textContent = scene.teach
    sceneWrap.setAttribute('data-nl-scene', scene.id)
    if (startDiffuse != null && startDiffuse !== '') {
      diffField.range.value = startDiffuse
    } else {
      diffField.range.value = '0'
    }
    if (compact) {
      marksLayer.hidden = true
      teach.hidden = true
      tabs.hidden = true
      key.hidden = true
      presets.hidden = true
      lumField.field.hidden = controlSet.indexOf('lumens') < 0
      kelField.field.hidden = controlSet.indexOf('kelvin') < 0
      fixtureRow.hidden = controlSet.indexOf('fixture') < 0
      diffField.field.hidden = controlSet.indexOf('diffuse') < 0
      colorRow.hidden = controlSet.indexOf('red') < 0
    }
    renderSceneTabs()
    renderFixtures()
    renderPresets()
    render()
  }

  function render() {
    var scene = currentScene()
    var lumens = Number(lumField.range.value)
    var kelvin = Number(kelField.range.value)
    var diffuse = Number(diffField.range.value) / 100
    var s = makeState(scene, lumens, kelvin, fixtureId, redMode, diffuse)

    preview.update(scene.id, s)
    const reading = scene.id === 'phone' ? s.bright * s.blueFactor : s.skyglow
    lumField.valueNode.textContent = fmtLumens(lumens)
    kelField.valueNode.textContent = redMode ? 'Night-vision red' : fmtKelvin(kelvin)
    diffField.valueNode.textContent = fmtDiffuse(Number(diffField.range.value))
    for (const field of [lumField, kelField, diffField])
      field.range.setAttribute('aria-valuetext', field.valueNode.textContent)
    kelField.range.disabled = redMode
    lumField.range.style.accentColor = s.hex
    kelField.range.style.accentColor = redMode ? rgbHex(RED) : s.hex

    chip.style.background = s.hex
    lumValue.innerHTML = '<strong>' + fmtLumens(lumens) + '</strong>'
    kelValue.innerHTML = '<strong>' + (redMode ? 'Red light' : fmtKelvin(kelvin)) + '</strong>'

    meterFill.style.width = (reading * 100).toFixed(0) + '%'
    meterValue.textContent = (reading * 100).toFixed(0) + '%'

    var v = computeVerdict(s)
    verdict.setAttribute('data-tone', v.tone)
    verdictLabel.textContent = v.label
    verdictNote.textContent = v.note

    var skyPct = (s.skyglow * 100).toFixed(0) + '%'
    markLive.stars.textContent = s.starOpacity < 0.35 ? 'Stars gone' : 'Stars'
    markLive.sky.textContent = 'Skyglow ' + skyPct
    markLive.source.textContent = fmtLumens(lumens)
    switch (scene.id) {
      case 'room':
        markLive.pool.textContent = 'Floor pool'
        markLive.spill.textContent = 'Light spill'
        break
      case 'phone':
        markLive.pool.textContent = 'Face wash'
        markLive.spill.textContent = 'In your eyes'
        break
      case 'tv':
        markLive.pool.textContent = 'Couch wash'
        markLive.spill.textContent = 'Room flood'
        break
      case 'clutter':
        markLive.pool.textContent = 'Street'
        markLive.spill.textContent = 'Sign fight'
        break
      default:
        markLive.pool.textContent = 'Ground pool'
        markLive.spill.textContent = 'Light spill'
    }
    markLive.beam.textContent = s.diffuse >= 0.55 ? 'Soft wash' : s.t > 0.6 ? 'Harsh glare' : 'Direct beam'
  }

  lumField.range.addEventListener('input', render)
  kelField.range.addEventListener('input', render)
  diffField.range.addEventListener('input', render)

  applyScene()

  return {
    destroy: function () {
      preview.destroy()
      root.remove()
      host.removeAttribute('data-nl-mounted')
    },
  }
}

window.__AS_LUMEN_LAB = { mount }
document.querySelectorAll('[data-as-lumen-lab]').forEach(mount)
if (document.querySelector('#night')) hero(document.querySelector('#night'))
