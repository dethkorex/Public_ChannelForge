import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {Miniflare} from 'miniflare';

test('relay tools require owner access and creator enrollment cannot invoke repair',async t=>{
  const modules=await Promise.all(['worker','index','diagnostics','moderation'].map(async name=>({type:'ESModule',path:'src/'+name+'.js',contents:await readFile(new URL('../src/'+name+'.js',import.meta.url),'utf8')})));
  const owner='aa'.repeat(32),creatorKey='bb'.repeat(32),broker='cc'.repeat(32),origin='https://relay.example/studio/0123456789abcdef',calls=[];
  let connected=false;
  const mf=new Miniflare({modules,scriptPath:'src/worker.js',compatibilityDate:'2025-01-01',durableObjects:{STUDIO_INDEX:{className:'StudioIndex',useSQLite:true}},kvNamespaces:['CREATORS'],bindings:{ADMIN_TOKEN:owner,RELAY_ENROLL_TOKEN:broker,RELAY_ENROLL_URL:'https://relay.example/internal/enroll'},outboundService:async request=>{
    if(new URL(request.url).pathname==='/internal/enroll'){
      assert.equal(request.headers.get('authorization'),'Bearer '+broker);
      const body=await request.json();calls.push(body);
      if(body.kind==='admin_status')return Response.json({managed:true,assignment_owner:'d'.repeat(32),repairable_assignment:true,tunnel_listening:connected,actual_version:''});
      if(body.kind==='admin_rebind')return Response.json({ok:true,message:'Key and slot preserved.'});
      if(body.kind==='admin_recover')return Response.json({managed:true,assignment_matches:true,key_authorized:true,tunnel_listening:false,message:'Waiting for Studio to reconnect.'});
      return Response.json({profile:{origin}});
    }
    assert.ok(new URL(request.url).searchParams.has('_cfprobe'),'Live checks must bypass old cached origin responses.');
    assert.equal(request.headers.get('cache-control'),'no-cache, no-store');
    return Response.json({channels:[{id:'kept',name:'Existing channel',number:'7',online:true,state:'standby',stream_url:origin+'/live/kept.m3u8'}]},{headers:{'X-ChannelForge-Version':'4.6.8'}});
  }});t.after(()=>mf.dispose());
  const call=async(path,body,key)=>{const r=await mf.dispatchFetch('https://directory.example'+path,{method:body?'POST':'GET',headers:key?{authorization:'Bearer '+key}:{},body:body?JSON.stringify(body):undefined});return {status:r.status,body:await r.json()};};
  const registered=await call('/v1/creators',{name:'Relay tool fixture',creator_version:'4.6.8',guide_url:origin+'/exports/guide.xml',playlist_url:origin+'/exports/channels.m3u',status_url:origin+'/api/public/channels',vault_url:origin+'/api/public/vault'},creatorKey);
  assert.equal(registered.status,201);const creator=registered.body.creator.id;
  assert.equal((await call('/v1/admin/relay',{creator,action:'check'},creatorKey)).status,403);
  assert.equal((await call('/v1/admin/relay',{creator,action:'recover'},creatorKey)).status,403);
  assert.equal((await call('/v1/admin/relay',{creator,action:'recover'},owner)).body.inventory_refreshed,false);
  connected=true;
  const archive=await call('/v1/admin/relay',{creator,action:'archive'},owner);
  assert.equal(archive.status,409);assert.match(archive.body.error,/tunnel is connected/);
  connected=false;
  assert.equal((await call('/v1/admin/relay',{creator,action:'check'},owner)).body.repairable_assignment,true);
  assert.equal(calls.at(-1).registered_origin,origin);
  assert.equal((await call('/v1/admin/relay',{creator,action:'refresh'},owner)).body.actual_version,'4.6.8');
  assert.equal((await call('/v1/admin/relay',{creator,action:'repair',expected_owner:'d'.repeat(32)},owner)).status,200);
  const adminCalls=calls.filter(c=>c.kind?.startsWith('admin')).length;
  await call('/v1/creators/'+creator+'/relay',{kind:'admin_rebind',public_key:'ssh-ed25519 '+'A'.repeat(68),expected_owner:'d'.repeat(32)},creatorKey);
  await call('/v1/creators/'+creator+'/relay',{kind:'admin_recover',public_key:'ssh-ed25519 '+'A'.repeat(68)},creatorKey);
  assert.equal(calls.filter(c=>c.kind?.startsWith('admin')).length,adminCalls);
});
