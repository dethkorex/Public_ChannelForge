let homeCampaigns=[],homeSeed=Math.random().toString(36).slice(2),homeLiveRanks=new Map(),homeMovieRanks=new Map();
let homeCatalogKey='',homeCatalogAt=0,homeCatalogGeneration=0,homeMoviePicks=[],homeRecentPicks=[];
const homeCategories=[['◉','Live TV','live'],['▣','Movies','cinema'],['✦','Anime','Anime'],['⚡','Action','Action'],['☻','Comedy','Comedy'],['★','Kids','kids'],['♡','Favorites','favorites']];
async function openHomeCategory(value){
    if(['live','favorites'].includes(value)){showScreen(value);return}
    vaultGenre=['kids','cinema'].includes(value)?'all':value;vaultKidsOnly=value==='kids';
    vaultRating='all';vaultSearch='';vaultFilter='all';
    const creator=allCreators.find(supportsCinema);
    if(creator){selectedCreator=creator;const loading=studio(creator,true,true);showScreen('cinema');await loading}
    else showScreen('cinema');
}
function homeKeepFocus(container,paint){
    const active=document.activeElement,identity=container.contains(active)?active?.dataset?.homeKey:null;
    paint();
    if(identity){const replacement=[...container.querySelectorAll('[data-home-key]')].find(node=>node.dataset.homeKey===identity);replacement?.focus({preventScroll:true})}
}
function homeMovieCard(movie){
    const card=document.createElement('button'),cover=movie.thumbnail_url||movie.poster_url;
    const art=smallArtwork(movie.backdrop_url)||cover;
    card.type='button';card.className='home-movie home-stream-card';card.title=movie.title;card.dataset.homeKey=movie.stream_url;
    card.innerHTML='<span class="home-movie-art" aria-hidden="true">'+esc(Array.from(movie.title)[0]||'')+(art?'<img src="'+esc(art)+'" alt="" loading="lazy" decoding="async">':'')+'</span>'
        +'<span class="home-card-play" aria-hidden="true">▶</span><span class="home-movie-label"><b>'+esc(movie.title)+'</b><small>'+esc(movie.year||'REWIND')+'</small></span>';
    watchArtwork(card.querySelector('img'),cover);
    card.onclick=async()=>{
        const creator=movie.homeCreator;
        if(!creator)return;
        selectedCreator=creator;const loading=studio(creator);showScreen('cinema');await loading;
        if(creator===selectedCreator&&document.body.classList.contains('cinema-mode')){selectTape(movie,null);$('#selected-play')?.focus()}
    };
    return card;
}
function paintHomeMovies(){
    for(const [id,picks]of [['home-discover',homeMoviePicks],['home-rewind',homeRecentPicks]]){
        const panel=$('#'+id),shelf=panel.querySelector('.home-shelf-items');
        panel.classList.toggle('home-shelf-empty',!picks.length);
        if(id==='home-discover')panel.querySelector('h2').textContent=picks.some(ForgeHome.weight)?'Popular in Rewind':'Discover a Movie';
        homeKeepFocus(shelf,()=>shelf.replaceChildren(...picks.slice(0,8).map(homeMovieCard)));
    }
}
async function loadHomeMovies(){
    const sources=ForgeHome.dedupe(allCreators.filter(supportsCinema),c=>c.public_id||c.id||c.vault_url);
    sources.sort((a,b)=>ForgeHome.hash(a.id,homeSeed)-ForgeHome.hash(b.id,homeSeed));
    const selected=sources.slice(0,8),key=selected.map(c=>c.vault_url).join('\n');
    if(key===homeCatalogKey&&Date.now()-homeCatalogAt<300000)return;
    homeCatalogKey=key;homeCatalogAt=Date.now();
    const generation=++homeCatalogGeneration;
    homeMovieRequest?.abort();const controller=new AbortController();homeMovieRequest=controller;
    const timer=setTimeout(()=>controller.abort(),18000),popular=[],recent=[];
    function publish(){
        if(generation!==homeCatalogGeneration)return;
        const candidates=ForgeHome.dedupe([...popular,...recent],movieKey);
        homeMoviePicks=ForgeHome.rank(candidates,movieKey,homeSeed,homeMovieRanks).slice(0,8);
        homeRecentPicks=ForgeHome.dedupe(recent,movieKey).filter(m=>Number(m.added_at)>0).sort((a,b)=>Number(b.added_at)-Number(a.added_at)||movieKey(a).localeCompare(movieKey(b))).slice(0,8);
        paintHomeMovies();
    }
    let cursor=0;
    async function worker(){
        while(cursor<selected.length&&!controller.signal.aborted){
            const creator=selected[cursor++];
            for(const sort of ['popular','added']){
                if(controller.signal.aborted)break;
                try{
                    const url=new URL(creator.vault_url);url.searchParams.set('limit','12');url.searchParams.set('sort',sort);url.searchParams.set('seed',homeSeed);
                    const value=await json(url.href,false,controller.signal);
                    (sort==='added'?recent:popular).push(...movieRecords(creator,value,false).map(movie=>({...movie,homeCreator:creator})));
                    publish();
                }catch(_error){/* A slow Studio must not hide other Studios' movies. */}
            }
        }
    }
    try{
        await Promise.all(Array.from({length:Math.min(3,selected.length)},worker));
        if(generation!==homeCatalogGeneration)return;
        publish();
    }finally{clearTimeout(timer)}
}
function renderHome(){
    renderHomePersonal();
    if(!homeHistoryLoaded){homeHistoryLoaded=true;renderContinueWatching().then(renderHomePersonal)}
    const now=Date.now(),featured=ForgeHome.rank(liveChannels,c=>c.stream_url,homeSeed,homeLiveRanks).slice(0,8).map(channel=>[channel,programAt(channel,now)]);
    const promo=liveChannels.find(c=>ForgeHome.campaignFor(c,homeCampaigns,now));
    const pick=promo?[promo,programAt(promo,now)]:(featured.find(([,program])=>program)||featured[0]);
    const key=JSON.stringify([pick?.[0].stream_url,promo?.id,featured.map(([c,p])=>[c.stream_url,c.name,p?.title,p?.start,p?.stop,channelArt(c,p)])]);
    if(key!==homeProgramKey){
        homeProgramKey=key;
        const feature=$('#home-spotlight .home-feature'),liveShelf=$('#home-on-now .home-shelf-items');
        homeKeepFocus(feature,()=>{
            feature.classList.toggle('home-feature-empty',!pick);
            if(pick){
                const [channel,program]=pick,art=program?.backdrop_url||channelArt(channel,program);
                feature.innerHTML=(art?'<img class="home-feature-art" alt="" src="'+esc(art)+'" decoding="async">':'')
                    +'<div class="home-feature-copy"><span class="home-live-label">'+(promo?'CHRISTMAS SPOTLIGHT · LIVE':'LIVE NOW · COMMUNITY TV')+'</span><h2>'+esc(programSeries(program)||channel.name)+'</h2><p>'+esc(channel.name)+' · CH '+esc(channel.number||'—')+'</p>'
                    +'<p class="home-feature-summary">'+esc(promo?'A little Christmas magic, live. Holiday movies and specials from Christmas Rewind TV.':String(program?.summary||'Tune in with the community. Find your next favorite on ChannelForge.').slice(0,180))+'</p>'+homeProgress(program,now)
                    +'<div class="home-feature-actions"><button type="button" data-home-key="watch" class="home-watch">▶ Watch Live</button><button type="button" data-home-key="info" class="home-info">ⓘ More Info</button></div></div>';
                feature.querySelector('.home-watch').onclick=()=>watchHomeChannel(channel);
                feature.querySelector('.home-info').onclick=()=>{
                    const dialog=document.createElement('dialog');dialog.className='watch-list-dialog';
                    const heading=document.createElement('h2');heading.textContent=program?.title||channel.name;
                    const copy=document.createElement('p');copy.textContent=program?.summary||channel.name+' · CH '+channel.number;
                    const watch=document.createElement('button');watch.textContent='▶ Watch Live';watch.onclick=()=>{dialog.close();watchHomeChannel(channel)};
                    const close=document.createElement('button');close.textContent='Close';close.onclick=()=>dialog.close();
                    dialog.append(heading,copy,watch,close);dialog.addEventListener('close',()=>dialog.remove(),{once:true});document.body.append(dialog);dialog.showModal();close.focus();
                };
                watchArtwork(feature.querySelector('img'),channel.logo_url);
            }else{
                feature.innerHTML='<div class="home-feature-copy"><span class="home-live-label">THE COMMUNITY DIAL</span><h2>Your next favorite is waiting.</h2><p>Explore Rewind Cinema while live Studios reconnect.</p><div class="home-feature-actions"><button type="button" data-home-key="browse" class="home-watch">Browse Movies</button><button type="button" data-home-key="guide" class="home-open-guide">Open Guide</button></div></div>';
                feature.querySelector('.home-watch').onclick=()=>showScreen('cinema');feature.querySelector('.home-open-guide').onclick=()=>showScreen('live');
            }
        });
        $('#home-on-now h2').textContent=featured.some(([c])=>ForgeHome.weight(c)>0)?'The Community Is Watching':'Discover Live TV';
        $('#home-on-now').classList.toggle('home-shelf-empty',!featured.length);
        homeKeepFocus(liveShelf,()=>{
            liveShelf.innerHTML=featured.map(([channel,program],index)=>'<button type="button" class="home-live-card" data-home-channel="'+index+'" data-home-key="'+esc(channel.stream_url)+'"><span class="home-channel-image">'+(channelArt(channel,program)?'<img src="'+esc(channelArt(channel,program))+'" alt="" loading="lazy" decoding="async">':'')+'</span><span class="home-card-play" aria-hidden="true">▶</span><span class="home-channel-copy"><b>'+esc(programSeries(program)||channel.name)+'</b><small>'+esc(channel.name)+' · CH '+esc(channel.number||'—')+'</small>'+homeProgress(program,now)+'</span></button>').join('');
            liveShelf.querySelectorAll('button').forEach(button=>{const channel=featured[Number(button.dataset.homeChannel)][0];watchArtwork(button.querySelector('img'),channel.logo_url);button.onclick=()=>watchHomeChannel(channel)});
        });
    }
    const categories=$('#home-categories');
    if(!categories.childElementCount)for(const [icon,label,value]of homeCategories){const button=document.createElement('button');button.type='button';button.innerHTML='<span aria-hidden="true">'+icon+'</span><b>'+label+'</b>';button.onclick=()=>openHomeCategory(value);categories.append(button)}
    loadHomeMovies();
}
