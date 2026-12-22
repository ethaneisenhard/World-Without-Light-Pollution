import {createRemoteJWKSet, jwtVerify} from 'jose'

export class HttpError extends Error {
  constructor(status, message) { super(message); this.status = status }
}

export function guardRequest(request, origin) {
  if (new URL(request.url).origin !== origin) throw new HttpError(403, 'Unexpected host')
  const source = request.headers.get('origin')
  if (source !== null && source !== origin) throw new HttpError(403, 'Unexpected origin')
}

export async function body(request, max = 65536) {
  if (+request.headers.get('content-length') > max) throw new HttpError(413, 'Request too large')
  if (!request.body) return ''
  const reader = request.body.getReader()
  let size = 0, data = ''
  const decoder = new TextDecoder()
  try {
    for (;;) {
      const {done, value} = await reader.read()
      if (done) return data + decoder.decode()
      size += value.length
      if (size > max) {
        void reader.cancel().catch(()=>{})
        throw new HttpError(413, 'Request too large')
      }
      data += decoder.decode(value, {stream:true})
    }
  } finally { reader.releaseLock() }
}

export async function jsonBody(request) {
  if (request.headers.get('content-type')?.split(';')[0].trim() !== 'application/json')
    throw new HttpError(415, 'Expected JSON')
  const data = await body(request)
  try { return JSON.parse(data) } catch { throw new HttpError(400, 'Malformed JSON') }
}

export function protect(response) {
  const headers = new Headers(response.headers)
  headers.set('Cache-Control','no-store')
  headers.set('Referrer-Policy','no-referrer')
  headers.set('X-Content-Type-Options','nosniff')
  headers.set('Content-Security-Policy',"default-src 'self'; img-src 'self' blob: data:; connect-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'")
  return new Response(response.body, {status:response.status,headers})
}

// Use a pinned issuer and JWKS endpoint from server configuration only.
export function verifier({issuer, audience, jwks}, resolveKey) {
  if (!issuer || !audience || !jwks || [issuer,jwks].some(x=>new URL(x).protocol !== 'https:'))
    throw Error('HTTPS issuer, JWKS and explicit audience required')
  const key = resolveKey ?? createRemoteJWKSet(new URL(jwks), {timeoutDuration:4000})
  return async (request, required) => {
    const token = /^Bearer ([^\s]+)$/i.exec(request.headers.get('authorization') ?? '')?.[1]
    if (!token || token.length > 8192) throw new HttpError(401, 'Bearer token required')
    let claims
    try {
      claims = (await jwtVerify(token,key,{issuer,audience,algorithms:['RS256','ES256'],
        requiredClaims:['sub','exp','iat'],typ:'at+jwt'})).payload
    } catch { throw new HttpError(401,'Invalid access token') }
    if (typeof claims.sub !== 'string' || !claims.sub || claims.sub.length>256)
      throw new HttpError(401,'Invalid subject')
    const scopes = new Set(typeof claims.scope==='string'?claims.scope.split(' '):[])
    if (!scopes.has(required)) throw new HttpError(403,'Insufficient scope')
    return {owner:JSON.stringify([issuer,claims.sub]), scopes}
  }
}

// Bounded local guard. Use an edge limiter on distributed deployments.
export function limiter({limit=60,windowMs=60000,capacity=4096}={}) {
  const buckets=new Map()
  return (key, now=Date.now())=>{
    let slot=buckets.get(key)
    if (!slot || now>=slot.until) {
      if (buckets.size>=capacity) for (const [k,v] of buckets) if (now>=v.until) buckets.delete(k)
      if (buckets.size>=capacity) throw new HttpError(429,'Busy')
      slot={until:now+windowMs,hits:0}
      buckets.set(key,slot)
    }
    if (++slot.hits>limit) throw new HttpError(429,'Slow down')
  }
}
