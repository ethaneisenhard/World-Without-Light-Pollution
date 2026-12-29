import {guardRequest, jsonBody, body, HttpError, protect, limiter, verifier} from './lib/security/index.js'
import {mcp, metadata, prefersMarkdown} from './lib/agents/index.js'
import {tasks, snapshot, Conflict, eventResponse} from './lib/tasks/index.js'
import {cachedCatalog,sqlStore} from './lib/cloudflare/index.js'
import {checkout,OrderError} from './lib/commerce/index.js'
import {discovery,documentPage,isPage,markdown} from './site.js'
import {name,items} from './catalog.js'
import {createTelemetry} from './lib/telemetry.js'

const json = value => Response.json(value)
const text = (value,type='text/plain')=>new Response(value,{headers:{'Content-Type':type+'; charset=utf-8'}})
const idPattern=/^[a-zA-Z0-9_-]{8,96}$/
const manifest={name,docs:'/llms.txt',api:'/openapi.json',mcp:'/mcp',catalog:'/api/catalog'}
const resources={'/api/catalog':'Night sky scenarios','/api/view':'JSON-render catalog','/health':'Health check'}
const openapi={openapi:'3.1.0',info:{title:name,version:'1.0.0'},paths:Object.fromEntries(
  Object.entries(resources).map(([path,summary])=>[path,{get:{summary,responses:{200:{description:summary}}}}]))}
