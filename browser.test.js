import { chromium } from '@playwright/test'
import assert from 'node:assert/strict'
import { fork } from 'node:child_process'
import { once } from 'node:events'
import { createServer } from 'node:net'

const probe = createServer().listen(0, '127.0.0.1')
await once(probe, 'listening')
const port = probe.address().port
await new Promise((resolve) => probe.close(resolve))
const base = 'http://127.0.0.1:' + port
const server = fork('server.js', [], { silent: true, env: { ...process.env, PORT: String(port) } })
server.stderr.pipe(process.stderr)
let browser
try {
  await Promise.race([
    once(server.stdout, 'data'),
    once(server, 'exit').then(() => {
      throw Error('Server closed')
    }),
  ])
  for (const path of [
    '/health',
    '/',
    '/api/catalog',
    '/api/view',
    '/llms.txt',
    '/.well-known/browserui',
    '/openapi.json',
    '/privacy',
    '/terms',
    '/cookies',
    '/models/street.glb',
    '/sitemap.xml',
    '/robots.txt',
  ]) {
    const result = await fetch(base + path)
    assert.equal(result.status, 200, path)
    console.log(
      result.status,
      path,
      result.headers.get('content-type'),
      (await result.arrayBuffer()).byteLength,
    )
  }
  assert.equal((await fetch(base + '/models/absent.glb')).status, 404)
  const md = await fetch(base, { headers: { Accept: 'text/markdown' } })
  assert.match(md.headers.get('content-type'), /text\/markdown/)
  assert.match(await md.text(), /Street lamp/)
  const mcp = await fetch(base + '/mcp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' },
    body: JSON.stringify({
      jsonrpc: '2.0',
      id: 1,
      method: 'tools/call',
      params: { name: 'list_catalog', arguments: {} },
    }),
  })
  assert.equal(mcp.status, 200)
  assert.equal(JSON.parse((await mcp.json()).result.content[0].text).length, 6)
  console.log('Markdown negotiation and POST /mcp list_catalog passed')
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--enable-unsafe-swiftshader'],
  })
  // Hold deferred enhancement until the server-rendered layout has actually painted.
  for (const width of [1440, 1280, 1024, 900, 768, 390]) {
    const home = await browser.newPage({ viewport: { width, height: width === 390 ? 844 : 900 } })
    const scripts = Promise.withResolvers()
    await home.route(/\/(dropdowns|menu|lumen-lab-3d)\.js$/, async (route) => {
      await scripts.promise
      await route.continue()
    })
    await home.addInitScript(() => {
      window.cls = 0
      const observer = new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) window.cls += entry.value
        }
      })
      observer.observe({ type: 'layout-shift', buffered: true })
    })
    await home.goto(base, { waitUntil: 'commit' })
    await home.waitForFunction(() => performance.getEntriesByName('first-contentful-paint').length)
    const layout = () =>
      home.locator('header nav, .embed, .editorial-media, #catalog').evaluateAll((elements) =>
        elements.map((element) => element.getBoundingClientRect().toJSON()),
      )
    const initial = await layout()
    scripts.resolve()
    await home.waitForLoadState('load')
    await home.waitForSelector('#night canvas[data-scene="street"]')
    await home.waitForFunction(() => document.querySelectorAll('.embed[data-nl-mounted]').length === 2)
    const stillLife = home.locator('.editorial-media img')
    await stillLife.scrollIntoViewIfNeeded()
    assert.deepEqual(await stillLife.evaluate(async (img) => {
      await img.decode()
      return [img.naturalWidth, img.naturalHeight]
    }), [1200, 800])
    assert.equal(await home.locator('#night canvas').isVisible(), true)
    await home.evaluate(() => window.scrollTo(0, 0))
    await home.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
    )
    const cls = await home.evaluate(() => window.cls)
    console.log('Homepage CLS', width, cls)
    assert.ok(cls < 0.005, `Homepage CLS at ${width}px was ${cls}`)
    assert.deepEqual(await layout(), initial, `Homepage geometry changed at ${width}px`)
    assert.equal(await home.locator('.nav-links').isVisible(), width > 1120)
    await home.close()
  }
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, reducedMotion: 'reduce' })
  const missing = await page.goto(base + '/404')
  assert.equal(missing.status(), 404)
  assert.equal(await page.locator('h1').count(), 1)
  await page.goto('about:blank')
  const errors = []
  page.on('console', (m) => {
    if (m.type() === 'error' || /WebGL.*(INVALID|ERROR)|THREE\./i.test(m.text())) errors.push(m.text())
  })
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('response', (r) => {
    if (!r.ok()) errors.push(r.status() + ' ' + r.url())
  })
  await page.addInitScript(() => {
    window.contexts = new Set()
    const get = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function (type, ...args) {
      const context = get.call(this, type, ...args)
      if (type.startsWith('webgl') && context) {
        window.contexts.add(context)
        this.addEventListener('webglcontextlost', () => console.error('WebGL context lost'))
      }
      return context
    }
  })
  const waitScene = async (id, root = page) => {
    try {
      await root
        .locator('canvas[data-scene="' + id + '"]:visible')
        .first()
        .waitFor({ timeout: 18000 })
    } catch (e) {
      console.log(errors)
      throw e
    }
  }
  const appearance = async (name) => {
    const trigger = page.locator('header .bui-select')
    await trigger.hover()
    await trigger.click()
    const menu = page.locator('.bui-menu')
    await menu.waitFor({ state: 'visible' })
    const iconCount = await menu.locator('.bui-icon').count()
    assert.equal(iconCount, 3)
    const styles = await trigger.evaluate((el) => {
      const s = getComputedStyle(el)
      return { color: s.color, bg: s.backgroundColor, radius: s.borderRadius }
    })
    const luminance = (rgb) => {
      const [r, g, b] = rgb
        .match(/\d+/g)
        .map((v) => Number(v) / 255)
        .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
      return 0.2126 * r + 0.7152 * g + 0.0722 * b
    }
    const fg = luminance(styles.color),
      bg = luminance(styles.bg)
    assert.ok((Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05) >= 4.5)
    await page.getByRole('option', { name, exact: true }).click()
    assert.equal(await page.locator('header .bui-value').innerText(), name)
    assert.ok(await page.locator('header .bui-value').isVisible())
    assert.ok(await page.locator('header .bui-leading .bui-icon').isVisible())
    assert.equal(await page.locator('html').getAttribute('data-mode'), name.toLowerCase())
  }
  await page.goto(base)
  await waitScene('street')
  if (process.env.CAPTURE_LABS) await page.screenshot({ path: '/tmp/ww-home.png' })
  assert.equal(await page.locator('#save,#filter').count(), 0)
  await appearance('Dark')
  assert.ok(await page.locator('header .nav-links').isVisible())
  assert.ok(!(await page.locator('#open').isVisible()))
  for (const theme of ['Dark', 'Light']) {
    await appearance(theme)
    const card = page.locator('.card').first()
    const rest = await card.evaluate((e) => {
      const s = getComputedStyle(e)
      return { bg: s.backgroundColor, border: parseFloat(s.borderTopWidth) }
    })
    assert.ok(rest.border >= 1, 'Cards must have a visible border')
    assert.notEqual(rest.bg, 'rgba(0, 0, 0, 0)', 'Cards must have a framed background surface')
    assert.equal(await card.locator('svg.hi').count(), 1)
    assert.ok(!(await page.content()).includes('↗'), 'Use Heroicons SVGs instead of raw ↗ glyphs')
    await card.hover()
    assert.equal(await card.evaluate((e) => getComputedStyle(e).backgroundColor), rest.bg)
  }
  await page.goto(base + '/lumens?scene=phone')
  await waitScene('phone')
  for (const id of ['street', 'car', 'room', 'phone', 'tv', 'clutter']) {
    const index = ['street', 'car', 'room', 'phone', 'tv', 'clutter'].indexOf(id)
    await page.locator('.nl-lab__tab').nth(index).click()
    await waitScene(id)
    assert.ok(page.url().endsWith('?scene=' + id))
    if (process.env.CAPTURE_LABS) await page.screenshot({ path: '/tmp/ww-' + id + '.png' })
    const frame = page.locator('canvas')
    const presets = await page.locator('.nl-lab__preset').all()
    for (const button of presets) await button.click()
    await presets[0].click()
    const pixel = () => frame.evaluate((c) => c.toDataURL('image/jpeg', 0.3).slice(-8000))
    const before = await pixel()
    for (const control of ['Lumens', 'Kelvin', 'Cover / diffusion']) {
      const input = page.getByRole('slider', { name: control })
      const attr = control === 'Cover / diffusion' ? 'diffuse' : control.toLowerCase()
      await input.press(attr === 'diffuse' ? 'End' : 'Home')
      const value = Number(await input.inputValue()) / (attr === 'diffuse' ? 100 : 1)
      await page.waitForFunction(
        ({ attr, value }) => Number(document.querySelector('canvas').dataset[attr]) === value,
        { attr, value },
      )
    }
    if (id !== 'phone') {
      await page.locator('.nl-lab__segrow').first().locator('button.nl-lab__segbtn').last().click()
      await page.waitForFunction(
        () =>
          document.querySelector('canvas').dataset.fixture ===
          document.querySelector('.nl-lab__scene').dataset.nlFixture,
      )
    }
    {
      await page.locator('.nl-lab__segbtn--red').click()
      await page.waitForSelector('canvas[data-color="#ff2a16"]')
      assert.ok(await page.getByRole('slider', { name: 'Kelvin' }).isDisabled())
      assert.equal(await page.locator('.nl-lab__meter-label [data-v]').innerText(), '0%')
    }
    assert.notEqual(await pixel(), before)
    await page.locator('.nl-lab__preset').first().click()
    assert.deepEqual(
      await frame.evaluate((c) => {
        const s = getComputedStyle(c)
        return { pointerEvents: s.pointerEvents, touchAction: s.touchAction }
      }),
      { pointerEvents: 'none', touchAction: 'auto' },
    )
    await page.locator('.nl-lab__mark-btn').first().click()
    assert.ok(await page.locator('.nl-lab__tip').first().isVisible())
    console.log('Rendered and controlled', id)
  }
  for (const [path, count] of Object.entries({
    '/': 2,
    '/what-is-light-pollution': 8,
    '/myths': 6,
    '/resources': 3,
    '/maps': 1,
    '/petition': 4,
    '/impacts': 3,
  })) {
    await page.goto(base + path)
    const embeds = page.locator('[data-nl-embed]')
    assert.equal(await embeds.count(), count)
    for (const el of await embeds.all()) {
      await el.evaluate((e) => e.scrollIntoView({ block: 'center' }))
      await waitScene(await el.getAttribute('data-nl-scene'), el)
      await el.getByRole('slider').first().press('Home')
      assert.equal(await page.evaluate(() => window.contexts.size), 1)
    }
    console.log('Shared renderer', path, count)
  }
  await page.goto(base + '/lumens?scene=phone')
  await waitScene('phone')
  await page.getByRole('button', { name: 'Night Shift', exact: true }).click()
  await page.waitForSelector('canvas[data-kelvin="2700"][data-lumens="180"]')
  await page.getByRole('button', { name: 'Red night', exact: true }).click()
  await page.waitForSelector('canvas[data-color="#ff2a16"][data-lumens="90"]')
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.goto(base + '/email-your-county')
  const letter = page.locator('#nl-county-letter-body')
  const body = await letter.inputValue()
  assert.ok(body.includes(base + '/petition'))
  await letter.fill(body + ' Edited')
  const mail = new URL(await page.locator('[href^="mailto:"]').getAttribute('href'))
  assert.equal(mail.searchParams.get('body'), await letter.inputValue())
  await page.click('[data-nl-copy]')
  await page.getByText('Copied', { exact: true }).waitFor()
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), await letter.inputValue())
  await page.setViewportSize({ width: 390, height: 844 })
  await page.waitForFunction(() => getComputedStyle(document.querySelector('#open')).display !== 'none')
  assert.ok(!(await page.locator('header .nav-links').isVisible()))
  await appearance('Dark')
  await page.click('#open')
  await page.waitForSelector('#menu[open]')
  assert.equal(await page.locator('#menu').evaluate((el) => getComputedStyle(el).borderRadius), '0px')
  await page.keyboard.press('Escape')
  await page.waitForSelector('#menu[open]', { state: 'detached' })
  assert.equal(await page.locator('#menu nav a').count(), 14)
  for (const url of [
    '/',
    '/lumens',
    '/resources',
    '/what-is-light-pollution',
    '/myths',
    '/email-your-county',
    '/contact',
    '/maps',
    '/about',
    '/petition',
    '/impacts',
    '/privacy',
    '/terms',
    '/cookies',
  ]) {
    await page.goto(base + url)
    if (url === '/' || url === '/lumens')
      if (process.env.CAPTURE_LABS)
        await page.screenshot({ path: '/tmp/ww-mobile' + (url === '/' ? 'home' : 'lab') + '.png' })
    assert.equal(await page.locator('h1').count(), 1)
    assert.equal(await page.locator('#save,#filter').count(), 0)
    assert.equal(await page.locator('link[rel=canonical]').getAttribute('href'), base + url)
    assert.equal(await page.locator('meta[property="og:image"]').count(), 1)
    assert.equal(await page.locator('script[type="application/ld+json"]').count(), 1)
    console.log('mobile', url)
    assert.equal(await page.locator('html').getAttribute('data-mode'), 'dark')
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    await appearance('Light')
    await appearance('Dark')
  }
  await page.click('[data-choice=no]')
  await page.click('[data-choice=yes]')
  await page.goto(base + '/cookies')
  await page.waitForFunction(() =>
    /Optional storage is on/.test(document.querySelector('#choice').textContent),
  )
  await page.click('[data-choice=no]')
  await page.waitForFunction(() =>
    /Only essentials are on/.test(document.querySelector('#choice').textContent),
  )
  assert.deepEqual(errors, [])
  console.log('No page, console, network or WebGL errors. Dialogs, controls, appearance and consent passed.')
} finally {
  await browser?.close()
  server.kill()
}
