import { test } from 'node:test'
import assert from 'node:assert/strict'
import { application } from './app.js'
import { localDB } from './lib/cloudflare/local.js'
import { readFile } from 'node:fs/promises'
const origin = 'https://example.test'
const app = application(
  { APP_ORIGIN: origin, DB: localDB() },
  async (file) => new Response(await readFile(new URL('./public/' + file, import.meta.url))),
)
const get = (path, headers = {}) => app.fetch(new Request(origin + path, { headers }))
test('catalog, spec, HTML, discovery and Markdown', async () => {
  const { items } = await (await get('/api/catalog')).json()
  const view = await (await get('/api/view')).json()
  assert.deepEqual(
    view.elements.grid.children,
    items.map((i) => i.id),
  )
  assert.match(await (await get('/')).text(), /id="catalog"/)
  assert.ok((await (await get('/', { accept: 'text/markdown' })).text()).includes(items[0].name))
  for (const path of ['/openapi.json', '/.well-known/browserui', '/lumen-lab-3d.js', '/llms.txt'])
    assert.equal((await get(path)).status, 200)
})
test('unconfigured routes and foreign origins fail closed', async () => {
  for (const path of ['/mcp/private', '/api/tasks', '/api/checkout', '/local.sqlite', '/.env'])
    assert.equal((await get(path)).status, 404)
  assert.equal((await get('/mcp', { origin: 'https://elsewhere.test' })).status, 403)
})
test('public MCP exposes exactly one read-only tool', async () => {
  const res = await app.fetch(
    new Request(origin + '/mcp', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' }),
    }),
  )
  assert.equal(res.status, 200)
  assert.deepEqual(
    (await res.json()).result.tools.map((t) => t.name),
    ['list_catalog'],
  )
})
test('OAuth discovery, scoped tools, durable reports and event polling', async () => {
  const { generateKeyPair, exportJWK, SignJWT } = await import('jose')
  const { privateKey, publicKey } = await generateKeyPair('ES256')
  const jwk = await exportJWK(publicKey)
  const issuer = 'https://identity.example',
    audience = origin + '/mcp/private'
  const db = localDB()
  const config = {
    APP_ORIGIN: origin,
    DB: db,
    OAUTH_ISSUER: issuer,
    OAUTH_AUDIENCE: audience,
    OAUTH_JWKS: issuer + '/jwks',
  }
  const secure = application(config, () => new Response(''))
  const original = globalThis.fetch
  globalThis.fetch = async (url) => {
    assert.equal(String(url), config.OAUTH_JWKS)
    return Response.json({ keys: [{ ...jwk, kid: 'fixture' }] })
  }
  try {
    const request = async (path, scope, body, user = 'writer') => {
      const jwt = await new SignJWT({ scope })
        .setProtectedHeader({ alg: 'ES256', typ: 'at+jwt', kid: 'fixture' })
        .setIssuer(issuer)
        .setSubject(user)
        .setAudience(audience)
        .setIssuedAt()
        .setExpirationTime('2m')
        .sign(privateKey)
      return secure.fetch(
        new Request(origin + path, {
          method: body ? 'POST' : 'GET',
          headers: {
            Authorization: 'Bearer ' + jwt,
            'content-type': 'application/json',
            accept: 'application/json, text/event-stream',
          },
          body: body ? JSON.stringify(body) : undefined,
        }),
      )
    }
    assert.equal((await secure.fetch(new Request(audience))).status, 401)
    const discovery = await secure.fetch(
      new Request(origin + '/.well-known/oauth-protected-resource/mcp/private'),
    )
    assert.equal((await discovery.json()).resource, audience)
    const id = 'report-123'
    assert.equal((await request('/api/tasks', 'tasks:read', { id })).status, 403)
    const launched = await request('/api/tasks', 'tasks:read tasks:write', { id })
    assert.equal(launched.status, 200)
    const saved = await launched.json()
    assert.equal(saved.status, 'completed')
    assert.deepEqual(await (await request('/api/tasks', 'tasks:read tasks:write', { id })).json(), saved)
    assert.equal((await request('/api/tasks/' + id, 'tasks:read', null, 'visitor')).status, 404)
    assert.match(
      await (await request('/api/tasks/' + id + '/events?after=2', 'tasks:read')).text(),
      /event: task/,
    )
    const result = await request('/mcp/private', 'tasks:read', {
      jsonrpc: '2.0',
      id: 1,
      method: 'tools/list',
    })
    assert.deepEqual((await result.json()).result.tools.map((t) => t.name).sort(), [
      'list_catalog',
      'task_status',
    ])
  } finally {
    globalThis.fetch = original
    db.close()
  }
})

