import {createServer} from 'node:http'
import {readFile} from 'node:fs/promises'
import {localDB} from './lib/cloudflare/local.js'
import {application,mime} from './app.js'
const port=Number(process.env.PORT??3000)
const origin='http://127.0.0.1:'+port
const db=localDB('./local.sqlite')
const app=application({...process.env,APP_ORIGIN:origin,DB:db},async file=>{
  try {
    return new Response(await readFile(new URL('./public/'+file,import.meta.url)),{headers:{'Content-Type':mime(file)}})
  } catch(error) {
    if(error.code==='ENOENT')return new Response(null,{status:404})
    throw error
  }
})
const server=createServer(async(req,res)=>{
  try {
    if(req.headers.host!==new URL(origin).host){res.writeHead(403).end();return}
    const controller=new AbortController()
    res.on('close',()=>controller.abort())
    const request=new Request(origin+req.url,{method:req.method,headers:req.headers,signal:controller.signal,
      ...(['GET','HEAD'].includes(req.method)?{}:{body:req,duplex:'half'})})
    const result=await app.fetch(request)
    res.writeHead(result.status,Object.fromEntries(result.headers))
    res.end(Buffer.from(await result.arrayBuffer()))
  } catch {res.writeHead(400).end()}
})
server.on('error',e=>{console.error(e.code==='EADDRINUSE'?'Port busy. Try PORT=3001 npm run dev':e.message);process.exitCode=1})
server.listen(port,'127.0.0.1',()=>console.log('BrowserUI running at '+origin))
