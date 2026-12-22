const edges = {
  queued:['running','cancelled','failed'], running:['completed','failed','cancelled'],
  completed:[], failed:[], cancelled:[]
}
const pause = (ms,signal)=>new Promise((resolve,reject)=>{
  if (signal?.aborted) return reject(signal.reason)
  const cancel=()=>{clearTimeout(timer);reject(signal.reason)}
  const timer=setTimeout(()=>{signal?.removeEventListener('abort',cancel);resolve()},ms)
  signal?.addEventListener('abort',cancel,{once:true})
})
export class Conflict extends Error {}

// Store contract: insert once, read by owner and id, atomic version-checked swap.
export function tasks(store) {
  async function read(owner,id) {
    const item=await store.read(owner,id)
    if (item && item.owner === owner && item.id === id) return item
    return null
  }
  return {
    read,
    async start(owner,id,input) {
      if (!owner || !/^[a-zA-Z0-9_-]{8,96}$/.test(id)) throw new TypeError('Invalid operation')
      const task={owner,id,input,status:'queued',version:1,result:null,updated:Date.now()}
      const created=await store.insert(task)
      const item=created?task:await read(owner,id)
      if (!item || JSON.stringify(item.input)!==JSON.stringify(input)) throw new Conflict('Operation ID already used')
      return {created,item}
    },
    async move(owner,id,version,status,result=null) {
      const current=await read(owner,id)
      if (!current || current.version!==version || !edges[current.status].includes(status))
        throw new Conflict('Refresh task')
      const next={...current,status,result,version:version+1,updated:Date.now()}
      if (!await store.swap(next,version)) throw new Conflict('Concurrent update')
      return next
    },
    async wait(owner,id,after=0,ms=0,signal) {
      const end=Date.now()+Math.max(0,Math.min(15000,Number(ms)||0))
      for(;;) {
        signal?.throwIfAborted()
        const current=await read(owner,id)
        if (!current || current.version>after || !edges[current.status].length || Date.now()>=end) return current
        await pause(Math.min(750,end-Date.now()),signal)
      }
    }
  }
}
export function snapshot({id,status,version,result,updated}) {
  return {id,status,version,result,updated}
}
// One latest-state event per connection. Use its version as the next cursor.
export function eventResponse(task,after=0) {
  const value=task.version>after ? 'id: '+task.version+'\nevent: task\ndata: '+JSON.stringify(snapshot(task))+'\n\n' : ': keepalive\n\n'
  return new Response(value,{headers:{'Content-Type':'text/event-stream','Cache-Control':'no-store'}})
}
