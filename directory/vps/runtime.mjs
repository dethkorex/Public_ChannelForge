import {DatabaseSync} from 'node:sqlite';
import {mkdirSync,statfsSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {timingSafeEqual} from 'node:crypto';

if(!crypto.subtle.timingSafeEqual)Object.defineProperty(crypto.subtle,'timingSafeEqual',{value:(a,b)=>{
  const left=Buffer.from(a),right=Buffer.from(b);return left.length===right.length&&timingSafeEqual(left,right);
}});

export class Storage {
  constructor(path,{health=false}={}) {
    this.path=path;this.depth=0;this.db=new DatabaseSync(path);
    this.db.exec(`PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA busy_timeout=5000;
      PRAGMA wal_autocheckpoint=256; PRAGMA journal_size_limit=4194304; PRAGMA max_page_count=${health?8192:65536};
      CREATE TABLE IF NOT EXISTS runtime_meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);`);
    this.sql={exec:(query,...bindings)=>{
      const statement=this.db.prepare(query),rows=statement.columns().length?statement.all(...bindings):(statement.run(...bindings),[]);
      return {toArray:()=>rows,one:()=>{if(rows.length!==1)throw new Error('Expected one SQL result.');return rows[0]},[Symbol.iterator]:()=>rows[Symbol.iterator]()};
    }};
  }
  transactionSync(fn){
    if(this.depth)return fn();
    this.db.exec('BEGIN IMMEDIATE');this.depth++;
    try{const value=fn();this.db.exec('COMMIT');return value}
    catch(e){this.db.exec('ROLLBACK');throw e}finally{this.depth--}
  }
  getAlarm(){const row=this.db.prepare("SELECT value FROM runtime_meta WHERE key='alarm'").get();return row?Number(row.value):null}
  setAlarm(value){this.db.prepare("INSERT OR REPLACE INTO runtime_meta VALUES('alarm',?)").run(String(value))}
  deleteAlarm(){this.db.prepare("DELETE FROM runtime_meta WHERE key='alarm'").run()}
  close(){this.db.close()}
}

export function makeEnvironment(StudioIndex,root,options={}) {
  mkdirSync(root,{recursive:true,mode:0o700});
  const stores=new Map(),instances=new Map(),background=new Set();
  const getByName=name=>{
    if(name!=='published-studios'&&!/^alpha-health:(windows|linux|fire-tv|android|roku)$/.test(name))throw new Error('Unknown directory data namespace');
    if(!instances.has(name)) {
      const health=name!=='published-studios',path=join(root,health?name.replace(':','-')+'.sqlite':'directory.sqlite');
      const storage=new Storage(path,{health});stores.set(name,storage);
      instances.set(name,new StudioIndex({storage},env));
    }
    return instances.get(name);
  };
  const kvStore=new Storage(join(root,'legacy-kv.sqlite'));
  kvStore.db.exec('CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY,value TEXT NOT NULL)');
  const value=(key,type)=>{const v=kvStore.db.prepare('SELECT value FROM kv WHERE key=?').get(key)?.value??null;return v!==null&&(type==='json'||type?.type==='json')?JSON.parse(v):v};
  const env={...options,STUDIO_INDEX:{getByName},CREATORS:{
    get:(key,type)=>Array.isArray(key)?new Map(key.map(k=>[k,value(k,type)])):value(key,type),
    put:(key,v)=>kvStore.db.prepare('INSERT OR REPLACE INTO kv VALUES(?,?)').run(key,String(v)),
    delete:key=>kvStore.db.prepare('DELETE FROM kv WHERE key=?').run(key),
    list:({prefix='',cursor='',limit=100}={})=>{const rows=kvStore.db.prepare('SELECT key FROM kv WHERE key LIKE ? AND key>? ORDER BY key LIMIT ?').all(prefix+'%',cursor,Math.min(1000,limit)+1);return {keys:rows.slice(0,limit).map(r=>({name:r.key})),list_complete:rows.length<=limit,cursor:rows.length>limit?rows[limit-1].key:''}},
  }};
  const ctx={waitUntil:p=>{const task=Promise.resolve(p).catch(e=>console.error('background_failure',e.name));background.add(task);task.finally(()=>background.delete(task))}};
  let pressure=false;
  function maintain(){
    const now=Math.floor(Date.now()/1000),space=statfsSync(root);pressure=Number(space.bavail)*Number(space.bsize)<512*1024*1024;
    for(const [name,storage] of stores){
      storage.transactionSync(()=>{
        const db=storage.db,table=t=>Boolean(db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?").get(t));
        if(table('alpha_health'))db.prepare('DELETE FROM alpha_health WHERE received<? OR id NOT IN (SELECT id FROM alpha_health ORDER BY received DESC LIMIT 10000)').run(now-14*86400);
        if(table('moderation_audit'))db.prepare('DELETE FROM moderation_audit WHERE at<? OR id NOT IN (SELECT id FROM moderation_audit ORDER BY at DESC LIMIT 10000)').run(now-180*86400);
        if(table('security_connections'))db.prepare('DELETE FROM security_connections WHERE at<?').run(now-30*86400);
        if(table('creator_notices'))db.prepare('DELETE FROM creator_notices WHERE active=0 AND updated<?').run(now-180*86400);
        if(table('channel_numbers'))instances.get(name).expireChannelNumbers(now);
      });
      storage.db.exec('PRAGMA wal_checkpoint(PASSIVE)');
      const alarm=storage.getAlarm();if(alarm&&alarm<=Date.now()){storage.deleteAlarm();ctx.waitUntil(instances.get(name).alarm())}
    }
  }
  return {env,ctx,maintain,underPressure:()=>pressure,stores,close:()=>{for(const s of stores.values())s.close();kvStore.close()}};
}
