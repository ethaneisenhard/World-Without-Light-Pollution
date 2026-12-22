import { marked } from 'marked'
import { name, items } from './catalog.js'
import docs from './content/pages.js'
import { SITE_NAV, SITE_FOOTER_GROUPS } from './content/site.js'
import { homePathsFromDoc } from './content/home-paths.js'
import {
  getNightLabEmbed,
  splitMarkdownLabBlocks,
  groupLabArticleBlocks,
  nightLabMountAttrString,
} from './content/night-lab.js'
import {
  COUNTY_LOOKUP_LINKS,
  COUNTY_LETTER_SUBJECT,
  countyLetterBody,
  countyLetterMailtoHref,
} from './content/county-letter.js'

const pages = new Map([
  ...SITE_NAV.map(({ path, id }) => {
    const { title, body } = docs[id]
    return [path, [title, body.split('\n')[0].replaceAll('**', ''), null, id]]
  }),
  [
    '/privacy',
    [
      'Privacy',
      'How World Without Light Pollution handles requests and browser preferences.',
      '<p>World Without Light Pollution runs the simulation in your browser. The site operator receives requests for pages, scenes and public tools. No account, location permission or camera access is needed.</p><p>The local server uses an in-memory request counter. On a Workers deployment, Cloudflare processes network addresses and requests on behalf of the host. Hosting logs are governed by the host’s retention settings. The simulator keeps no browsing history on the server and sends no advertising or analytics events.</p><p>Your appearance and privacy preferences stay in this browser until changed, withdrawn or cleared. You can withdraw consent for optional device storage at any time. For questions about hosting or logs, contact the operator who provided this instance.</p><a href="/cookies">Manage cookie preferences</a>',
    ],
  ],
  [
    '/terms',
    [
      'Terms',
      'Using the night sky simulator and interpreting its estimates.',
      '<p>The scenes are artistic reconstructions. Star positions, sky brightness, lighting output and visibility are illustrative. Actual conditions depend on weather, season, elevation and your eyes’ adaptation to darkness.</p><p>Use these comparisons for exploration. A lighting preset does not certify an installation or assess street safety, health or navigation. Keep essential safety lights working.</p><p>Respect request limits when using the catalog and read-only agent tools. Access only resources you are authorized to use.</p>',
    ],
  ],
  [
    '/cookies',
    [
      'Cookie preferences',
      'Manage optional browser storage for World Without Light Pollution.',
      '<p>We use essential browser storage only for your appearance theme and privacy choice. This simulator sets no analytics or advertising cookies.</p><p>Optional browser storage is off unless you turn it on below.</p><button data-choice="yes">Allow optional storage</button> <button data-choice="no">Use essentials only</button><p role="status" id="choice"></p><noscript>Optional storage is off without JavaScript.</noscript><script type="module" src="/preferences.js"></script>',
    ],
  ],
])
const ICON_ARROW_UP_RIGHT =
  '<svg class="hi card-arrow" viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 19.5L19.5 4.5M19.5 4.5L8.25 4.5M19.5 4.5V15.75"/></svg>'
const ICON_ARROW_RIGHT =
  '<svg class="hi" viewBox="0 0 24 24" aria-hidden="true"><path d="M13.5 4.5L21 12M21 12L13.5 19.5M21 12H3"/></svg>'

const missing = [
  'Page not found',
  'This page is missing.',
  `<div class="lost" aria-hidden="true">404</div><p>We couldn’t find that page. Return to the simulator to explore the lighting labs.</p><a class="return inline-link" href="/">Explore the night sky ${ICON_ARROW_RIGHT}</a>`,
]

export function discovery(path, origin) {
  if (path === '/robots.txt')
    return new Response('User-agent: *\nAllow: /\nSitemap: ' + origin + '/sitemap.xml\n')
  if (path === '/sitemap.xml') {
    const urls = Array.from(pages.keys(), (p) => '<url><loc>' + origin + p + '</loc></url>').join('')
    return new Response(
      '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
        urls +
        '</urlset>',
      { headers: { 'Content-Type': 'application/xml' } },
    )
  }
}

const escape = (s) => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;')
const link = ({ path, href, label }) => `<a href="${path || href}">${escape(label)}</a>`
const links = (rows) => rows.map(link).join('')
const legal = ['privacy', 'terms', 'cookies'].map((id) => ({ path: '/' + id, label: pages.get('/' + id)[0] }))
const primary = [
  'what-is-light-pollution',
  'lumens',
  'petition',
  'impacts',
  'resources',
  'maps',
  'email-your-county',
].map((id) => SITE_NAV.find((row) => row.id === id))
const footer =
  SITE_FOOTER_GROUPS.map(
    (group) => `<nav aria-label="${group.title}"><b>${group.title}</b>${links(group.items)}</nav>`,
  ).join('') +
  `<div class="utility"><span>© ${name}</span>${links(legal)}<a class="inline-link" href="/.well-known/browserui">Agent access ${ICON_ARROW_UP_RIGHT}</a></div>`

