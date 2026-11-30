let state={channels:[],assets:[],tools:[],config:{}},libraries=[],mediaChoices=[],workspaceMedia=[],libraryMediaCache=new Map(),hlsPlayer=null,activeChannel="",draggedChannel="",builderStep=1,retuneTimer=0,updateRelease=null,plexSigninTimer=0,guideOffsetHours=0;
const selectedLineup = new Map();
let displayedLineup = [], lineupOrderRequest = 0, lineupSeed = '', lineupDisplayLimit = 200;
let mediaLoadRequest = 0, workspaceLibraryRequest = 0, workspaceMediaRequest = 0;
let libraryRequest, libraryFetchedAt = 0;
let builderLibraryKind = "all", builderLibraries = [], builderLibraryRequest = 0;
let groupedMediaChoices = [], detailedMediaChoices = null;
const builderLibrarySelections = new Map();
const builderLibraryPool = "@all";
let builderPoolSignature = "";
const builderPageSize = 100;
let builderDisplayLimit = builderPageSize, builderReturnView = "channels", builderTrigger, builderSaving = false;
const workspaceBatchSize = 96;
let workspaceDisplayLimit = workspaceBatchSize;
const $=s=>document.querySelector(s),escapeHtml=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function mediaThumb(item, section) {
  if (item.source === "local") return `/api/local/image?section=${encodeURIComponent(section)}&id=${encodeURIComponent(item.id)}`;
  if (item.source === "jellyfin") return `/api/jellyfin/image?section=${encodeURIComponent(section)}&id=${encodeURIComponent(item.thumb)}`;
  return `/api/plex/image?path=${encodeURIComponent(item.thumb)}&server=${encodeURIComponent(item.plex_server_id || "")}&size=poster`;
}
const nextChannelNumber=()=>String(Math.max(0,...state.channels.map(channel=>Number.parseInt(channel.number,10)||0))+1);
if(window.Hls){Hls.DefaultConfig.manifestLoadingTimeOut=30000;Hls.DefaultConfig.fragLoadingTimeOut=30000}
async function api(path,options={}){const response=await fetch(path,{headers:{"Content-Type":"application/json"},...options});const data=await response.json();if(!response.ok)throw new Error(data.error||`Request failed (${response.status})`);return data}
function toast(message,error=false){const el=$("#toast");el.textContent=message;el.className=error?"show error":"show";setTimeout(()=>el.className="",3500)}
function renderChannels(){const box=$("#channel-list");box.innerHTML=state.channels.length?state.channels.map(c=>{const logo=state.assets.find(a=>a.id===c.logo_asset_id),live=state.now_playing?.[c.id],finished=Date.parse(c.air_until)<=Date.now(),mode={custom:"Maximum customization",ordered:"In order",shuffle:"Retired preset · restart to update episode order",shuffle_in_order:"Shuffle shows · episodes in order",mixed_rotation:"Shows + movies in release order",franchise_rotation:"Franchise shuffle · finish each series",marathon:"Series marathon",franchise:"Smart franchise timeline"}[c.playback_mode||"ordered"];return `<article class="channel-card" draggable="true" data-channel-card="${c.id}" data-search="${escapeHtml(`${c.name} ${c.number}`.toLowerCase())}">${logo?`<img draggable="false" class="channel-logo-small" src="/user-assets/${encodeURIComponent(logo.filename)}" alt="">`:""}<span class="drag-handle" tabindex="0" data-channel-move aria-label="Move ${escapeHtml(c.name)}" title="Drag to move, or focus and use Alt + Up/Down">⋮⋮</span><span class="channel-number">CH ${escapeHtml(c.number)} · ${finished?"OFFLINE":"LIVE"}</span><h3>${escapeHtml(c.name)}</h3><p class="meta">${finished?"Lineup finished":live?`Now playing: ${escapeHtml(live.title)}`:`${c.items.length} titles in rotation`} · ${mode}</p><div class="actions"><button data-edit="${c.id}">Edit</button><button class="danger" data-delete="${c.id}">Delete</button><button class="primary" data-channel-action="refresh" data-id="${c.id}" title="Restart from the beginning of the saved preset and update the public TV guide">Restart channel</button></div></article>`}).join(""):`<div class="empty">No channels yet. Add a local folder or connect Plex in Media Sources, then create your first channel.</div>`}
function builderIsOpen(){return $("#channel-builder").classList.contains("active")}
function showView(view) {
  const building = view === "channel-builder";
  const navView = building || view === "channel-analytics" ? "channels" :
    ["updates", "tools", "developer", "studio-activity"].includes(view) ? "system" : view;
  if (!building && builderIsOpen()) {
    ++builderLibraryRequest;
    ++mediaLoadRequest;
  }
  if (view !== "watch") stopCreatorPreview();
  document.querySelectorAll(".view").forEach(element => element.classList.toggle("active", element.id === view));
  for (const button of document.querySelectorAll(".studio-sidebar button[data-view]")) {
    const current = button.dataset.view === navView;
    button.classList.toggle("active", current);
    if (current) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  document.body.classList.toggle("building-channel", building);
  $("#workspace-title").textContent = ({start:"Overview",watch:"Watch TV",channels:"Channels",library:"Library",assets:"Branding",
    exports:"Guide & playlist",setup:"Sources & sharing",system:"System",updates:"Updates",tools:"Community tools",
    "studio-activity":"Activity","channel-builder":"Channel builder","channel-analytics":"Channel analytics"})[view] || "Studio";
  window.scrollTo({top:0});
}
function selectSettingsPanel(panel) {
  for (const button of document.querySelectorAll("[data-settings-panel]")) {
    const selected = button.dataset.settingsPanel === panel;
    button.setAttribute("aria-pressed", String(selected));
    document.getElementById(button.getAttribute("aria-controls")).hidden = !selected;
  }
}
const studioActivityView = $("#studio-activity");
let readingStudioActivity = false;
async function refreshStudioActivity() {
  if (document.hidden || !studioActivityView.classList.contains("active") || readingStudioActivity) return;
  readingStudioActivity = true;
  const status = $("#studio-activity-status");
  try {
    const current = await api("/api/studio/activity");
    const percent = value => Number.isFinite(value) ? value.toFixed(2) + "%" : "Unavailable";
    const minutes = Math.floor(current.uptime_seconds / 60);
    const heartbeat = current.heartbeat.last_success;
    const sharing = {live:"Online", retrying:"Reconnecting", connecting:"Connecting", private:"Private"};
    const movies = current.movies || [];
    const metrics = [
      ["Studio CPU", percent(current.cpu_percent)],
      ["Studio RAM", percent(current.ram_percent)],
      ["Studio upload", (current.video_bps / 1_000_000).toFixed(2) + " Mbps"],
      ["Studio sharing", sharing[current.sharing] || "Standby"],
      ["Active live channels", current.live_channels],
      ["Live TV viewer sessions", current.viewer_sessions],
      ["Active movies", movies.length],
      ["Movie viewer sessions", movies.reduce((sum, movie) => sum + movie.viewers, 0)],
      ["Running encoders", current.encoder_count],
      ["Encoders starting", current.encoder_starting],
      ["Studio uptime", Math.floor(minutes / 60) + " h " + (minutes % 60) + " min"],
      ["Last directory heartbeat", heartbeat ? new Date(heartbeat * 1000).toLocaleTimeString() : "—"]
    ];
    $("#studio-activity-metrics").replaceChildren(...metrics.map(([label, value]) => {
      const tile = document.createElement("div");
      const name = document.createElement("dt");
      const number = document.createElement("dd");
      name.textContent = label;
      number.textContent = value;
      tile.append(name, number);
      return tile;
    }));
    renderBroadcasts(current.broadcasts, $("#studio-live-activity"));
    renderMovieActivity(movies);
    status.textContent = "Updated " + new Date().toLocaleTimeString();
  } catch {
    status.textContent = "Could not read the latest Studio activity. Retrying…";
  } finally {
    readingStudioActivity = false;
  }
}
new MutationObserver(refreshStudioActivity).observe(studioActivityView, {attributes:true, attributeFilter:["class"]});
document.addEventListener("visibilitychange", refreshStudioActivity);
setInterval(refreshStudioActivity, 3000);
for (const button of document.querySelectorAll("[data-settings-panel]")) {
  button.addEventListener("click", () => selectSettingsPanel(button.dataset.settingsPanel));
}
function renderStudioSummary(){
  const count=state.channels.length;
  $("#overview-channel-count").textContent=`${count} channel${count===1?"":"s"}`;
  $("#creator-overview-title").textContent=state.config.creator_profile?.name||"Your ChannelForge studio";
  const checks=[{name:"Plex connection",ok:state.config.token_saved,detail:state.config.plex_profile?.server_name||"Not connected"},{name:"Standalone encoder",ok:state.playback_engine?.available!==false,detail:state.playback_engine?.source||"FFmpeg HLS engine"},{name:"Hosted guide",ok:true,detail:`${state.channels.length} channels published`},{name:"Branding library",ok:state.assets.length>0,detail:`${state.assets.length} assets available`}].map(check=>`<article class="${check.ok?"ok":""}"><span class="check-icon">${check.ok?"✓":"!"}</span><div><b>${check.name}</b><small>${escapeHtml(check.detail)}</small></div></article>`).join("");if($("#system-checks").innerHTML!==checks)$("#system-checks").innerHTML=checks;const now=state.channels.map(channel=>{const live=state.now_playing?.[channel.id],logo=state.assets.find(asset=>asset.id===channel.logo_asset_id);return `<article>${logo?`<img draggable="false" class="channel-logo-small" src="/user-assets/${encodeURIComponent(logo.filename)}" alt="">`:""}<span class="channel-number">CH ${escapeHtml(channel.number)}</span><h3>${escapeHtml(channel.name)}</h3><p>${escapeHtml(live?.title||"Ready to play")}</p><div class="actions"><button data-watch="${channel.id}" data-view="watch">Watch now</button><button data-edit="${channel.id}">Edit lineup</button></div></article>`}).join("")||'<div class="empty">Create a channel to begin your live lineup.</div>';if($("#overview-now-playing").innerHTML!==now)$("#overview-now-playing").innerHTML=now;const artwork=state.channels.map(channel=>{const logo=state.assets.find(asset=>asset.id===channel.logo_asset_id);return `<article class="guide-artwork-card">${logo?`<img src="/user-assets/${encodeURIComponent(logo.filename)}" alt="">`:'<span class="poster-placeholder">CF</span>'}<b>CH ${escapeHtml(channel.number)} · ${escapeHtml(channel.name)}</b><small>${logo?"Published in XMLTV":"Uses text identity — assign a logo in Channels"}</small></article>`}).join("");if($("#guide-artwork-grid").innerHTML!==artwork)$("#guide-artwork-grid").innerHTML=artwork}
function libraryOptions(items) {
  return '<option value="">Choose a library</option>' + items.map(item =>
    `<option value="${escapeHtml(item.key)}">${escapeHtml(item.title)} (${escapeHtml(({local: "local folder", jellyfin: "Jellyfin"})[item.source] || item.type)})</option>`
  ).join("");
}
function requestLibraries(force = false) {
  if (libraryRequest) return libraryRequest;
  if (!force && libraryFetchedAt && Date.now() - libraryFetchedAt < 60000) return Promise.resolve(libraries);
  libraryRequest = api("/api/libraries").then(data => {
    libraries = data.libraries;
    libraryFetchedAt = Date.now();
    return libraries;
  }).finally(() => { libraryRequest = null; });
  return libraryRequest;
}
async function loadWorkspaceLibraries(force = false) {
  const request = ++workspaceLibraryRequest;
  const select = $("#workspace-library"), status = $("#workspace-library-status");
  const render = items => {
    if (request !== workspaceLibraryRequest) return;
    const selected = select.value;
    select.innerHTML = libraryOptions(items);
    if (items.some(item => item.key === selected)) select.value = selected;
  };
  let finished = false;
  status.textContent = "Finding local and shared libraries…";
  if (libraries.length) render(libraries);
  else api("/api/libraries?scope=connected").then(data => {
    if (!finished && data.libraries.length) render(data.libraries);
  }).catch(() => {});
  try {
    const items = await requestLibraries(force);
    finished = true;
    if (request !== workspaceLibraryRequest) return;
    render(items);
    status.textContent = items.length ? "" : "Add a media source to browse your library.";
  } catch (error) {
    finished = true;
    if (request === workspaceLibraryRequest) status.textContent = error.message;
  }
}
function renderWorkspaceMedia(){
  const query=$("#workspace-library-search").value.trim().toLowerCase();
  const visible=workspaceMedia.filter(item=>`${item.title} ${item.year}`.toLowerCase().includes(query));
  const grid=$("#workspace-library-grid"),section=$("#workspace-library").value;
  $("#workspace-library-count").textContent=`${visible.length} playable titles`;
  grid.innerHTML=visible.length?visible.slice(0,workspaceDisplayLimit).map(item=>
    `<article class="studio-media-card">${item.thumb?`<img src="${mediaThumb(item,section)}" alt="" loading="lazy" decoding="async">`:'<span class="poster-placeholder">CF</span>'}<div><b>${escapeHtml(item.title)}</b><small>${escapeHtml(item.type)}${item.year?` · ${escapeHtml(item.year)}`:""}</small></div></article>`
  ).join(""):'<div class="empty">No matching titles.</div>';
  if(visible.length>workspaceDisplayLimit){
    const more=document.createElement("button");
    more.textContent=`Show ${Math.min(workspaceBatchSize,visible.length-workspaceDisplayLimit)} more titles`;
    more.className="workspace-more-media";
    more.onclick=()=>{
      const previous=workspaceDisplayLimit;
      workspaceDisplayLimit+=workspaceBatchSize;
      renderWorkspaceMedia();
      grid.children[previous]?.scrollIntoView({block:"nearest"});
    };
    grid.append(more);
  }
}
function updateMediaSelection() {
  const choices = [...selectedLineup.values()];
  const videos = choices.reduce((total, choice) => total + choice.items.length, 0);
  $("#selection-count").textContent = `${choices.length.toLocaleString()} selected`;
  $("#selection-count").title = `${videos.toLocaleString()} playable videos`;
  if (builderStep === 2) refreshLineup(choices);
  const selected = selectedMediaKeys();
  document.querySelectorAll("#media-list input").forEach(input => {
    const choice=mediaChoices[Number(input.value)];
    input.checked = Boolean(choice && choice.items.every(item=>selected.has(mediaIdentity(item))));
  });
}
function renderLineup(choices, keepLimit = false) {
  if (!keepLimit) lineupDisplayLimit = 200;
  displayedLineup = choices;
  const list = $("#selected-media-list");
  const position = list.scrollTop;
  const query = mediaSearchText($("#lineup-search").value).trim();
  const matches = choices.map((choice, index) => ({choice, index})).filter(({choice}) =>
    mediaSearchText([choice.title, choice.episodeLabel, choice.year].filter(Boolean).join(" ")).includes(query));
  list.innerHTML = matches.slice(0, lineupDisplayLimit).map(({choice, index}) => {
    const title = escapeHtml(choice.title);
    const format = choice.type === "show"
      ? [`${choice.items.length} ${choice.items.length === 1 ? "episode" : "episodes"}`, choice.episodeLabel].filter(Boolean).join(" · ")
      : choice.episodeLabel || choice.type;
    const artwork = choice.thumb ? `<img src="${mediaThumb(choice, choice.section)}" alt="" draggable="false" loading="lazy" decoding="async">` : "";
    return `<article class="lineup-card" data-lineup-index="${index}" draggable="true">
      <div class="lineup-art"><i class="film-icon" aria-hidden="true"></i>${artwork}<span class="lineup-position" aria-hidden="true">${index + 1}</span></div>
      <div class="lineup-title"><b>${title}</b><small>${escapeHtml([format, choice.year].filter(Boolean).join(" · "))}</small></div>
      <div class="lineup-actions">
        <label>Position<input type="number" data-lineup-position min="1" max="${choices.length}" value="${index + 1}" aria-label="Position for ${title}"></label>
        <button type="button" data-lineup-move="-1" aria-label="Move ${title} earlier" ${index === 0 ? "disabled" : ""}>↑</button>
        <button type="button" data-lineup-move="1" aria-label="Move ${title} later" ${index === choices.length - 1 ? "disabled" : ""}>↓</button>
        <button type="button" data-remove-media aria-label="Remove ${title}">×</button>
      </div>
    </article>`;
  }).join("");
  const shown = Math.min(lineupDisplayLimit, matches.length);
  $("#lineup-count").textContent = `${matches.length.toLocaleString()} playback cards${shown < matches.length ? ` · showing ${shown.toLocaleString()}` : ""}`;
  const more = $("#lineup-more");
  more.hidden = shown >= matches.length;
  more.textContent = `Show next ${Math.min(200, matches.length - shown).toLocaleString()}`;
  const empty = $("#lineup-empty");
  empty.hidden = matches.length > 0;
  empty.textContent = choices.length ? "No titles in your lineup match that search." : "Go back to choose movies or shows for this channel.";
  $("#clear-media").disabled = choices.length === 0;
  $("#preview-lineup").disabled = choices.length === 0;
  list.scrollTop = position;
}
function fetchLineupPlan(items, overrides = {}) {
  return api("/api/channels/lineup-preview", {method:"POST", body:JSON.stringify({
    items, playback_mode:$("#playback-mode").value, lineup_seed:lineupSeed, franchise_order:$("#franchise-order").value, channel_id:$("#channel-id").value,
    restore_preset:restorePresetOnSave, lineup_reordered:lineupReordered, ...overrides,
  })});
}
async function refreshLineup(choices = [...selectedLineup.values()]) {
  const request = ++lineupOrderRequest;
  const list = $("#selected-media-list");
  const next = $("#builder-next");
  const status = $("#lineup-edit-status");
  const automatic = ["franchise", "franchise_rotation", "mixed_rotation", "shuffle_in_order", "shuffle"].includes($("#playback-mode").value) && choices.length > 0;
  const groupsReady = $("#playback-mode").value !== "franchise_rotation" || choices.every(choice => choice.items.every(item => String(item.franchise_group || "").trim()));
  const more = $("#lineup-more");
  if (more) more.disabled = automatic;
  const warnings = $("#lineup-warnings");
  if (warnings) { warnings.textContent = ""; warnings.hidden = true; }
  list.inert = next.disabled = automatic;
  if (!automatic) {
    status.textContent = "";
    renderLineup(choices);
    return;
  }
  status.textContent = "Updating playback order…";
  const indexed = choices.flatMap(choice => choice.items.map(item => ({choice, item})));
  let ready = false;
  try {
    const preview = await fetchLineupPlan(indexed.map(entry => entry.item));
    if (request !== lineupOrderRequest || builderStep !== 2 || !builderIsOpen()) return;
    if (warnings) { warnings.textContent = (preview.warnings || []).join(" "); warnings.hidden = !warnings.textContent; }
    const segments = [];
    for (const slot of preview.items) {
      const {choice, item} = indexed[slot.position];
      const last = segments.at(-1);
      if (last?.choice === choice) last.items.push(item);
      else segments.push({choice, items:[item]});
    }
    const episodeLabel = item => `S${String(item.season ?? 0).padStart(2, "0")}E${String(item.episode ?? 0).padStart(2, "0")}`;
    renderLineup(segments.map(({choice, items}, index) => ({
      ...choice, items, key: JSON.stringify([choice.key, index]),
      episodeLabel: choice.type === "show" && items.length < choice.items.length
        ? [episodeLabel(items[0]), ...(items.length > 1 ? [episodeLabel(items.at(-1))] : [])].join("–")
        : choice.episodeLabel,
    })));
    status.textContent = groupsReady ? "Playback order updated. The saved guide uses this same order." : "Review franchise groups before continuing. The preview uses suggested groups.";
    ready = true;
  } catch (error) {
    if (request !== lineupOrderRequest || builderStep !== 2 || !builderIsOpen()) return;
    renderLineup(choices);
    status.textContent = "Playback order could not be loaded. Choose the preset again to retry, or arrange the cards manually.";
  } finally {
    if (request === lineupOrderRequest && builderStep === 2 && builderIsOpen()) {
      list.inert = false;
      next.disabled = !ready || !groupsReady;
      if (more) more.disabled = false;
    }
  }
}
function filterLineup() {
  $("#selected-media-list").scrollTop = 0;
  renderLineup(displayedLineup);
}
async function diagnosePlayback(channelId) {
  const generation = previewGeneration;
  for (let attempt = 0; attempt < 12; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 1000));
    if (generation !== previewGeneration || activeChannel !== channelId || $("#tv-player").readyState >= 3) return;
    try {
      const status = await api(`/api/playback/status?channel=${encodeURIComponent(channelId)}`);
      if (generation !== previewGeneration) return;
      if (status.error) {
        $("#playback-status").className = "danger";
        $("#playback-status").textContent = status.error;
        return;
      }
    } catch { return; }
  }
}
function setBuilderStep(step) {
  builderStep = step;
  ++lineupOrderRequest;
  $("#builder-next").disabled = false;
  document.querySelectorAll("[data-builder-step]").forEach(section => section.classList.toggle("active", Number(section.dataset.builderStep) === step));
  const editing = Boolean($("#channel-id").value);
  $("#dialog-title").textContent = [editing ? "Edit channel setup" : "Set up your channel", "Choose titles", "Arrange lineup", "Channel branding", "Review channel"][step];
  $("#builder-description").textContent = ["Name your channel, choose a free number, set its rating and broadcast quality.", "Build a channel from your Plex, Jellyfin, or local libraries.", "Drag a card, use the arrows, or enter a position to move it.", "Choose how your channel looks in the guide and player.", "Confirm your lineup and sharing settings."][step];
  $("#selection-count").hidden = step !== 1;
  $("#builder-back").hidden = step === 0;
  $("#builder-next").hidden = step === 4;
  $("#builder-next").textContent = step === 1 ? "Arrange lineup" : "Continue";
  $("#builder-save").hidden = step !== 4;
  if (step === 2) {
    renderLineup([...selectedLineup.values()]);
    refreshLineup();
  }
  if (step === 4) {
    const choices = [...selectedLineup.values()];
    const videos = choices.reduce((count, choice) => count + choice.items.length, 0);
    $("#builder-summary").innerHTML = `<b>${$("#channel-number").value ? "CH " + escapeHtml($("#channel-number").value) : "Automatic channel number"} · ${escapeHtml($("#channel-name").value)}</b><p>${choices.length} selected · ${videos} playable videos</p><small>${escapeHtml($("#channel-rating").value || "Unrated")} · ${escapeHtml($("#playback-mode").selectedOptions[0]?.textContent || "")}</small>`;
  }
  if (step === 0) showRatingImpact();
  $("#dialog-title").focus({preventScroll:true});
  window.scrollTo({top:0});
}
function renderAssets(){const box=$("#asset-list"), artwork=state.assets.filter(a=>!a.retired&&a.kind!=="ambience");box.innerHTML=artwork.length?artwork.map(a=>`<article class="asset-card"><img loading="lazy" decoding="async" class="asset-preview" src="/user-assets/${encodeURIComponent(a.filename)}" alt="${escapeHtml(a.name)}"><div class="asset-body"><h4>${escapeHtml(a.name)}</h4><span class="meta">${escapeHtml(a.kind.replaceAll("-"," "))}${a.built_in?" · starter pack":""}</span><div class="actions"><a class="button" href="/user-assets/${encodeURIComponent(a.filename)}" download>Download</a>${a.built_in?"":`<button class="danger" data-delete-asset="${a.id}">Delete</button>`}</div></div></article>`).join(""):`<div class="empty">No artwork yet. Generate a design or upload your own.</div>`;renderBrandingWorkspace()}

