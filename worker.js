import {application} from './app.js'
import {consume} from './lib/cloudflare/index.js'
const instances=new WeakMap()
function instance(env){
  if (!instances.has(env)) instances.set(env,application(env,file=>env.ASSETS.fetch(new URL('/'+file,env.APP_ORIGIN))))
  return instances.get(env)
}
export default {
  fetch(request,env){
    const url=new URL(request.url)
    const canonical=new URL(env.APP_ORIGIN)
    if (url.hostname==='www.'+canonical.hostname) {
      return Response.redirect(canonical.origin+url.pathname+url.search,301)
    }
    return instance(env).fetch(request,request.headers.get('CF-Connecting-IP')??'unknown')
  },
  queue(batch,env){return consume(batch,instance(env).run)}
}
