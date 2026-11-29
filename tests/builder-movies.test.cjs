const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const script = fs.readFileSync(require('node:path').join(__dirname, '../web/app.js'), 'utf8');
const context = vm.createContext({});
vm.runInContext(script.slice(script.indexOf('function uniqueBuilderMovies('), script.indexOf('async function loadMedia(')), context);
const sources = [{key:'1', source:'plex', shared:false}, {key:'plex:friend:2', source:'plex-shared', shared:true}];
const movie = (section, id, title='28 Days Later', year='2002') => ({section, id, title, year, type:'movie', items:[{id,section}], thumb:'poster-'+id});

test('combined picker prefers own movie and keeps its playback and artwork references', () => {
  const own=movie('1','local'), shared=movie('plex:friend:2','shared');
  for (const input of [[shared,own],[own,shared]]) {
    const result=context.uniqueBuilderMovies(input,sources);
    assert.equal(result.length,1);
    assert.equal(result[0],own);
    assert.equal(result[0].items[0].section,'1');
    assert.equal(result[0].thumb,'poster-local');
    assert.equal(input.length,2);
  }
});
test('normalizes title case and whitespace but preserves different remakes and missing dates', () => {
  const result=context.uniqueBuilderMovies([
    movie('1','a'),movie('plex:friend:2','b',' 28 DAYS   Later '),
    movie('1','c','28 Days Later','2025'),movie('1','d','28 Days Later',''),
    movie('plex:friend:2','e','28 Days Later',''),movie('plex:friend:2','f','Shared only','2007')
  ],sources);
  assert.equal(result.length,5);
  assert.ok(result.some(c=>c.id==='f'));
});
test('shared-only duplicates choose consistently regardless of fetch completion order', () => {
  const a=movie('plex:friend:2','a'),b=movie('plex:other:3','b');
  assert.equal(context.uniqueBuilderMovies([a,b],sources)[0], context.uniqueBuilderMovies([b,a],sources)[0]);
});
test('does not collapse shows or episodes with the same title', () => {
  const choices=['show','episode'].flatMap(type=>[ {...movie('1','a'),type}, {...movie('plex:friend:2','b'),type}]);
  assert.equal(context.uniqueBuilderMovies(choices,sources).length,4);
});
