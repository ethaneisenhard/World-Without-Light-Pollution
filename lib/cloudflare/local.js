import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
export function localDB(path=':memory:') {
  const db=new DatabaseSync(path)
  db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'))
  return {close:()=>db.close(),prepare(sql){
    const statement=db.prepare(sql)
    return {bind(...args){return {
      async first(){ return statement.get(...args) ?? null },
      async run(){ return {meta:statement.run(...args)} }
    }}}
  }}
}
