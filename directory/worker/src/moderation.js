// Owner-only state lives separately from creator-owned profiles and survives unregister.
export class ModerationStore {
  constructor(storage) {
    this.storage=storage; this.sql=storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS moderation (target TEXT PRIMARY KEY, creator TEXT NOT NULL, channel TEXT NOT NULL, action TEXT NOT NULL, reason TEXT NOT NULL, expires INTEGER NOT NULL, updated INTEGER NOT NULL)`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS moderation_audit (id TEXT PRIMARY KEY, at INTEGER NOT NULL, payload TEXT NOT NULL)`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS creator_notices (id TEXT PRIMARY KEY, creator TEXT NOT NULL, title TEXT NOT NULL, message TEXT NOT NULL, expires INTEGER NOT NULL, active INTEGER NOT NULL, updated INTEGER NOT NULL)`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS security_connections (creator TEXT PRIMARY KEY, ip TEXT NOT NULL, at INTEGER NOT NULL)`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS relay_enforcement (id INTEGER PRIMARY KEY, at INTEGER NOT NULL, payload TEXT NOT NULL)`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS moderation_targets (target TEXT PRIMARY KEY, payload TEXT NOT NULL)`);
  }
  audit(payload,now) {
    this.sql.exec('INSERT INTO moderation_audit VALUES(?,?,?)',crypto.randomUUID(),now,JSON.stringify(payload));
    this.sql.exec('DELETE FROM moderation_audit WHERE at<? OR id NOT IN (SELECT id FROM moderation_audit ORDER BY at DESC,rowid DESC LIMIT 10000)',now-180*86400);
  }
  active(now) { return this.sql.exec("SELECT * FROM moderation WHERE action!='restore' AND (expires=0 OR expires>?)",now).toArray(); }
  snapshot(now) {
    this.sql.exec('DELETE FROM security_connections WHERE at<?',now-30*86400);
    const ack=this.sql.exec('SELECT at,payload FROM relay_enforcement WHERE id=1').toArray()[0];
    const relay=ack?{at:ack.at,...JSON.parse(ack.payload)}:{};
    relay.message=ack&&now-ack.at<45?(relay.enforced?'Connected · VPS guard active · policy refreshed '+(now-ack.at)+'s ago':'Connected · guard awaiting NGINX activation'):'No recent VPS acknowledgement — enforcement is unverified.';
    return {relay,targets:this.sql.exec('SELECT target,payload FROM moderation_targets').toArray().map(r=>({target:r.target,...JSON.parse(r.payload)})),restrictions:this.active(now),history:this.sql.exec('SELECT * FROM moderation ORDER BY updated DESC').toArray(),
      notices:this.sql.exec('SELECT * FROM creator_notices ORDER BY updated DESC').toArray(),
      audit:this.sql.exec('SELECT * FROM moderation_audit ORDER BY at DESC,rowid DESC LIMIT 500').toArray().map(r=>({id:r.id,at:r.at,...JSON.parse(r.payload)}))};
  }
  act(body,now,profile) {
    const {creator,channel='',action,reason='',hours=0}=body;
    if (!/^[a-f0-9-]{8,64}$/.test(creator||'') || (channel && !/^[a-zA-Z0-9_-]{1,80}$/.test(channel)) ||
        !['offline','temporary','ban','remove','restore'].includes(action) || typeof reason!=='string' || reason.trim().length<3 || reason.length>2000)
      throw new Error('Choose a valid creator, action and a reason (3–2000 characters).');
    if (action==='temporary' && (!Number.isFinite(hours)||hours<1/60||hours>8760)) throw new Error('Suspension must last 1 minute to 365 days.');
    const expires=action==='temporary'?now+Math.ceil(hours*3600):0, target=creator+'/'+channel;
    return this.storage.transactionSync(()=>{
      if(!this.sql.exec('SELECT 1 FROM moderation WHERE target=?',target).toArray().length&&this.sql.exec('SELECT COUNT(*) AS n FROM moderation').one().n>=10000)throw new Error('Moderation record capacity reached. Export and review records before adding more targets.');
      const item=profile?.channel_inventory?.find(c=>c.id===channel);
      const prior=this.sql.exec('SELECT payload FROM moderation_targets WHERE target=?',target).toArray()[0];
      const meta=prior?JSON.parse(prior.payload):{};
      Object.assign(meta,{creator,channel,creator_name:profile?.name||meta.creator_name||creator});
      if(item)Object.assign(meta,{channel_name:item.name,number:item.number});
      // Owner-supplied labels are display-only; identifiers alone determine enforcement.
      if(typeof body.channel_name==='string')meta.channel_name=body.channel_name.slice(0,120);
      if(typeof body.number==='string')meta.number=body.number.slice(0,16);
      this.sql.exec('INSERT OR REPLACE INTO moderation_targets VALUES(?,?)',target,JSON.stringify(meta));
      this.sql.exec('INSERT OR REPLACE INTO moderation VALUES(?,?,?,?,?,?,?)',target,creator,channel,action,reason.trim(),expires,now);
      this.audit({kind:'moderation',creator,channel,action,reason:reason.trim(),expires},now);
      return {ok:true,target,expires};
    });
  }
  pin(body,now) {
    const {id=crypto.randomUUID(),creator='',title='',message='',expires=0,active=true}=body;
    if(!/^[a-zA-Z0-9-]{1,64}$/.test(id)||(creator&&!/^[a-f0-9-]{8,64}$/.test(creator))||typeof title!=='string'||!title.trim()||title.length>160||typeof message!=='string'||!message.trim()||message.length>4000||!Number.isSafeInteger(expires)||expires<0) throw new Error('Invalid pinned notice.');
    return this.storage.transactionSync(()=>{
      if(!this.sql.exec('SELECT 1 FROM creator_notices WHERE id=?',id).toArray().length&&this.sql.exec('SELECT COUNT(*) AS n FROM creator_notices').one().n>=1000)throw new Error('Notice capacity reached. Reuse an existing notice.');
      this.sql.exec('INSERT OR REPLACE INTO creator_notices VALUES(?,?,?,?,?,?,?)',id,creator,title.trim(),message.trim(),expires,active?1:0,now);
      this.audit({kind:'notice',id,creator,title,message,expires,active:Boolean(active)},now);
      return {ok:true,id};
    });
  }
  notices(creator,now) {
    return {checked_at:now,restrictions:this.active(now).filter(r=>r.creator===creator),
      notices:this.sql.exec("SELECT id,title,message,expires,updated FROM creator_notices WHERE (creator='' OR creator=?) AND active=1 AND (expires=0 OR expires>?) ORDER BY updated DESC LIMIT 50",creator,now).toArray()};
  }
  connection(creator,ip,now) {
    if(typeof ip==='string'&&/^[0-9a-fA-F:.]{3,45}$/.test(ip)) this.sql.exec('INSERT OR REPLACE INTO security_connections VALUES(?,?,?)',creator,ip,now);
  }
  connections(creator,now) { return this.sql.exec('SELECT creator,ip,at FROM security_connections WHERE creator=? AND at>=?',creator,now-30*86400).toArray(); }
  acknowledge(body,now) {
    if(!/^[a-f0-9]{64}$/.test(body.policy_hash||'')||!Number.isSafeInteger(body.slots)||body.slots<1||body.slots>256||typeof body.enforced!=='boolean') throw new Error('Invalid relay acknowledgement.');
    this.sql.exec('INSERT OR REPLACE INTO relay_enforcement VALUES(1,?,?)',now,JSON.stringify({policy_hash:body.policy_hash,slots:body.slots,enforced:body.enforced}));
    return {ok:true};
  }
}

export async function secretMatches(request,secret) {
  if(typeof secret!=='string'||secret.length<32) return false;
  const value=request.headers.get('authorization')?.match(/^Bearer ([a-zA-Z0-9_-]{32,256})$/)?.[1];
  if(!value) return false;
  const digest=s=>crypto.subtle.digest('SHA-256',new TextEncoder().encode(s));
  return crypto.subtle.timingSafeEqual(await digest(secret),await digest(value));
}