const assetPaths=new Set(['favicon.svg','favicon-32.png','apple-touch-icon.png','og.png','index.html','style.css','preferences.js','menu.js','appearance.js','dropdowns.js','dropdowns.css','scene-viewer.js','lumen-lab-3d.js','worlds.js','county-letter.js','motion.css','analytics.js'])
const media=/^\/(?:models\/[\w-]+\.glb|textures\/[\w-]+\.(?:png|jpe?g|webp)|vendor\/(?:[\w-]+\/)*[\w.-]+\.m?js)$/
export function mime(file){
  return {glb:'model/gltf-binary',webp:'image/webp',jpg:'image/jpeg',jpeg:'image/jpeg',svg:'image/svg+xml',png:'image/png',html:'text/html',js:'text/javascript',mjs:'text/javascript',json:'application/json',css:'text/css'}[file.split('.').pop()]
}
export function application(env,asset,fetchImpl=globalThis.fetch) {
  const {APP_ORIGIN:origin,DB:db}=env
  if(!origin || new URL(origin).origin!==origin) throw Error('Set APP_ORIGIN to the canonical origin without a trailing slash')
  const jobs=tasks(sqlStore(db))
  const auth=env.OAUTH_ISSUER && env.OAUTH_JWKS && env.OAUTH_AUDIENCE ?
    verifier({issuer:env.OAUTH_ISSUER,audience:env.OAUTH_AUDIENCE,jwks:env.OAUTH_JWKS}) : null
  const shop=auth && env.STRIPE_SECRET_KEY ? checkout({origin,db,catalog:items,
    key:env.STRIPE_SECRET_KEY,webhookSecret:env.STRIPE_WEBHOOK_SECRET,
    perOrder:Number(env.ORDER_CAP_CENTS),daily:Number(env.DAILY_CAP_CENTS)}) : null
  const limit=limiter({limit:120})
  const telemetryLimit=limiter({limit:90})
  const telemetry=createTelemetry(env,fetchImpl)
  const catalog=()=>cachedCatalog(env.CATALOG,'catalog:'+name+':v3',()=>items)

  async function run({owner,id}) {
    let t=await jobs.read(owner,id)
    if (!t || !['queued','running'].includes(t.status)) return
    try {
      if (t.status==='queued') t=await jobs.move(owner,id,t.version,'running')
      // Pure, replayable work. Use a transactional outbox before adding external effects.
      await jobs.move(owner,id,t.version,'completed',{count:(await catalog()).length})
    } catch (error) { if (!(error instanceof Conflict)) throw error }
  }
  function operations({owner,scopes}) {
    async function status(id){
      const item=await jobs.read(owner,id)
      if (!item) throw new HttpError(404,'Task not found')
      return snapshot(item)
    }
    return {status,...(scopes.has('tasks:write')?{async start(id){
      const {item}=await jobs.start(owner,id,{kind:'report'})
      if (['queued','running'].includes(item.status)) {
        if (env.JOBS) await env.JOBS.send({owner,id})
        else await run({owner,id})
      }
      return status(id)
    }}:{})}
  }
  async function handle(req,ip,waitUntil) {
    guardRequest(req,origin)
    const {pathname:p,searchParams:q}=new URL(req.url)
    const get=req.method==='GET'||req.method==='HEAD'
    const post=req.method==='POST'
    if (post && p==='/api/telemetry') {
      telemetryLimit(ip)
      const data=await jsonBody(req)
      const result=telemetry.ingestClientBatch(data,req,ip,waitUntil)
      return json({ok:true,...result})
    }
    if(!get || !(media.test(p) || assetPaths.has(p.slice(1)))) limit(ip)
    if (get && p==='/health') return json({ok:true})
    if (get && p==='/.well-known/browserui') return json(manifest)
    if (get && p==='/openapi.json') return json(openapi)
    if (get && p==='/llms.txt') return text('# '+name+'\n\n## Public resources\n- [Catalog](/api/catalog)\n- [OpenAPI](/openapi.json)\n- [MCP](/mcp)\n')
    if (get && p==='/api/catalog') return json({items:await catalog()})
    if (get && p==='/api/view') {
      const list=await catalog()
      return json({root:'grid',elements:{grid:{type:'Grid',props:{title:name},children:list.map(i=>i.id)},
        ...Object.fromEntries(list.map(i=>[i.id,{type:'Edition',props:i,children:[]}]))}})
    }
    if (get) {
      const resource=discovery(p,origin)
      if(resource)return resource
    }
    if (get && isPage(p)) {
      const response=prefersMarkdown(req.headers.get('accept')??'') ?
        text(markdown(p,origin),'text/markdown'):
        await documentPage(p,origin,asset)
      const h=new Headers(response.headers); h.set('Vary','Accept')
      return new Response(response.body,{status:response.status,headers:h})
    }
    if(get && media.test(p)){
      const file=p.slice(1)
      const response=await asset(file)
      if(!response.ok)throw new HttpError(404,'Asset not found')
      return new Response(response.body,{headers:{'Content-Type':mime(file)}})
    }
    if (get && p!=='/index.html' && assetPaths.has(p.slice(1))) return asset(p.slice(1))
    if (p==='/mcp') return mcp(req,{origin,catalog})
    if (auth && get && p==='/.well-known/oauth-protected-resource/mcp/private')
      return json(metadata(origin,env.OAUTH_ISSUER))
    if (auth && p==='/mcp/private')
      return mcp(req,{origin,catalog,operations:operations(await auth(req,'tasks:read'))})
    if (auth && p==='/api/tasks' && post) {
      const user=await auth(req,'tasks:write')
      if(!user.scopes.has('tasks:read')) throw new HttpError(403,'Read scope required')
      const data=await jsonBody(req)
      if (typeof data?.id!=='string'||!idPattern.test(data.id)||Object.keys(data).length!==1)
        throw new HttpError(400,'Supply a unique operation id')
      return json(await operations(user).start(data.id))
    }
    const match=p.match(/^\/api\/tasks\/([\w-]{8,96})(\/events)?$/)
    if (auth && get && match) {
      const {owner}=await auth(req,'tasks:read')
      const after=Number(req.headers.get('last-event-id')??q.get('after')??0)
      if (!Number.isSafeInteger(after) || after<0) throw new HttpError(400,'Invalid cursor')
      const item=await jobs.wait(owner,match[1],after,q.get('wait'),req.signal)
      if (!item) throw new HttpError(404,'Task not found')
      return match[2]?eventResponse(item,after):json(snapshot(item))
    }
    if (shop && post && p==='/api/checkout') {
      const {owner}=await auth(req,'checkout:write')
      const data=await jsonBody(req)
      if (typeof data?.id!=='string'||typeof data?.sku!=='string'||Object.keys(data).length!==2)
        throw new HttpError(400,'Provide id and sku only')
      return json(await shop.start(owner,data.id,data.sku))
    }
    if (shop && post && p==='/stripe/webhook') {
      await shop.webhook(await body(req,262144),req.headers.get('stripe-signature'))
      return json({received:true})
    }
    const order=p.match(/^\/api\/orders\/([\w-]{8,96})$/)
    if (shop && order && get) {
      const {owner}=await auth(req,'checkout:read')
      const result=await shop.status(owner,order[1])
      if(!result) throw new HttpError(404,'Order not found')
      return json(result)
    }
    if(get && !/^\/(api|mcp|\.well-known)(\/|$)/.test(p) && !p.includes('.'))
      return documentPage(p,origin,asset)
    throw new HttpError(404,'Not found')
  }
  return {run,async fetch(req,ip='local',waitUntil){
    try {
      const response=protect(await handle(req,ip,waitUntil))
      if(!isPage(new URL(req.url).pathname) || response.status!==200 || !origin.startsWith('https://') || !response.headers.get('content-type')?.startsWith('text/html'))
        response.headers.set('X-Robots-Tag','noindex')
      return req.method==='HEAD'?new Response(null,{headers:response.headers,status:response.status}):response
    } catch(e) {
      const status=e instanceof HttpError?e.status:e instanceof Conflict?409:e instanceof OrderError?400:500
      const response=protect(Response.json({error:status===500?'Unavailable':e.message},{status}))
      response.headers.set('X-Robots-Tag','noindex')
      if(status===401) response.headers.set('WWW-Authenticate',new URL(req.url).pathname==='/mcp/private'?
        'Bearer resource_metadata="'+origin+'/.well-known/oauth-protected-resource/mcp/private"':'Bearer')
      return response
    }
  }}
}
