import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {makeEnvironment} from './runtime.mjs';
import {StudioIndex,default as worker} from '../worker/src/worker.js';
import edge from '../worker/src/edge-proxy.js';

test('VPS directory preserves keys, claims and moderation across service restart',async t=>{
 const root=mkdtempSync(join(tmpdir(),'cf-directory-test-')),owner='c'.repeat(64),key='a'.repeat(64);
 const original=globalThis.fetch;
 globalThis.fetch=async address=>{const url=new URL(address);return Response.json({channels:[{id:'channel1',name:'Channel',number:'7',online:true,state:'standby',stream_url:url.origin+'/live/channel1.m3u8'}]},{headers:{'X-ChannelForge-Version':'4.6.10'}})};
 let runtime=makeEnvironment(StudioIndex,root,{ADMIN_TOKEN:owner,MINIMUM_CREATOR_VERSION:'4.6.8'});
 t.after(()=>{globalThis.fetch=original;runtime.close();rmSync(root,{recursive:true,force:true})});
 const call=async(path,body,secret,method)=>{
  const r=await worker.fetch(new Request('https://directory.example'+path,{method:method||(body?'POST':'GET'),headers:{...(secret?{authorization:'Bearer '+secret}:{}),...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})}),runtime.env,runtime.ctx);
  return {status:r.status,body:await r.json()};
 };
 const profile={name:'Existing creator',creator_version:'4.6.10',guide_url:'https://studio.example/exports/guide.xml',playlist_url:'https://studio.example/exports/channels.m3u',status_url:'https://studio.example/api/public/channels',vault_url:'https://studio.example/api/public/vault'};
 let r=await call('/v1/creators',profile,key);assert.equal(r.status,201);const id=r.body.creator.id;
 assert.equal((await call('/v1/admin/snapshot',null,key)).status,403);
 assert.equal((await call('/v1/creators/'+id+'/channel-numbers',{mode:'sync',channels:[{id:'channel1',number:'7'}]},key)).status,200);
 assert.equal((await call('/v1/channel-number?number=7')).body.available,false);
 assert.equal((await call('/v1/admin/moderate',{creator:id,channel:'channel1',action:'temporary',hours:1,reason:'Test restriction'},owner)).status,200);
 runtime.close();runtime=makeEnvironment(StudioIndex,root,{ADMIN_TOKEN:owner,MINIMUM_CREATOR_VERSION:'4.6.8'});
 assert.equal((await call('/v1/creators/'+id+'/heartbeat',{state:'standby'},key)).status,200);
 assert.equal((await call('/v1/creators/'+id+'/heartbeat',{state:'standby'},'b'.repeat(64))).status,403);
 const snapshot=(await call('/v1/admin/snapshot',null,owner)).body;
 assert.equal(snapshot.creators.length,1);assert.equal(snapshot.creators[0].id,id);assert.equal(snapshot.restrictions.length,1);
 assert.equal((await call('/v1/channel-number?number=7')).body.available,false);
 assert.equal((await call('/v1/catalog')).body.creators[0].channel_inventory.length,0);
 assert.equal((await call('/v1/admin/moderate',{creator:id,channel:'channel1',action:'restore',reason:'Test restored'},owner)).status,200);
 assert.equal((await call('/v1/catalog')).body.creators[0].channel_inventory.length,1);
 runtime.maintain();assert.equal((await call('/v1/admin/snapshot',null,owner)).body.creators.length,1);
});

test('VPS cleanup caps diagnostics and preserves registration tables',async()=>{
 const root=mkdtempSync(join(tmpdir(),'cf-retention-test-'));const r=makeEnvironment(StudioIndex,root);
 try{
  const index=r.env.STUDIO_INDEX.getByName('alpha-health:windows'),s=r.stores.get('alpha-health:windows'),now=Math.floor(Date.now()/1000);
  await index.recordAlphaHealth({platform:'windows'});
  s.transactionSync(()=>{const statement=s.db.prepare('INSERT INTO alpha_health VALUES(?,?,?)');for(let i=0;i<10005;i++)statement.run(String(i),now,'{}');statement.run('expired',now-15*86400,'{}')});
  r.maintain();assert.equal(s.db.prepare('SELECT COUNT(*) AS n FROM alpha_health').get().n,10000);
  assert.equal(s.db.prepare("SELECT COUNT(*) AS n FROM alpha_health WHERE id='expired'").get().n,0);
 }finally{r.close();rmSync(root,{recursive:true,force:true})}
});

test('compatibility proxy forwards authentication without using Durable Objects',async t=>{
 const original=globalThis.fetch;let received;
 globalThis.fetch=async(url,init)=>{received={url:String(url),init};return Response.json({ok:true})};t.after(()=>{globalThis.fetch=original});
 const env={VPS_DIRECTORY_URL:'https://relay.example/directory',DIRECTORY_BRIDGE_TOKEN:'d'.repeat(64),get STUDIO_INDEX(){throw Error('Cloudflare state must not be used')}};
 const r=await edge.fetch(new Request('https://old.example/v1/creators/id/heartbeat',{method:'POST',headers:{authorization:'Bearer existing-key','content-type':'application/json'},body:'{}'}),env);
 assert.equal(r.status,200);assert.equal(received.url,'https://relay.example/directory/v1/creators/id/heartbeat');
 assert.equal(received.init.headers.get('authorization'),'Bearer existing-key');
 assert.equal(received.init.headers.get('x-channelforge-bridge'),env.DIRECTORY_BRIDGE_TOKEN);
});
