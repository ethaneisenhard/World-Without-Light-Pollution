var scenes = [
  {
    id: 'car',
    label: 'Car headlights',
    teach:
      'High beams throw glare into your eyes and the sky. Aimed low — or deep red — lights the road instead.',
    meterLabel: 'Skyglow',
    redSupport: true,
    fixtures: [
      { id: 'high', label: 'High beams', shield: 1.0 },
      { id: 'low', label: 'Low beams', shield: 0.3 },
    ],
    defaultFixture: 'high',
    lumens: { min: 200, max: 4000, value: 3200 },
    kelvin: { min: 1800, max: 6500, value: 6000 },
    presets: [
      { label: 'Cool LED', lumens: 3200, kelvin: 6000 },
      { label: 'Halogen', lumens: 1500, kelvin: 3200 },
      { label: 'Aimed low', fixture: 'low', lumens: 1200, kelvin: 3000 },
      { label: 'Red night', lumens: 800, kelvin: 1800, red: true },
      { label: 'Frosted cover', lumens: 1400, kelvin: 3000, diffuse: 80 },
    ],
  },
  {
    id: 'street',
    label: 'Street lamp',
    teach: 'A pale dome over the roofs. Aimed down and warmer, the sidewalk stays and the sky comes back.',
    meterLabel: 'Skyglow',
    redSupport: true,
    fixtures: [
      { id: 'cobra', label: 'Street lamp, no shade', shield: 1.0 },
      { id: 'bollard', label: 'Street lamp with a shade', shield: 0.15 },
    ],
    defaultFixture: 'cobra',
    lumens: { min: 100, max: 10000, value: 4000 },
    kelvin: { min: 1800, max: 6500, value: 4000 },
    presets: [
      { label: 'No shade', lumens: 4000, kelvin: 4000 },
      { label: 'With a shade', fixture: 'bollard', lumens: 2000, kelvin: 2700 },
      { label: 'Dimmed at 3am', fixture: 'bollard', lumens: 800, kelvin: 2200 },
      { label: 'Red night', lumens: 600, kelvin: 1800, red: true },
      { label: 'Frosted cover', lumens: 2200, kelvin: 2700, diffuse: 85 },
    ],
  },
  {
    id: 'room',
    label: 'Room',
    teach: 'Indoor light leaking out the window. Warm, dim, and shaded keeps the night outside.',
    meterLabel: 'Light spill',
    redSupport: true,
    fixtures: [
      { id: 'overhead', label: 'Bare overhead', shield: 1.0 },
      { id: 'lamp', label: 'Shaded lamp', shield: 0.25 },
    ],
    defaultFixture: 'overhead',
    lumens: { min: 50, max: 2000, value: 800 },
    kelvin: { min: 1800, max: 6500, value: 2700 },
    presets: [
      { label: 'Daylight bulb', lumens: 1600, kelvin: 5000 },
      { label: 'Warm white', lumens: 800, kelvin: 2700 },
      { label: 'Night lamp', fixture: 'lamp', lumens: 250, kelvin: 2200 },
      { label: 'Red night', lumens: 180, kelvin: 1800, red: true },
    ],
  },
  {
    id: 'phone',
    label: 'Phone screen',
    teach: 'The screen fills the pillow. Dim it, or let it go red — the window keeps its stars.',
    meterLabel: 'Blue glare',
    redSupport: true,
    fixtures: [{ id: 'hand', label: 'In your hand', shield: 1.0 }],
    defaultFixture: 'hand',
    lumens: { min: 20, max: 800, value: 400 },
    kelvin: { min: 1800, max: 6500, value: 6500 },
    presets: [
      { label: 'Full blast', lumens: 700, kelvin: 6500 },
      { label: 'Night Shift', lumens: 180, kelvin: 2700 },
      { label: 'Red night', lumens: 90, kelvin: 1800, red: true },
    ],
  },
  {
    id: 'tv',
    label: 'Television',
    teach: 'HDR at midnight is a window-sized flood. Dim the set — the room should not outshine the show.',
    meterLabel: 'Room wash',
    redSupport: true,
    fixtures: [
      { id: 'hdr', label: 'HDR vivid', shield: 1.0 },
      { id: 'cinema', label: 'Dim cinema', shield: 0.28 },
    ],
    defaultFixture: 'hdr',
    lumens: { min: 80, max: 1600, value: 900 },
    kelvin: { min: 1800, max: 6500, value: 6500 },
    presets: [
      { label: 'HDR vivid', lumens: 1200, kelvin: 6500 },
      { label: 'Evening', fixture: 'cinema', lumens: 400, kelvin: 3000 },
      { label: 'Red night', lumens: 180, kelvin: 1800, red: true },
    ],
  },
  {
    id: 'clutter',
    label: 'Sign clutter',
    teach: 'One aimed light is easier to follow than a row of competing floods.',
    meterLabel: 'Visual noise',
    redSupport: true,
    fixtures: [
      { id: 'messy', label: 'Competing signs', shield: 1.0 },
      { id: 'calm', label: 'One aimed light', shield: 0.22 },
    ],
    defaultFixture: 'messy',
    lumens: { min: 200, max: 9000, value: 6000 },
    kelvin: { min: 1800, max: 6500, value: 4500 },
    presets: [
      { label: 'Strip mall', lumens: 7000, kelvin: 5000 },
      { label: 'One fixture', fixture: 'calm', lumens: 1800, kelvin: 2700 },
    ],
  },
]

// Street first — that's the lesson most people came for.
scenes.sort(function (a, b) {
  var order = { street: 1, car: 2, room: 3, phone: 4, tv: 5, clutter: 6 }
  return (order[a.id] || 9) - (order[b.id] || 9)
})

export { scenes }