function ambienceOptions(selected) {
  const silent = '<option value="silent">Silent</option>';
  const clips = state.assets.filter(asset => asset.kind === "ambience" && asset.id !== "builtin-ambience-silent");
  return silent + clips.map(asset => `<option value="${escapeHtml(asset.id)}"${asset.id === selected || asset.id === `builtin-ambience-${selected}` ? " selected" : ""}>${escapeHtml(asset.name)}</option>`).join("");
}
function readBranding(form) {
  return {enabled:form.querySelector('[name="up-next-enabled"]').checked,
    style:form.querySelector('[name="up-next-style"]').value,
    seconds:Number(form.querySelector('[name="up-next-duration"]').value),
    ambience:form.querySelector('[name="up-next-ambience"]').value};
}
function brandingStyleOptions(selected) {
  const styles = state.branding_styles || [{id:"studio",label:"Clean Studio"},{id:"rewind",label:"Rewind"},{id:"midnight",label:"Midnight"}];
  return styles.map(({id,label}) => `<option value="${escapeHtml(id)}"${id===selected?" selected":""}>${escapeHtml(label)}</option>`).join("");
}
function refreshAmbiencePreview(form) {
  const audio=form.querySelector("audio"), selected=form.querySelector('[name="up-next-ambience"]').value;
  const clip=state.assets.find(asset=>asset.id===selected&&asset.kind==="ambience");
  const source=clip?`/user-assets/${encodeURIComponent(clip.filename)}`:"";
  if (audio.getAttribute("src")!==source) {
    audio.pause();
    if (source) audio.src=source;
    else {audio.removeAttribute("src");audio.load()}
  }
  audio.hidden=!clip;
}
function brandingPreviewUrl(channel, style) {
  const revision = state.channels.find(item => item.id === channel)?.updated_at || "";
  return "/api/branding/preview?" + new URLSearchParams({channel:channel || "", style, revision});
}
function renderBrandingWorkspace() {
  const grid=$("#channel-branding-grid");
  if (!state.channels.length) {
    grid.innerHTML='<p class="empty">Create a channel to preview and configure its Up Next card.</p>';
    return;
  }
  grid.innerHTML=state.channels.map(channel=>{
    const branding=channel.branding||{};
    const currentStyle=branding.style || "studio";
    const image=brandingPreviewUrl(channel.id,currentStyle);
    return `<article class="brand-card" data-brand-channel="${escapeHtml(channel.id)}">
      <img src="${escapeHtml(image)}" loading="lazy" alt="Up Next preview for ${escapeHtml(channel.name)}">
      <div class="brand-card-body"><span class="channel-number">CH ${escapeHtml(channel.number)}</span><h3>${escapeHtml(channel.name)}</h3>
      <details><summary>Settings &amp; audio <small>${branding.enabled ? branding.seconds + "s post-roll" : "Post-roll off"}</small></summary>
      <form class="brand-card-controls" data-branding-form><label class="wide"><input type="checkbox" name="up-next-enabled"${branding.enabled?" checked":""}> Air after each programme</label>
      <label>Card style<select name="up-next-style">${brandingStyleOptions(currentStyle)}</select></label>
      <label>Duration in seconds<input type="number" min="5" max="25" name="up-next-duration" value="${branding.seconds||18}" required></label>
      <label>Ambience<select name="up-next-ambience">${ambienceOptions(branding.ambience)}</select></label>
      <button type="button" data-branding-package>Use matching ambience</button>
      <button type="button" data-preview-branding>Full preview</button><audio controls hidden preload="none" aria-label="Preview ambience"></audio>
      <button type="submit" class="primary wide">Save branding</button></form></details></div></article>`;
  }).join("");
  for (const form of grid.querySelectorAll("[data-branding-form]")) refreshAmbiencePreview(form);
}
$("#channel-branding-grid").addEventListener("submit", async event => {
  const form=event.target.closest("[data-branding-form]");
  if (!form) return;
  event.preventDefault();
  const card=form.closest("[data-brand-channel]"), button=form.querySelector('[type="submit"]');
  button.disabled=true;
  try {
    const payload=readBranding(form);
    const result=await api(`/api/channels/${encodeURIComponent(card.dataset.brandChannel)}/branding`,{method:"PUT",body:JSON.stringify(payload)});
    state.channels=state.channels.map(channel=>channel.id===result.channel.id?result.channel:channel);
    card.querySelector("summary small").textContent=payload.enabled?`${payload.seconds}s post-roll`:"Post-roll off";
    card.querySelector("img").src=brandingPreviewUrl(result.channel.id,payload.style);
    toast("Channel branding saved.");
  } catch (error) {toast(error.message,true)}
  finally {button.disabled=false}
});
document.addEventListener("change", event=>{
  const controls=event.target.closest(".brand-card-controls");
  if (!controls) return;
  if (event.target.name==="up-next-ambience") refreshAmbiencePreview(controls);
  const card=controls.closest("[data-brand-channel]");
  if (card&&event.target.name==="up-next-style") card.querySelector("img").src=brandingPreviewUrl(card.dataset.brandChannel,event.target.value);
});
document.addEventListener("click", event=>{
  const packageButton=event.target.closest("[data-branding-package]");
  if (packageButton) {
    const controls=packageButton.closest(".brand-card-controls");
    const selection=state.branding_styles?.find(style=>style.id===readBranding(controls).style);
    if (selection) {
      controls.querySelector('[name="up-next-ambience"]').value=`builtin-ambience-${selection.ambience}`;
      refreshAmbiencePreview(controls);
    }
    return;
  }
  const button=event.target.closest("[data-preview-branding]");
  if (!button) return;
  const controls=button.closest(".brand-card-controls");
  const channel=button.closest("[data-brand-channel]")?.dataset.brandChannel || $("#channel-id").value;
  window.open(brandingPreviewUrl(channel,readBranding(controls).style),"_blank","noopener");
});
function renderTools(){const box=$("#tool-list");box.innerHTML=state.tools.length?state.tools.map(t=>`<article><h3>${escapeHtml(t.name)}</h3><p>${escapeHtml(t.description)}</p><button data-tool="${t.id}" ${t.disabled?"disabled":""}>Run tool</button></article>`).join(""):`<div class="empty">No tools installed. See PLUGIN_DEVELOPMENT.md to create one.</div>`}
function renderPlexProfile(){const profile=state.config.plex_profile||{},box=$("#plex-profile");box.innerHTML=state.config.token_saved?`<span class="plex-dot"></span><div><b>${escapeHtml(profile.server_name||"Plex connected")}</b><small>${profile.username?`Signed in as ${escapeHtml(profile.username)} · `:""}${profile.version?`Server ${escapeHtml(profile.version)}`:"Connection verified"}</small></div>`:`<span class="plex-dot offline"></span><div><b>Plex not connected</b><small>Sign in to index movies and build channels.</small></div>`}
function renderLocalLibraries(){const box=$("#local-library-list"),values=state.config.local_libraries||[];box.innerHTML=values.length?values.map(item=>`<article class="local-library-row"><div><b>${escapeHtml(item.name)}</b><small>${escapeHtml(item.path)}</small></div><button type="button" class="danger" data-delete-local="${item.id}">Remove</button></article>`).join(""):'<p class="muted">No local folders added yet.</p>';const selected=$("#upload-library").value;$("#upload-library").innerHTML='<option value="">Choose a local library</option>'+values.map(item=>`<option value="local:${item.id}">${escapeHtml(item.name)}</option>`).join("");$("#upload-library").value=selected;renderCreatorPublish()}
function renderCreatorPublish(){
  const profile=state.config.creator_profile||{};
  const set=(selector,value)=>{if(document.activeElement!==$(selector))$(selector).value=value||""};
  set("#creator-name",profile.name);
  set("#creator-slug",profile.slug);
  set("#creator-description",profile.description);
  set("#creator-logo-url",profile.logo_asset_id?"":profile.logo_url);
  const logoSelect=$("#creator-logo-asset"),selected=logoSelect.value||profile.logo_asset_id||"";
  logoSelect.innerHTML='<option value="">No studio asset</option>'+state.assets.filter(asset=>asset.kind==="logo").map(asset=>`<option value="${asset.id}">${escapeHtml(asset.name)}</option>`).join("");
  logoSelect.value=selected;
  set("#directory-url",state.config.directory_url);
  set("#creator-pairing-url",state.config.public_tunnel||state.config.legacy_relay?"":state.config.public_url);
  renderSharingStatus(state.config);
}
function renderSharingStatus(config){
  const privateStudio=config.auto_publish_channels===false&&!config.creator_published;
  $("#unpublish-creator").hidden=privateStudio;
  $("#resume-publishing").hidden=!privateStudio;
  const sharing=privateStudio?"private":config.sharing_status;
  $("#retry-publishing").hidden=sharing!=="retrying";
  const status=$("#creator-publish-status");
  let host="";
  try { host=new URL(config.public_url).hostname; } catch {}
  const route=config.community_relay_active?"ChannelForge VPS relay":host.endsWith(".ts.net")?"Tailscale Funnel":config.legacy_relay?"localhost.run fallback":"Public HTTPS";
  status.className="connection-result"+(sharing==="live"?" success":"");
  status.textContent=({
    live:`Your studio is listed in ChannelForge TV via ${route}. Keep Creator running while sharing.`,
    connecting:"Connecting your studio to ChannelForge TV…",
    retrying:[config.sharing_error || "The connection dropped.", "Studio will retry automatically."].join(" "),
    private:"Your studio is offline.",
  })[sharing]||"Channels and scanned Plex movies appear in ChannelForge TV automatically.";
  const overview=$("#overview-sharing");
  overview.dataset.sharing=sharing||"idle";
  overview.textContent=({live:"On air worldwide",connecting:"Connecting",retrying:"Reconnecting",private:"Private"})[sharing]||"Ready to publish";
  if(config.creator_profile?.name)$("#creator-overview-title").textContent=config.creator_profile.name;
  const scan=config.movie_scan;
  $("#movie-scan-status").textContent=scan?.state==="scanning"?"Scanning Plex movies…":scan?.state==="ready"
    ? `${scan.movies} movies indexed for Rewind Cinema.` : scan?.state==="retry"
    ? "The scan could not finish. Check Plex, then use Scan libraries to try again."
    : "Creator scans Plex movies on startup.";
  $("#overview-movies").textContent=$("#movie-scan-status").textContent;
}
async function startPlexSignin(event){
  const fromSetup=event?.currentTarget?.id==="setup-plex-signin";
  const button=$(fromSetup?"#setup-plex-signin":"#plex-signin"),status=$(fromSetup?"#setup-plex-signin-status":"#plex-signin-status");
  button.disabled=true;status.textContent="Creating a secure Plex sign-in…";
  try{
    const signin=await api("/api/plex/signin/start",{method:"POST",body:"{}"});
    status.textContent="Plex opened in your default browser. Finish signing in there; ChannelForge will connect automatically.";
    clearInterval(plexSigninTimer);const started=Date.now();
    plexSigninTimer=setInterval(async()=>{
      try{
        const result=await api(`/api/plex/signin/status?pin_id=${encodeURIComponent(signin.pin_id)}`);
        if(result.complete){clearInterval(plexSigninTimer);plexSigninTimer=0;await refresh();status.textContent="Plex connected. Movie scanning is automatic.";button.disabled=false;libraryFetchedAt=0;if($("#library").classList.contains("active"))loadWorkspaceLibraries(true);toast("Plex connected.");return}
        if(Date.now()-started>(signin.expires_in||900)*1000){clearInterval(plexSigninTimer);plexSigninTimer=0;button.disabled=false;status.textContent="The Plex sign-in expired. Select Sign in with Plex to try again."}
      }catch(error){clearInterval(plexSigninTimer);plexSigninTimer=0;button.disabled=false;status.textContent=error.message;toast(error.message,true)}
    },1200);
  }catch(error){button.disabled=false;status.textContent=error.message;toast(error.message,true)}
}
async function checkForUpdate(notifyOnLaunch=false){const status=$("#update-status"),button=$("#install-update");status.textContent="Checking for updates…";button.hidden=true;try{updateRelease=await api("/api/update");$("#installed-version").textContent=`v${updateRelease.current_version}`;const notes=$("#update-notes");notes.textContent=updateRelease.notes||"Playback and reliability improvements.";notes.hidden=false;if(updateRelease.update_available){status.textContent=`Version v${updateRelease.latest_version} is available.`;button.textContent="Download and install";button.hidden=false;if(notifyOnLaunch&&!builderIsOpen()){showView("updates");if(confirm(`ChannelForge v${updateRelease.latest_version} is available. Download, verify, and install it now?`))installUpdate(true)}}else{status.textContent="You have the latest version."}}catch(error){status.textContent=error.message;toast(error.message,true)}}
function formatBytes(bytes){if(!bytes)return "0 B";const units=["B","KB","MB","GB"],power=Math.min(Math.floor(Math.log(bytes)/Math.log(1024)),units.length-1);return `${(bytes/1024**power).toFixed(power?1:0)} ${units[power]}`}
async function installUpdate(skipConfirmation=false){if(!updateRelease?.update_available)return;if(!skipConfirmation&&!confirm(`Download, verify, and install ChannelForge v${updateRelease.latest_version} in place?`))return;const button=$("#install-update"),wrap=$("#update-progress-wrap"),bar=$("#update-progress");button.disabled=true;button.textContent="Update in progress…";wrap.hidden=false;bar.value=0;try{const started=await api("/api/update/start",{method:"POST",body:JSON.stringify({launch:true})});while(true){const job=await api(`/api/update/progress?id=${encodeURIComponent(started.job_id)}`),labels={starting:"Preparing update…",checking:"Checking release…",checksum:"Downloading checksum…",downloading:"Downloading update…",verifying:"Verifying SHA-256…",installing:"Installing verified update…",complete:"Update verified",error:"Update failed"};$("#update-stage").textContent=labels[job.stage]||job.stage;$("#update-percent").textContent=`${Math.round(job.percent||0)}%`;bar.value=job.percent||0;$("#update-bytes").textContent=job.total?`${formatBytes(job.downloaded)} of ${formatBytes(job.total)}`:job.stage==="verifying"?"Checking downloaded file integrity…":"Contacting GitHub…";if(job.status==="error")throw new Error(job.error||"Update failed.");if(job.status==="complete"){const result=job.result,applied=result.can_launch;button.textContent=applied?"Restarting to update…":"Downloaded — install required";$("#update-status").textContent=applied?"Download verified. ChannelForge will restart and replace the existing application automatically; the setup wizard will not reopen.":"Download verified, but the running version has not changed yet. Complete the installation below.";if(!applied){if(result.install_error)$("#update-status").textContent="Automatic installation could not finish. Use the verified command below.";$("#install-command").textContent=result.command;$("#install-instructions").hidden=false}toast(`Update v${result.version} downloaded and verified.`);break}await new Promise(resolve=>setTimeout(resolve,400))}}catch(error){button.disabled=false;button.textContent="Download and install";$("#update-stage").textContent="Update failed";$("#update-bytes").textContent=error.message;toast(error.message,true)}}
function renderWatchChannels(){const box=$("#watch-channels"),onAir=state.channels.filter(channel=>!(Date.parse(channel.air_until)<=Date.now()));box.innerHTML=onAir.length?onAir.map(channel=>{const logo=state.assets.find(asset=>asset.id===channel.logo_asset_id),live=state.now_playing?.[channel.id];return `<div class="watch-channel-row"><button class="watch-channel ${activeChannel===channel.id?"active":""}" data-watch="${channel.id}">${logo?`<img src="/user-assets/${encodeURIComponent(logo.filename)}" alt="">`:`<span class="mark">${escapeHtml(channel.number)}</span>`}<span><b>${escapeHtml(channel.name)}</b><small>${escapeHtml(live?.title||"Ready to watch")}</small></span></button><button data-edit="${channel.id}" title="Edit ${escapeHtml(channel.name)}" aria-label="Edit ${escapeHtml(channel.name)}">Edit</button><button class="watch-delete danger" data-delete="${channel.id}" title="Delete ${escapeHtml(channel.name)}" aria-label="Delete ${escapeHtml(channel.name)}">Delete</button></div>`}).join(""):'<div class="empty">No channels on air. Open Channels to create or air a lineup.</div>'}
function applyChannelOverlays(channel){const background=state.assets.find(asset=>asset.id===channel.background_asset_id),bug=state.assets.find(asset=>asset.id===channel.corner_bug_asset_id),bg=$("#channel-bg"),corner=$("#channel-bug");bg.src=background?`/user-assets/${encodeURIComponent(background.filename)}`:"";corner.src=bug?`/user-assets/${encodeURIComponent(bug.filename)}`:"";corner.classList.toggle("active",Boolean(bug))}
async function loadGuide(){try{const guide=await api(`/api/guide?offset=${guideOffsetHours}`),now=Date.now(),start=Date.parse(guide.generated_at),end=start+6*3600000;$("#guide-range").textContent=`${new Date(start).toLocaleString([], {weekday:"short",hour:"numeric",minute:"2-digit"})} – ${new Date(end).toLocaleString([], {weekday:"short",hour:"numeric",minute:"2-digit"})}`;$("#guide-grid").innerHTML=guide.channels.length?guide.channels.map(channel=>`<div class="guide-row"><button class="guide-station" data-watch="${channel.channel_id}"><b>CH ${escapeHtml(channel.number)}</b><br>${escapeHtml(channel.name)}</button><div class="guide-programs">${channel.programs.map(program=>{const programStart=Date.parse(program.start),stop=Date.parse(program.stop),live=programStart<=now&&now<stop;return `<article class="guide-program ${live?"live":""}" data-watch="${channel.channel_id}" title="${escapeHtml(program.title)}"><time>${new Date(programStart).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}</time><b>${escapeHtml(program.title)}</b><small>${escapeHtml(program.type)}${program.year?` · ${escapeHtml(program.year)}`:""}</small></article>`}).join("")}</div></div>`).join(""):'<div class="empty">No channels yet. Use Get Started to create one.</div>'}catch(error){toast(error.message,true)}}
async function showPlaybackError(channelId,fallback="Playback could not start."){if(!channelId)return;const generation=previewGeneration;let message=fallback;try{const status=await api(`/api/playback/status?channel=${encodeURIComponent(channelId||"")}`);if(status.error)message=status.error}catch(_error){}if(generation!==previewGeneration)return;const box=$("#playback-status");box.className="danger";box.textContent=message;toast(message,true)}
let previewGeneration = 0;
let previewLease = "";
function releaseCreatorPreview() {
  if (!activeChannel || !previewLease) return;
  window.ChannelForgeLiveDeparture?.(`/live/${encodeURIComponent(activeChannel)}.m3u8`,previewLease);
  previewLease = "";
}
function stopCreatorPreview() {
  releaseCreatorPreview();
  ++previewGeneration;
  clearTimeout(retuneTimer);
  retuneTimer = 0;
  activeChannel = "";
  const video = $("#tv-player");
  const attached = Boolean(hlsPlayer || video.currentSrc || video.srcObject || video.hasAttribute("src"));
  if (hlsPlayer) {
    hlsPlayer.destroy();
    hlsPlayer = null;
  }
  if (attached || !video.paused) {
    video.pause();
    video.srcObject = null;
    video.removeAttribute("src");
    video.load();
  }
  video.style.display = "none";
  $("#player-placeholder").hidden = false;
  $("#playing-channel").textContent = "ChannelForge Live";
  $("#playing-title").textContent = "Select a channel from the guide";
  $("#playing-progress").style.width = "0";
  $("#playing-time").textContent = "";
  $("#playback-status").textContent = "";
}
window.addEventListener("pagehide", stopCreatorPreview);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) stopCreatorPreview();
});
function watchChannel(channelId){const channel=state.channels.find(item=>item.id===channelId);if(!channel||document.hidden)return;const generation=++previewGeneration;if(activeChannel!==channelId)releaseCreatorPreview();if(!previewLease)previewLease=crypto.randomUUID().replaceAll("-", "");activeChannel=channelId;$("#playback-status").textContent="";clearTimeout(retuneTimer);renderWatchChannels();applyChannelOverlays(channel);const live=state.now_playing?.[channel.id];$("#playing-channel").textContent=`CH ${channel.number} · ${channel.name}`;$("#playing-title").textContent=live?.title||"Live stream";if(live){const start=Date.parse(live.start),stop=Date.parse(live.stop),percent=Math.max(0,Math.min(100,(Date.now()-start)/(stop-start)*100));$("#playing-progress").style.width=`${percent}%`;$("#playing-time").textContent=`${new Date(start).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})} – ${new Date(stop).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}`;retuneTimer=setTimeout(async()=>{await refresh();if(generation===previewGeneration&&!document.hidden)watchChannel(channelId)},Math.max(1000,stop-Date.now()+500))}const video=$("#tv-player"),url=`/live/${encodeURIComponent(channelId)}.m3u8?viewer=${previewLease}`;$("#player-placeholder").hidden=true;video.style.display="block";video.pause();video.removeAttribute("src");video.load();if(hlsPlayer){hlsPlayer.destroy();hlsPlayer=null}if(window.Hls&&Hls.isSupported()){hlsPlayer=new Hls({enableWorker:true,startPosition:-1,liveSyncDurationCount:3});hlsPlayer.loadSource(url);hlsPlayer.attachMedia(video);hlsPlayer.on(Hls.Events.MANIFEST_PARSED,()=>{if(generation===previewGeneration&&!document.hidden)video.play().catch(()=>{})});hlsPlayer.on(Hls.Events.ERROR,(_event,data)=>{if(generation!==previewGeneration||!data.fatal)return;if(data.type===Hls.ErrorTypes.MEDIA_ERROR){hlsPlayer.recoverMediaError();return}showPlaybackError(channelId,`Playback error: ${data.details}`)})}else if(video.canPlayType("application/vnd.apple.mpegurl")){video.src=url;video.play().catch(()=>{})}else{showPlaybackError(channelId,"This browser cannot play HLS video.")}}
function mediaSourceLabels(config) {
  const labels = [];
  const jellyfinCount = config.jellyfin_connections?.length || 0;
  const folders = config.local_libraries?.length || 0;
  if (config.token_saved) labels.push("Plex");
  if (jellyfinCount) labels.push(jellyfinCount === 1 ? "Jellyfin" : `${jellyfinCount} Jellyfin servers`);
  if (folders) labels.push(`${folders} local folder${folders === 1 ? "" : "s"}`);
  return labels;
}
function renderJellyfinConnections() {
  const connections = state.config.jellyfin_connections || [];
  $("#jellyfin-connections").innerHTML = connections.map(connection =>
    `<article class="local-library-row"><div><b>${escapeHtml(connection.name)}</b><small>${escapeHtml(connection.username)} · ${escapeHtml(connection.url)}</small></div><button type="button" class="danger" data-delete-jellyfin="${escapeHtml(connection.id)}">Disconnect</button></article>`
  ).join("") || '<p class="muted">No Jellyfin servers connected yet.</p>';
}
async function refresh() {
  state = await api("/api/status");
  const noticeBox=$("#directory-notices"), messages=state.config.directory_notices||{};
  if(noticeBox){
    const expiry=n=>n?` Until ${new Date(n*1000).toLocaleString()}.`:"";
    const content=[...(messages.restrictions||[]).map(r=>`<article class="panel"><h3>${r.channel?`Channel restriction · ${escapeHtml(state.channels.find(c=>c.id===r.channel)?.name||r.channel)}`:'Studio restriction'}</h3><p>${escapeHtml(r.reason)}${escapeHtml(expiry(r.expires))}</p><p>For review or setup help, contact <a href="https://discord.gg/Kug9rZQP2D" target="_blank" rel="noopener">ChannelForge support</a>. Your local lineup is preserved.</p></article>`),
      ...(messages.notices||[]).map(n=>`<article class="panel"><h3>${escapeHtml(n.title)}</h3><p style="white-space:pre-wrap;overflow-wrap:anywhere">${escapeHtml(n.message)}</p></article>`)].join('');
    noticeBox.hidden=!content;if(noticeBox.innerHTML!==content)noticeBox.innerHTML=content;
  }
  $("#version").textContent = `v${state.version}`;
  $("#plex-url").value = state.config.plex_url;
  $("#bind-host").value = state.config.bind_host;
  $("#public-url").value = state.config.public_url;
  $("#public-url").readOnly = Boolean(state.config.managed_relay);
  $("#token-status").textContent = state.config.token_saved ? "Connected and ready." : "Plex is optional and not connected.";
  const sources = mediaSourceLabels(state.config);
  const sourceSummary = sources.join(" + ");
  $("#step-connect-status").textContent = sourceSummary || "Add a local folder or connect Plex or Jellyfin.";
  $("#topbar-status").textContent = $("#sidebar-source-status").textContent = sourceSummary || "No media source";
  $("#backup-count").textContent = `${state.backup_count || 0} backups available`;
  $("#data-dir").textContent = `Application data: ${state.data_dir}`;
  const base = state.server_base || location.origin;
  $("#xmltv-url").value = `${base}/exports/guide.xml`;
  $("#m3u-url").value = `${base}/exports/channels.m3u`;
  renderChannels(); renderWatchChannels(); renderAssets(); renderTools(); renderPlexProfile();
  renderLocalLibraries(); renderJellyfinConnections(); renderStudioSummary();
  renderBroadcasts(state.broadcasts);
  if ($("#watch.active")) loadGuide();
  if (sources.length && $("#plex-onboarding").open) $("#plex-onboarding").close();
}
function renderBroadcasts(broadcasts, activityPanel = null) {
  const container = activityPanel || $("#studio-broadcast-list");
  if(!container||!state.channels)return;
  const statusLabels={idle:"Idle",starting:"Starting",live:"Live",cooldown:"Cooling down"};
  const fragment=document.createDocumentFragment();
  for (const channel of state.channels) {
    const current=broadcasts?.[channel.id]||{};
    const row=document.createElement("div");
    row.className="broadcast-monitor-row";
    row.dataset.status=current.state||"idle";
    const title=document.createElement("div");
    title.className = "studio-activity-row-title";
    const name = document.createElement("strong");
    name.textContent = (activityPanel && channel.number ? "CH " + channel.number + " · " : "") + channel.name;
    title.append(name);
    if (activityPanel && current.program && row.dataset.status !== "idle") {
      const program = document.createElement("small");
      program.textContent = current.program;
      title.append(program);
    }
    const status=document.createElement("span");
    status.textContent=statusLabels[row.dataset.status]||"Idle";
    const viewers=document.createElement("span");
    const count=current.viewers||0;
    viewers.textContent = current.legacy_activity && !count ? "Count unavailable" :
      count + (count === 1 ? " viewer" : " viewers") + (current.legacy_activity ? " + uncounted" : "");
    const details=document.createElement("small");
    details.textContent="Peak "+(current.peak_viewers||0)+" · "+((current.upload_bps||0)/1000000).toFixed(2)+" Mbps served";
    row.append(title,status,viewers,details);
    fragment.append(row);
  }
  if(fragment.childNodes.length)container.replaceChildren(fragment);
  else container.textContent="Create a channel to monitor its broadcast.";
}
function renderMovieActivity(movies) {
  const container = $("#studio-movie-activity");
  if (!movies.length) {
    const empty = document.createElement("p");
    empty.className = "muted studio-activity-empty";
    empty.textContent = "No movies are playing right now.";
    container.replaceChildren(empty);
    return;
  }
  container.replaceChildren(...movies.map(movie => {
    const row = document.createElement("div");
    row.className = "broadcast-monitor-row";
    row.dataset.status = "live";
    const title = document.createElement("strong");
    const status = document.createElement("span");
    const viewers = document.createElement("span");
    const encoder = document.createElement("small");
    title.textContent = movie.title;
    status.textContent = movie.viewers ? "Playing" : "Recent playback";
    viewers.textContent = movie.viewers ? movie.viewers + (movie.viewers === 1 ? " viewer" : " viewers") : "Count unavailable";
    encoder.textContent = movie.encoder_count ? movie.encoder_count + (movie.encoder_count === 1 ? " encoder" : " encoders") : "Cached video";
    row.append(title, status, viewers, encoder);
    return row;
  }));
}
function resetBuilderFilters() {
  $("#media-filter").value = "";
  $("#smart-genre").value = $("#smart-rating").value = "all";
  $("#smart-holiday").value = $("#smart-series").value = "all";
  $("#smart-year-min").value = $("#smart-year-max").value = "";
}
function builderSources() {
  return builderLibraries.filter(library => builderLibraryKind === "all" || library.type === builderLibraryKind);
}
function setBuilderLibraries(preferred = "") {
  const select = $("#channel-library"), old = select.value, sources = builderSources();
  const remembered = builderLibrarySelections.get(builderLibraryKind) || preferred;
  const combined = sources.length > 1;
  select.innerHTML = libraryOptions(sources);
  if (combined) select.add(new Option("Search all matching libraries", builderLibraryPool), 1);
  select.value = sources.some(library => library.key === remembered) ? remembered
    : combined ? builderLibraryPool : sources[0]?.key || "";
  for (const button of document.querySelectorAll("[data-builder-library-kind]")) {
    button.setAttribute("aria-pressed", String(button.dataset.builderLibraryKind === builderLibraryKind));
  }
  if (!select.value) {
    loadMedia("");
    return;
  }
  const signature = sources.map(library => library.key).join("\n");
  if (select.value !== old || (select.value === builderLibraryPool && signature !== builderPoolSignature)) {
    if (select.value !== old) resetBuilderFilters();
    builderPoolSignature = signature;
    loadMedia(select.value);
  }
}
async function loadBuilderLibraries(preferred) {
  const request = ++builderLibraryRequest;
  const status = $("#builder-library-status");
  status.textContent = "Finding connected and shared libraries…";
  let finished = false;
  const show = items => {
    if (request !== builderLibraryRequest || !builderIsOpen()) return;
    builderLibraries = items;
    setBuilderLibraries(preferred);
  };
  if (libraries.length) show(libraries);
  else api("/api/libraries?scope=connected").then(data => {
    if (!finished) show(data.libraries);
  }).catch(() => {});
  try {
    const items = await requestLibraries();
    finished = true;
    if (request !== builderLibraryRequest || !builderIsOpen()) return;
    show(items);
    status.textContent = "";
  } catch (error) {
    finished = true;
    if (request === builderLibraryRequest && builderIsOpen()) status.textContent = error.message;
  }
}
function smartMatches(choice){const genre=$("#smart-genre").value.toLocaleLowerCase(),rating=$("#smart-rating").value.toLocaleLowerCase(),min=Number($("#smart-year-min").value)||0,max=Number($("#smart-year-max").value)||9999,year=Number(choice.year)||0,genres=[...choice.genres,...choice.tags].map(value=>String(value).toLocaleLowerCase()),contentRating=String(choice.content_rating||"Unrated").toLocaleLowerCase();return(genre==="all"||genres.includes(genre))&&(rating==="all"||contentRating===rating)&&(!year||year>=min&&year<=max)}
function mediaSearchText(value) {
  return String(value || "").normalize("NFKC").toLocaleLowerCase();
}
function holidaySearchText(value) {
  return String(value ?? "").normalize("NFKD").toLowerCase()
    .replace(/(\p{Script=Latin})\p{M}+/gu, "$1")
    .replace(/['’ʼ＇]/gu, "")
    .replace(/[^\p{L}\p{M}\p{N}]+/gu, " ").trim();
}
const HOLIDAYS = [
  ["christmas","Christmas",/\b(?:christmas|xmas|yuletide|noel|santa claus|secret santa|krampus|boxing day|north pole|rudolph|nutcracker)\b/,/^(?:home alone|home alone 2 lost in new york|klaus|elf|die hard|die hard 2|gremlins|the polar express|the grinch|the santa clause|a christmas carol)(?: \d{4})?$/],
  ["halloween","Halloween",/\b(?:halloween|hallowe en|halloweentown|trick or treat(?:ing)?|all hallows eve|jack o lantern|haunted hayride|treehouse of horror|costume party|pumpkin patch)\b/,/^(?:hocus pocus(?: 2)?|the nightmare before christmas|its the great pumpkin charlie brown|beetlejuice|coraline)(?: \d{4})?$/],
  ["thanksgiving","Thanksgiving",/\b(?:thanksgiving|turkey day|friendsgiving|thanksgiving dinner)\b/,/^(?:planes trains and automobiles|a charlie brown thanksgiving)$/],
  ["newyear","New Year",/\b(?:new year(?:s)?(?: eve| day)?|auld lang syne|times square ball drop|hogmanay)\b/],
  ["valentines","Valentine’s Day",/\b(?:valentine(?:s)?(?: day)?|st valentine|valentine card|cupid)\b/],
  ["easter","Easter",/\b(?:easter(?: sunday| bunny| egg hunt)?|good friday|resurrection sunday)\b/],
  ["hanukkah","Hanukkah",/\b(?:hanukkah|chanukah|hanukah|chanukkah|menorah|dreidel|festival of lights)\b/],
  ["kwanzaa","Kwanzaa",/\b(?:kwanzaa|kinara|nguzo saba)\b/],
  ["lunar","Lunar New Year",/\b(?:lunar new year|chinese new year|spring festival|tet holiday|seollal|year of the dragon)\b/],
  ["diwali","Diwali",/\b(?:diwali|deepavali|divali|diyas)\b/],
  ["eid","Ramadan & Eid",/\b(?:ramadan|eid al fitr|eid ul fitr|eid al adha|eid ul adha|iftar|suhur)\b/],
  ["patrick","St. Patrick’s Day",/\b(?:st patricks day|saint patricks day|leprechaun parade)\b/],
  ["national","Independence & Canada Day",/\b(?:independence day|fourth of july|4th of july|canada day|dominion day)\b/],
  ["family","Mother’s & Father’s Day",/\b(?:mothers day|fathers day)\b/],
  ["passover","Passover",/\b(?:passover|pesach|passover seder)\b/],
];
$("#smart-holiday").append(new Option("Any holiday", "any"), ...HOLIDAYS.map(([key,label])=>new Option(label,key)));
function holidayTags(item) {
  const isEpisode=item.type==="episode";
  const displayTitle=String(item.title||"");
  const prefix=`${item.series} · `;
  const programTitle=isEpisode&&item.series&&displayTitle.startsWith(prefix)?displayTitle.slice(prefix.length):displayTitle;
  const title=holidaySearchText(programTitle);
  const tags=item.program_tags ?? item.tags ?? [];
  const aliases=item.program_aliases ?? (isEpisode?[]:item.aliases ?? []);
  const evidence=holidaySearchText([programTitle,item.program_summary ?? item.summary,...tags,...aliases,...(isEpisode?[]:item.genres||[])].join(" "));
  return HOLIDAYS.filter(([, , words, known])=>words.test(evidence)||known?.test(title)).map(([key])=>key);
}
function mediaIdentity(item) {return JSON.stringify([item.section,item.plex_server_id || "",String(item.id)]);}
function selectedMediaKeys() {return new Set([...selectedLineup.values()].flatMap(choice=>choice.items.map(mediaIdentity)));}
function selectMediaChoice(choice, selected, keys) {
  if (selected) {
    const extra=choice.items.filter(item=>!keys.has(mediaIdentity(item)));
    if (extra.length) {
      const previous=selectedLineup.get(choice.key);
      for (const item of extra) keys.add(mediaIdentity(item));
      selectedLineup.set(choice.key,{...choice,items:[...(previous?.items||[]),...extra]});
    }
  } else {
    const removed=new Set(choice.items.map(mediaIdentity));
    for (const [key, entry] of selectedLineup) {
      const remaining=entry.items.filter(item=>!removed.has(mediaIdentity(item)));
      if (!remaining.length) selectedLineup.delete(key);
      else if (remaining.length!==entry.items.length) selectedLineup.set(key,{...entry,items:remaining});
    }
  }
}
function expandSelectedEpisodes() {
  const choices=[...selectedLineup.values()];
  if (!choices.some(choice=>choice.type==="show")) return;
  selectedLineup.clear();
  for (const choice of choices) {
    const entries=choice.type==="show"?buildMediaChoices(choice.items,choice.section,"",true):[choice];
    for(const entry of entries) selectedLineup.set(entry.key,entry);
  }
}
const CHANNEL_RATING_LEVELS = new Map([
  ["TV-Y", 1], ["TV-Y7", 2], ["TV-Y7-FV", 2], ["G", 3], ["TV-G", 3], ["PG", 4], ["TV-PG", 4],
  ["PG-13", 5], ["TV-14", 6], ["R", 7], ["TV-MA", 8], ["NC-17", 9]
]);
function aboveRatingLimit(choice, ceiling) {
  return Boolean(ceiling) && (!choice.ratingLevel || choice.ratingLevel > ceiling);
}
function showRatingImpact() {
  const ceiling = CHANNEL_RATING_LEVELS.get($("#channel-rating").value);
  const removed = [...selectedLineup.values()].filter(choice => aboveRatingLimit(choice, ceiling)).length;
  const note = $("#channel-rating-impact");
  note.hidden = removed === 0;
  note.textContent = removed ? `Continuing will remove ${removed} ineligible ${removed === 1 ? "title" : "titles"} from this draft.` : "";
}
$("#channel-rating").addEventListener("change", showRatingImpact);
function filteredMediaChoices() {
  const ceiling = CHANNEL_RATING_LEVELS.get($("#channel-rating").value);
  const holiday=$("#smart-holiday").value, series=$("#smart-series").value;
  const eligible = mediaChoices.filter(choice => !aboveRatingLimit(choice, ceiling) &&
    (series==="all"||choice.series===series) && (holiday==="all" || choice.holidays.includes(holiday) ||
      holiday==="any"&&choice.holidays.length>0));
  const terms = mediaSearchText($("#media-filter").value).match(/[\p{L}\p{N}]+/gu) || [];
  return eligible.filter(choice => smartMatches(choice) && terms.every(term => choice.searchText.includes(term)));
}
function renderMediaChoices() {
  const matches = filteredMediaChoices();
  const box = $("#media-list");
  $("#smart-match-count").textContent = `${matches.length.toLocaleString()} ${matches.length === 1 ? "title" : "titles"}`;
  $("#select-all-media").disabled = !matches.length;
  const selected=selectedMediaKeys();
  box.innerHTML = matches.slice(0, builderDisplayLimit).map(choice => {
    const topic=choice.holidays.length?HOLIDAYS.find(([key])=>key===choice.holidays[0])?.[1]:"";
    const meta = [choice.episodeLabel, choice.year, choice.content_rating, topic || choice.genres[0] || (choice.type === "show" ? `${choice.items.length} episodes` : "")].filter(Boolean).join(" · ");
    const title=choice.type==="episode"&&choice.series?choice.series+" · "+choice.title:choice.title;
    return `<article class="builder-title-card"><label class="media-item poster-item" title="${escapeHtml(title)}">
      <input type="checkbox" value="${choice.index}" aria-label="${escapeHtml(title)}" ${choice.items.every(item=>selected.has(mediaIdentity(item))) ? "checked" : ""}>
      <span class="builder-poster"><i aria-hidden="true" class="film-icon"></i>${choice.thumb ? `<img src="${mediaThumb(choice, choice.section)}" alt="" loading="lazy" decoding="async">` : ""}</span>
      <span class="builder-card-info"><b>${escapeHtml(title)}</b><small>${escapeHtml(meta)}</small></span>
    </label>${choice.type==="show"?`<button type="button" data-choose-episodes="${escapeHtml(choice.title)}">Choose episodes</button>`:""}</article>`;
  }).join("");
  if (!matches.length && mediaChoices.length) box.innerHTML = '<div class="empty">No titles match the channel rating, search, and filters.</div>';
  if (matches.length > builderDisplayLimit) {
    const more = document.createElement("button");
    more.type = "button";
    more.className = "builder-more";
    more.textContent = "Show more titles";
    more.onclick = () => {
      const next = builderDisplayLimit;
      builderDisplayLimit += builderPageSize;
      renderMediaChoices();
      box.children[next]?.querySelector("input")?.focus();
    };
    box.append(more);
  }
}
function refreshSmartMatches() {
  const detailed=$("#builder-detail-toggle").getAttribute("aria-pressed")==="true"||
    $("#smart-holiday").value!=="all"||$("#smart-series").value!=="all"||$("#playback-mode").value==="custom";
  if (detailed && !detailedMediaChoices) detailedMediaChoices=buildMediaChoices(groupedMediaChoices.flatMap(choice=>choice.items),"","",true);
  mediaChoices=detailed?detailedMediaChoices:groupedMediaChoices;
  mediaChoices.forEach((choice,index)=>{choice.index=index});
  builderDisplayLimit = builderPageSize;
  $("#media-list").scrollTop = 0;
  renderMediaChoices();
}
function buildMediaChoices(items, librarySection, libraryName = "", individualEpisodes = false) {
  const groups = new Map();
  for (const item of items) {
    const section = item.section || librarySection;
    const isShow = !individualEpisodes && item.type === "episode" && Boolean(item.series);
    const title = isShow ? item.series : item.title;
    const key = JSON.stringify([section, item.plex_server_id || "", isShow ? "show" : "title", isShow ? item.series_id || item.series : String(item.id)]);
    if (!groups.has(key)) {
      groups.set(key, {
        key, section, title, id: item.id, type: isShow ? "show" : item.type,
        thumb: (isShow && item.series_thumb) || item.thumb, source: item.source,
        plex_server_id: item.plex_server_id, summary: item.summary,
        content_rating: item.content_rating || "Unrated", year: item.year, genres: [], items: [],
        series:item.series || "", episodeLabel:item.type==="episode"&&!isShow ? `S${String(item.season??0).padStart(2,"0")}E${String(item.episode??0).padStart(2,"0")}` : ""
      });
    }
    groups.get(key).items.push({...item, section});
  }
  for (const choice of groups.values()) {
    choice.items.sort((a, b) => (a.season - b.season) || (a.episode - b.episode) || a.title.localeCompare(b.title));
    let highest = 0;
    for (const item of choice.items) {
      const rating = String(item.content_rating || "").trim().toUpperCase().replace(/^(?:US|USA)[: -]+/, "");
      const level = CHANNEL_RATING_LEVELS.get(rating);
      if (!level) { highest = 0; break; }
      if (level > highest) {
        highest = level;
        choice.content_rating = rating;
      }
    }
    choice.ratingLevel = highest;
    choice.genres = [...new Set(choice.items.flatMap(item => item.genres || []).filter(Boolean))].sort();
    choice.tags = [...new Set(choice.items.flatMap(item => item.tags || []).filter(Boolean))].sort();
    choice.holidays=choice.type==="show"?[]:holidayTags(choice.items[0]);
    if ([libraryName,...choice.tags].some(value => /\banime\b|アニメ/iu.test(String(value))) &&
        !choice.tags.some(value => mediaSearchText(value) === "anime")) choice.tags.push("Anime");
    if (choice.type === "show") {
      const years = choice.items.map(item => Number(item.year)).filter(Boolean);
      if (years.length) choice.year = Math.min(...years);
    }
    const credits = new Set(choice.items.flatMap(item => [...(item.actors || []), ...(item.directors || [])]));
    choice.searchText = mediaSearchText([choice.title, choice.series, choice.episodeLabel, choice.year, choice.content_rating, choice.summary,
      libraryName, ...choice.genres, ...choice.tags, ...credits].join(" "));
  }
  return [...groups.values()];
}

function uniqueBuilderMovies(choices, sources) {
  // Collapse only the combined picker. A specific library still exposes its
  // copies, and saved lineups retain their original playable source references.
  const libraries = new Map(sources.map(library => [library.key, library]));
  const movies = new Map(), result = [];
  const priority = choice => {
    const library = libraries.get(choice.section);
    return library?.shared || library?.source === "plex-shared" ||
      choice.plex_server_id || String(choice.section).startsWith("plex:") ? 1 : 0;
  };
  const tieBreak = choice => JSON.stringify([choice.section, choice.plex_server_id || "", String(choice.id)]);
  for (const choice of choices) {
    const title = String(choice.title || "").normalize("NFKC").toLocaleLowerCase("en-US")
      .replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/\s+/g, " ").trim();
    const year = String(choice.year || "").trim();
    // Unknown dates cannot distinguish remakes reliably; keep those separate.
    if (choice.type !== "movie" || !title || !/^\d{4}$/.test(year)) {
      result.push(choice);
      continue;
    }
    const key = JSON.stringify([title, year]), previous = movies.get(key);
    if (!previous || priority(choice) < priority(previous) ||
        (priority(choice) === priority(previous) && tieBreak(choice) < tieBreak(previous))) movies.set(key, choice);
  }
  return [...result, ...movies.values()];
}

async function loadMedia(section) {
  const request = ++mediaLoadRequest;
  const status = $("#media-status");
  mediaChoices = groupedMediaChoices = [];
  detailedMediaChoices=null;
  if (!section) {
    status.textContent = builderLibraryKind === "show" ? "No TV show libraries available."
      : builderLibraryKind === "movie" ? "No movie libraries available." : "Choose a media library to add titles.";
    refreshSmartMatches();
    return;
  }
  status.textContent = "Loading titles…";
  refreshSmartMatches();
  try {
    const sources = section === builderLibraryPool ? builderSources() : builderSources().filter(library => library.key === section);
    const choices = [], failures = [];
    let index = 0;
    async function fetchTitles() {
      while (request === mediaLoadRequest && builderIsOpen() && index < sources.length) {
        const library = sources[index++];
        try {
          const data = libraryMediaCache.get(library.key) || await api(`/api/library/items?section=${encodeURIComponent(library.key)}`);
          libraryMediaCache.set(library.key, data);
          for (const choice of buildMediaChoices(data.items, library.key, library.title)) choices.push(choice);
        } catch (error) {
          failures.push(error.message);
        }
      }
    }
    await Promise.all(Array.from({length: Math.min(3, sources.length)}, fetchTitles));
    if (request !== mediaLoadRequest || !builderIsOpen()) return;
    if (failures.length && failures.length === sources.length) throw new Error(failures[0]);
    groupedMediaChoices = (section === builderLibraryPool ? uniqueBuilderMovies(choices, sources) : choices)
      .sort((a,b) => a.title.localeCompare(b.title) || a.section.localeCompare(b.section));
    if (selectedLineup.size) {
      const media = new Map(choices.flatMap(choice => choice.items.map(item => [mediaIdentity(item), item])));
      for (const choice of selectedLineup.values()) for (const item of choice.items) {
        const indexed = media.get(mediaIdentity(item));
        if (indexed?.release_date) item.release_date = indexed.release_date;
        if (indexed?.release_year) item.release_year = indexed.release_year;
      }
    }
    detailedMediaChoices=null;
    mediaChoices=groupedMediaChoices;
    const genres = [...new Set(mediaChoices.flatMap(choice => [...choice.genres,...choice.tags]))].sort();
    const ratings = [...new Set(mediaChoices.map(choice => choice.content_rating))].sort();
    const options = (title, values) => '<option value="all">' + title + '</option>'
      + values.map(value => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("");
    $("#smart-genre").innerHTML = options("All genres and tags", genres);
    $("#smart-rating").innerHTML = options("All ratings", ratings);
    $("#smart-series").innerHTML=options("All shows",[...new Set(choices.map(choice=>choice.series).filter(Boolean))].sort());
    status.textContent = failures.length ? `${failures.length} ${failures.length === 1 ? "library is" : "libraries are"} temporarily unavailable.`
      : mediaChoices.length ? "" : "No playable titles were found in this selection.";
    refreshSmartMatches();
    updateMediaSelection();
  } catch (error) {
    if (request !== mediaLoadRequest || !builderIsOpen()) return;
    status.textContent = error.message;
    updateMediaSelection();
  }
}
function renderChannelBrandingPreview(){
  for(const [input,target] of [["#channel-background","#branding-preview-background"],
    ["#channel-logo","#branding-preview-logo"],["#channel-corner-bug","#branding-preview-bug"]]){
    const asset=state.assets.find(entry=>entry.id===$(input).value), image=$(target);
    image.hidden=!asset;
    if(asset)image.src=`/user-assets/${encodeURIComponent(asset.filename)}`;
    else image.removeAttribute("src");
  }
  $("#branding-preview-name").textContent=$("#channel-name").value.trim()||"Your channel";
  $("#branding-preview-number").textContent=$("#channel-number").value ? "CH "+$("#channel-number").value.trim() : "CH AUTO";
}
for(const control of ["#channel-background","#channel-logo","#channel-corner-bug","#channel-name","#channel-number"]){
  $(control).addEventListener("input",renderChannelBrandingPreview);
}
let restorePresetOnSave = false;
let lineupReordered = false;
const presetDescriptions = {
  custom: "Place individual episodes and movies in the exact order you want. Rearrange the selection using drag and drop or arrow buttons.",
  ordered: "Plays the selected titles in the order shown in your lineup.",
  shuffle_in_order: "Rotates between shows while advancing each show’s episodes in order.",
  mixed_rotation: "Variety rotation: one episode per available show, in season/episode order. Movies keep their original release order while their insertion points are mixed between episodes throughout the lineup. Tied or missing movie dates keep selection order. Starts with the earliest selected regular episode, normally S1E1.",
  franchise_rotation: "Shuffles between franchise groups. Within each group, finish the earlier TV series before starting the next one; episodes stay in order and movies follow release dates. Click Review franchise groups to confirm or change suggestions. This uses release chronology, not guessed story chronology.",
  marathon: "Plays each show’s selected episodes together, then advances to the next title in your lineup.",
  franchise: "Chronological marathon, not a variety shuffle. Original release order follows movie premieres and episode air dates. Story order uses known timelines and can play a complete show together. Use Shuffle shows in order + mix movies for a variety channel. Moving a card switches to selection order.",
};
function updatePresetDescription() {
  const mode = $("#playback-mode").value;
  $("#franchise-order-field").hidden = mode !== "franchise";
  $("#review-franchise-groups").hidden = mode !== "franchise_rotation";
  $("#preview-lineup").hidden = !["franchise", "franchise_rotation", "mixed_rotation", "shuffle_in_order", "shuffle"].includes(mode);
  $("#preview-lineup").textContent = mode === "franchise" ? "Preview timeline" : "Preview playback";
  const description = presetDescriptions[mode] || "";
  const existing = state.channels.find(channel => channel.id === $("#channel-id").value);
  const notice = restorePresetOnSave ? "Preset/order change not published yet. Continue to Save channel to apply it and start this lineup from its beginning."
    : mode === "franchise" && existing?.playback_mode === "franchise" && (existing.franchise_timeline_version || 1) < 2
      ? "Restore the preset on save to apply this timeline to your existing channel."
      : mode === "mixed_rotation" && existing?.playback_mode === "mixed_rotation" && (existing.mixed_rotation_version || 1) < 2
        ? "This existing channel keeps its previous movie shuffle. Restore the preset on save to use movie release order." : "";
  $("#preset-description").textContent = [description, notice].filter(Boolean).join(" ");
}
$("#playback-mode").addEventListener("change", () => {
  restorePresetOnSave = Boolean($("#channel-id").value);
  updatePresetDescription();
  if ($("#playback-mode").value === "custom") expandSelectedEpisodes();
  refreshSmartMatches();
  updateMediaSelection();
});
$("#franchise-order").addEventListener("change", () => {
  restorePresetOnSave = Boolean($("#channel-id").value);
  updatePresetDescription();
  if (builderStep === 2) refreshLineup();
});
$("#restore-preset").onclick = () => {
  restorePresetOnSave = true;
  updatePresetDescription();
  if (builderStep === 2) refreshLineup();
  toast("Save the channel to start its selected preset from the beginning.");
};
async function openChannel(channel = null) {
  if (builderSaving || builderIsOpen()) return;
  if (!channel && !mediaSourceLabels(state.config).length) {
    toast("Add a local folder or connect Plex or Jellyfin in Sources & Sharing first.", true);
    return;
  }
  builderTrigger = document.activeElement;
  builderReturnView = $(".view.active")?.id || "channels";
  $("#channel-form").reset();
  setBuilderPanel("builder-filter-toggle", "builder-filters", false);
  $("#lineup-edit-status").textContent = "";
  restorePresetOnSave = false;
  lineupReordered = false;
  lineupSeed = channel?.lineup_seed || channel?.id || Array.from(crypto.getRandomValues(new Uint8Array(16)), value => value.toString(16).padStart(2,"0")).join("");
  $("#restore-preset").hidden = !channel;
  $("#channel-id").value = channel?.id || "";
  $("#channel-name").value = channel?.name || "";
  $("#channel-number").value = channel?.number || "";
  $("#channel-number-display").textContent = channel ? `CH ${channel.number} · automatic` : "Assigned automatically on save";
  $("#channel-number-status").textContent = "Reordering channels updates their public number slots automatically.";
  $("#channel-rating").value = channel ? (channel.channel_rating || "UNRATED") : "";
  $("#broadcast-height").value = String(channel?.broadcast_height ?? 720);
  $("#broadcast-kbps").value = String(channel?.broadcast_kbps ?? 2500);
  const preset = $("#playback-mode");
  if (channel?.playback_mode === "shuffle") {
    preset.value = channel.items.some(item => !(item.series || item.type === "episode")) ? "mixed_rotation" : "shuffle_in_order";
    restorePresetOnSave = true;
  } else preset.value = channel?.playback_mode || "ordered";
  $("#franchise-order").value = channel?.franchise_order || "release";
  updatePresetDescription();
  const branding=channel?.branding || {enabled:!channel, seconds:18, style:"studio", ambience:channel?"silent":"soft-synth"};
  const brandFields=$("#builder-branding");
  brandFields.querySelector('[name="up-next-enabled"]').checked=branding.enabled;
  brandFields.querySelector('[name="up-next-enabled"]').disabled=!channel;
  brandFields.querySelector('[name="up-next-style"]').innerHTML=brandingStyleOptions(branding.style || "studio");
  brandFields.querySelector('[name="up-next-duration"]').value=branding.seconds || 18;
  brandFields.querySelector('[name="up-next-duration"]').readOnly=!channel;
  brandFields.querySelector('[name="up-next-ambience"]').innerHTML=ambienceOptions(branding.ambience);
  refreshAmbiencePreview(brandFields);
  for (const [control, kind, fallback, selected] of [
    ["#channel-logo", "logo", "No logo", channel?.logo_asset_id],
    ["#channel-background", "guide-background", "Default background", channel?.background_asset_id],
    ["#channel-corner-bug", "corner-bug", "No corner bug", channel?.corner_bug_asset_id],
  ]) {
    const select = $(control);
    select.innerHTML = '<option value="">' + fallback + '</option>' +
      state.assets.filter(asset => asset.kind === kind && (!asset.retired || asset.id===selected))
        .map(asset => '<option value="' + escapeHtml(asset.id) + '">' + escapeHtml(asset.name) + '</option>').join("");
    select.value = selected || (!channel ? "builtin-studio-studio-" + kind : "");
  }
  ++mediaLoadRequest;
  mediaChoices = groupedMediaChoices = [];
  detailedMediaChoices=null;
  $("#builder-detail-toggle").setAttribute("aria-pressed", String(channel?.playback_mode === "custom"));
  selectedLineup.clear();
  for (const choice of buildMediaChoices(channel?.items || [], channel?.section || "", "", channel?.playback_mode === "custom")) {
    selectedLineup.set(choice.key, choice);
  }
  builderLibrarySelections.clear();
  builderLibraryKind = "all";
  builderLibraries = [];
  resetBuilderFilters();
  setBuilderLibraries();
  updateMediaSelection();
  $("#worldwide-on-save").hidden = Boolean(channel);
  $("#publish-on-save").checked = state.config.creator_published || state.config.auto_publish_channels !== false;
  $("#publish-on-save").disabled = Boolean(state.config.creator_published);
  renderChannelBrandingPreview();
  showView("channel-builder");
  setBuilderStep(0);
  await loadBuilderLibraries(builderReturnView === "library" ? $("#workspace-library").value : "");
}

function setBuilderPanel(buttonId, panelId, expanded) {
  document.getElementById(buttonId).setAttribute("aria-expanded", String(expanded));
  document.getElementById(panelId).hidden = !expanded;
}
function cancelBuilder() {
  if (builderSaving) return;
  showView(builderReturnView);
  if (builderTrigger?.isConnected) builderTrigger.focus();
}

document.addEventListener("click",async event=>{const button=event.target.closest("button,article[data-watch]");if(!button)return;if(button.dataset.view){showView(button.dataset.view);if(button.dataset.view==="watch")loadGuide();if(button.dataset.view==="library")loadWorkspaceLibraries()}if(button.dataset.watch)watchChannel(button.dataset.watch);if(button.id==="refresh-guide")loadGuide();if(button.id==="new-channel")openChannel();if(button.dataset.edit)openChannel(state.channels.find(c=>c.id===button.dataset.edit));if(button.dataset.delete&&confirm("Delete this channel?")){try{await api(`/api/channels/${button.dataset.delete}`,{method:"DELETE"});await refresh();toast("Channel deleted.")}catch(e){toast(e.message,true)}}if(button.dataset.deleteAsset&&confirm("Delete this artwork? Channels using it will keep working without the logo.")){try{await api(`/api/assets/${button.dataset.deleteAsset}`,{method:"DELETE"});await refresh();toast("Artwork deleted.")}catch(e){toast(e.message,true)}}if(button.dataset.tool){try{const data=await api(`/api/tools/${button.dataset.tool}`,{method:"POST",body:"{}"});toast(typeof data.result==="string"?data.result:"Tool finished.")}catch(e){toast(e.message,true)}}});
$("#setup-form").addEventListener("submit",async event=>{event.preventDefault();try{await api("/api/setup",{method:"POST",body:JSON.stringify({plex_url:$("#plex-url").value,plex_token:$("#plex-token").value,bind_host:$("#bind-host").value,public_url:$("#public-url").value})});$("#plex-token").value="";await refresh();toast("Creator settings saved.")}catch(e){toast(e.message,true)}});
async function publishStudio(event){
  event.preventDefault();
  const status=$("#creator-publish-status"),button=$("#publish-creator");
  status.className="connection-result wide";
  status.textContent="Connecting your studio to ChannelForge TV…";
  button.disabled=true;
  const payload={
    name:$("#creator-name").value,slug:$("#creator-slug").value,description:$("#creator-description").value,
    logo_asset_id:$("#creator-logo-asset").value,logo_url:$("#creator-logo-url").value,
    public_url:$("#creator-pairing-url").value,directory_url:$("#directory-url").value
  };
  if (state.config.managed_relay && payload.public_url && payload.public_url !== state.config.public_url) payload.managed_relay=false;
  try{
    await api("/api/directory/publish",{method:"POST",body:JSON.stringify(payload)});
    await refresh();
    toast("Studio published to the ChannelForge TV directory.");
  }catch(error){
    status.classList.add("error");
    status.textContent=error.message;
  }finally{button.disabled=false}
}
$("#creator-publish-form").addEventListener("submit",publishStudio);
$("#retry-publishing").onclick=async()=>{
  try {
    await api("/api/directory/retry",{method:"POST",body:"{}"});
    toast("Retrying worldwide sharing.");
  } catch(error) { toast(error.message,true); }
};
$("#unpublish-creator").onclick=async()=>{if(!confirm("Remove this studio from ChannelForge TV? Your local channels will not be deleted."))return;try{await api("/api/directory/publish",{method:"DELETE"});await refresh();toast("Studio removed from the TV directory.")}catch(error){toast(error.message,true)}};
$("#builder-library-types").addEventListener("click", event => {
  const type = event.target.closest("[data-builder-library-kind]")?.dataset.builderLibraryKind;
  if (!type || type === builderLibraryKind) return;
  builderLibraryKind = type;
  setBuilderLibraries();
});
$("#channel-library").addEventListener("change", event => {
  builderLibrarySelections.set(builderLibraryKind, event.target.value);
  resetBuilderFilters();
  loadMedia(event.target.value);
});
$("#channel-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (builderStep !== 4 || builderSaving) return;
  const items = [...selectedLineup.values()].flatMap(choice => choice.items);
  if (!items.length) return;
  const id = $("#channel-id").value;
  if (!$("#broadcast-kbps").reportValidity()) return;
  const payload = {
    name: $("#channel-name").value.trim(), number: $("#channel-number").value.trim(), section: items[0].section,
    channel_rating: $("#channel-rating").value === "UNRATED" ? "" : $("#channel-rating").value,
    broadcast_height: Number($("#broadcast-height").value),
    broadcast_kbps: Number($("#broadcast-kbps").value || 2500),
    playback_mode: $("#playback-mode").value, lineup_seed:lineupSeed, franchise_order: $("#franchise-order").value, logo_asset_id: $("#channel-logo").value,
    background_asset_id: $("#channel-background").value, corner_bug_asset_id: $("#channel-corner-bug").value,
    branding: readBranding($("#builder-branding")), items
  };
  if (id && restorePresetOnSave) payload.restore_preset = true;
  if (id && lineupReordered) payload.lineup_reordered = true;
  if (!id) payload.publish_worldwide = $("#publish-on-save").checked;
  const buttons = [$("#cancel-dialog"), $("#builder-back"), $("#builder-save")];
  builderSaving = true;
  buttons.forEach(button => { button.disabled = true; });
  try {
    const saved = await api(id ? `/api/channels/${id}` : "/api/channels", {method: id ? "PUT" : "POST", body: JSON.stringify(payload)});
    if (saved.channel?.playback_mode !== payload.playback_mode) {
      throw new Error("Studio did not confirm the selected preset. Keep this builder open, check for an update, then retry Save.");
    }
    const savedPreset = $("#playback-mode").selectedOptions[0]?.textContent || saved.channel.playback_mode;
    if (builderIsOpen()) {
      showView("channels");
      $("#new-channel").focus();
    }
    toast(saved.publishing_pending ? `Saved ${savedPreset}. Publishing this studio worldwide in the background.` : `Saved ${savedPreset}. Guide regenerated.`);
    await refresh();
  } catch (error) {
    toast(error.message, true);
  } finally {
    builderSaving = false;
    buttons.forEach(button => { button.disabled = false; });
  }
});
$("#generate-asset").addEventListener("submit",async event=>{event.preventDefault();try{await api("/api/assets/generate",{method:"POST",body:JSON.stringify({name:$("#asset-name").value,kind:$("#asset-kind").value,primary:$("#asset-primary").value,secondary:$("#asset-secondary").value})});await refresh();toast("Original artwork generated.")}catch(e){toast(e.message,true)}});
$("#upload-asset").addEventListener("submit",async event=>{event.preventDefault();const file=$("#upload-file").files[0];if(!file)return;try{const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(new Error("Could not read that file."));reader.readAsDataURL(file)});await api("/api/assets/upload",{method:"POST",body:JSON.stringify({name:$("#upload-name").value,kind:$("#upload-kind").value,data})});event.target.reset();await refresh();toast("Artwork added to your library.")}catch(e){toast(e.message,true)}});
$("#upload-ambience").addEventListener("submit", async event=>{
  event.preventDefault();
  const form=event.currentTarget, file=form.elements.clip.files[0], button=form.querySelector("button");
  if (!file) return;
  if (file.size > 3500000) {toast("Choose an audio file under 3.5 MB.",true);return}
  button.disabled=true;
  try {
    const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(new Error("Could not read the clip."));reader.readAsDataURL(file)});
    await api("/api/assets/ambience",{method:"POST",body:JSON.stringify({name:form.elements.name.value,data})});
    form.reset();
    await refresh();
    toast("Ambience added to your library.");
  } catch (error) {toast(error.message,true)}
  finally {button.disabled=false}
});
$("#cancel-dialog").onclick = cancelBuilder;
$("#regenerate").onclick=()=>api("/api/exports",{method:"POST",body:"{}"}).then(()=>toast("Exports regenerated.")).catch(e=>toast(e.message,true));
$("#check-update").onclick=()=>checkForUpdate(false);$("#install-update").onclick=()=>installUpdate(false);$("#plex-signin").onclick=startPlexSignin;
$("#start-connect").onclick=()=>{showView("setup");selectSettingsPanel("sources")};
$("#setup-plex-signin").onclick=startPlexSignin;
$("#resume-publishing").onclick=async()=>{
  try{
    await api("/api/directory/resume",{method:"POST",body:"{}"});
    await refresh();
  }catch(error){toast(error.message,true)}
};
$("#local-library-form").addEventListener("submit",async event=>{event.preventDefault();try{await api("/api/local/libraries",{method:"POST",body:JSON.stringify({name:$("#local-library-name").value,path:$("#local-library-path").value})});event.target.reset();await refresh();await loadWorkspaceLibraries(true);toast("Local media library added.")}catch(error){toast(error.message,true)}});
async function reloadConnectedSources() {
  await libraryRequest?.catch(() => {});
  libraryFetchedAt = 0;
  libraryMediaCache.clear();
  await refresh();
  if (document.querySelector("#library.active")) await loadWorkspaceLibraries(true);
}
$("#jellyfin-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  const password = $("#jellyfin-password");
  button.disabled = true;
  try {
    const body = JSON.stringify({url: $("#jellyfin-url").value, name: $("#jellyfin-name").value,
      username: $("#jellyfin-username").value, password: password.value});
    password.value = "";
    await api("/api/jellyfin/connections", {method: "POST", body});
    form.reset();
    await reloadConnectedSources();
    toast("Jellyfin connected.");
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
});
$("#jellyfin-connections").addEventListener("click", async event => {
  const button = event.target.closest("[data-delete-jellyfin]");
  if (!button || !confirm("Disconnect this Jellyfin server? Channels skip titles from it until you reconnect.")) return;
  button.disabled = true;
  try {
    await api(`/api/jellyfin/connections/${encodeURIComponent(button.dataset.deleteJellyfin)}`, {method: "DELETE"});
    await reloadConnectedSources();
    toast("Jellyfin disconnected.");
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
});
$("#movie-upload-form").addEventListener("submit",event=>{event.preventDefault();const file=$("#movie-upload-file").files[0],section=$("#upload-library").value;if(!file||!section)return;const wrap=$("#movie-upload-progress"),bar=$("#movie-upload-bar"),percent=$("#movie-upload-percent"),button=event.target.querySelector("button[type=submit],button:not([type])");wrap.hidden=false;bar.value=0;button.disabled=true;const request=new XMLHttpRequest();request.open("POST",`/api/local/upload?section=${encodeURIComponent(section)}`);request.setRequestHeader("X-File-Name",encodeURIComponent(file.name));request.upload.onprogress=progress=>{if(!progress.lengthComputable)return;const value=Math.round(progress.loaded/progress.total*100);bar.value=value;percent.textContent=`${value}%`;$("#movie-upload-stage").textContent=`Uploading ${file.name}…`};request.onload=async()=>{button.disabled=false;if(request.status>=200&&request.status<300){event.target.reset();await refresh();toast("Movie uploaded and added to the library.")}else{try{toast(JSON.parse(request.responseText).error,true)}catch{toast("Movie upload failed.",true)}}};request.onerror=()=>{button.disabled=false;toast("Movie upload failed.",true)};request.send(file)});
document.addEventListener("click",async event=>{const button=event.target.closest("[data-delete-local]");if(!button||!confirm("Remove this local library? Existing channels keep their lineup, but files cannot play until the folder is added again."))return;try{await api(`/api/local/libraries/${button.dataset.deleteLocal}`,{method:"DELETE"});await refresh();await loadWorkspaceLibraries(true);toast("Local library removed.")}catch(error){toast(error.message,true)}});
$("#guide-earlier").onclick=()=>{guideOffsetHours=Math.max(-24,guideOffsetHours-6);loadGuide()};
$("#guide-now").onclick=()=>{guideOffsetHours=0;loadGuide()};
$("#guide-later").onclick=()=>{guideOffsetHours=Math.min(6,guideOffsetHours+6);loadGuide()};
$("#test-plex").onclick=async()=>{const result=$("#setup-result");result.className="connection-result wide";result.textContent="Testing Plex server and library access…";try{const data=await api("/api/plex/test",{method:"POST",body:JSON.stringify({plex_url:$("#plex-url").value,plex_token:$("#plex-token").value})});result.classList.add("success");result.textContent=`Connected to ${data.profile.server_name||"Plex"}. ${data.libraries} libraries are available.`}catch(error){result.classList.add("error");result.textContent=`Connection failed: ${error.message}`}};
$("#media-filter").addEventListener("input",refreshSmartMatches);
for(const selector of ["#smart-genre","#smart-year-min","#smart-year-max","#smart-rating"])$(selector).addEventListener("input",refreshSmartMatches);
$("#builder-filter-toggle").onclick = () => {
  setBuilderPanel("builder-filter-toggle", "builder-filters", $("#builder-filters").hidden);
};
$("#select-all-media").onclick = () => {
  const keys=selectedMediaKeys();
  for (const choice of filteredMediaChoices()) selectMediaChoice(choice,true,keys);
  updateMediaSelection();
};
function openEpisodeView(series) {
  $("#builder-detail-toggle").setAttribute("aria-pressed","true");
  if (series) {
    $("#smart-series").value=series;
    $("#media-filter").value="";
    setBuilderPanel("builder-filter-toggle","builder-filters",true);
  }
  if ($("#playback-mode").value==="ordered") {$("#playback-mode").value="custom";updatePresetDescription()}
  expandSelectedEpisodes();
  refreshSmartMatches();
  updateMediaSelection();
}
$("#builder-detail-toggle").onclick = event => {
  if (event.currentTarget.getAttribute("aria-pressed")==="false") return openEpisodeView("");
  event.currentTarget.setAttribute("aria-pressed","false");
  $("#smart-series").value=$("#smart-holiday").value="all";
  if ($("#playback-mode").value==="custom") {$("#playback-mode").value="ordered";updatePresetDescription()}
  refreshSmartMatches();
};
$("#media-list").addEventListener("click",event=>{
  const button=event.target.closest("[data-choose-episodes]");
  if (button) {openEpisodeView(button.dataset.chooseEpisodes);$("#media-filter").focus()}
});
for (const id of ["#smart-holiday","#smart-series"]) $(id).addEventListener("change", event=>{
  if (event.target.value!=="all") openEpisodeView("");
  else refreshSmartMatches();
});
$("#clear-media").onclick = () => {
  selectedLineup.clear();
  updateMediaSelection();
};
$("#media-list").addEventListener("change", event => {
  const input = event.target;
  if (!input.matches('input[type="checkbox"]')) return;
  const choice = mediaChoices[Number(input.value)];
  if (!choice) return;
  selectMediaChoice(choice,input.checked,selectedMediaKeys());
  updateMediaSelection();
});
$("#media-list").addEventListener("error", event => {
  if (event.target.matches("img")) event.target.hidden = true;
}, true);
const lineupList = $("#selected-media-list");
$("#lineup-search").addEventListener("input", filterLineup);
$("#lineup-more").onclick = () => { lineupDisplayLimit += 200; renderLineup(displayedLineup, true); };
let franchiseGroupChoices = [], franchiseGroupRequest = 0;
async function prepareFranchiseGroups(refresh = false) {
  const request = ++franchiseGroupRequest;
  const dialog = $("#franchise-groups-dialog"), rows = $("#franchise-groups-items"), status = $("#franchise-groups-status");
  const apply = $("#apply-franchise-groups");
  rows.replaceChildren();
  $("#franchise-groups-search").value = "";
  status.textContent = "Preparing suggested groups…";
  apply.disabled = true;
  if (!dialog.open) dialog.showModal();
  franchiseGroupChoices = buildMediaChoices([...selectedLineup.values()].flatMap(choice => choice.items), "");
  try {
    const preview = await fetchLineupPlan(franchiseGroupChoices.flatMap(choice => choice.items), refresh ? {refresh_groups:true, restore_preset:true} : {});
    if (request !== franchiseGroupRequest || !dialog.open) return;
    const groups = new Map(preview.groups.map(entry => [entry.position, entry.group]));
    let position = 0;
    rows.innerHTML = franchiseGroupChoices.map((choice, index) => {
      const group = groups.get(position) || choice.title;
      position += choice.items.length;
      return `<label class="franchise-group-row"><span><b>${escapeHtml(choice.title)}</b><small>${escapeHtml([choice.type, choice.year].filter(Boolean).join(" · "))}</small></span><span>Franchise group<input data-franchise-choice="${index}" list="franchise-group-names" value="${escapeHtml(group)}" required maxlength="120" aria-label="Franchise group for ${escapeHtml(choice.title)}"></span></label>`;
    }).join("");
    $("#franchise-group-names").innerHTML = [...new Set([...groups.values()])].map(group => `<option value="${escapeHtml(group)}"></option>`).join("");
    status.textContent = `${franchiseGroupChoices.length.toLocaleString()} selected titles. ${refresh ? "Fresh suggestions are shown; your saved channel is unchanged. " : ""}Confirm that films and their parent TV series use the same group.`;
    apply.disabled = false;
  } catch (error) {
    if (request === franchiseGroupRequest && dialog.open) status.textContent = error.message;
  }
}
$("#review-franchise-groups").onclick = () => prepareFranchiseGroups();
$("#regroup-franchise-groups").onclick = () => prepareFranchiseGroups(true);
$("#cancel-franchise-groups").onclick = () => $("#franchise-groups-dialog").close();
$("#franchise-groups-dialog").addEventListener("close", () => ++franchiseGroupRequest);
$("#franchise-groups-search").addEventListener("input", event => {
  const query = mediaSearchText(event.target.value).trim();
  for (const row of $("#franchise-groups-items").children) {
    row.hidden = !mediaSearchText(row.textContent + " " + row.querySelector("input").value).includes(query);
  }
});
$("#franchise-groups-form").onsubmit = event => {
  event.preventDefault();
  const inputs = [...$("#franchise-groups-items").querySelectorAll("[data-franchise-choice]")];
  if (inputs.length !== franchiseGroupChoices.length || inputs.some(input => !input.value.trim())) return;
  const choices = inputs.map(input => {
    const choice = franchiseGroupChoices[Number(input.dataset.franchiseChoice)];
    return {...choice, items:choice.items.map(item => ({...item, franchise_group:input.value.trim()}))};
  });
  selectedLineup.clear();
  for (const choice of choices) selectedLineup.set(choice.key, choice);
  restorePresetOnSave = Boolean($("#channel-id").value);
  $("#franchise-groups-dialog").close();
  updatePresetDescription();
  updateMediaSelection();
};
let lineupPreviewRequest = 0;
$("#preview-lineup").onclick = async () => {
  const request = ++lineupPreviewRequest;
  const dialog = $("#lineup-preview-dialog"), status = $("#lineup-preview-status"), rows = $("#lineup-preview-items");
  rows.replaceChildren();
  const chronological = $("#playback-mode").value === "franchise";
  $("#lineup-preview-title").textContent = chronological ? "Timeline preview" : "Playback preview";
  status.textContent = "Preparing your playback order…";
  dialog.showModal();
  const items = [...selectedLineup.values()].flatMap(choice => choice.items);
  try {
    const preview = await fetchLineupPlan(items);
    if (request !== lineupPreviewRequest) return;
    const entries = document.createDocumentFragment();
    for (const item of preview.items) {
      const row = document.createElement("li");
      const title = document.createElement("b");
      title.textContent = item.title;
      const details = document.createElement("small");
      details.textContent = [item.group, item.type === "episode" ? "Episode" : item.type === "movie" ? "Movie" : "Video", item.date || (chronological ? "Release date unavailable" : "")].filter(Boolean).join(" · ");
      row.append(title, details);
      entries.append(row);
    }
    rows.append(entries);
    const missing = preview.items.filter(item => !item.date).length;
    status.textContent = `${preview.items.length.toLocaleString()} programmes${chronological && missing ? ` · ${missing.toLocaleString()} without a release date` : ""}${preview.warnings?.length ? " · " + preview.warnings.join(" ") : ""}`;
  } catch (error) {
    if (request === lineupPreviewRequest) status.textContent = error.message;
  }
};
lineupList.addEventListener("error", event => {
  if (event.target.matches("img")) event.target.hidden = true;
}, true);
function moveSelectedTitle(from, to, direction = "") {
  if (lineupList.inert || !Number.isInteger(to) || from === to || from < 0 || to < 0 || from >= displayedLineup.length || to >= displayedLineup.length) return;
  const entries = [...displayedLineup];
  const [entry] = entries.splice(from, 1);
  entries.splice(to, 0, entry);
  selectedLineup.clear();
  for (const choice of entries) selectedLineup.set(choice.key, choice);
  lineupReordered = true;
  restorePresetOnSave = false;
  const preset = $("#playback-mode");
  const automatic = ["franchise", "franchise_rotation", "mixed_rotation", "shuffle", "shuffle_in_order"].includes(preset.value);
  if (automatic) {
    preset.value = preset.value === "franchise" ? "custom" : "ordered";
    toast("Playback now follows your arranged order.");
  }
  updatePresetDescription();
  updateMediaSelection();
  const row = lineupList.querySelector(`[data-lineup-index="${to}"]`);
  const control = direction === "position" ? row?.querySelector("[data-lineup-position]")
    : direction && row?.querySelector(`[data-lineup-move="${direction}"]:not(:disabled)`);
  (control || row?.querySelector("button:not(:disabled)"))?.focus({preventScroll:true});
  row?.scrollIntoView({block:"nearest"});
  $("#lineup-edit-status").textContent = `${entry.title} moved to position ${to + 1}.`;
}
lineupList.addEventListener("click", event => {
  const row = event.target.closest("[data-lineup-index]");
  const button = event.target.closest("[data-lineup-move], [data-remove-media]");
  if (!row || !button || lineupList.inert) return;
  const from = Number(row.dataset.lineupIndex);
  const direction = button.dataset.lineupMove;
  if (direction) return moveSelectedTitle(from, from + Number(direction), direction);
  selectMediaChoice(displayedLineup[from], false, selectedMediaKeys());
  updateMediaSelection();
  (lineupList.children[Math.min(from, selectedLineup.size - 1)]?.querySelector("[data-remove-media]") || $("#lineup-search")).focus();
});
lineupList.addEventListener("change", event => {
  const field = event.target.closest("[data-lineup-position]");
  if (!field) return;
  const from = Number(field.closest("[data-lineup-index]").dataset.lineupIndex);
  if (!field.checkValidity() || !Number.isInteger(field.valueAsNumber)) {
    field.value = from + 1;
    return;
  }
  moveSelectedTitle(from, field.valueAsNumber - 1, "position");
});
lineupList.addEventListener("keydown", event => {
  if (event.key !== "Enter" || !event.target.matches("[data-lineup-position]")) return;
  event.preventDefault();
  event.target.blur();
});
let draggingLineupRow = null, lineupDropTarget = null;
function showLineupDropTarget(target) {
  if (lineupDropTarget === target) return;
  lineupDropTarget?.classList.remove("lineup-drop-target");
  lineupDropTarget = target;
  lineupDropTarget?.classList.add("lineup-drop-target");
}
lineupList.addEventListener("dragstart", event => {
  if (event.target.closest("button, input")) return;
  draggingLineupRow = event.target.closest("[data-lineup-index]");
  if (!draggingLineupRow) return;
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", draggingLineupRow.dataset.lineupIndex);
});
lineupList.addEventListener("dragover", event => {
  const target = event.target.closest("[data-lineup-index]");
  if (!draggingLineupRow || !target || target === draggingLineupRow) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = "move";
  showLineupDropTarget(target);
});
lineupList.addEventListener("drop", event => {
  const row = event.target.closest("[data-lineup-index]");
  if (!draggingLineupRow || !row) return;
  event.preventDefault();
  showLineupDropTarget(null);
  moveSelectedTitle(Number(draggingLineupRow.dataset.lineupIndex), Number(row.dataset.lineupIndex));
  draggingLineupRow = null;
});
lineupList.addEventListener("dragleave", event => {
  if (!lineupList.contains(event.relatedTarget)) showLineupDropTarget(null);
});
lineupList.addEventListener("dragend", () => { draggingLineupRow = null; showLineupDropTarget(null); });
$("#overview-create").onclick=$("#library-create-channel").onclick=()=>openChannel();
$("#builder-next").onclick = async () => {
  if (builderStep === 0) {
    for (const input of [$("#channel-name"), $("#channel-rating"), $("#broadcast-height"), $("#broadcast-kbps")]) {
      if (!input.reportValidity()) return;
    }
    const ceiling = CHANNEL_RATING_LEVELS.get($("#channel-rating").value);
    for (const [key, choice] of selectedLineup) {
      if (aboveRatingLimit(choice, ceiling)) selectedLineup.delete(key);
    }
    updateMediaSelection();
    refreshSmartMatches();
  }
  if ((builderStep === 1 || builderStep === 2) && !selectedLineup.size) {
    toast("Select at least one playable title.", true);
    return;
  }
  setBuilderStep(builderStep + 1);
};
$("#builder-back").onclick=()=>setBuilderStep(builderStep-1);
$("#workspace-library").addEventListener("change", async event => {
  const request = ++workspaceMediaRequest, section = event.target.value;
  const grid = $("#workspace-library-grid");
  workspaceMedia = [];
  workspaceDisplayLimit = workspaceBatchSize;
  $("#workspace-library-count").textContent = "";
  if (!section) { grid.textContent = "Choose a media library to browse."; return; }
  grid.textContent = "Loading playable media…";
  try {
    const data = await api(`/api/library/items?indexed=1&section=${encodeURIComponent(section)}`);
    if (request !== workspaceMediaRequest) return;
    workspaceMedia = data.items;
    renderWorkspaceMedia();
  } catch (error) {
    if (request === workspaceMediaRequest) grid.textContent = error.message;
  }
});
$("#workspace-library-search").addEventListener("input",()=>{workspaceDisplayLimit=workspaceBatchSize;renderWorkspaceMedia()});
$("#channel-search").addEventListener("input",event=>{const query=event.target.value.trim().toLowerCase();document.querySelectorAll("[data-channel-card]").forEach(card=>card.hidden=!card.dataset.search.includes(query))});
$("#topbar-scan").onclick=async()=>{const button=$("#topbar-scan");button.disabled=true;button.textContent="Scanning…";libraryMediaCache.clear();try{await loadWorkspaceLibraries(true);if(state.config.token_saved){const result=await api("/api/rewind/refresh",{method:"POST",body:"{}"});toast(`Libraries refreshed · ${result.movies} Plex movies added to Rewind Cinema.`)}else toast("Media libraries refreshed.");if($("#workspace-library").value)$("#workspace-library").dispatchEvent(new Event("change"));await refresh()}catch(error){toast(error.message,true)}finally{button.disabled=false;button.textContent="Scan libraries"}};
$("#copy-install-command").onclick=async()=>{try{await navigator.clipboard.writeText($("#install-command").textContent);toast("Install command copied.")}catch{toast("Could not copy automatically. Select the command and copy it manually.",true)}};
document.addEventListener("click", async event => {
  const button = event.target.closest("[data-copy-target]");
  if (!button) return;
  const field = document.getElementById(button.dataset.copyTarget);
  const label = button.textContent;
  try {
    try {
      await navigator.clipboard.writeText(field.value);
    } catch {
      field.focus();
      field.select();
      if (!document.execCommand("copy")) throw new Error("Copy unavailable");
    }
    button.textContent = "✓ Copied";
    setTimeout(() => { button.textContent = label; }, 1800);
  } catch {
    field.focus();
    field.select();
    toast("Your link is selected. Copy it with Ctrl+C or your device’s Copy action.", true);
  }
});
$("#tv-player").addEventListener("loadstart",()=>{$("#playback-status").className="muted";$("#playback-status").textContent="Connecting through ChannelForge…"});
$("#tv-player").addEventListener("canplay",()=>{$("#playback-status").className="muted";$("#playback-status").textContent="Stream ready."});
$("#tv-player").addEventListener("playing",()=>{$("#playback-status").className="muted";$("#playback-status").textContent="✓ Playing live."});
$("#tv-player").addEventListener("error",()=>showPlaybackError(activeChannel,"Playback failed. Check that the media source is online, then select the channel again."));
$("#manual-plex-setup").onclick=()=>{clearInterval(plexSigninTimer);plexSigninTimer=0;$("#plex-onboarding").close();showView("setup")};
$("#add-local-onboarding").onclick=()=>{$("#plex-onboarding").close();showView("setup");selectSettingsPanel("sources");$("#local-library-path").focus()};
refresh().then(()=>{$("#installed-version").textContent=$("#version").textContent;checkForUpdate(true)}).catch(e=>toast(e.message,true));
document.addEventListener("click",event=>{const target=event.target.closest("[data-watch]");if(target?.dataset.watch===activeChannel)diagnosePlayback(activeChannel);});
$("#channel-list").addEventListener("click", async event => {
  const button = event.target.closest("button[data-channel-action]");
  if (!button) return;
  button.disabled = true;
  try {
    const result = await api(`/api/channels/${encodeURIComponent(button.dataset.id)}/${button.dataset.channelAction}`, {method:"POST", body:"{}"});
    if (!result.restarted) throw new Error("Studio did not confirm the restart. Update Studio, then try Refresh guide again.");
    guideOffsetHours = 0;
    await refresh();
    toast({reair:"Channel is back on TV.",refresh:"Channel restarted from the beginning. TV guides will refresh automatically.",shuffle:"Lineup reshuffled."}[button.dataset.channelAction]);
  } catch (error) {
    button.disabled = false;
    toast(error.message, true);
  }
});
let pendingChannelOrder = null, savingChannelOrder = false, channelOrderRevision = 0;
function channelOrderStatus(message, failed=false) {
  const status = $("#channel-order-status");
  status.textContent = message;
  status.className = failed ? "danger" : "muted";
}
async function persistChannelOrder() {
  if (savingChannelOrder) return;
  savingChannelOrder = true;
  try {
    while (pendingChannelOrder) {
      const ids = pendingChannelOrder, revision = channelOrderRevision;
      pendingChannelOrder = null;
      try {
        const data = await api("/api/channels/order", {method:"POST",body:JSON.stringify({ids})});
        if (revision === channelOrderRevision) {
          const focus = document.activeElement?.closest("[data-channel-card]")?.dataset.channelCard;
          if (data.channels.length === state.channels.length && data.channels.every(row=>state.channels.some(c=>c.id===row.id))) {
            state.channels = data.channels;
            renderChannels();
            if (focus) document.querySelector(`[data-channel-card="${CSS.escape(focus)}"] [data-channel-move]`)?.focus({preventScroll:true});
          }
          channelOrderStatus("Order and numbers saved. TV guides update on rescan or automatic refresh.");
        }
      } catch(error) {
        if (!pendingChannelOrder) {
          try { state.channels = (await api("/api/status")).channels; renderChannels(); } catch {}
          channelOrderStatus("Order could not be saved. " + error.message, true);
          toast(error.message, true);
        }
      }
    }
  } finally { savingChannelOrder = false; }
}
function moveStudioChannel(id, targetId, after=false) {
  const ids = state.channels.map(c=>c.id), from = ids.indexOf(id);
  if (from < 0 || id === targetId || !ids.includes(targetId)) return;
  ids.splice(from, 1);
  ids.splice(ids.indexOf(targetId)+(after?1:0), 0, id);
  if (ids.every((value,index)=>value===state.channels[index].id)) return;
  const rows = new Map(state.channels.map(c=>[c.id,c]));
  const slots = state.channels.map(c=>c.number).sort((a,b)=>Number(a)-Number(b));
  state.channels = ids.map((value,index)=>({...rows.get(value),number:slots[index]}));
  renderChannels();
  pendingChannelOrder = ids;
  ++channelOrderRevision;
  channelOrderStatus("Saving order and public numbers…");
  persistChannelOrder();
}
function clearChannelDropTarget() {
  document.querySelectorAll("#channel-list .drop-before,#channel-list .drop-after").forEach(card=>card.classList.remove("drop-before","drop-after"));
}
let channelPointerDrag = null;
function updateChannelDropTarget(event) {
  const target=document.elementFromPoint(event.clientX,event.clientY)?.closest("#channel-list [data-channel-card]");
  if(!target||target.dataset.channelCard===draggedChannel){clearChannelDropTarget();return null;}
  const rect=target.getBoundingClientRect(),columns=getComputedStyle($("#channel-list")).gridTemplateColumns.split(" ").length;
  const after=columns>1?event.clientX>rect.left+rect.width/2:event.clientY>rect.top+rect.height/2;
  clearChannelDropTarget();target.classList.add(after?"drop-after":"drop-before");
  if(event.clientY<90)window.scrollBy(0,-18);
  else if(event.clientY>innerHeight-65)window.scrollBy(0,18);
  return {id:target.dataset.channelCard,after};
}
$("#channel-list").addEventListener("pointerdown",event=>{
  const handle=event.target.closest("[data-channel-move]");
  if(!handle||event.button!==0)return;
  event.preventDefault();
  handle.focus({preventScroll:true});
  handle.setPointerCapture(event.pointerId);
  channelPointerDrag={id:handle.closest("[data-channel-card]").dataset.channelCard,handle,pointer:event.pointerId,x:event.clientX,y:event.clientY,moving:false,target:null};
});
$("#channel-list").addEventListener("pointermove",event=>{
  const drag=channelPointerDrag;
  if(!drag||event.pointerId!==drag.pointer)return;
  if(!drag.moving&&Math.hypot(event.clientX-drag.x,event.clientY-drag.y)<6)return;
  event.preventDefault();drag.moving=true;draggedChannel=drag.id;
  drag.handle.closest("[data-channel-card]").classList.add("dragging");
  drag.target=updateChannelDropTarget(event);
});
function finishChannelPointerDrag(event) {
  const drag=channelPointerDrag;
  if(!drag||event.pointerId!==drag.pointer)return;
  if(drag.handle.hasPointerCapture(drag.pointer))drag.handle.releasePointerCapture(drag.pointer);
  channelPointerDrag=null;draggedChannel="";
  clearChannelDropTarget();
  drag.handle.closest("[data-channel-card]")?.classList.remove("dragging");
  if(event.type!=="pointercancel"&&drag.moving&&drag.target)moveStudioChannel(drag.id,drag.target.id,drag.target.after);
}
$("#channel-list").addEventListener("pointerup",finishChannelPointerDrag);
$("#channel-list").addEventListener("pointercancel",finishChannelPointerDrag);
$("#channel-list").addEventListener("dragstart",event=>{
  const card=event.target.closest("[data-channel-card]");
  if(!card)return;
  draggedChannel=card.dataset.channelCard;
  event.dataTransfer.effectAllowed="move";
  event.dataTransfer.setData("text/plain",draggedChannel);
  card.classList.add("dragging");
});
$("#channel-list").addEventListener("dragend",()=>{
  draggedChannel="";
  clearChannelDropTarget();
  document.querySelectorAll("#channel-list .dragging").forEach(card=>card.classList.remove("dragging"));
});
$("#channel-list").addEventListener("dragover",event=>{
  const target=event.target.closest("[data-channel-card]");
  if(!target||!draggedChannel||target.dataset.channelCard===draggedChannel)return;
  event.preventDefault();event.dataTransfer.dropEffect="move";
  const rect=target.getBoundingClientRect(),columns=getComputedStyle($("#channel-list")).gridTemplateColumns.split(" ").length;
  const after=columns>1?event.clientX>rect.left+rect.width/2:event.clientY>rect.top+rect.height/2;
  clearChannelDropTarget();target.classList.add(after?"drop-after":"drop-before");
  if(event.clientY<90)window.scrollBy(0,-18);
  else if(event.clientY>innerHeight-65)window.scrollBy(0,18);
});
$("#channel-list").addEventListener("drop",event=>{
  event.preventDefault();
  const target=event.target.closest("[data-channel-card]");
  if(target&&draggedChannel)moveStudioChannel(draggedChannel,target.dataset.channelCard,target.classList.contains("drop-after"));
  draggedChannel="";clearChannelDropTarget();
});
$("#channel-list").addEventListener("keydown",event=>{
  const handle=event.target.closest("[data-channel-move]");
  if(!handle||!event.altKey||!["ArrowUp","ArrowDown"].includes(event.key))return;
  event.preventDefault();
  const id=handle.closest("[data-channel-card]").dataset.channelCard,index=state.channels.findIndex(c=>c.id===id);
  const next=index+(event.key==="ArrowUp"?-1:1),target=state.channels[next];
  if(!target)return;
  moveStudioChannel(id,target.id,event.key==="ArrowDown");
  document.querySelector(`[data-channel-card="${CSS.escape(id)}"] [data-channel-move]`)?.focus({preventScroll:true});
});
let checkingStatus = false;
window.addEventListener("pywebviewready", () => {
  const hide = $("#hide-studio");
  if (!window.pywebview?.api?.hide_studio || !hide) return;
  hide.hidden = false;
  if (/Linux/i.test(navigator.platform)) hide.textContent = "Minimize Studio";
  hide.onclick = () => {
    stopCreatorPreview();
    window.pywebview.api.hide_studio();
  };
});
setInterval(async()=>{
  if (document.hidden || checkingStatus) return;
  checkingStatus = true;
  try{
    const current=await api("/api/status?brief=1");
    if(state.version&&current.version!==state.version)location.reload();
    else if(current.config)renderSharingStatus(current.config);
    if($("#start.active, #channel-analytics.active"))renderBroadcasts(current.broadcasts);
    if (state.channels?.some(c => Date.parse(c.air_until) <= Date.now() && state.now_playing?.[c.id])) {
      await refresh();
    }
  } catch { /* The updater may temporarily stop the server while installing. */ }
  finally { checkingStatus = false; }
},4000);

// One navigation model for keyboard, PC gamepads, and television-style D-pads.
function controllerTargets(){const dialog=$("dialog[open]"),view=$(".view.active"),selector='button:not([disabled]),a[href],input:not([type="hidden"]):not([disabled]),select:not([disabled]),[tabindex]:not([tabindex="-1"])';const elements=dialog?[...dialog.querySelectorAll(selector)]:[...$(".studio-sidebar nav").querySelectorAll(selector),...(view?.querySelectorAll(selector)||[])];return elements.filter(element=>!element.hidden&&element.offsetParent!==null&&getComputedStyle(element).visibility!=="hidden")}
function moveControllerFocus(direction){const targets=controllerTargets();if(!targets.length)return;const current=targets.includes(document.activeElement)?document.activeElement:null;if(!current){targets[0].focus({preventScroll:true});targets[0].scrollIntoView({block:"nearest",inline:"nearest"});return}const origin=current.getBoundingClientRect(),ox=origin.left+origin.width/2,oy=origin.top+origin.height/2;let best=null,bestScore=Infinity;for(const target of targets){if(target===current)continue;const rect=target.getBoundingClientRect(),tx=rect.left+rect.width/2,ty=rect.top+rect.height/2,dx=tx-ox,dy=ty-oy,primary=direction==="left"?-dx:direction==="right"?dx:direction==="up"?-dy:dy,secondary=direction==="left"||direction==="right"?Math.abs(dy):Math.abs(dx);if(primary<=4)continue;const score=primary+secondary*2.25;if(score<bestScore){bestScore=score;best=target}}if(best){best.focus({preventScroll:true});best.scrollIntoView({behavior:"smooth",block:"nearest",inline:"nearest"})}}
function controllerBack(){const dialog=document.querySelector("dialog[open]");if(dialog){dialog.close();return}if(builderIsOpen()){if(builderStep===1&&!$("#builder-filters").hidden){setBuilderPanel("builder-filter-toggle","builder-filters",false);$("#builder-filter-toggle").focus();return}if(builderStep>0)setBuilderStep(builderStep-1);else cancelBuilder();return}showView("start");document.querySelector('nav button[data-view="start"]')?.focus()}
function controllerActivate(){const target=document.activeElement;if(!target||target===document.body)return;const item=target.closest("label.media-item");if(item){const input=item.querySelector('input[type="checkbox"]');input.checked=!input.checked;input.dispatchEvent(new Event("change",{bubbles:true}));return}target.click()}
document.addEventListener("keydown",event=>{const editable=event.target.matches?.('input:not([type="checkbox"]),textarea,select,[contenteditable="true"]');if(editable&&event.key!=="Escape")return;const direction={ArrowLeft:"left",ArrowRight:"right",ArrowUp:"up",ArrowDown:"down"}[event.key];if(direction){event.preventDefault();moveControllerFocus(direction)}else if((event.key==="Enter"||event.key===" ")&&document.activeElement?.matches?.('[tabindex]:not([tabindex="-1"]),.media-item input')){event.preventDefault();controllerActivate()}else if(event.key==="Escape"){event.preventDefault();controllerBack()}});
let gamepadState={},gamepadRepeat=0;
let gamepadFrame = 0;
function startGamepadPolling() {
  if (!gamepadFrame && !document.hidden && Array.from(navigator.getGamepads?.() || []).some(Boolean)) {
    gamepadFrame = requestAnimationFrame(pollGamepads);
  }
}
function pollGamepads(now){gamepadFrame=0;const pad=[...(navigator.getGamepads?.()||[])].find(Boolean);if(pad){const pressed={up:pad.buttons[12]?.pressed||pad.axes[1]<-.55,down:pad.buttons[13]?.pressed||pad.axes[1]>.55,left:pad.buttons[14]?.pressed||pad.axes[0]<-.55,right:pad.buttons[15]?.pressed||pad.axes[0]>.55,activate:pad.buttons[0]?.pressed,back:pad.buttons[1]?.pressed};for(const action of Object.keys(pressed)){const repeatable=["up","down","left","right"].includes(action),canRepeat=repeatable&&pressed[action]&&gamepadState[action]&&now-gamepadRepeat>190;if(pressed[action]&&(!gamepadState[action]||canRepeat)){if(repeatable){moveControllerFocus(action);gamepadRepeat=now}else if(action==="activate")controllerActivate();else if(action==="back")controllerBack()}}gamepadState=pressed}else gamepadState={};startGamepadPolling()}
window.addEventListener("gamepadconnected", startGamepadPolling);
document.addEventListener("visibilitychange", startGamepadPolling);
startGamepadPolling();
