import Stripe from 'stripe'

export class OrderError extends Error {}
const dayKey = () => new Date().toISOString().slice(0,10)
const valid = n=>Number.isSafeInteger(n) && n>0 && n<=99999999

// This starter has no live mode. A hosted Checkout page always requires human payment.
export function checkout({db,catalog,origin,key,webhookSecret,perOrder,daily}, client) {
  if (!key?.startsWith('sk_test_') || !webhookSecret?.startsWith('whsec_') ||
      !valid(perOrder) || !valid(daily) || new URL(origin).protocol!=='https:')
    throw new OrderError('Test keys, HTTPS and positive spending caps required')
  const stripe=client ?? new Stripe(key,{httpClient:Stripe.createFetchHttpClient(),timeout:8000,maxNetworkRetries:1})
  const find=(owner,id)=>db.prepare('SELECT * FROM orders WHERE owner=? AND id=?').bind(owner,id).first()
  const view=order=>order && ({id:order.id,sku:order.sku,amount:order.amount,state:order.state,
    ...(order.state==='open'?{url:order.url}:{})})
  return {
    async status(owner,id){ return view(await find(owner,id)) },
    async start(owner,id,sku) {
      const product=catalog.find(item=>item.id===sku)
      if (!owner || !/^[\w-]{8,96}$/.test(id) || !valid(product?.cents) || product.cents>perOrder)
        throw new OrderError('Unknown item, invalid ID or order cap exceeded')
      const amount=product.cents, day=dayKey()
      // One atomic reservation per owner and key, even during concurrent requests.
      await db.prepare(`INSERT INTO orders(owner,id,sku,amount,day)
        SELECT ?,?,?,?,? WHERE COALESCE((SELECT SUM(amount) FROM orders
          WHERE owner=? AND day=? AND state!='expired'),0) + ? <= ?
        ON CONFLICT(owner,id) DO NOTHING`).bind(owner,id,sku,amount,day,owner,day,amount,daily).run()
      const row=await find(owner,id)
      if (!row || row.sku!==sku || row.amount!==amount) throw new OrderError('Budget exceeded or key reused')
      if (row.state!=='reserved') return view(row)
      if (row.day!==day) throw new OrderError('Reservation requires reconciliation')
      const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([origin,owner,id])))
      const idempotencyKey=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('')
      const session=await stripe.checkout.sessions.create({
        mode:'payment',payment_method_types:['card'],
        line_items:[{price_data:{currency:'usd',product_data:{name:product.name},unit_amount:amount},quantity:1}],
        success_url:origin+'/?checkout=return',cancel_url:origin+'/?checkout=cancel'
      },{idempotencyKey})
      if (session.livemode!==false || !session.url?.startsWith('https://checkout.stripe.com/'))
        throw new OrderError('Test checkout unavailable')
      await db.prepare("UPDATE orders SET session=?,url=?,state='open' WHERE owner=? AND id=? AND state='reserved'")
        .bind(session.id,session.url,owner,id).run()
      return view(await find(owner,id))
    },
    async webhook(raw,signature) {
      let event
      try { event=await stripe.webhooks.constructEventAsync(raw,signature,webhookSecret,300,Stripe.createSubtleCryptoProvider()) }
      catch { throw new OrderError('Invalid webhook') }
      if (event.livemode!==false) throw new OrderError('Unexpected mode')
      const item=event.data.object
      const paid=event.type==='checkout.session.completed' && item.payment_status==='paid'
      if (!paid && event.type!=='checkout.session.expired') return false
      if (!item.id || item.currency!=='usd' || !valid(item.amount_total)) throw new OrderError('Invalid session')
      const result=await db.prepare("UPDATE orders SET state=?,url=NULL WHERE session=? AND state='open' AND amount=?")
        .bind(paid?'paid':'expired',item.id,item.amount_total).run()
      return result.meta.changes===1
    }
  }
}
