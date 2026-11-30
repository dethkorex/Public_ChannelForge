const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const script = fs.readFileSync(require('node:path').join(__dirname, '../web/app.js'), 'utf8');

function fixture(api) {
  const controls = {
    '#playback-mode':{value:'mixed_rotation'}, '#franchise-order':{value:'release'},
    '#channel-id':{value:''}, '#selected-media-list':{}, '#builder-next':{}, '#lineup-edit-status':{},
  };
  const context = vm.createContext({
    $:selector=>controls[selector], api, lineupSeed:'abc123456789', restorePresetOnSave:false,
    lineupReordered:false, lineupOrderRequest:0, builderStep:2, builderIsOpen:()=>true,
    selectedLineup:new Map(), renderLineup:choices=>{context.rendered=choices;},
  });
  vm.runInContext(script.slice(script.indexOf('function fetchLineupPlan('), script.indexOf('function filterLineup(')), context);
  const show = {key:'show', type:'show', title:'Unlisted show', items:[{id:'ep1',season:1,episode:1},{id:'ep2',season:1,episode:2}]};
  const film = {key:'movie', type:'movie', title:'Unlisted film', items:[{id:'film'}]};
  return {context, controls, choices:[show,film]};
}

test('mixed preset sends its mode and persistent seed and renders the real episode/movie playback order', async () => {
  let body;
  const f = fixture(async (path,options)=>{
    assert.equal(path,'/api/channels/lineup-preview');
    body=JSON.parse(options.body);
    return {items:[{position:0},{position:2},{position:1}]};
  });
  await f.context.refreshLineup(f.choices);
  assert.equal(body.playback_mode,'mixed_rotation');
  assert.equal(body.lineup_seed,'abc123456789');
  assert.deepEqual(Array.from(f.context.rendered, choice=>Array.from(choice.items,item=>item.id)), [['ep1'],['film'],['ep2']]);
  assert.equal(f.context.rendered[0].episodeLabel,'S01E01');
  assert.equal(f.context.rendered[2].episodeLabel,'S01E02');
  assert.equal(f.controls['#builder-next'].disabled,false);
});

test('a delayed older preset response cannot overwrite the current arranged lineup', async () => {
  const pending=[];
  const f=fixture(()=>new Promise(resolve=>pending.push(resolve)));
  const first=f.context.refreshLineup(f.choices);
  const second=f.context.refreshLineup(f.choices);
  pending[1]({items:[{position:2},{position:0},{position:1}]});
  await second;
  pending[0]({items:[{position:0},{position:2},{position:1}]});
  await first;
  assert.equal(f.context.rendered[0].type,'movie');
});

test('failed automatic ordering does not let the creator save a misleading raw lineup', async () => {
  const f=fixture(async ()=>{throw Error('Offline');});
  await f.context.refreshLineup(f.choices);
  assert.equal(f.controls['#builder-next'].disabled,true);
  assert.equal(f.controls['#selected-media-list'].inert,false);
  assert.match(f.controls['#lineup-edit-status'].textContent,/retry/);
});

test('franchise rotation requires reviewed groups before allowing the next builder step', async () => {
  const f=fixture(async ()=>({items:[{position:0},{position:2},{position:1}]}));
  f.controls['#playback-mode'].value='franchise_rotation';
  await f.context.refreshLineup(f.choices);
  assert.equal(f.controls['#builder-next'].disabled,true);
  assert.match(f.controls['#lineup-edit-status'].textContent,/Review franchise groups/);
  for (const choice of f.choices) choice.items=choice.items.map(item=>({...item,franchise_group:'Confirmed group'}));
  await f.context.refreshLineup(f.choices);
  assert.equal(f.controls['#builder-next'].disabled,false);
});

test('regroup preview sends its override and missing-date warnings are visible to creators', async () => {
  let payload;
  const f=fixture(async (path,options)=>{
    payload=JSON.parse(options.body);
    return {items:[{position:0},{position:2},{position:1}],warnings:['Episode air dates are missing.']};
  });
  f.controls['#lineup-warnings']={};
  await f.context.fetchLineupPlan([], {refresh_groups:true,restore_preset:true});
  assert.equal(payload.refresh_groups,true);
  assert.equal(payload.restore_preset,true);
  await f.context.refreshLineup(f.choices);
  assert.equal(f.controls['#lineup-warnings'].hidden,false);
  assert.equal(f.controls['#lineup-warnings'].textContent,'Episode air dates are missing.');
});

test('large arranged lineups keep every item while rendering a bounded number of cards; search finds later items', () => {
  const controls={};
  for(const id of ['#selected-media-list','#lineup-search','#lineup-count','#lineup-more','#lineup-empty','#clear-media','#preview-lineup']) controls[id]={value:'',scrollTop:0};
  const c=vm.createContext({$:selector=>controls[selector],lineupDisplayLimit:200,displayedLineup:[],
    escapeHtml:String,mediaSearchText:value=>String(value).toLowerCase(),mediaThumb:()=>''});
  vm.runInContext(script.slice(script.indexOf('function renderLineup('),script.indexOf('function fetchLineupPlan(')),c);
  vm.runInContext(script.slice(script.indexOf('function filterLineup('),script.indexOf('async function diagnosePlayback(')),c);
  const choices=Array.from({length:10000},(_,n)=>({title:`Title ${n}`,type:'movie',items:[{id:String(n)}]}));
  c.renderLineup(choices);
  assert.equal((controls['#selected-media-list'].innerHTML.match(/class="lineup-card"/g)||[]).length,200);
  assert.equal(c.displayedLineup.length,10000);
  assert.equal(controls['#lineup-more'].hidden,false);
  controls['#lineup-search'].value='Title 9999';
  c.filterLineup();
  assert.match(controls['#selected-media-list'].innerHTML,/data-lineup-index="9999"/);
  assert.equal(controls['#lineup-more'].hidden,true);
  assert.equal(c.displayedLineup.length,10000);
});
