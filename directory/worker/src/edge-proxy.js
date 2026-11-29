// Compatibility address for installed apps. State and API execution live on the VPS.
// Keep the existing namespace binding available for a deliberate, fenced migration.
export {StudioIndex} from './worker.js';
export default {
  async fetch(request,env){
    const original=new URL(request.url);
    if(!/^\/(?:v1\/|health$|setup$|fire$)/.test(original.pathname))return new Response('Not found',{status:404});
    const base=env.VPS_DIRECTORY_URL;
    if(!base||!env.DIRECTORY_BRIDGE_TOKEN)return Response.json({error:'Directory migration is being completed. Retry shortly.'},{status:503,headers:{'retry-after':'15','cache-control':'no-store','access-control-allow-origin':'*'}});
    const target=new URL(base);target.pathname=target.pathname.replace(/\/$/,'')+original.pathname;target.search=original.search;
    const headers=new Headers(request.headers);headers.delete('host');headers.set('x-channelforge-bridge',env.DIRECTORY_BRIDGE_TOKEN);
    try{
      const response=await fetch(target,{method:request.method,headers,body:request.body,redirect:'manual',signal:AbortSignal.timeout(25000)});
      return new Response(response.body,{status:response.status,headers:response.headers});
    }catch{return Response.json({error:'The VPS directory is temporarily unreachable. Existing registrations are preserved.'},{status:503,headers:{'retry-after':'15','cache-control':'no-store','access-control-allow-origin':'*'}})}
  },
  async scheduled(){},
};
