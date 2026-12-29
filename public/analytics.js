const ENDPOINT = '/api/telemetry'
const SITE_ID = 'world-without-light-pollution'
const DISTINCT_STORAGE_KEY = 'wwlp:ph-distinct-id:v1'
const SESSION_STORAGE_KEY = 'wwlp:ph-session:v1'
const SESSION_TTL_MS = 30 * 60 * 1000
const FLUSH_INTERVAL_MS = 2200

function privacyOptOut() {
  try {
    return Boolean(navigator.globalPrivacyControl || navigator.doNotTrack === '1')
  } catch {
    return false
  }
}

function uuid() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'ph-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10)
}

function getDistinctId() {
  try {
    const id = sessionStorage.getItem(DISTINCT_STORAGE_KEY) || uuid()
    sessionStorage.setItem(DISTINCT_STORAGE_KEY, id)
    return id
  } catch {
    return uuid()
  }
}

function getSessionId() {
  const now = Date.now()
  try {
    const raw = sessionStorage.getItem(SESSION_STORAGE_KEY)
    if (raw) {
      const parsed = JSON.parse(raw)
      if (parsed?.id && typeof parsed.ts === 'number' && now - parsed.ts < SESSION_TTL_MS) {
        sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify({ id: parsed.id, ts: now }))
        return parsed.id
      }
    }
    const id = uuid()
    sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify({ id, ts: now }))
    return id
  } catch {
    return uuid()
  }
}

function getUtmProperties() {
  const out = {}
  try {
    const params = new URLSearchParams(window.location.search)
    for (const key of ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'ref']) {
      const v = params.get(key)
      if (v) out[key] = v.slice(0, 120)
    }
  } catch {}
  return out
}

function getReferrerHost() {
  try {
    if (!document.referrer) return '$direct'
    return new URL(document.referrer).hostname || '$direct'
  } catch {
    return '$direct'
  }
}

function safeHost(url) {
  try {
    return new URL(url).hostname
  } catch {
    return ''
  }
}

function baseProperties() {
  const w = window.innerWidth || 0
  return {
    site_id: SITE_ID,
    $current_url: window.location.origin + window.location.pathname,
    $pathname: window.location.pathname,
    $host: window.location.host,
    $session_id: getSessionId(),
    $viewport_width: w,
    $viewport_height: window.innerHeight || 0,
    $device_type: w < 640 ? 'Mobile' : w < 1024 ? 'Tablet' : 'Desktop'
  }
}

const queue = []
let flushTimer = 0
let interactions = 0
let maxScrollPct = 0
const pageStartTs = Date.now()
let pageleaveSent = false

function sendPayload(batch, useBeacon = false) {
  if (!batch.length || privacyOptOut()) return
  const payload = JSON.stringify({ batch })
  if (useBeacon && typeof navigator !== 'undefined' && typeof navigator.sendBeacon === 'function') {
    try {
      if (navigator.sendBeacon(ENDPOINT, new Blob([payload], { type: 'application/json' }))) return
    } catch {}
  }
  try {
    fetch(ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: payload,
      keepalive: true
    }).catch(() => {})
  } catch {}
}

function flush(useBeacon = false) {
  if (flushTimer) {
    clearTimeout(flushTimer)
    flushTimer = 0
  }
  if (!queue.length) return
  const batch = queue.splice(0, 25)
  sendPayload(batch, useBeacon)
}

function track(event, properties = {}, options = {}) {
  if (privacyOptOut()) return
  if (event !== '$pageview' && event !== '$pageleave' && event !== 'web_vitals_measured') {
    interactions++
  }
  queue.push({
    event,
    distinct_id: getDistinctId(),
    timestamp: new Date().toISOString(),
    properties: {
      ...baseProperties(),
      ...properties
    }
  })
  if (options.flush || queue.length >= 12) {
    flush(Boolean(options.beacon))
  } else if (!flushTimer) {
    flushTimer = window.setTimeout(() => flush(false), FLUSH_INTERVAL_MS)
  }
}

function trackWebVitals() {
  if (typeof PerformanceObserver === 'undefined') return null
  const vitals = {}
  try {
    const nav = performance.getEntriesByType?.('navigation')?.[0]
    if (nav && Number.isFinite(nav.responseStart)) vitals.ttfb_ms = Math.round(nav.responseStart)
  } catch {}
  const observe = (type, fn) => {
    try {
      const po = new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) fn(entry)
      })
      po.observe({ type, buffered: true })
    } catch {}
  }
  observe('paint', (e) => { if (e.name === 'first-contentful-paint') vitals.fcp_ms = Math.round(e.startTime) })
  observe('largest-contentful-paint', (e) => { vitals.lcp_ms = Math.round(e.startTime) })
  let cls = 0
  observe('layout-shift', (e) => { if (!e.hadRecentInput) { cls += e.value; vitals.cls = Number(cls.toFixed(4)) } })
  return () => vitals
}

function boot() {
  if (window.__wwlpAnalyticsBooted || privacyOptOut()) return
  window.__wwlpAnalyticsBooted = true
  const readVitals = trackWebVitals()

  track('$pageview', {
    $referrer: document.referrer || '$direct',
    $referring_domain: getReferrerHost(),
    page_title: document.title,
    ...getUtmProperties()
  })

  window.addEventListener('scroll', () => {
    const el = document.documentElement
    const scrollable = Math.max(1, el.scrollHeight - window.innerHeight)
    const pct = Math.min(100, Math.round((window.scrollY / scrollable) * 100))
    if (pct > maxScrollPct) maxScrollPct = pct
  }, { passive: true })

  document.addEventListener('change', (e) => {
    if (!e.target?.matches?.('[data-appearance]')) return
    track('theme_changed', {
      theme_selected: e.target.value,
      theme_resolved: document.documentElement.classList.contains('dark') ? 'dark' : 'light'
    })
  })

  document.addEventListener('click', (e) => {
    const link = e.target?.closest?.('a[href]')
    if (!link) return
    const href = link.getAttribute('href') || ''
    const label = (link.textContent || link.getAttribute('aria-label') || '').trim().slice(0, 80)
    if (link.classList.contains('card')) {
      track('lab_card_clicked', { href: href.slice(0, 240), label }, { flush: true, beacon: true })
      return
    }
    const location = link.closest('header') ? 'header' : link.closest('#menu') ? 'drawer' : link.closest('footer') ? 'footer' : 'body'
    const isExternal = /^https?:\/\//i.test(href) && safeHost(href) !== window.location.host
    if (isExternal) {
      track('outbound_link_clicked', { href: href.slice(0, 240), host: safeHost(href), label, location }, { flush: true, beacon: true })
    } else if (location !== 'body') {
      track('nav_link_clicked', { href: href.slice(0, 160), label, location })
    }
  })

  const finishVisit = () => {
    if (pageleaveSent) return
    pageleaveSent = true
    const vitals = readVitals ? readVitals() : {}
    if (Object.keys(vitals).length > 0) track('web_vitals_measured', vitals)
    track('$pageleave', {
      time_on_page_ms: Math.max(0, Date.now() - pageStartTs),
      max_scroll_pct: maxScrollPct,
      interactions_count: interactions
    }, { flush: true, beacon: true })
  }

  window.addEventListener('pagehide', finishVisit)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flush(true)
  })
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot, { once: true })
} else {
  boot()
}
