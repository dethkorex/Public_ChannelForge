const {test}=require('node:test');
const assert=require('node:assert/strict');
const home=require('../web/home-discovery.js');
test('actual activity leads discovery; refresh preserves selection positions',()=>{
    const rows=[{id:'a'},{id:'b',audience:{recent_plays:5}},{id:'c'}],held=new Map();
    const first=home.rank(rows,r=>r.id,'seed',held);
    assert.equal(first[0].id,'b');
    rows[2].audience={active_viewers:40};
    assert.deepEqual(home.rank(rows.reverse(),r=>r.id,'seed',held).map(r=>r.id),first.map(r=>r.id));
    const random=home.rank([{id:'a'},{id:'b'},{id:'c'},{id:'d'}],r=>r.id,'another');
    assert.equal(new Set(random.map(r=>r.id)).size,4);
});
test('Christmas promotion matches stable creator/channel IDs and expires even in cached directories',()=>{
    const row={id:'christmas',studio_id:'creator'};
    const campaign={creator_id:'creator',channel_id:'christmas',ends_at:'2026-12-26T04:00:00Z'};
    assert.ok(home.campaignFor(row,[campaign],Date.parse('2026-12-26T03:59:59Z')));
    assert.equal(home.campaignFor(row,[campaign],Date.parse(campaign.ends_at)),null);
    assert.equal(home.campaignFor({...row,studio_id:'another'},[campaign],Date.parse('2026-12-01')),null);
    assert.equal(home.campaignFor({},[{ends_at:campaign.ends_at}],Date.parse('2026-12-01')),null);
});
test('duplicate movies preserve the copy with measured activity',()=>{
    const movies=[{id:'a',title:'Film'},{id:'b',title:'Film',audience:{recent_plays:7}}];
    assert.equal(home.dedupe(movies,r=>r.title)[0].id,'b');
    assert.equal(home.weight({audience:{recent_plays:-100}}),0);
});
