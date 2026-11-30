/* Pure discovery policy. Viewing histories remain on the device. */
(function(root){
    function weight(row){
        const value=row?.audience||{};
        return Math.min(1000000,Math.max(0,Number(value.active_viewers)||0))*10
            +Math.min(1000000,Math.max(0,Number(value.recent_plays)||0));
    }
    function hash(key,seed){
        let value=2166136261;
        for(const char of String(seed)+':'+String(key))value=Math.imul(value^char.codePointAt(0),16777619);
        return value>>>0;
    }
    function campaignFor(row,campaigns,now){
        return (campaigns||[]).find(c=>typeof c.creator_id==='string'&&c.creator_id.length>0&&typeof c.channel_id==='string'&&c.channel_id.length>0&&c.creator_id===row.studio_id&&c.channel_id===row.id
            &&Number.isFinite(Date.parse(c.ends_at))&&now<Date.parse(c.ends_at)
            &&(!c.starts_at||now>=Date.parse(c.starts_at)))||null;
    }
    function rank(rows,key,seed,held=new Map()){
        const sorted=[...rows].sort((a,b)=>weight(b)-weight(a)||hash(key(a),seed)-hash(key(b),seed)||String(key(a)).localeCompare(String(key(b))));
        for(const row of sorted)if(!held.has(key(row)))held.set(key(row),held.size);
        return sorted.sort((a,b)=>held.get(key(a))-held.get(key(b)));
    }
    function dedupe(rows,key){
        const result=new Map();
        for(const row of rows){
            const id=key(row),previous=result.get(id);
            if(!previous||weight(row)>weight(previous))result.set(id,row);
        }
        return [...result.values()];
    }
    const api={weight,hash,campaignFor,rank,dedupe};
    if(typeof module!=='undefined'&&module.exports)module.exports=api;
    else root.ForgeHome=api;
})(globalThis);
