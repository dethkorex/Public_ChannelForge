import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {makeEnvironment} from './runtime.mjs';
import {StudioIndex,default as worker} from '../worker/src/worker.js';
import edge from '../worker/src/edge-proxy.js';
import {homeCampaigns} from './home.mjs';

test('Christmas spotlight expires on December 26 in Halifax, including cached clients',()=>{
 assert.equal(homeCampaigns(Date.parse('2026-12-26T03:59:59Z'))[0].channel_id,'d674d511b58cf176');
 assert.deepEqual(homeCampaigns(Date.parse('2026-12-26T04:00:00Z')),[]);
 assert.deepEqual(homeCampaigns(Date.parse('2027-01-01T00:00:00Z')),[]);
});

test('automatic slots are unique, stable, reusable and reorder only their creator',async t=>{
 const root=mkdtempSync(join(tmpdir(),'cf-auto-number-test-'));let runtime=makeEnvironment(StudioIndex,root);
 t.after(()=>{runtime.close();rmSync(root,{recursive:true,force:true})});
 let index=runtime.env.STUDIO_INDEX.getByName('published-studios'),now=Math.floor(Date.now()/1000);
 const profile=id=>({id,slug:id,name:id,key_hash:id,channel_inventory:[]});
 index.put(profile('owner'),now,true,true);index.put(profile('other'),now,true,true);
 assert.equal(index.channelNumbers('creator:owner',[{id:'first',number:'7'},{id:'large',number:'9999'}],'sync'),'ok');
 assert.equal(index.channelNumbers('creator:other',[{id:'other',number:'8'}],'sync'),'ok');
 runtime.close();runtime=makeEnvironment(StudioIndex,root);index=runtime.env.STUDIO_INDEX.getByName('published-studios');
 let assigned=index.assignedChannelNumbers('creator:owner');
 assert.deepEqual(assigned,[{id:'large',number:'1'},{id:'first',number:'7'}]);
 const mapping=index.allocateChannelNumbers('creator:owner',[{id:'first'},{id:'large'}],true);
 assert.deepEqual(mapping,[{id:'first',number:'1'},{id:'large',number:'7'}]);
 assert.deepEqual(index.allocateChannelNumbers('creator:owner',[{id:'first'},{id:'large'}]),mapping);
 assert.deepEqual(index.assignedChannelNumbers('creator:other'),[{id:'other',number:'8'}]);
 assert.equal(index.channelNumbers('creator:owner',[{id:'first',number:'9999'},{id:'large',number:'9998'}],'sync'),'ok');
 assert.deepEqual(index.assignedChannelNumbers('creator:owner'),mapping);
 index.channelNumbers('creator:owner',[{id:'large',number:'7'}],'sync');
 assert.deepEqual(index.allocateChannelNumbers('creator:other',[{id:'new'}]),[{id:'new',number:'1'}]);
 assert.equal(index.get('creator:owner').key_hash,'owner');
});

test('pending first-create allocations race safely and expire without publishing',async t=>{
 const root=mkdtempSync(join(tmpdir(),'cf-pending-numbers-'));const runtime=makeEnvironment(StudioIndex,root);
 t.after(()=>{runtime.close();rmSync(root,{recursive:true,force:true})});
 const call=async key=>{
  const response=await worker.fetch(new Request('https://directory.example/v1/channel-numbers/allocate',{
   method:'POST',headers:{authorization:'Bearer '+key,'content-type':'application/json'},body:JSON.stringify({channels:[{id:'channel'}]})}),runtime.env,runtime.ctx);
  assert.equal(response.status,200);return response.json();
 };
 const results=await Promise.all([call('a'.repeat(64)),call('b'.repeat(64))]);
 assert.equal(new Set(results.map(r=>r.channels[0].number)).size,2);
 assert.deepEqual(await call('a'.repeat(64)),results[0]);
 const index=runtime.env.STUDIO_INDEX.getByName('published-studios');
 index.expireChannelNumbers(Math.floor(Date.now()/1000)+601);
 assert.equal(index.channelNumberOwner('1'),false);
 assert.equal(index.channelNumberOwner('2'),false);
});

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