function prose(text) {
  return marked.parse(text).replace(/<(h[23])>(.*?)<\/\1>/g, (_, tag, inner) => {
    const id = inner
      .replace(/&#39;|&quot;|&amp;|['"“”‘’]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '')
    return `<${tag} id="${id}"><a href="#${id}">${inner}</a></${tag}>`
  })
}
function lab(id) {
  const row = getNightLabEmbed(id)
  // Use the same grid and row sizes as the live controls, including single-column layouts.
  const controls = ['lumens', 'kelvin', 'fixture', 'diffuse', 'red']
    .filter((control) => row.controls.includes(control))
    .map((control) => `<div class="nl-lab__${['fixture', 'red'].includes(control) ? 'segrow' : 'field'}"></div>`)
    .join('')
  return `<div class="embed" aria-label="${row.caption}" ${nightLabMountAttrString(row)}>
    <div class="nl-lab nl-lab--compact" aria-hidden="true">
      <div class="nl-lab__frame" data-stage-state="loading"><img class="stage-poster" src="/textures/thumb-${row.scene}.jpg" width="960" height="540" alt=""><div class="stage-loader"><span class="stage-spinner" aria-hidden="true"></span><span>Loading 3D scene…</span></div></div>
      <div class="nl-lab__panel">${controls}<div class="nl-lab__meter"></div><div class="nl-lab__verdict"></div></div>
    </div></div>`
}
function article(body) {
  return groupLabArticleBlocks(splitMarkdownLabBlocks(body))
    .map((block) => {
      const copy = block.text ? `<div class="prose">${prose(block.text)}</div>` : ''
      return block.embedId
        ? `<section class="lesson ${copy ? 'paired' : ''}">${copy}${lab(block.embedId)}</section>`
        : copy
    })
    .join('')
}
function home(title, description) {
  const tonight = `<figure class="editorial-media"><img loading="lazy" src="/textures/three-things.jpg" width="1200" height="800" alt="A phone set to a deep red screen, a warm amber shielded porch fixture, and a compact red-mode headlamp resting on a dark table by a starry window"></figure>`
  const paths = homePathsFromDoc(docs.home.body)
    .map(
      ({ id, eyebrow, title, story, cta, more = [], embedId }) =>
        `<section class="band ${embedId || id === 'self' ? 'paired' : ''}"><div><span class="eyebrow">${eyebrow}</span><h2>${title}</h2><p>${story}</p>
    <div class="actions">${links([cta, ...more])}</div></div>${embedId ? lab(embedId) : id === 'self' ? tonight : ''}</section>`,
    )
    .join('')
  const cards = items
    .map(
      (i) =>
        `<a class="card" href="${i.url}"><span class="card-media"><img loading="lazy" src="${i.thumbnail}" width="960" height="540" alt=""></span><span class="card-body"><span class="card-head"><span class="card-title">${escape(i.name)}</span>${ICON_ARROW_UP_RIGHT}</span><span class="card-desc">${escape(i.description)}</span></span></a>`,
    )
    .join('')
  return `<section class="hero"><div id="night" data-stage-state="loading"><div class="stage-loader"><span class="stage-spinner" aria-hidden="true"></span><span>Loading night sky…</span></div></div>
    <div class="intro"><h1>${title}</h1><p>${description}</p>
    <div class="actions"><a href="/petition">Sign the petition</a><a href="/lumens">Learn about lumens</a></div></div>
    <label class="sky-control">Skyglow <input type="range" value="12" min="0" max="100" id="skyglow"></label>
    </section>${paths}<section class="band"><h2>Explore the 6 3D lighting labs</h2><div id="catalog">${cards}</div></section>`
}
function letter(siteOrigin) {
  const opts = { siteOrigin }
  return `<div class="prose"><section data-nl-county-letter>
    <p><strong>Subject</strong> ${COUNTY_LETTER_SUBJECT}</p>
    <label for="nl-county-letter-body">Letter</label>
    <textarea id="nl-county-letter-body" rows="16">${escape(countyLetterBody(opts))}</textarea>
    <div class="actions"><a href="${escape(countyLetterMailtoHref(opts))}">Open in mail</a><button data-nl-copy aria-live="polite">Copy letter</button></div>
    </section><h2>Find who to write</h2>
    <p>There is no single national list of county emails. Start with these directories, then look for Public Works, Transportation, or Street Lighting on your city or county site.</p>
    <ul>${COUNTY_LOOKUP_LINKS.map((row) => `<li>${link(row)}<p>${row.note}</p></li>`).join('')}</ul>
    <h2>What to send with it</h2>
    <ul><li><a href="/petition">The petition</a> — the five asks, to share with neighbors</li>
    <li><a href="/impacts">Health &amp; wildlife</a> — sleep, birds, and the night sky</li>
    <li><a href="/resources#3-the-one-page-standard-to-ask-for">The one-page standard</a> — 3000K, full shielding, dim after midnight</li>
    <li><a href="/maps">Maps</a> — your street on a sky-brightness map</li></ul>
    <script defer src="/county-letter.js"></script></div>`
}
const contact = `<form id="contact" class="prose">
<label>Name<input name="name" autocomplete="name" placeholder="Alex Rivera"></label>
<label>Email<input name="email" type="email" autocomplete="email" placeholder="alex@company.com"></label>
<label>Message<textarea name="message" rows="5" required></textarea></label>
<p>Opens a draft in your mail app. Add the site operator’s address before sending.</p>
<button type="submit" disabled>Send message</button></form>`

export const isPage = (path) => pages.has(path)
export function markdown(path, siteOrigin) {
  const [title, , html, id] = pages.get(path)
  let text =
    docs[id]?.body.replace(/\[\[lab:([\w-]+)\]\]/g, (_, key) => {
      const { caption, scene } = getNightLabEmbed(key)
      return `[${caption}](/lumens?scene=${scene})`
    }) ?? html.replace(/<[^>]+>/g, ' ')
  if (id === 'home' || id === 'lumens')
    text += '\n\n' + items.map((i) => `- [${i.name}](${i.url}) — ${i.description}`).join('\n')
  if (id === 'email-your-county')
    text +=
      '\n\n' +
      countyLetterBody({ siteOrigin }) +
      '\n\n' +
      COUNTY_LOOKUP_LINKS.map((x) => `- [${x.label}](${x.href})`).join('\n')
  return '# ' + title + '\n\n' + text
}
export async function documentPage(path, origin, asset) {
  const [heading, description, body, id] = pages.get(path) ?? missing
  const url = origin + (isPage(path) ? path : '/404')
  const title = heading + ' · ' + name
  const schema = {
    '@context': 'https://schema.org',
    '@type': path === '/' ? 'WebSite' : 'WebPage',
    name: title,
    url,
    description,
  }
  const metadata = `<title>${escape(title)}</title>
<meta name="description" content="${escape(description)}">
<link rel="canonical" href="${url}">
<meta property="og:type" content="website">
<meta property="og:title" content="${escape(title)}">
<meta property="og:description" content="${escape(description)}">
<meta property="og:url" content="${url}">
<meta property="og:image" content="${origin}/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="${name}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${escape(title)}">
<meta name="twitter:description" content="${escape(description)}">
<meta name="twitter:image" content="${origin}/og.png">
<meta name="twitter:image:alt" content="${name}">
<script type="application/ld+json">${JSON.stringify(schema).replaceAll('<', '\\u003c')}</script>`
  const extra =
    id === 'lumens'
      ? '<div data-as-lumen-lab></div>'
      : id === 'email-your-county'
        ? letter(origin)
        : id === 'contact'
          ? contact
          : ''
  const content =
    id === 'home'
      ? home(heading, description)
      : `<h1>${heading}</h1>${body || article(docs[id].body)}${extra}`
  const scripts = content.includes('data-as-lumen-lab')
    ? '<script type="module" src="/lumen-lab-3d.js"></script>'
    : ''
  const template = await asset('index.html')
  const html = (await template.text())
    .replace('<!-- metadata -->', () => metadata)
    .replace('<!-- links -->', links(primary))
    .replace('<!-- drawer -->', links([...SITE_NAV, ...legal]))
    .replace('<!-- footer -->', footer)
    .replace(
      '<!-- content -->',
      () =>
        `<main class="${id === 'home' ? 'home' : body ? 'reading' : id === 'lumens' ? 'playground' : 'article'}">${content}</main>${scripts}`,
    )
  return new Response(html, {
    status: isPage(path) ? 200 : 404,
    headers: { 'Content-Type': 'text/html; charset=utf-8' },
  })
}
