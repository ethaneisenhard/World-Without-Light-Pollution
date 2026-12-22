// BrowserUI security · Workers + D1. Keep in sync with packages/security/form-guard.ts.
export type Sender = {
  send(message: { from: {name:string; email:string}; to:string; subject:string; html:string; text:string }): Promise<unknown>;
};

export function validEmail(value: unknown): value is string {
  if (typeof value !== "string" || value.length > 254) return false;
  const [local, domain, extra] = value.split("@");
  return extra === undefined && !!domain && local.length <= 64 &&
    /^[a-z0-9.!#$%&'*+/=?^_\x60{|}~-]+$/i.test(local) &&
    !local.startsWith(".") && !local.endsWith(".") && !local.includes("..") &&
    domain.includes(".") && /[a-z]$/i.test(domain) &&
    domain.split(".").every(part => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(part));
}

export async function hash(input: string) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
  return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,"0")).join("");
}

export function sameSite(request: Request) {
  const source = request.headers.get("Origin");
  return (!source || source === new URL(request.url).origin) &&
    request.headers.get("Sec-Fetch-Site") !== "cross-site";
}

// Only use the edge-provided client IP. Local requests share one bucket.
export async function allowForm(db: D1Database, request: Request, group: string, max: number,
  key = request.headers.get("CF-Connecting-IP") || "local", ttl = 600_000) {
  const now = Date.now();
  const bucket = await hash(group + ":" + key);
  const row = await db.prepare(`INSERT INTO form_limits VALUES (?,1,?)
    ON CONFLICT(bucket) DO UPDATE SET
      uses=CASE WHEN expires<=? THEN 1 ELSE uses+1 END,
      expires=CASE WHEN expires<=? THEN excluded.expires ELSE expires END
    WHERE expires<=? OR uses<? RETURNING uses`)
    .bind(bucket, now+ttl, now, now, now, max).first();
  if (row && Math.random()<0.05) {
    await db.prepare("DELETE FROM form_limits WHERE expires<=?").bind(now).run();
    await db.prepare("DELETE FROM form_codes WHERE expires<=?").bind(now).run();
  }
  return !!row;
}

function reply(error: string, status: number) {
  return Response.json({error}, {status,headers:{"Cache-Control":"no-store"}});
}

export async function formCode(request: Request, db: D1Database | undefined, sender: Sender | undefined,
  from: {name:string; email:string}, purposes: string[]) {
  if (request.method !== "POST" || !sameSite(request) ||
      !request.headers.get("content-type")?.startsWith("application/json")) return reply("Invalid request.",403);
  const unavailable = () => reply("Email verification is unavailable. Please try again later.",503);
  if (!db || !sender) return unavailable();
  const limited = () => reply("Too many attempts. Please try again later.",429);
  const invalid = () => reply("That code is incorrect or expired. Check your email or request a new code.",400);
  try {
    if (!await allowForm(db,request,"checks",40)) return limited();
    const reader = request.body?.getReader();
    if (!reader) return invalid();
    let raw = "";
    const decoder = new TextDecoder();
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      raw += decoder.decode(value,{stream:true});
      if (raw.length>2048) { void reader.cancel(); return reply("Request too large.",413); }
    }
    let data;
    try { data = JSON.parse(raw + decoder.decode()); } catch { return invalid(); }
    const email = typeof data?.email === "string" ? data.email.trim().toLowerCase() : "";
    if (!validEmail(email)) return reply("Enter a valid email address.",400);
    if (!purposes.includes(data.purpose) || data.website) return invalid();
    const target = await hash(data.purpose+":"+email);
    const headers = {"Cache-Control":"no-store"};
    if (data.id !== undefined) {
      if (typeof data.id !== "string" || typeof data.code !== "string" || !/^\d{6}$/.test(data.code)) return invalid();
      const digest = await hash(data.id+":"+data.code);
      const receipt = crypto.randomUUID();
      const row = await db.prepare(`UPDATE form_codes SET attempts=attempts-1,
        receipt=CASE WHEN digest=? THEN ? END
        WHERE id=? AND target=? AND expires>? AND attempts>0 AND receipt IS NULL RETURNING receipt`)
        .bind(digest,await hash(receipt),data.id,target,Date.now()).first<{receipt:string|null}>();
      return row?.receipt ? Response.json({receipt},{headers}) : invalid();
    }
    if (!await allowForm(db,request,"send",8) ||
        !await allowForm(db,request,"cooldown:"+data.purpose,1,email,60_000) ||
        !await allowForm(db,request,"address",3,email,3600_000)) return limited();
    const id = crypto.randomUUID();
    const code = String(100000 + crypto.getRandomValues(new Uint32Array(1))[0] % 900000);
    await db.prepare("INSERT INTO form_codes VALUES (?,?,?,5,?,NULL)")
      .bind(id,target,await hash(id+":"+code),Date.now()+600_000).run();
    const text = "Your " + from.name + " verification code is " + code +
      ". It expires in 10 minutes. If you didn't request it, ignore this message. Never share your code.";
    await sender.send({from,to:email,subject:"Verify your email for "+from.name,text,html:"<p>"+text+"</p>"});
    return Response.json({id},{headers});
  } catch { return unavailable(); }
}

export async function consumeProof(db: D1Database, email: string, purpose: string, receipt: unknown) {
  if (typeof receipt !== "string" || receipt.length!==36) return false;
  return !!await db.prepare("DELETE FROM form_codes WHERE receipt=? AND target=? AND expires>? RETURNING id")
    .bind(await hash(receipt),await hash(purpose+":"+email.trim().toLowerCase()),Date.now()).first();
}

// A signup started before an opt-out cannot silently opt the subscriber back in.
export async function revokeSignup(db:D1Database,email:string) {
  await db.prepare("DELETE FROM form_codes WHERE target=?")
    .bind(await hash("newsletter:"+email.trim().toLowerCase())).run();
}
