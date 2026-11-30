const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');
const source = fs.readFileSync('web/app.js', 'utf8');

test('channel cards offer only Edit, Delete and Restart channel', () => {
  const box = {innerHTML:''};
  const sandbox = {state:{assets:[],channels:[{id:'a',name:'Channel',number:'1',items:[],playback_mode:'ordered'}]},
    $:()=>box,escapeHtml:value=>String(value)};
  vm.runInNewContext(source.slice(source.indexOf('function renderChannels()'),source.indexOf('function builderIsOpen()')),sandbox);
  sandbox.renderChannels();
  assert.deepEqual([...box.innerHTML.matchAll(/<button[^>]*>([^<]+)<\/button>/g)].map(match=>match[1]), ['Edit','Delete','Restart channel']);
  const html = fs.readFileSync('web/index.html','utf8');
  assert.ok(!html.includes('<option value="shuffle">'));
});

for (const confirmed of [true,false]) test(`restart ${confirmed ? 'confirms a real clock reset' : 'does not claim success from an older server'}`,async()=>{
  const button={dataset:{id:'channel',channelAction:'refresh'},disabled:false};
  let click,refreshed=0;const messages=[],requests=[];
  const sandbox={guideOffsetHours:6,$:()=>({addEventListener:(_event,fn)=>{if(_event==='click')click=fn}}),
    api:async(...args)=>{requests.push(args);return {restarted:confirmed}},
    refresh:async()=>refreshed++,toast:(...args)=>messages.push(args),encodeURIComponent};
  const start=source.indexOf('$("#channel-list").addEventListener("click", async event => {');
  const end=source.indexOf('$("#channel-list").addEventListener("dragstart"',start);
  vm.runInNewContext(source.slice(start,end),sandbox);
  await click({target:{closest:()=>button}});
  assert.equal(requests[0][0],'/api/channels/channel/refresh');
  assert.equal(requests[0][1].method,'POST');
  assert.equal(refreshed,confirmed?1:0);
  if(confirmed){assert.equal(sandbox.guideOffsetHours,0);assert.match(messages[0][0],/restarted from the beginning/)}
  else {assert.equal(messages[0][1],true);assert.equal(button.disabled,false)}
});

test('rapid channel moves update numbers immediately and serialize the final persisted order',async()=>{
  const calls=[],resolvers=[],status={};
  const sandbox={state:{channels:[{id:'a',number:'1'},{id:'b',number:'2'},{id:'c',number:'3'}]},
    $:selector=>selector==='#channel-order-status'?status:{addEventListener:()=>{}},
    renderChannels:()=>{},document:{activeElement:null,querySelector:()=>null},
    api:(path,options)=>{calls.push(JSON.parse(options.body).ids);return new Promise(resolve=>resolvers.push(resolve))},toast:()=>{}};
  const start=source.indexOf('let pendingChannelOrder = null');
  const end=source.indexOf('let checkingStatus = false;',start);
  vm.runInNewContext(source.slice(start,end),sandbox);
  sandbox.moveStudioChannel('c','a');
  assert.deepEqual(Array.from(sandbox.state.channels,c=>[c.id,c.number]),[['c','1'],['a','2'],['b','3']]);
  sandbox.moveStudioChannel('b','c');
  assert.equal(calls.length,1);
  resolvers[0]({channels:[{id:'c',number:'1'},{id:'a',number:'2'},{id:'b',number:'3'}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(Array.from(sandbox.state.channels,c=>c.id),['b','c','a']);
  assert.deepEqual(Array.from(calls[1]),['b','c','a']);
  resolvers[1]({channels:[{id:'b',number:'1'},{id:'c',number:'2'},{id:'a',number:'3'}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(status.textContent,/Order and numbers saved/);
});
