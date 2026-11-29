import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {Miniflare} from 'miniflare';

test('mandatory Studio upgrade recovers the same registration and key',async t=>{
  const modules=await Promise.all(['worker','index','diagnostics','moderation'].map(async name=>({type:'ESModule',path:'src/'+name+'.js',contents:await readFile(new URL('../src/'+name+'.js',import.meta.url),'utf8')})));
  let binary='4.6.7';
  const options={modules,scriptPath:'src/worker.js',compatibilityDate:'2025-01-01',durableObjects:{STUDIO_INDEX:{className:'StudioIndex',useSQLite:true}},kvNamespaces:['CREATORS'],outboundService:()=>Response.json({channels:[{id:'kept',name:'Existing channel',number:'7',online:true,state:'standby',stream_url:'https://studio.example/live/kept.m3u8'}]},{headers:{'x-channelforge-version':binary}})};
  const mf=new Miniflare(options);t.after(()=>mf.dispose());
  const key='cd'.repeat(32);
  const call=async(path,method='GET',body)=>{const r=await mf.dispatchFetch('https://directory.example'+path,{method,headers:{authorization:'Bearer '+key},body:body?JSON.stringify(body):undefined});return {status:r.status,body:await r.json()};};
  const profile={name:'Upgrade fixture',creator_version:binary,vault_url:'https://studio.example/api/public/vault',guide_url:'https://studio.example/exports/guide.xml',playlist_url:'https://studio.example/exports/channels.m3u',status_url:'https://studio.example/api/public/channels'};
  const first=await call('/v1/creators','POST',profile);assert.equal(first.status,201);
  const id=first.body.creator.id;
  await mf.setOptions({...options,bindings:{MINIMUM_CREATOR_VERSION:'4.6.8'}});
  assert.equal((await call('/v1/catalog')).body.creators.length,0);
  assert.equal((await call('/v1/creators/'+id+'/heartbeat','POST',{state:'standby'})).status,426);
  assert.equal((await call('/v1/creators','POST',profile)).status,426);
  binary='4.6.8';
  const updated=await call('/v1/creators/'+id,'PUT',{...profile,creator_version:binary});assert.equal(updated.status,200,JSON.stringify(updated.body));
  assert.equal(updated.body.creator.id,id);
  const catalog=(await call('/v1/catalog')).body;assert.equal(catalog.creators[0].id,id);assert.equal(catalog.creators[0].channel_inventory[0].id,'kept');
  assert.equal((await call('/v1/creators/'+id+'/heartbeat','POST',{state:'standby'})).status,200);
  assert.equal((await call('/v1/moderation')).body.minimum_creator_version,'4.6.8');
});
