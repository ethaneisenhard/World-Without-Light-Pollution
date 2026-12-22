import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import { WebStandardStreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js'
import { z } from 'zod'
import {jsonBody,guardRequest,HttpError} from '../security/index.js'

const result = value => ({content:[{type:'text',text:JSON.stringify(value)}]})
const id=z.string().regex(/^[A-Za-z0-9_-]{8,96}$/)
export async function mcp(request,{origin,catalog,operations}) {
  guardRequest(request,origin)
  if(request.method!=='POST') return new Response(null,{status:405,headers:{Allow:'POST'}})
  const parsedBody=await jsonBody(request)
  if (!parsedBody || Array.isArray(parsedBody) || typeof parsedBody!=='object') throw new HttpError(400,'One request required')
  const server=new McpServer({name:'browserui',version:'1.0.0'})
  const read={readOnlyHint:true}
  server.registerTool('list_catalog',{description:'List the six lighting labs, their controls, presets and 3D assets.',inputSchema:{},annotations:read},async()=>result(await catalog()))
  if (operations) {
    server.registerTool('task_status',{description:'Read one of your tasks.',inputSchema:{id},annotations:read},
      async ({id})=>result(await operations.status(id)))
    if (operations.start) server.registerTool('start_report',{
      description:'Prepare a catalog report. Reuse the same operation ID for retries.',
      inputSchema:{id},annotations:{idempotentHint:true,destructiveHint:false,openWorldHint:false}
    },async({id})=>result(await operations.start(id)))
  }
  const transport=new WebStandardStreamableHTTPServerTransport({sessionIdGenerator:undefined,enableJsonResponse:true})
  await server.connect(transport)
  try { return await transport.handleRequest(request,{parsedBody}) }
  finally { await server.close() }
}
export function metadata(origin,issuer) {
  return {resource:origin+'/mcp/private',authorization_servers:[issuer],
    bearer_methods_supported:['header'],scopes_supported:['tasks:read','tasks:write']}
}
export function prefersMarkdown(accept='') {
  const q=new Map(accept.toLowerCase().split(',').map(entry=>{
    const [type,...params]=entry.trim().split(/\s*;\s*/)
    const value=Number(params.find(p=>p.startsWith('q='))?.slice(2)??1)
    return [type,value>=0&&value<=1?value:0]
  }))
  const score=type=>q.get(type)??q.get('text/*')??q.get('*/*')??0
  return score('text/markdown')>score('text/html')
}
