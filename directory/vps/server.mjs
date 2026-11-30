import {createServer} from 'node:http';
import {join} from 'node:path';
import {makeEnvironment} from './runtime.mjs';
import {homeCampaigns} from './home.mjs';
const {StudioIndex,default:worker}=await import('../worker/src/worker.js');

const root=process.env.DIRECTORY_DATA||'/var/lib/channelforge-directory';
const runtime=makeEnvironment(StudioIndex,root,{
  ADMIN_TOKEN:process.env.ADMIN_TOKEN,RELAY_ENROLL_TOKEN:process.env.CHANNELFORGE_RELAY_ENROLL_TOKEN,
  RELAY_ENROLL_URL:process.env.RELAY_ENROLL_URL,
  MINIMUM_CREATOR_VERSION:process.env.MINIMUM_CREATOR_VERSION||'4.6.8',
  OFFLINE_AFTER_SECONDS:'360',MODERATION_INSTALLER:'relay:moderation-installer-v4',
});
runtime.env.STUDIO_INDEX.getByName('published-studios');runtime.maintain();
const originalFetch=globalThis.fetch;
globalThis.fetch=(input,init={})=>originalFetch(input,{...init,signal:init.signal||AbortSignal.timeout(12000)});
let active=0,scheduled=false,catalogCache=null,catalogPending=null;
async function answer(request){
  const path=new URL(request.url).pathname;
  if(request.method!=='GET'||path!=='/v1/catalog'){
    if(!['GET','HEAD','OPTIONS'].includes(request.method))catalogCache=null;
    const response=await worker.fetch(request,runtime.env,runtime.ctx);
    return {status:response.status,headers:Object.fromEntries(response.headers),body:Buffer.from(await response.arrayBuffer())};
  }
  if(catalogCache&&catalogCache.until>Date.now())return catalogCache.value;
  if(!catalogPending)catalogPending=(async()=>{
    const response=await worker.fetch(request,runtime.env,runtime.ctx);
    const body=await response.arrayBuffer();
    let payload=Buffer.from(body);
    if(response.status===200){
      const document=JSON.parse(payload.toString());document.home_campaigns=homeCampaigns();
      payload=Buffer.from(JSON.stringify(document));
    }
    const value={status:response.status,headers:Object.fromEntries(response.headers),body:payload};
    delete value.headers['content-length'];
    if(response.status===200)catalogCache={until:Date.now()+2000,value};
    return value;
  })().finally(()=>{catalogPending=null});
  return catalogPending;
}
const server=createServer({maxHeaderSize:16384},async(req,res)=>{
  if(active>=64){res.writeHead(503,{'Retry-After':'5'});res.end();return}
  active++;
  try{
    const url=new URL(req.url,'http://localhost');
    if(url.pathname==='/health'){res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify({ok:true,service:'ChannelForge VPS directory',storage_pressure:runtime.underPressure()}));return}
    if(runtime.underPressure()&&req.method==='POST'&&['/v1/creators','/v1/diagnostics/exit','/v1/channel-numbers/allocate'].includes(url.pathname)){
      res.writeHead(503,{'Content-Type':'application/json','Retry-After':'60'});res.end(JSON.stringify({error:'Directory storage protection is active. Existing registrations are retained.'}));return
    }
    const chunks=[];let size=0;
    for await(const chunk of req){size+=chunk.length;if(size>65536){res.writeHead(413);res.end();return}chunks.push(chunk)}
    const headers=new Headers();for(const [name,v] of Object.entries(req.headers))if(v&&name!=='host')headers.set(name,Array.isArray(v)?v.join(','):v);
    const bridge=process.env.DIRECTORY_BRIDGE_TOKEN;
    if(!bridge||headers.get('x-channelforge-bridge')!==bridge)headers.set('cf-connecting-ip',req.headers['x-real-ip']||req.socket.remoteAddress||'');
    headers.delete('x-channelforge-bridge');
    const request=new Request('https://directory.channelforge.invalid'+url.pathname+url.search,{method:req.method,headers,...(!['GET','HEAD'].includes(req.method)?{body:Buffer.concat(chunks)}:{})});
    const response=await answer(request);
    res.writeHead(response.status,response.headers);res.end(response.body);
  }catch(e){console.error('request_failure',e.name);if(!res.headersSent)res.writeHead(503,{'Content-Type':'application/json'});res.end(JSON.stringify({error:'Directory temporarily unavailable; registrations retained.'}))}
  finally{active--}
});
server.requestTimeout=30000;server.headersTimeout=15000;server.keepAliveTimeout=5000;server.maxConnections=128;
server.listen(Number(process.env.PORT||18090),'127.0.0.1',()=>console.log('directory_ready'));
const maintenance=setInterval(()=>{try{runtime.maintain()}catch(e){console.error('maintenance_failure',e.name)}},60000);
const probe=setInterval(async()=>{if(scheduled)return;scheduled=true;try{const tasks=[];await worker.scheduled({},runtime.env,{waitUntil:p=>tasks.push(p)});await Promise.allSettled(tasks)}finally{scheduled=false}},60000);
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>{clearInterval(maintenance);clearInterval(probe);server.close(()=>{runtime.close();process.exit(0)});setTimeout(()=>process.exit(1),10000).unref()});
