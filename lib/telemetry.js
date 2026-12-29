export const SITE_ID = 'world-without-light-pollution'

export const ALLOWED_CLIENT_EVENTS = new Set([
  '$pageview',
  '$pageleave',
  'web_vitals_measured',
  'nav_link_clicked',
  'outbound_link_clicked',
  'lab_card_clicked',
  'theme_changed'
])

const BOT_UA_RE = /bot\b|crawler|spider|slurp|mediapartners|facebookexternalhit|headlesschrome|playwright|puppeteer|curl\/|wget\/|python-requests|go-http-client|lighthouse|pagespeed|uptime|pingdom|datadog|ahrefs|semrush|mj12bot|bytespider|gptbot|claudebot|anthropic-ai|ccbot|oai-searchbot|perplexitybot/i
const BLOCKED_PROP_KEYS = new Set(['email', 'ip', 'authorization', 'cookie', 'message'])
const DISTINCT_ID_RE = /^[a-zA-Z0-9:._-]{6,96}$/
const ISO_TS_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/

export function isBotUserAgent(ua) {
  return Boolean(ua && BOT_UA_RE.test(ua))
}

function sanitizeProperties(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) return {}
  const out = {}
  let count = 0
  for (const [k, v] of Object.entries(input)) {
    if (count >= 28) break
    if (!k || k.length > 64 || BLOCKED_PROP_KEYS.has(k.toLowerCase())) continue
    if (typeof v === 'string') {
      out[k] = v.slice(0, 240)
      count++
    } else if (typeof v === 'number' && Number.isFinite(v)) {
      out[k] = v
      count++
    } else if (typeof v === 'boolean') {
      out[k] = v
      count++
    }
  }
  return out
}

function validDistinctId(value) {
  const s = typeof value === 'string' ? value.trim() : ''
  return DISTINCT_ID_RE.test(s) ? s : ''
}

function isPublicIp(ip) {
  return Boolean(ip && ip !== 'unknown' && ip !== 'local' && ip !== '127.0.0.1' && ip !== '::1')
}

export function createTelemetry(env, fetchImpl = globalThis.fetch) {
  const apiKey = typeof env.POSTHOG_API_KEY === 'string' ? env.POSTHOG_API_KEY.trim() : ''
  const phHost = (typeof env.POSTHOG_HOST === 'string' && env.POSTHOG_HOST.trim() ? env.POSTHOG_HOST.trim() : 'https://us.i.posthog.com').replace(/\/$/, '')
  const siteId = typeof env.POSTHOG_SITE_ID === 'string' && env.POSTHOG_SITE_ID.trim() ? env.POSTHOG_SITE_ID.trim() : SITE_ID
  const canonicalUrl = new URL(env.APP_ORIGIN)
  const canonicalHost = canonicalUrl.host
  const isProdOrigin = canonicalUrl.protocol === 'https:' && canonicalUrl.hostname === 'worldwithoutlightpollution.org'
  const enabled = Boolean(apiKey.startsWith('phc_') && (isProdOrigin || env.POSTHOG_ALLOW_NONPROD === '1'))

  async function postBatch(batch) {
    if (!enabled || !batch.length) return false
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 4500)
    try {
      const res = await fetchImpl(`${phHost}/batch/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ api_key: apiKey, batch }),
        signal: controller.signal
      })
      return Boolean(res?.ok)
    } catch {
      return false
    } finally {
      clearTimeout(timer)
    }
  }

  function schedule(promise, waitUntil) {
    if (typeof waitUntil === 'function') waitUntil(promise)
    else void promise.catch(() => {})
  }

  function ingestClientBatch(payload, req, ip, waitUntil) {
    const ua = req.headers.get('user-agent') ?? ''
    if (isBotUserAgent(ua)) return { accepted: 0, dropped: 'bot' }
    if (!payload || !Array.isArray(payload.batch)) return { accepted: 0, dropped: 'invalid' }
    const items = payload.batch.slice(0, 25)
    const batch = []
    for (const item of items) {
      if (!item || typeof item !== 'object') continue
      if (typeof item.event !== 'string' || !ALLOWED_CLIENT_EVENTS.has(item.event)) continue
      const distinctId = validDistinctId(item.distinct_id) || validDistinctId(req.headers.get('x-ph-distinct-id')) || `anon:${crypto.randomUUID()}`
      const props = sanitizeProperties(item.properties)
      const enriched = {
        ...props,
        distinct_id: distinctId,
        site_id: siteId,
        $host: canonicalHost,
        $lib: 'wwlp-posthog-edge',
        $lib_version: '1.0.0',
        $process_person_profile: false,
        ...(isPublicIp(ip) ? { $ip: ip } : {}),
        ...(ua ? { $raw_user_agent: ua.slice(0, 256) } : {})
      }
      const timestamp = typeof item.timestamp === 'string' && ISO_TS_RE.test(item.timestamp) ? item.timestamp : new Date().toISOString()
      batch.push({ event: item.event, distinct_id: distinctId, timestamp, properties: enriched })
    }
    if (batch.length) schedule(postBatch(batch), waitUntil)
    return { accepted: batch.length }
  }

  function captureServerEvent(event, properties, req, ip, waitUntil) {
    if (!enabled || !event) return
    const ua = req.headers.get('user-agent') ?? ''
    const headerId = validDistinctId(req.headers.get('x-ph-distinct-id'))
    const distinctId = headerId || `srv:${crypto.randomUUID()}`
    const props = sanitizeProperties(properties)
    const entry = {
      event,
      distinct_id: distinctId,
      timestamp: new Date().toISOString(),
      properties: {
        ...props,
        distinct_id: distinctId,
        site_id: siteId,
        $host: canonicalHost,
        $lib: 'wwlp-posthog-edge',
        $lib_version: '1.0.0',
        $process_person_profile: false,
        ...(isPublicIp(ip) ? { $ip: ip } : {}),
        ...(ua ? { $raw_user_agent: ua.slice(0, 256) } : {})
      }
    }
    schedule(postBatch([entry]), waitUntil)
  }

  return { enabled, siteId, ingestClientBatch, captureServerEvent }
}
