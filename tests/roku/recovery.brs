' Off-device regression tests for the catalog and player callbacks.
sub main()
  a = {id: "alpha", playlist_url: "https://old.example/channels"}
  b = {id: "beta", playlist_url: "https://second.example/channels"}
  changed = {id: "alpha", playlist_url: "https://new.example/channels"}
  c = {id: "charlie", playlist_url: "https://third.example/channels"}
  cached = [a, b]
  fresh = [c, changed]
  merged = mergeStudioRows(cached, fresh, false)
  verify(merged.Count() = 3, "partial result keeps the missing studio and includes new studios")
  verify(merged[1].playlist_url = changed.playlist_url, "stable id accepts new public endpoint")
  verify(mergeStudioRows(cached, [], false).Count() = 2, "empty partial preserves cache")
  verify(mergeStudioRows(cached, [], true).Count() = 0, "complete empty removes registered studios")
  verify(mergeStudioRows(cached, fresh, true).Count() = 2, "complete snapshot removes individual unpublished studio")
  legacy = {playlist_url: changed.playlist_url}
  verify(mergeStudioRows([legacy], [changed], false).Count() = 1, "legacy URL matches upgraded registration")
  verify(mergeStudioRows(cached, [invalid, {}, {id: "bad"}], false).Count() = 2, "malformed rows preserve cached guide")

  movie = parseDeepLink({ContentID: "alpha:0123456789abcdef01234567", MediaType: "Movie"})
  verify(movie.kind = "movie" and movie.studioId = "alpha" and movie.itemId = "0123456789abcdef01234567", "movie link uses case-insensitive Roku input")
  live = parseDeepLink({contentId: "alpha:0123456789abcdef", mediaType: "livefeed"})
  verify(live.kind = "livefeed" and live.itemId = "0123456789abcdef", "live link resolves stable channel ID")
  verify(parseDeepLink({contentId: "https://example.test/live", mediaType: "livefeed"}) = invalid, "deep links cannot supply stream URLs")
  verify(parseDeepLink({contentId: "alpha:0123456789abcdef", mediaType: "movie"}) = invalid, "movie link rejects channel ID")
  verify(parseDeepLink({contentId: "alpha:0123456789abcdef", mediaType: "unknown"}) = invalid, "unsupported deep link returns home")
  verify(parseDeepLink({}) = invalid, "regular launch takes the home route")

  bookmarks = {
    entries: {},
    Read: function(key as string) as string
      if m.entries.DoesExist(key) then return m.entries[key]
      return ""
    end function,
    Write: function(key as string, value as string) as boolean
      if not m.entries.DoesExist(key) and m.entries.Count() >= 16 then return false
      m.entries[key] = value
      return true
    end function,
    Delete: function(key as string) as boolean
      return m.entries.Delete(key)
    end function,
    GetKeyList: function() as object
      return m.entries.Keys()
    end function,
    Flush: function() as boolean
      return true
    end function
  }
  bookmarkKey = movieBookmarkKey("alpha", "film|2000")
  verify(movieResumePosition(bookmarks, bookmarkKey, [{key: bookmarkKey, position: 35.5}]) = 35.5, "old shelf bookmarks still resume")
  writeMovieBookmark(bookmarks, bookmarkKey, 81.5, false, 1000)
  for index = 1 to 15
    writeMovieBookmark(bookmarks, movieBookmarkKey("alpha", "next" + index.ToStr()), 12.0, false, 2000)
  end for
  verify(movieResumePosition(bookmarks, bookmarkKey, []) = 81.5, "shelf eviction does not erase the bookmark")
  verify(movieResumePosition(bookmarks, movieBookmarkKey("beta", "film|2000"), []) = 0, "matching title at a different studio has its own bookmark")
  writeMovieBookmark(bookmarks, "too soon", 13.0, false, 1000 + 30 * 24 * 60 * 60)
  verify(movieResumePosition(bookmarks, bookmarkKey, []) = 81.5, "a full registry preserves 30 days of bookmarks")
  writeMovieBookmark(bookmarks, "new film", 16.0, false, 1001 + 30 * 24 * 60 * 60)
  verify(movieResumePosition(bookmarks, "new film", []) = 16, "a full registry can reclaim an expired bookmark")
  writeMovieBookmark(bookmarks, "new film", 16.0, true, 1002 + 30 * 24 * 60 * 60)
  verify(movieResumePosition(bookmarks, "new film", []) = 0, "a completed movie starts over")

  m.liveControls = {visible: false}
  m.liveControlsTimer = {}
  m.controlsIdleTimer = {}
  m.guide = {visible: false}
  m.video = {state: "buffering", content: {title: "QA"}, position: 15, visible: true}
  m.bufferTitle = {} : m.bufferDetails = {} : m.bufferPanel = {}
  m.progressTimer = {} : m.liveRetryTimer = {}
  m.programBoundaryTimer = {} : m.upcomingTimer = {}
  m.ejectingMovie = false : m.resolvingMovie = false : m.resolvingLive = false
  m.retryPending = false : m.waitingForVideo = false
  m.activeMovie = {title: "QA"}
  m.movieRetries = 0 : m.moviePosition = 15
  videoStateChanged()
  verify(m.waitingForVideo and m.progressTimer.control = "start", "post-start buffering arms a deadline")
  verify(m.video.disableScreenSaver, "movie buffering keeps the display awake")
  m.lastProgress = fakeClock(21)
  videoStateChanged()
  m.video.state = "playing"
  videoStateChanged()
  verify(m.lastProgress.TotalSeconds() = 21 and m.waitingForVideo, "alternating native state alone cannot extend deadline")
  checkPlaybackProgress()
  verify(m.retryPending and m.movieRetries = 1 and m.moviePosition = 15, "retry keeps last movie position")
  videoStateChanged()
  verify(m.movieRetries = 1, "late state event does not spend another retry")
  m.retryPending = false
  playbackTimedOut()
  verify(m.movieRetries = 2 and m.liveRetryTimer.duration = 4, "two retries with backoff")
  m.retryPending = false
  playbackTimedOut()
  verify(m.liveRetryTimer.control = "stop" and not m.retryPending, "exhausted retries stop")
  m.video.state = "paused"
  videoStateChanged()
  verify(not m.waitingForVideo and m.progressTimer.control = "stop", "pause cannot trigger stall recovery")
  verify(not m.video.disableScreenSaver, "pause releases the display")
  m.video.state = "playing" : m.video.position = 12 : m.moviePosition = 12
  videoStateChanged()
  m.lastProgress = fakeClock(18)
  m.video.position = 11.8 : trackPlaybackPosition()
  m.video.position = 12 : trackPlaybackPosition()
  verify(m.waitingForVideo and m.lastProgress.TotalSeconds() = 18, "backward jitter does not renew the watchdog")
  m.video.position = 45 : trackPlaybackPosition()
  verify(m.waitingForVideo and m.movieRetries = 2 and m.moviePosition = 12, "seek jump alone cannot clear retries")
  m.video.position = 45.5 : trackPlaybackPosition()
  verify(not m.waitingForVideo and m.moviePosition = 45.5 and m.lastProgress.TotalSeconds() = 0, "forward progress confirms recovery")
  for tick = 1 to 60
    m.video.position += 0.5
    trackPlaybackPosition()
  end for
  verify(m.movieRetries = 0, "30 seconds of sustained playback restores automatic retry budget")
  m.video.state = "buffering" : videoStateChanged()
  m.video.state = "playing" : videoStateChanged()
  m.video.position += 0.5 : trackPlaybackPosition()
  m.video.state = "buffering" : videoStateChanged()
  m.windowStarted = fakeClock(20) : m.windowMedia = 1 : m.lastProgress = fakeClock(2)
  checkPlaybackProgress()
  verify(m.movieRetries = 1 and m.retryPending, "frequent stalls with brief advances lower startup quality on retry")
  m.retryPending = false
  clearPlaybackDeadline()
  quality = {url: "https://example.test/vault/a.m3u8"}
  configureHls(quality, false, false)
  verify(quality.AdaptiveMaxStartBitrate = 800 and quality.MaxBandwidth = invalid, "movie permits upward adaptation after startup")
  configureHls(quality, true, true)
  verify(quality.AdaptiveMaxStartBitrate = 320 and quality.live, "live recovery uses a conservative startup hint")
  m.video.state = "playing"
  elapsed = {TotalSeconds: function() : return 21 : end function}
  m.lastProgress = elapsed
  m.liveItem = {title: "Live QA"}
  m.liveRetries = 0 : m.activeMovie = invalid
  videoStateChanged()
  verify(m.video.disableScreenSaver, "live playback keeps the display awake")
  checkPlaybackProgress()
  verify(m.liveRetries = 1 and m.retryPending, "silent stall while playing triggers a bounded live retry")
  m.retryPending = false : m.guide.visible = true
  checkPlaybackProgress()
  verify(m.liveRetries = 1 and not m.retryPending, "closed player ignores watchdog")
  m.guide.visible = false : m.video.state = "finished"
  m.liveItem.continuous = true : m.liveItem.airUntil = 1
  videoStateChanged()
  verify(m.bufferTitle.text = "BROADCAST FINISHED" and not m.retryPending, "scheduled sign-off ends live playback")
  m.liveItem.airUntil = 0
  videoStateChanged()
  verify(m.retryPending and m.liveRetries = 2, "unexpected end of continuous HLS reconnects")
  m.retryPending = false
  studioA = {key: "a", IsSameNode: function(other) : return m.key = other.key : end function}
  studioB = {key: "b", IsSameNode: studioA.IsSameNode}
  eventA = {node: studioA, GetRoSGNode: function() : return m.node : end function}
  eventB = {node: studioB, GetRoSGNode: eventA.GetRoSGNode}
  m.vaultTask = studioB : m.playlistTask = studioB : m.onAirGuideTask = studioB
  m.vault = {content: "B movies"} : m.channels = {content: "B channels"}
  vaultLoaded(eventA)
  playlistLoaded(eventA)
  verify(m.vault.content = "B movies" and m.channels.content = "B channels", "late responses cannot overwrite selected studio")
  m.guide.visible = false : m.resolvingLive = true : m.checkingOffline = false
  m.liveItem = {channelId: "ch2", title: "After School", url: "https://old.example/live/ch2"}
  onAirGuideLoaded(eventA)
  verify(m.resolvingLive, "late recovery response is ignored")
  channel = {channelId: "ch2", title: "After School", url: "https://new.example/live/ch2", streamFormat: "hls", continuous: true}
  guide = {rows: [channel], GetChildCount: function() : return m.rows.Count() : end function, GetChild: function(index) : return m.rows[index] : end function}
  studioB.content = guide : studioB.catalogAvailable = true
  m.video.state = "stopped"
  onAirGuideLoaded(eventB)
  verify(m.video.control = "play" and m.video.content.url = channel.url, "reconnects using channel ID on rotated route")
  verify(m.video.content.AdaptiveMaxStartBitrate = 320, "retuned channel keeps conservative startup on its refreshed route")
  m.resolvingLive = true
  guide.rows = []
  onAirGuideLoaded(eventB)
  verify(m.bufferTitle.text = "THIS CHANNEL IS OFFLINE", "confirmed unpublish stops reconnect")
  pilot = "registered.example.org=relay.example.org"
  stream = "https://registered.example.org/broadcast/alpha/master.m3u8?viewer=abc"
  verify(preferredRelayUrl(stream, pilot) = "https://relay.example.org/broadcast/alpha/master.m3u8?viewer=abc", "relay preserves media path and viewer lease")
  verify(preferredRelayUrl("https://registered.example.org/exports/guide.xml", pilot) = "https://registered.example.org/exports/guide.xml", "relay leaves guide on registered route")
  verify(preferredRelayUrl(stream, "other.example.org=relay.example.org") = stream, "relay stays scoped to the configured studio")
  m.home = {visible: false}
  m.guide.visible = true
  m.continuePage = {visible: false}
  m.vault = focusTarget(true)
  m.insertMovie = focusTarget(false)
  m.moreMovies = focusTarget(false)
  m.homeMenu = focusTarget(false)
  m.sideItems = focusTarget(false)
  m.studioPicker = focusTarget(false)
  m.liveControls = {visible: false}
  m.systemPage = {visible: false}
  m.favoritesPage = {visible: false}
  m.libraryPresentation = {visible: true}
  m.livePresentation = {visible: false}
  m.movieFilterButtons = []
  m.guideToolbar = []
  m.cinemaStudios = focusTarget(false)
  m.guideSchedule = focusTarget(false)
  m.guideSort = focusTarget(false)
  m.channels = focusTarget(false)
  m.channels.itemFocused = 0
  m.creators = focusTarget(false)
  m.updates = focusTarget(false)
  m.selectedMovie = {title: "QA"}
  verify(onKeyEvent("right", true) and m.insertMovie.focused, "Right from a selected tape reaches Insert Movie")
  m.vault.focused = false
  verify(onKeyEvent("left", true) and m.vault.focused, "Left from Insert Movie returns to the shelf")
  m.insertMovie.focused = false
  m.vault.focused = false
  m.channels.focused = true
  m.libraryPresentation.visible = false
  m.livePresentation.visible = true
  search = focusTarget(false)
  m.guideToolbar = [search, m.guideSort, m.guideSchedule]
  m.studioChips = focusTarget(false)
  verify(onKeyEvent("up", true) and m.guideSort.focused, "Up from the first channel reaches guide sorting")
  m.channels.focused = false
  verify(onKeyEvent("right", true) and m.guideSchedule.focused, "Right from sorting reaches Full Guide")
  m.guideSchedule.focused = false
  m.studioPicker.focused = false
  m.guideSort.focused = true
  verify(onKeyEvent("left", true) and search.focused, "Left from guide sorting reaches Search Guide")
  m.home.visible = true
  m.updates.focused = false
  focusSystemButton()
  verify(m.updates.focused, "Closing System on Home restores focus to the shared header control")
  m.top = {dialog: invalid, nodes: {}, findNode: function(id) : return m.nodes[id] : end function}
  browse = focusTarget(true)
  m.top.nodes.continueBrowse = browse
  m.home.visible = false
  m.continuePage.visible = true
  m.continueMovies = focusTarget(false)
  m.sideItems.focused = false
  verify(onKeyEvent("left", true) and m.sideItems.focused, "Empty Continue Watching has a working exit to the sidebar")
  m.home.visible = true
  m.continuePage.visible = false
  m.sideItems.focused = false
  m.homeWatch = focusTarget(true)
  m.homeLive = focusTarget(false)
  cinemaRows = [{studioId:"live-only",shortDescriptionLine2:""},{studioId:"cinema",shortDescriptionLine2:"https://studio.example/vault"}]
  verify(homeCinemaSource(cinemaRows,"live-only") = 1,"Home Movies chooses a Studio that actually shares movies")
  verify(homeCinemaSource(cinemaRows,"cinema") = 1,"Movie picks keep the originating Studio")
  ranked = rankHomeRows([{url:"quiet",homeScore:0},{url:"popular",homeScore:7}],"url","seed",{})
  verify(ranked[0].url = "popular", "Measured community plays lead the initial Home picks")
  held = {quiet:0,popular:1}
  stable = rankHomeRows([{url:"popular",homeScore:999},{url:"quiet",homeScore:0}],"url","seed",held)
  verify(stable[0].url = "quiet", "Later popularity refresh cannot move the user's Home selection")
  campaign = {creator_id:"studio",channel_id:"christmas",ends_at:"2026-12-26T04:00:00Z",ends_at_epoch_ms:1000000.0}
  holiday = {sourceStudioId:"studio",channelId:"christmas"}
  verify(homeCampaignChannel([holiday],[campaign],999) <> invalid,"Christmas is promoted through Christmas Day")
  verify(homeCampaignChannel([holiday],[campaign],1000) = invalid,"Cached Christmas campaign expires automatically")
  verify(onKeyEvent("left", true) and m.sideItems.focused, "Left from Watch Live reaches the sidebar")
  verify(onKeyEvent("back", true) and m.top.exitRequested, "Back from Home requests a normal app exit")
  movieUrl = "https://relay.example/studio/" + String(16, "a") + "/vault/" + String(24, "b") + ".m3u8"
  preview = moviePreviewUrl(movieUrl, "viewer", 37)
  verify(Instr(1, preview, "/studio/" + String(16,"a") + "/api/public/movie-art?type=Frame&id=") > 0, "Seek thumbnail retains its Studio relay scope")
  verify(Instr(1, preview, "&at=37&viewer=viewer") > 0, "Seek thumbnail carries target time and active viewer lease")
  verify(moviePreviewUrl("https://relay.example/exports/guide.xml", "viewer", 37) = "", "Guide URLs cannot become movie thumbnail requests")
  linked = parseDeepLink({mediaType:"live", contentId:"public-studio:" + String(16,"a")})
  verify(linked <> invalid and linked.kind = "livefeed", "Roku dashboard live media type opens a live-feed deep link")
  m.liveControls = {visible:false}
  showChannelBanner({})
  verify(not m.liveControls.visible, "Background playback metadata cannot reopen controls")
  m.liveControls.visible = true
  m.liveControlsTimer = {control:"start"}
  m.controlsIdleTimer = {control:"start"}
  m.seekPreview = {visible:false}
  m.activeMovie = invalid
  m.top.dialog = invalid
  m.guide.visible = false
  m.playbackInput = focusTarget(false)
  hideIdlePlaybackControls()
  verify(not m.liveControls.visible and m.playbackInput.focused, "Idle hides controls and restores remote playback focus")
  showChannelBanner({})
  verify(not m.liveControls.visible, "Later guide updates leave idle controls hidden")
  shelf = {itemFocused:1, content:fakeShelf(["a","b","c"]), jumpToItem:-1}
  stableListContent(shelf, fakeShelf(["b","c","a"]), "url")
  verify(shelf.jumpToItem = 0, "Home refresh keeps the same channel after reordering")
  shelf.itemFocused = 2
  stableListContent(shelf, fakeShelf(["new"]), "url")
  verify(shelf.jumpToItem = 0, "Removed shelf item clamps to an existing selection")
  m.top = {dialog:invalid, nodes:{favoritesBrowse:focusTarget(false)}, findNode:function(id) : return m.nodes[id] : end function}
  m.drawer = {visible:false}
  m.guide = {visible:true}
  m.favoritesPage = {visible:true}
  m.sideItems = focusTarget(false)
  m.favoriteChannels = focusTarget(true)
  m.favoriteChannels.itemFocused = 1
  m.favoriteChannels.content = fakeShelf(["a","b","c","d","e","f"])
  verify(not onKeyEvent("down",true), "Down inside a Favorites grid keeps navigating within its rows")
  m.favoriteChannels.itemFocused = 4
  verify(onKeyEvent("down",true) and m.top.nodes.favoritesBrowse.focused, "Only the last Favorites row exits to Browse")
  print "PASS Roku discovery and recovery"
end sub

function fakeShelf(urls as object) as object
  rows = []
  for each address in urls
    rows.Push({url:address})
  end for
  return {rows:rows, GetChildCount:function() : return m.rows.Count() : end function, GetChild:function(index) : if index < 0 or index >= m.rows.Count() then return invalid
    return m.rows[index]
  end function}
end function

function focusTarget(focused as boolean) as object
  return {focused: focused, visible: true, HasFocus: function() : return m.focused : end function, SetFocus: sub(value as boolean) : m.focused = value : end sub}
end function

function fakeClock(elapsed as integer) as object
  return {elapsed: elapsed, TotalSeconds: function() : return m.elapsed : end function, Mark: sub() : m.elapsed = 0 : end sub}
end function

sub verify(ok as boolean, label as string)
  if not ok
    print "FAILED: "; label
    stop
  end if
end sub