test('support distinguishes authenticated app reports and archives stale listings without deleting identity',async t=>{
 const root=mkdtempSync(join(tmpdir(),'cf-support-test-')),owner='c'.repeat(64),key='a'.repeat(64),origin='https://studio.example';
 const original=globalThis.fetch;let online=true;
 globalThis.fetch=async()=>online?Response.json({channels:[{id:'kept',name:'Channel',number:'8',online:true,stream_url:origin+'/live/kept.m3u8'}]},{headers:{'X-ChannelForge-Version':'4.6.10'}}):new Response('',{status:503});
 const runtime=makeEnvironment(StudioIndex,root,{ADMIN_TOKEN:owner,MINIMUM_CREATOR_VERSION:'4.6.8'});
 t.after(()=>{globalThis.fetch=original;runtime.close();rmSync(root,{recursive:true,force:true})});
 const call=async(path,body,secret,ua)=>{
  const response=await worker.fetch(new Request('https://directory.example'+path,{method:body?'POST':'GET',headers:{...(secret?{authorization:'Bearer '+secret}:{}),...(ua?{'user-agent':ua}:{})},...(body?{body:JSON.stringify(body)}:{})}),runtime.env,runtime.ctx);
  return {status:response.status,body:await response.json()};
 };
 const profile={name:'Support fixture',creator_version:'4.6.10',guide_url:origin+'/exports/guide.xml',playlist_url:origin+'/exports/channels.m3u',status_url:origin+'/api/public/channels',vault_url:origin+'/api/public/vault'};
 const registered=await call('/v1/creators',profile,key);assert.equal(registered.status,201,JSON.stringify(registered.body));const id=registered.body.creator.id;
 const index=runtime.env.STUDIO_INDEX.getByName('published-studios'),db=runtime.stores.get('published-studios').db;
 assert.equal((await call('/v1/creators/'+id+'/notices',null,'b'.repeat(64),'Public_ChannelForge/99.0.0')).status,403);
 assert.equal((await call('/v1/admin/snapshot',null,owner)).body.creators[0].reported_client_version,'');
 await call('/v1/creators/'+id+'/notices',null,key,'Public_ChannelForge/4.6.10');
 let snapshot=(await call('/v1/admin/snapshot',null,owner)).body.creators[0];
 assert.equal(snapshot.reported_client_version,'4.6.10');assert.equal(snapshot.verified_creator_version,'');assert.ok(snapshot.last_authenticated_at);
 online=false;
 assert.equal((await call('/v1/admin/relay',{creator:id,action:'archive'},key)).status,403);
 assert.equal((await call('/v1/admin/relay',{creator:id,action:'archive'},owner)).status,409);
 const old=Math.floor(Date.now()/1000)-7200;
 db.prepare('UPDATE studios SET seen=?').run(old);db.prepare('UPDATE profiles SET heartbeat=0').run();db.prepare('UPDATE studio_contacts SET at=?,version_at=?').run(old,old);
 const before=index.get('creator:'+id,true);
 assert.equal((await call('/v1/channel-number?number=8')).body.available,false);
 assert.equal((await call('/v1/admin/relay',{creator:id,action:'archive'},owner)).status,200);
 assert.equal((await call('/v1/channel-number?number=8')).body.available,true);
 assert.equal((await call('/v1/catalog')).body.creators.length,0);
 assert.equal(index.get('creator:'+id).key_hash,before.profile.key_hash);
 index.checked('creator:'+id,before.generation,true,{inventory:before.profile.channel_inventory},Math.floor(Date.now()/1000));
 assert.equal(index.get('creator:'+id).channel_inventory.length,0,'A delayed pre-archive probe cannot restore the old inventory');
 assert.equal((await call('/v1/creators/'+id+'/notices',null,key)).status,200,'Archived identity still authenticates');
 online=true;
 const restored=await worker.fetch(new Request('https://directory.example/v1/creators/'+id,{method:'PUT',headers:{authorization:'Bearer '+key},body:JSON.stringify(profile)}),runtime.env,runtime.ctx);
 assert.equal(restored.status,200);assert.equal(index.get('creator:'+id).listing_archived_at,undefined);
 assert.equal((await call('/v1/catalog')).body.creators.length,1);
 assert.equal((await call('/v1/channel-number?number=8')).body.available,false);
 assert.equal((await call('/v1/catalog')).body.creators[0].reported_client_version,undefined);
});
