export function sqlStore(db) {
  const run=async (sql,...args)=>(await db.prepare(sql).bind(...args).run()).meta.changes===1
  return {
    insert:t=>run('INSERT INTO tasks(owner,id,version,data) VALUES(?,?,?,?) ON CONFLICT(owner,id) DO NOTHING',t.owner,t.id,t.version,JSON.stringify(t)),
    async read(owner,id) {
      const row=await db.prepare('SELECT data FROM tasks WHERE owner=? AND id=?').bind(owner,id).first()
      return row?JSON.parse(row.data):null
    },
    swap:(t,v)=>run('UPDATE tasks SET data=?,version=? WHERE owner=? AND id=? AND version=?',JSON.stringify(t),t.version,t.owner,t.id,v)
  }
}
export async function cachedCatalog(kv,key,load) {
  const saved=await kv?.get(key,'json')
  if (saved) return saved
  const items=await load()
  await kv?.put(key,JSON.stringify(items),{expirationTtl:120})
  return items
}
export async function consume(batch,handle) {
  for (const message of batch.messages) {
    try { await handle(message.body); message.ack() }
    catch { message.retry({delaySeconds:Math.min(300,2**message.attempts)}) }
  }
}