test('public pages, discovery and branded errors', async () => {
  const paths = [
    '/',
    '/what-is-light-pollution',
    '/lumens',
    '/myths',
    '/impacts',
    '/petition',
    '/maps',
    '/resources',
    '/email-your-county',
    '/about',
    '/contact',
    '/privacy',
    '/terms',
    '/cookies',
  ]
  assert.match(await (await get('/robots.txt')).text(), /Sitemap: https:\/\/example.test\/sitemap.xml/)
  const xml = await (await get('/sitemap.xml')).text()
  assert.deepEqual(
    [...xml.matchAll(/<loc>(.*?)<\/loc>/g)].map((m) => m[1]),
    paths.map((p) => origin + p),
  )
  const titles = new Set(),
    descriptions = new Set()
  for (const path of [...paths, '/404']) {
    const res = await get(path + '?token=private')
    const html = await res.text()
    assert.equal((html.match(/<h1>/g) ?? []).length, 1)
    assert.ok(html.includes('href="/favicon.svg"'))
    assert.doesNotMatch(html, /token=private/)
    for (const href of paths.slice(1)) assert.ok(html.includes('href="' + href + '"'))
    assert.doesNotMatch(html, /Saved \(0\)|id="(?:save|filter)"|reading_list|\[\[lab:/)
    titles.add(html.match(/<title>(.*?)<\/title>/)[1])
    descriptions.add(html.match(/name="description" content="([^"]+)"/)[1])
    if (path === '/404') {
      assert.equal(res.status, 404)
      assert.equal(res.headers.get('x-robots-tag'), 'noindex')
      assert.match(html, /404[\s\S]*href="\/"/)
    } else {
      assert.equal(res.status, 200)
    }
    {
      for (const key of ['og:image', 'twitter:image'])
        assert.ok(html.includes(key + '" content="' + origin + '/og.png"'))
      assert.ok(html.includes('content="summary_large_image"'))
      assert.ok(html.includes('rel="canonical" href="' + origin + path + '"'))
      assert.match(html, /name="description".*\n[\s\S]*og:title[\s\S]*twitter:card/)
      assert.equal(JSON.parse(html.match(/application\/ld\+json">([^<]+)/)[1]).url, origin + path)
    }
  }
  assert.equal(titles.size, 15)
  assert.equal(descriptions.size, 15)
  assert.equal((await get('/api/catalog')).headers.get('x-robots-tag'), 'noindex')
  assert.match((await get('/api/missing')).headers.get('content-type'), /json/)
})

test('serves branded icons and a large social card', async () => {
  assert.match(await (await get('/favicon.svg')).text(), /<svg/)
  for (const [path, w, h] of [
    ['/og.png', 1200, 630],
    ['/favicon-32.png', 32, 32],
    ['/apple-touch-icon.png', 180, 180],
  ]) {
    const res = await get(path)
    assert.equal(res.status, 200)
    const png = Buffer.from(await res.arrayBuffer())
    assert.equal(png.toString('ascii', 1, 4), 'PNG')
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [w, h])
  }
})

test('six complete scenario records with valid binary glTF and JPEG posters', async () => {
  const { items } = await (await get('/api/catalog')).json()
  assert.deepEqual(
    items.map((i) => i.id),
    ['street', 'car', 'room', 'phone', 'tv', 'clutter'],
  )
  for (const item of items) {
    assert.ok(item.description.length > 20)
    assert.ok(item.presets.length >= 2)
    assert.equal(item.model, '/models/' + item.id + '.glb')
    const res = await get(item.model)
    assert.equal(res.status, 200)
    assert.equal(res.headers.get('content-type'), 'model/gltf-binary')
    assert.equal(res.headers.get('x-content-type-options'), 'nosniff')
    const data = Buffer.from(await res.arrayBuffer())
    assert.equal(data.toString('ascii', 0, 4), 'glTF')
    assert.equal(data.readUInt32LE(4), 2)
    assert.equal(data.readUInt32LE(8), data.length)
    const gltf = JSON.parse(data.toString('utf8', 20, 20 + data.readUInt32LE(12)))
    assert.equal(gltf.asset.version, '2.0')
    assert.match(gltf.asset.generator, /Blender/)
    const names = gltf.nodes.map((n) => n.name)
    for (const group of ['FIXTURE_PRIMARY', 'DIFFUSE_COVER', 'EMISSIVE_SOURCE'])
      assert.ok(names.includes(group), item.id + ' ' + group)
    if (item.id !== 'phone') assert.ok(names.includes('FIXTURE_ALT'))
    assert.ok(gltf.materials.some((m) => m.normalTexture && m.pbrMetallicRoughness.metallicRoughnessTexture))
    assert.ok(gltf.meshes.every((m) => m.primitives.every((p) => p.attributes.TEXCOORD_0 != null)))
    assert.ok(gltf.images.every((image) => image.bufferView != null))
    if (['phone', 'tv', 'clutter'].includes(item.id)) assert.ok(gltf.materials.some((m) => m.emissiveTexture))
    assert.equal(gltf.cameras.length, 1)
    const img = await get(item.thumbnail)
    assert.equal(img.headers.get('content-type'), 'image/jpeg')
    assert.equal(Buffer.from(await img.arrayBuffer()).readUInt16BE(0), 0xffd8)
  }
  for (const [path, type] of [
    ['/textures/dust.webp', 'image/webp'],
    ['/vendor/three/index.js', 'text/javascript'],
  ]) {
    assert.equal((await get(path)).headers.get('content-type'), type)
  }
  for (const path of ['/vendor/three/LICENSE', '/models/x.js', '/textures/%2e%2e/app.js', '/server.js'])
    assert.equal((await get(path)).status, 404)
})
test('shared branded pages, controls and policy disclosures', async () => {
  for (const path of ['/', '/privacy', '/terms', '/cookies', '/missing']) {
    const html = await (await get(path)).text()
    assert.match(html, /World Without Light Pollution/)
    assert.match(html, /aria-label="Appearance" data-appearance/)
    assert.match(html, /defer src="\/dropdowns.js"/)
    assert.match(html, /data-bui="menu"/)
    assert.doesNotMatch(html, /pocket guide|Field edition|example prices|USD/)
    if (path === '/cookies') assert.match(html, /data-choice="yes"[\s\S]+data-choice="no"/)
    if (path === '/privacy') assert.match(html, /withdraw consent/)
    if (path === '/terms') assert.match(html, /illustrative/)
  }
  const res = await get('/', { accept: 'text/markdown' })
  assert.match(res.headers.get('content-type'), /text\/markdown/)
  assert.match(await res.text(), /Sign clutter/)
})
test('restored lessons, fragment links and county letter', async () => {
  const expected = {
    '/': 'iphone town',
    '/what-is-light-pollution': 'skyglow glare trespass clutter phone tv kitchen porch',
    '/myths': 'safety diffuse kelvin dim red iphone',
    '/impacts': 'bedroom skyglow dim',
    '/petition': 'shield diffuse kelvin dim',
    '/resources': 'glare diffuse kelvin',
    '/maps': 'skyglow',
  }
  const pages = {}
  for (const [path, ids] of Object.entries(expected)) {
    const html = (pages[path] = await (await get(path)).text())
    assert.deepEqual(
      [...html.matchAll(/data-nl-embed="([^"]+)"/g)].map((m) => m[1]),
      ids.split(' '),
    )
    const md = await (await get(path, { accept: 'text/markdown' })).text()
    assert.doesNotMatch(md, /\[\[lab:/)
    assert.match(md, /lumens\?scene=/)
  }
  for (const [path, html] of Object.entries(pages)) {
    for (const [, route, anchor] of html.matchAll(/href="(\/[^"#]*)?#([^"]+)"/g)) {
      assert.ok(pages[route || path].includes('id="' + anchor + '"'), anchor)
    }
  }
  const html = await (await get('/email-your-county')).text()
  assert.match(html, /mailto:\?subject=.*&amp;body=Dear/)
  assert.match(html, /www.usa.gov\/elected-officials/)
  assert.match(html, /openstates.org/)
  assert.match(html, /data-nl-copy/)
})
