// Reuse the existing directory rules on Node without a second implementation.
import {registerHooks} from 'node:module';
registerHooks({resolve(specifier,context,next){
  if(specifier==='cloudflare:workers')return {url:'data:text/javascript,export class DurableObject { constructor(ctx,env) {} }',shortCircuit:true};
  return next(specifier,context);
}});
