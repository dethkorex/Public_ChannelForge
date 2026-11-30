sub init()
  device = CreateObject("roDeviceInfo")
  display = device.GetDisplaySize()
  m.displayWidth = display.w
  m.displayHeight = display.h
  m.osMajor = 0
  os = device.GetOSVersion()
  if os.major <> invalid then m.osMajor = Int(Val(os.major.ToStr()))
  m.guide = m.top.findNode("guide") : m.video = m.top.findNode("video") : m.creators = m.top.findNode("creators") : m.channels = m.top.findNode("channels") : m.vault = m.top.findNode("vault") : m.updates = m.top.findNode("updates") : m.status = m.top.findNode("status") : m.directoryTimer = m.top.findNode("directoryTimer")
  m.creators.observeField("itemSelected", "creatorSelected") : m.channels.observeField("itemSelected", "channelSelected") : m.vault.observeField("itemSelected", "vaultSelected") : m.updates.observeField("buttonSelected", "showSystem")
  m.home = m.top.findNode("home")
  m.livePresentation = m.top.findNode("livePresentation")
  m.libraryPresentation = m.top.findNode("libraryPresentation")
  m.homeLive = m.top.findNode("homeLive")
  m.homeCinema = m.top.findNode("homeCinema")
  m.homeContinue = m.top.findNode("homeContinue")
  m.continuePage = m.top.findNode("continuePage")
  m.continueMovies = m.top.findNode("continueMovies")
  m.homeContinue.observeField("buttonSelected", "showContinueWatching")
  m.continueMovies.observeField("itemSelected", "resumeSavedMovie")
  m.homeMenu = m.top.findNode("homeMenu")
  m.homeWatch = m.top.findNode("homeWatch")
  m.homeChannels = m.top.findNode("homeChannels")
  m.homeMovies = m.top.findNode("homeMovies")
  m.homeCategories = m.top.findNode("homeCategories")
  categories = CreateObject("roSGNode", "ContentNode")
  labels = ["Live TV", "Movies", "Anime", "Action", "Comedy", "Kids", "Favorites"]
  icons = ["TV", "VHS", "ANIME", "FX", "HA!", "KIDS", "FAV"]
  for index = 0 to labels.Count() - 1
    item = categories.CreateChild("ContentNode")
    item.title = labels[index] : item.shortDescriptionLine1 = icons[index]
  end for
  m.homeCategories.content = categories
  m.homeCategories.observeField("itemSelected", "selectHomeCategory")
  m.homeSeed = Rnd(1000000).ToStr()
  m.homeLiveRanks = {} : m.homeMovieRanks = {}
  m.homeCampaigns = []
  m.homeResumes = m.top.findNode("homeResumes")
  m.drawer = m.top.findNode("navigationDrawer")
  m.drawerItems = m.top.findNode("navigationItems")
  choices = CreateObject("roSGNode", "ContentNode")
  icons = ["home", "live", "cinema", "continue", "favorites", "system"]
  for each label in ["Home", "Live TV Guide", "Rewind Cinema", "Continue Watching", "Favorites", "System"]
    item = choices.CreateChild("ContentNode")
    item.title = label
    item.AddFields({active: label = "Home"})
    item.hdPosterUrl = "pkg:/images/nav-" + icons[choices.GetChildCount() - 1] + ".png"
  end for
  m.drawerItems.content = choices
  m.drawerItems.observeField("itemSelected", "drawerSelected")
  m.sideNavigation = m.top.findNode("sideNavigation")
  m.sideItems = m.top.findNode("sideItems")
  m.sideItems.content = choices.Clone(true)
  m.sideItems.observeField("itemSelected", "sideSelected")
  m.studioPicker = m.top.findNode("studioPicker")
  m.studioPicker.observeField("buttonSelected", "showStudioPicker")
  m.studioChips = m.top.findNode("studioChips")
  m.studioChips.observeField("rowItemSelected", "studioChipSelected")
  m.cinemaStudios = m.top.findNode("cinemaStudios")
  m.cinemaStudios.observeField("rowItemSelected", "cinemaStudioSelected")
  m.favoritesOnly = false
  m.favoritesPage = m.top.findNode("favoritesPage")
  m.favoriteChannels = m.top.findNode("favoriteChannels")
  m.favoriteChannels.observeField("itemSelected", "watchFavorite")
  m.top.findNode("favoritesBrowse").observeField("buttonSelected", "openLiveGuide")
  m.top.findNode("continueBrowse").observeField("buttonSelected", "openCinema")
  m.systemPage = m.top.findNode("systemPage")
  m.systemButtons = []
  for each id in ["systemUpdate", "systemDiagnostics"]
    m.systemButtons.Push(m.top.findNode(id))
  end for
  m.systemButtons[0].observeField("buttonSelected", "checkUpdates")
  m.systemButtons[1].observeField("buttonSelected", "showDiagnostics")
  m.top.findNode("systemQuality").observeField("buttonSelected", "showPlaybackQuality")
  m.top.findNode("systemPair").observeField("buttonSelected", "showPairing")
  m.playbackInput = m.top.findNode("playbackInput")
  m.seekPreview = m.top.findNode("seekPreview")
  m.seekTarget = invalid
  m.top.findNode("seekCommitTimer").observeField("fire", "commitMovieSeek")
  m.top.findNode("seekPreviewTimer").observeField("fire", "hideMoviePreview")
  m.top.findNode("seekFrame").observeField("loadStatus", "moviePreviewLoaded")
  m.liveControls = m.top.findNode("liveControls")
  m.liveControlButtons = []
  for each id in ["liveQuality", "liveUp", "liveDown", "liveGuide"]
    m.liveControlButtons.Push(m.top.findNode(id))
  end for
  m.liveControlButtons[0].observeField("buttonSelected", "showPlaybackQuality")
  m.liveControlButtons[1].observeField("buttonSelected", "liveChannelUp")
  m.liveControlButtons[2].observeField("buttonSelected", "liveChannelDown")
  m.liveControlButtons[3].observeField("buttonSelected", "returnFromLivePlayback")
  m.liveControlsTimer = m.top.findNode("liveControlsTimer")
  m.liveControlsTimer.observeField("fire", "refreshLiveControls")
  m.controlsIdleTimer = m.top.findNode("controlsIdleTimer")
  m.controlsIdleTimer.observeField("fire", "hideIdlePlaybackControls")
  m.homeWatch.observeField("buttonSelected", "watchHomeChannel")
  m.homeChannels.observeField("itemSelected", "watchHomeSelection")
  m.homeMovies.observeField("itemSelected", "selectHomeMovie")
  m.homeResumes.observeField("itemSelected", "resumeFromHome")
  m.guideSort = m.top.findNode("guideSort")
  m.guideSchedule = m.top.findNode("guideSchedule")
  m.guideSchedule.observeField("buttonSelected", "openGuideSchedule")
  m.guideSort.observeField("buttonSelected", "toggleGuideSort")
  m.guideToolbar = []
  for each id in ["scanChannels", "guideEarlier", "guideNow", "guideLater", "searchGuide", "guideSort", "guideSchedule"]
    m.guideToolbar.Push(m.top.findNode(id))
  end for
  m.top.findNode("scanChannels").observeField("buttonSelected", "refreshCatalog")
  m.top.findNode("guideEarlier").observeField("buttonSelected", "earlierGuide")
  m.top.findNode("guideNow").observeField("buttonSelected", "currentGuide")
  m.top.findNode("guideLater").observeField("buttonSelected", "laterGuide")
  m.top.findNode("searchGuide").observeField("buttonSelected", "searchGuide")
  m.guideSearch = ""
  m.guideScrollX = 0
  m.studioGuides = {}
  m.additionalGuideTasks = []
  m.guideStudioFilter = ""
  selectCatalogPresentation(false, false)
  m.sortByRating = false
  m.navigationTick = m.top.findNode("navigationTick")
  m.homeLive.observeField("buttonSelected", "showHomeInfo")
  m.homeAllChannels = m.top.findNode("homeAllChannels")
  m.homeAllChannels.observeField("buttonSelected", "openLiveGuide")
  m.homeCinema.observeField("buttonSelected", "openHomeCinema")
  m.homeMenu.observeField("buttonSelected", "toggleDrawer")
  m.programArt = m.top.findNode("programArt")
  m.channels.observeField("itemFocused", "updateGuideArtwork")
  m.homeLive.SetFocus(true)
  m.directoryTimer.observeField("fire", "refreshCatalog") : m.directoryTimer.control = "start"
  m.liveRetryTimer = m.top.findNode("liveRetryTimer")
  m.liveRetryTimer.observeField("fire", "resumePlayback")
  appInfo = CreateObject("roAppInfo")
  m.relayRoute = appInfo.GetValue("channelforge_relay_route")
  installedVersion = appInfo.GetValue("channelforge_version")
  if installedVersion = "" then installedVersion = appInfo.GetVersion()
  if Right(installedVersion, 2) = ".0" then installedVersion = Left(installedVersion, Len(installedVersion) - 2)
  m.updateButtonLabel = "Alpha Version " + installedVersion
  m.updates.text = m.updateButtonLabel
  m.progressTimer = m.top.findNode("progressTimer")
  m.progressTimer.observeField("fire", "checkPlaybackProgress")
  m.upcomingTimer = m.top.findNode("upcomingTimer")
  m.upcomingTimer.observeField("fire", "showUpcomingBanner")
  m.programBoundaryTimer = m.top.findNode("programBoundaryTimer")
  m.programBoundaryTimer.observeField("fire", "scheduleNextProgram")
  m.video.observeField("state", "videoStateChanged")
  m.video.observeField("position", "trackPlaybackPosition")
  m.bannerTimer = m.top.findNode("bannerTimer")
  m.bannerTimer.observeField("fire", "hideChannelBanner")
  m.bufferPanel = m.top.findNode("buffering")
  m.bufferTitle = m.top.findNode("bufferTitle")
  m.bufferDetails = m.top.findNode("bufferDetails")
  m.insertMovie = m.top.findNode("insertMovie")
  m.insertMovie.observeField("buttonSelected", "insertSelectedMovie")
  m.moreMovies = m.top.findNode("moreMovies")
  m.moreMovies.observeField("buttonSelected", "loadMoreMovies")
  m.movieFilters = {q: "", decade: "", genre: "", rating: "", kids_only: "0"}
  m.movieFilterButtons = []
  for index = 0 to 6
    button = m.top.findNode("movieDecade" + index.ToStr())
    button.observeField("buttonSelected", "movieDecadeSelected")
    m.movieFilterButtons.Push(button)
  end for
  for each id in ["movieSearch", "movieGenre", "movieRating", "movieKids"]
    m.movieFilterButtons.Push(m.top.findNode(id))
  end for
  m.top.findNode("movieSearch").observeField("buttonSelected", "searchMovies")
  m.top.findNode("movieGenre").observeField("buttonSelected", "chooseMovieGenre")
  m.top.findNode("movieRating").observeField("buttonSelected", "chooseMovieRating")
  m.top.findNode("movieKids").observeField("buttonSelected", "toggleKidsMovies")
  m.tapeTimer = m.top.findNode("tapeTimer")
  m.tapeTimer.observeField("fire", "tapeMotionDone")
  m.ejectingMovie = false
  m.activeMovie = invalid
  m.liveItem = invalid
  m.liveProgramStop = 0
  m.checkingOffline = false
  m.liveRetries = 0
  m.waitingForVideo = false
  m.retryPending = false
  m.resolvingLive = false
  m.resolvingMovie = false
  m.upcomingDue = false
  m.upcomingShown = false
  m.catalogLoading = false
  m.launchComplete = false
  m.deepLinkTimer = m.top.findNode("deepLinkTimer")
  m.deepLinkTimer.observeField("fire", "deepLinkTimedOut")
  m.top.observeField("deepLinkRequest", "deepLinkRequested")
  m.top.observeField("memoryPressure", "releaseOffscreenArtwork")
  m.creatorUrl = ""
  m.creatorId = ""
  m.movieKeys = {}
  m.pairBase = CreateObject("roRegistrySection", "ChannelForge").Read("creator_url")
  m.qualityKbps = Int(Val(CreateObject("roRegistrySection", "ChannelForge").Read("quality_kbps")))
  refreshCatalog()
end sub
sub releaseOffscreenArtwork()
  ' These textures are restored from current catalog data when their pages open.
  ' Do not discard the current playback, guide, bookmarks, or Studio routes.
  if not m.home.visible then m.top.findNode("homeArt").uri = ""
  if not m.livePresentation.visible then m.programArt.uri = ""
  if not m.seekPreview.visible then m.top.findNode("seekFrame").uri = ""
end sub
sub refreshCatalog()
  if m.guide.visible and not m.home.visible then updateGuideArtwork()
  if m.guide.visible then m.status.text = "Refreshing public creator studios…"
  requestCatalog()
end sub
sub showHome()
  activateNavigation(0)
  cancelDeepLink()
  playMenuSound()
  m.continuePage.visible = false
  restoreFullGuide()
  m.home.visible = true
  selectCatalogPresentation(false, false)
  if m.homeWatch <> invalid then updateHomeFeature()
  m.homeLive.SetFocus(true)
  completeAppLaunch()
end sub
sub toggleDrawer()
  playMenuSound()
  m.drawer.visible = not m.drawer.visible
  if m.drawer.visible then m.drawerItems.SetFocus(true) else m.homeMenu.SetFocus(true)
end sub
sub drawerSelected()
  choice = m.drawerItems.itemSelected
  m.drawer.visible = false
  navigatePage(choice)
end sub
sub sideSelected()
  navigatePage(m.sideItems.itemSelected)
end sub
sub navigatePage(choice as integer)
  m.systemPage.visible = false
  m.favoritesPage.visible = false
  activateNavigation(choice)
  if choice = 0 then showHome()
  if choice = 1 then openLiveGuide()
  if choice = 2 then openCinema()
  if choice = 3 then showContinueWatching()
  if choice = 4 then showFavorites()
  if choice = 5 then showSystem()
end sub
sub showStudioPicker()
  if m.creators.content = invalid or m.creators.content.GetChildCount() = 0 then refreshCatalog() : return
  panel = viewerDialog()
  panel.title = "Choose a Studio"
  options = []
  for each creator in m.creators.content.GetChildren(-1, 0)
    options.Push(creator.title)
  end for
  options.Push("Scan for channels")
  options.Push("Close")
  panel.buttons = options
  panel.observeField("buttonSelected", "studioPicked")
  presentDialog(panel)
end sub
sub activateNavigation(choice as integer)
  for each list in [m.sideItems, m.drawerItems]
    for index = 0 to list.content.GetChildCount() - 1
      list.content.GetChild(index).active = index = choice
    end for
    list.jumpToItem = choice
  end for
end sub
sub studioPicked()
  if m.top.dialog = invalid then return
  choice = m.top.dialog.buttonSelected
  m.top.dialog = invalid
  if m.creators.content = invalid then return
  if choice < m.creators.content.GetChildCount()
    restoreFullGuide()
    m.creators.jumpToItem = choice
    loadCreator(choice)
  else if choice = m.creators.content.GetChildCount()
    refreshCatalog()
  end if
  m.studioPicker.SetFocus(true)
end sub
sub renderStudioChips()
  root = CreateObject("roSGNode", "ContentNode")
  row = root.CreateChild("ContentNode")
  all = row.CreateChild("ContentNode")
  all.title = "ALL STUDIOS"
  all.AddFields({studioFilter: "", active: m.guideStudioFilter = ""})
  if m.creators.content <> invalid
    for each creator in m.creators.content.GetChildren(-1, 0)
      chip = row.CreateChild("ContentNode")
      chip.title = creator.title
      key = studioKey(creator)
      chip.AddFields({studioFilter: key, active: m.guideStudioFilter = key})
    end for
  end if
  m.studioChips.content = root
  cinema = CreateObject("roSGNode", "ContentNode")
  row = cinema.CreateChild("ContentNode")
  if m.creators.content <> invalid
    for index = 0 to m.creators.content.GetChildCount() - 1
      creator = m.creators.content.GetChild(index)
      if creator.shortDescriptionLine2 <> ""
        chip = row.CreateChild("ContentNode")
        chip.title = creator.title
        chip.AddFields({creatorIndex: index, active: creator.url = m.creatorUrl})
      end if
    end for
  end if
  m.cinemaStudios.content = cinema
end sub
sub cinemaStudioSelected()
  if m.cinemaStudios.content = invalid then return
  position = m.cinemaStudios.rowItemSelected
  item = m.cinemaStudios.content.GetChild(0).GetChild(position[1])
  if item = invalid then return
  loadCreator(item.creatorIndex)
  renderStudioChips()
  m.vault.SetFocus(true)
end sub
sub studioChipSelected()
  if m.studioChips.content = invalid then return
  position = m.studioChips.rowItemSelected
  row = m.studioChips.content.GetChild(0)
  item = row.GetChild(position[1])
  if item = invalid then return
  m.guideStudioFilter = item.studioFilter
  applyGuideSort()
  renderStudioChips()
  m.channels.SetFocus(true)
end sub
sub restoreFullGuide()
  if not m.favoritesOnly then return
  m.favoritesOnly = false
  if m.guideRows = invalid then return
  root = CreateObject("roSGNode", "ContentNode")
  for each channel in m.guideRows
    root.AppendChild(channel.Clone(true))
  end for
  m.channels.content = root
end sub
sub showFavorites()
  activateNavigation(4)
  restoreFullGuide()
  m.home.visible = false
  m.continuePage.visible = false
  selectCatalogPresentation(false, false)
  m.favoritesPage.visible = true
  favorites = CreateObject("roRegistrySection", "ChannelForgeFavorites")
  root = CreateObject("roSGNode", "ContentNode")
  if m.guideRows <> invalid
    for each channel in m.guideRows
      if favorites.Read(channelFavoriteKey(channel)) = "1"
        feature = guideFeature(channel)
        item = channel.Clone(true)
        item.hdPosterUrl = feature.artwork
        item.shortDescriptionLine1 = feature.title
        item.AddFields({progress: feature.fraction})
        root.AppendChild(item)
      end if
    end for
  end if
  m.favoriteChannels.content = root
  m.top.findNode("favoriteStatus").text = "Select a channel to watch live"
  if root.GetChildCount() = 0 then m.top.findNode("favoriteStatus").text = "Press * on a channel in the guide to save it here."
  m.top.findNode("favoritesBrowse").SetFocus(true)
  if root.GetChildCount() > 0 then m.favoriteChannels.SetFocus(true)
end sub
sub watchFavorite()
  if m.favoriteChannels.content = invalid or m.channels.content = invalid then return
  item = m.favoriteChannels.content.GetChild(m.favoriteChannels.itemSelected)
  if item = invalid then return
  for index = 0 to m.channels.content.GetChildCount() - 1
    if m.channels.content.GetChild(index).url = item.url then playChannel(index) : return
  end for
  m.channels.content.AppendChild(item.Clone(true))
  playChannel(m.channels.content.GetChildCount() - 1)
end sub
function channelFavoriteKey(channel as object) as string
  id = channel.url
  if channel.channelId <> invalid and channel.channelId <> "" then id = channel.channelId
  studio = m.creatorId
  if channel.sourceStudioId <> invalid and channel.sourceStudioId <> "" then studio = channel.sourceStudioId
  return studio + ":" + id
end function
sub toggleChannelFavorite()
  if m.channels.content = invalid then return
  channel = m.channels.content.GetChild(m.channels.itemFocused)
  if channel = invalid then return
  favorites = CreateObject("roRegistrySection", "ChannelForgeFavorites")
  key = channelFavoriteKey(channel)
  if favorites.Read(key) = "1"
    favorites.Delete(key)
    m.status.text = "Removed from favorites"
  else
    favorites.Write(key, "1")
    m.status.text = "Added to favorites  ·  Find it in the left menu"
  end if
  favorites.Flush()
  if m.favoritesOnly then showFavorites()
end sub
sub watchHomeChannel()
  if m.homePickUrl <> invalid then playHomeUrl(m.homePickUrl)
end sub
sub watchHomeSelection()
  if m.homeChannels.content = invalid then return
  row = m.homeChannels.content.GetChild(m.homeChannels.itemSelected)
  if row <> invalid then playHomeUrl(row.url)
end sub
sub playHomeUrl(address as string)
  cancelDeepLink()
  m.guideStudioFilter = ""
  restoreFullGuide()
  applyGuideSort()
  if m.channels.content = invalid then return
  for index = 0 to m.channels.content.GetChildCount() - 1
    if m.channels.content.GetChild(index).url = address
      m.home.visible = false
      playChannel(index)
      return
    end if
  end for
end sub
sub showHomeInfo()
  if m.homePickUrl = invalid or m.homePickUrl = "" then openLiveGuide() : return
  dialog = CreateObject("roSGNode", "Dialog")
  dialog.title = m.top.findNode("homeTitle").text
  dialog.message = m.homeSummaryText
  dialog.buttons = ["Watch Live", "Open Guide", "Close"]
  dialog.observeField("buttonSelected", "homeInfoSelected")
  m.top.dialog = dialog
end sub
sub homeInfoSelected(event as object)
  choice = event.GetData()
  m.top.dialog = invalid
  if choice = 0 then watchHomeChannel()
  if choice = 1 then openLiveGuide()
  if choice = 2 then m.homeLive.SetFocus(true)
end sub
sub selectHomeCategory()
  index = m.homeCategories.itemSelected
  if index = 0 then openLiveGuide() : return
  if index = 6 then showFavorites() : return
  m.movieFilters = {q: "", decade: "", genre: "", rating: "", kids_only: "0"}
  if index = 2 then m.movieFilters.genre = "Anime"
  if index = 3 then m.movieFilters.genre = "Action"
  if index = 4 then m.movieFilters.genre = "Comedy"
  if index = 5 then m.movieFilters.kids_only = "1"
  m.top.findNode("movieKids").text = "Kids only · 16 & under"
  if index = 5 then m.top.findNode("movieKids").text = "✓ Kids only · 16 & under"
  openCinema()
  if not ensureHomeCinema(m.creatorId) then reloadMovieFilters()
end sub
function homeCinemaSource(rows as object, wanted as string) as integer
  first = -1
  for index = 0 to rows.Count() - 1
    row = rows[index]
    if row.shortDescriptionLine2 <> invalid and row.shortDescriptionLine2 <> ""
      if first < 0 then first = index
      if row.studioId = wanted then return index
    end if
  end for
  return first
end function
function ensureHomeCinema(wanted as string) as boolean
  if m.creators.content = invalid then return false
  index = homeCinemaSource(m.creators.content.GetChildren(-1, 0), wanted)
  if index < 0 then return false
  if m.creators.content.GetChild(index).url = m.creatorUrl then return false
  loadCreator(index)
  return true
end function
sub openHomeCinema()
  openCinema()
  ensureHomeCinema(m.creatorId)
end sub
sub openGuideSchedule()
  if m.channels.content = invalid then return
  index = m.channels.itemFocused
  if index < 0 then index = 0
  m.scheduleChannel = m.channels.content.GetChild(index)
  if m.scheduleChannel = invalid then return
  if m.scheduleHour = invalid then m.scheduleHour = 0
  showGuideSchedule()
end sub
sub earlierGuide()
  if m.scheduleHour = invalid then m.scheduleHour = 0
  if m.scheduleHour > 0 then m.scheduleHour--
  applyGuideSort()
end sub
sub currentGuide()
  m.scheduleHour = 0
  m.guideScrollX = 0
  m.top.findNode("guideScrollContent").translation = [0, 0]
  applyGuideSort()
  updateGuideArtwork()
  m.channels.SetFocus(true)
end sub
sub laterGuide()
  if m.scheduleHour = invalid then m.scheduleHour = 0
  if m.scheduleHour < 12 then m.scheduleHour++
  applyGuideSort()
end sub
sub searchGuide()
  panel = CreateObject("roSGNode", "KeyboardDialog")
  panel.title = "Search guide"
  panel.text = m.guideSearch
  panel.buttons = ["Search", "Clear", "Cancel"]
  panel.observeField("buttonSelected", "guideSearchSelected")
  presentDialog(panel)
end sub
sub guideSearchSelected()
  if m.top.dialog = invalid then return
  choice = m.top.dialog.buttonSelected
  text = LCase(m.top.dialog.text.Trim())
  m.top.dialog = invalid
  if choice = 2 then return
  m.guideSearch = ""
  if choice = 0 then m.guideSearch = text
  applyGuideSort()
end sub
sub showGuideSchedule()
  channel = m.scheduleChannel
  now = CreateObject("roDateTime").AsSeconds()
  start = now + m.scheduleHour * 3600
  finish = start + 3600
  text = ""
  for each program in channel.programs
    if program.type <> "interstitial" and program.start_epoch_ms <> invalid and program.stop_epoch_ms <> invalid and program.title <> invalid
      if program.start_epoch_ms / 1000# < finish and program.stop_epoch_ms / 1000# > start
        clock = CreateObject("roDateTime")
        clock.FromSeconds(Int(program.start_epoch_ms / 1000#))
        clock.ToLocalTime()
        text += clock.GetHours().ToStr() + ":" + Right("0" + clock.GetMinutes().ToStr(), 2) + "  " + Left(program.title, 68) + Chr(10)
        if Len(text) > 190 then exit for
      end if
    end if
  end for
  if text = "" then text = "No programs listed for this time."
  panel = viewerDialog()
  panel.title = channel.title + "  •  " + m.scheduleHour.ToStr() + "h ahead"
  panel.message = text
  panel.buttons = ["Previous hour", "Next hour", "Now", "Close"]
  panel.observeField("buttonSelected", "guideScheduleSelected")
  presentDialog(panel)
end sub
sub guideScheduleSelected()
  if m.top.dialog = invalid then return
  choice = m.top.dialog.buttonSelected
  m.top.dialog = invalid
  if choice = 0 and m.scheduleHour > 0 then m.scheduleHour--
  if choice = 1 and m.scheduleHour < 12 then m.scheduleHour++
  if choice = 2 then m.scheduleHour = 0
  if choice = 3 then m.guideSchedule.SetFocus(true) else showGuideSchedule()
end sub
sub selectHomeMovie()
  if m.homeMovies.content = invalid then return
  item = m.homeMovies.content.GetChild(m.homeMovies.itemSelected)
  if item = invalid then return
  openCinema()
  if item.savedStudioId <> invalid then ensureHomeCinema(item.savedStudioId)
  revealMovie(item)
end sub
sub openLiveGuide()
  activateNavigation(1)
  cancelDeepLink()
  completeAppLaunch()
  m.top.signalBeacon("EPGLaunchInitiate")
  playMenuSound()
  m.continuePage.visible = false
  restoreFullGuide()
  m.home.visible = false
  selectCatalogPresentation(false, true)
  m.channels.SetFocus(true)
  updateGuideArtwork()
  m.top.signalBeacon("EPGLaunchComplete")
end sub
sub openCinema()
  activateNavigation(2)
  cancelDeepLink()
  completeAppLaunch()
  playMenuSound()
  m.continuePage.visible = false
  restoreFullGuide()
  m.home.visible = false
  selectCatalogPresentation(true, true)
  m.vault.SetFocus(true)
end sub
sub selectCatalogPresentation(cinema as boolean, showControls as boolean)
  if m.systemPage <> invalid then m.systemPage.visible = false
  if m.favoritesPage <> invalid then m.favoritesPage.visible = false
  if m.livePresentation <> invalid then m.livePresentation.visible = not cinema
  if m.libraryPresentation <> invalid then m.libraryPresentation.visible = cinema
  if m.guideSchedule <> invalid then m.guideSchedule.visible = showControls and not cinema
  if m.guideSort <> invalid then m.guideSort.visible = showControls and not cinema
  if m.sideNavigation <> invalid then m.sideNavigation.visible = true
  if m.studioPicker <> invalid then m.studioPicker.visible = false
end sub
sub playMenuSound()
  if m.navigationTick <> invalid and m.navigationTick.state <> "playing" then m.navigationTick.control = "play"
end sub
sub showSystem()
  activateNavigation(5)
  playMenuSound()
  m.home.visible = false
  m.continuePage.visible = false
  selectCatalogPresentation(false, false)
  m.systemPage.visible = true
  m.systemButtons[0].SetFocus(true)
end sub
sub showPlaybackQuality()
  panel = viewerDialog()
  panel.title = "Playback quality"
  panel.message = "Lower the quality when a channel or movie buffers."
  panel.buttons = ["HQ · up to 720p", "Balanced · 480p / 1 Mbps", "Data Saver · 270p / 0.4 Mbps", "Close"]
  panel.observeField("buttonSelected", "playbackQualitySelected")
  presentDialog(panel)
end sub
sub showAdvancedSystem()
  panel = viewerDialog()
  panel.title = "Advanced"
  panel.buttons = ["Playback quality", "Pair a Studio", "Close"]
  panel.observeField("buttonSelected", "advancedSystemSelected")
  presentDialog(panel)
end sub
sub advancedSystemSelected()
  if m.top.dialog = invalid then return
  choice = m.top.dialog.buttonSelected
  m.top.dialog = invalid
  if choice = 0 then showPlaybackQuality()
  if choice = 1 then showPairing()
end sub
sub showLivePlaybackControls()
  hideChannelBanner()
  m.liveControls.visible = true
  m.bannerTimer.control = "stop"
  refreshLiveControls()
  m.liveControlButtons[0].SetFocus(true)
  m.liveControlsTimer.control = "start"
  restartControlsIdleTimer()
end sub
sub restartControlsIdleTimer()
  m.controlsIdleTimer.control = "stop"
  m.controlsIdleTimer.control = "start"
end sub
sub hideIdlePlaybackControls()
  if not m.liveControls.visible then return
  if m.top.dialog <> invalid or (m.activeMovie <> invalid and m.video.state = "paused") or m.seekPreview.visible
    restartControlsIdleTimer()
    return
  end if
  hideLiveControls()
  if not m.guide.visible then m.playbackInput.SetFocus(true)
end sub
sub refreshLiveControls()
  if m.activeMovie <> invalid
    m.top.findNode("liveChannel").text = "REWIND CINEMA"
    m.top.findNode("liveTitle").text = m.activeMovie.title
    m.top.findNode("liveNext").text = movieTimeLabel(m.moviePosition) + "  |  Rewind / Fast forward  |  Play/Pause"
    m.liveControlButtons[1].text = "−30s"
    m.liveControlButtons[2].text = "Pause"
    if m.video.state = "paused" then m.liveControlButtons[2].text = "Resume"
    m.liveControlButtons[3].text = "Eject"
    quality = "HQ"
    if m.qualityKbps = 1000 then quality = "Balanced"
    if m.qualityKbps = 400 then quality = "Data Saver"
    m.liveControlButtons[0].text = "Quality · " + quality
    fraction = 0
    if m.activeMovie.length > 0 then fraction = m.moviePosition / m.activeMovie.length
    if fraction > 1 then fraction = 1
    m.top.findNode("liveProgress").width = 1000 * fraction
    return
  end if
  if m.liveItem = invalid then hideLiveControls() : return
  m.liveControlButtons[1].text = "CH +"
  m.liveControlButtons[2].text = "CH −"
  m.liveControlButtons[3].text = "Guide"
  feature = guideFeature(m.liveItem)
  m.top.findNode("liveChannel").text = "LIVE NOW  ·  CH " + m.liveItem.shortDescriptionLine1 + "  ·  " + m.liveItem.title
  m.top.findNode("liveTitle").text = feature.title
  m.top.findNode("liveProgress").width = 1000 * feature.fraction
  m.top.findNode("liveNext").text = ""
  now = CreateObject("roDateTime").AsSeconds()
  for each program in m.liveItem.programs
    if program.type <> "interstitial" and program.start_epoch_ms <> invalid and program.start_epoch_ms / 1000# > now
      m.top.findNode("liveNext").text = "UP NEXT  ·  " + program.title
      exit for
    end if
  end for
  quality = "HQ"
  if m.qualityKbps = 1000 then quality = "Balanced"
  if m.qualityKbps = 400 then quality = "Data Saver"
  m.liveControlButtons[0].text = "Quality · " + quality
end sub
sub hideLiveControls()
  if m.seekPreview <> invalid and m.seekPreview.visible then hideMoviePreview()
  m.liveControls.visible = false
  m.liveControlsTimer.control = "stop"
  m.controlsIdleTimer.control = "stop"
end sub
sub liveChannelUp()
  if m.activeMovie <> invalid then seekMovie(-30) : return
  stepLiveChannel(1)
end sub
sub liveChannelDown()
  if m.activeMovie <> invalid then toggleMoviePause() : return
  stepLiveChannel(-1)
end sub
sub stepLiveChannel(direction as integer)
  if m.liveItem = invalid or m.channels.content = invalid then return
  keepControls = m.liveControls.visible
  index = 0
  for position = 0 to m.channels.content.GetChildCount() - 1
    if m.channels.content.GetChild(position).url = m.liveItem.url then index = position : exit for
  end for
  playChannel(index + direction)
  if keepControls
    refreshLiveControls()
    button = 1
    if direction < 0 then button = 2
    m.liveControlButtons[button].SetFocus(true)
  end if
end sub
sub returnFromLivePlayback()
  if m.activeMovie <> invalid then animateTape(false) : return
  hideLiveControls()
  releaseLiveViewer()
  finishDiagnosticStall()
  m.liveItem = invalid
  m.retryPending = false
  m.resolvingLive = false
  cancelContentTask(m.onAirGuideTask)
  m.onAirGuideTask = invalid
  clearPlaybackDeadline()
  m.liveRetryTimer.control = "stop"
  m.upcomingTimer.control = "stop"
  m.programBoundaryTimer.control = "stop"
  m.video.control = "stop"
  m.video.visible = false
  m.guide.visible = true
  m.bufferPanel.visible = false
  hideChannelBanner()
  m.channels.SetFocus(true)
end sub
sub playbackQualitySelected()
  if m.top.dialog = invalid then return
  choice = m.top.dialog.buttonSelected
  m.top.dialog = invalid
  if choice < 0 or choice > 2
    if m.liveControls.visible then m.liveControlButtons[0].SetFocus(true)
    return
  end if
  picks = [0, 1000, 400]
  if m.qualityKbps = picks[choice]
    if m.liveControls.visible then m.liveControlButtons[0].SetFocus(true)
    return
  end if
  m.qualityKbps = picks[choice]
  registry = CreateObject("roRegistrySection", "ChannelForge")
  registry.Write("quality_kbps", m.qualityKbps.ToStr())
  registry.Flush()
  if m.guide.visible
    focusSystemButton()
  else if m.activeMovie <> invalid and not m.ejectingMovie
    if m.video.position > 0 then m.moviePosition = m.video.position
    restartMovie()
  else if m.liveItem <> invalid
    restartLive()
  end if
end sub
sub focusSystemButton()
  if not m.guide.visible or m.continuePage.visible then return
  m.updates.SetFocus(true)
end sub
sub showDiagnostics()
  playMenuSound()
  panel = viewerDialog()
  panel.title = "Playback diagnostics"
  panel.message = "Player state: " + m.video.state + Chr(10) + "Live retries: " + m.liveRetries.ToStr()
  if m.movieRetries <> invalid then panel.message = panel.message + Chr(10) + "Movie retries: " + m.movieRetries.ToStr()
  if m.diagnosticClock <> invalid
    panel.message += Chr(10) + "Playback ID " + m.viewerLease + Chr(10) + "Route " + m.diagnosticPath
    panel.message += Chr(10) + "Buffer events " + m.diagnosticStalls.ToStr() + " for " + diagnosticStallTime().ToStr() + " ms"
    if m.diagnosticFirst >= 0 then panel.message += Chr(10) + "First playback progress " + m.diagnosticFirst.ToStr() + " ms"
  end if
  panel.buttons = ["Close"]
  panel.observeField("buttonSelected", "dismissDiagnostics")
  presentDialog(panel)
end sub
sub resetPlaybackDiagnostics(kind as string)
  m.viewerLease = ""
  for digit = 1 to 32
    m.viewerLease += Mid("0123456789abcdef", Rnd(16), 1)
  end for
  m.diagnosticClock = CreateObject("roTimespan")
  m.diagnosticKind = kind
  m.diagnosticPath = "unknown"
  m.diagnosticFirst = -1
  m.diagnosticStalls = 0
  m.diagnosticStallMs = 0
  m.diagnosticBuffer = invalid
  m.diagnosticPosition = 0
end sub
function diagnosticStallTime() as integer
  elapsed = m.diagnosticStallMs
  if m.diagnosticBuffer <> invalid then elapsed += m.diagnosticBuffer.TotalMilliseconds()
  return elapsed
end function
sub finishDiagnosticStall()
  if m.diagnosticBuffer = invalid then return
  m.diagnosticStallMs = diagnosticStallTime()
  m.diagnosticBuffer = invalid
end sub
sub dismissDiagnostics()
  m.top.dialog = invalid
  focusSystemButton()
end sub
function savedMovies() as object
  registry = CreateObject("roRegistrySection", "ChannelForge")
  raw = registry.Read("movie_history")
  if raw <> ""
    rows = ParseJson(raw)
    if type(rows) = "roArray" then return rows
  end if
  return []
end function
sub saveMoviePosition(completed as boolean)
  if m.activeMovie = invalid then return
  if not completed and m.moviePosition <= 0 then return
  movie = m.activeMovie
  key = movieBookmarkKey(m.movieStudioId, movie.movieKey)
  time = CreateObject("roDateTime")
  writeMovieBookmark(CreateObject("roRegistrySection", "ChannelForgePlayheads"), key, m.moviePosition, completed, time.AsSeconds())
  rows = []
  if not completed
    rows.Push({key: key, movieKey: movie.movieKey, studioId: m.movieStudioId,
        title: movie.title, url: movie.url, poster: movie.hdPosterUrl, position: m.moviePosition, length: movie.length})
  end if
  for each previous in savedMovies()
    if previous.key <> key and rows.Count() < 12 then rows.Push(previous)
  end for
  registry = CreateObject("roRegistrySection", "ChannelForge")
  registry.Write("movie_history", FormatJson(rows))
  registry.Flush()
end sub
function resumePositionFor(studioId as string, movieKey as string) as dynamic
  key = movieBookmarkKey(studioId, movieKey)
  return movieResumePosition(CreateObject("roRegistrySection", "ChannelForgePlayheads"), key, savedMovies())
end function
sub showContinueWatching()
  activateNavigation(3)
  cancelDeepLink()
  completeAppLaunch()
  m.home.visible = false
  m.continuePage.visible = true
  selectCatalogPresentation(false, false)
  root = CreateObject("roSGNode", "ContentNode")
  for each row in savedMovies()
    if row.position > 0 and row.url <> ""
      item = root.CreateChild("ContentNode")
      item.AddFields({movieKey: row.movieKey, savedStudioId: row.studioId, resumePosition: row.position, progress: 0.0})
      item.title = row.title
      item.url = row.url
      item.streamFormat = "hls"
      item.hdPosterUrl = row.poster
      if row.length <> invalid then item.length = row.length
      item.shortDescriptionLine1 = "• Resume at " + movieTimeLabel(row.position)
    end if
  end for
  m.continueMovies.content = root
  label = m.top.findNode("continueStatus")
  if root.GetChildCount() > 0
    label.text = "Select a movie to resume"
    m.continueMovies.SetFocus(true)
  else
    label.text = "No unfinished movies yet. Press Back to return home."
    m.top.findNode("continueBrowse").SetFocus(true)
  end if
end sub
sub resumeFromHome()
  if m.homeResumes.content = invalid then return
  item = m.homeResumes.content.GetChild(m.homeResumes.itemSelected)
  if item = invalid then return
  m.home.visible = false
  startCinemaMovie(item, item.resumePosition, item.savedStudioId, false)
end sub
function movieTimeLabel(position as float) as string
  seconds = Int(position)
  minutes = Int(seconds / 60)
  remainder = (seconds MOD 60).ToStr()
  if Len(remainder) < 2 then remainder = "0" + remainder
  return minutes.ToStr() + ":" + remainder
end function
sub resumeSavedMovie()
  item = m.continueMovies.content.GetChild(m.continueMovies.itemSelected)
  if item = invalid then return
  startCinemaMovie(item, item.resumePosition, item.savedStudioId, false)
end sub
sub updateGuideArtwork()
  if m.libraryPresentation <> invalid and m.libraryPresentation.visible then return
  if m.home.visible or not m.guide.visible or m.channels.content = invalid then return
  index = m.channels.itemFocused
  if index < 0 then index = 0
  if index >= m.channels.content.GetChildCount() then return
  channel = m.channels.content.GetChild(index)
  feature = guideFeature(channel)
  m.top.findNode("programTitle").text = feature.title
  source = channel.title
  if channel.sourceStudioName <> invalid and channel.sourceStudioName <> "" then source = channel.sourceStudioName
  caption = source + "  •  CH " + channel.shortDescriptionLine1
  if channel.channelRating <> invalid and channel.channelRating <> "" then caption += "  •  " + channel.channelRating
  m.top.findNode("programChannel").text = caption
  m.top.findNode("programProgress").width = feature.fraction * 875
  if m.programArt.uri <> feature.artwork then m.programArt.uri = feature.artwork
end sub
function guideFeature(channel as object) as object
  result = {title: channel.title, artwork: channel.hdPosterUrl, thumbnail: channel.hdPosterUrl, summary: "", fraction: 0.0}
  now = CreateObject("roDateTime").AsSeconds()
  if m.guide.visible and not m.home.visible and channel.guideMoment <> invalid then now = channel.guideMoment
  for each program in channel.programs
    if program.type <> "interstitial" and program.start_epoch_ms <> invalid and program.stop_epoch_ms <> invalid
      start = program.start_epoch_ms / 1000# : finish = program.stop_epoch_ms / 1000#
      if start <= now and now < finish
        if program.title <> invalid then result.title = program.title
        if program.summary <> invalid then result.summary = program.summary
        if program.thumbnail_url <> invalid then result.thumbnail = program.thumbnail_url
        for each art in [program.backdrop_url, program.series_poster_url, program.poster_url]
          if art <> invalid and art <> "" then result.artwork = art : exit for
        end for
        result.fraction = (now - start) / (finish - start)
        exit for
      end if
    end if
  end for
  return result
end function
function rankHomeRows(rows as object, key as string, seed as string, held as object) as object
  ranked = []
  for each row in rows
    score = 0
    if row.homeScore <> invalid then score = row.homeScore
    identity = seed + ":" + row[key]
    tie = 0.0
    for index = 1 to Len(identity)
      tie = (tie * 31 + Asc(Mid(identity, index, 1))) MOD 1000003
    end for
    ranked.Push({priority: -score + tie / 1000003#, identity: row[key], item: row})
  end for
  ranked.SortBy("priority")
  for each row in ranked
    if not held.DoesExist(row.identity) then held[row.identity] = held.Count()
    row.position = held[row.identity]
  end for
  ranked.SortBy("position")
  result = []
  for each row in ranked
    result.Push(row.item)
  end for
  return result
end function
function homeCampaignChannel(rows as object, campaigns as dynamic, now as double) as dynamic
  if type(campaigns) <> "roArray" then return invalid
  for each campaign in campaigns
    if type(campaign) = "roAssociativeArray" and GetInterface(campaign.ends_at, "ifString") <> invalid
      expiry = CreateObject("roDateTime")
      valid = CreateObject("roRegex", "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", "")
      if valid.IsMatch(campaign.ends_at)
        finish = 0.0
        if campaign.ends_at_epoch_ms <> invalid
          finish = campaign.ends_at_epoch_ms / 1000#
        else
          expiry.FromISO8601(campaign.ends_at)
          finish = expiry.AsSeconds()
        end if
        if now < finish
          for each row in rows
            if row.sourceStudioId = campaign.creator_id and row.channelId = campaign.channel_id then return row
          end for
        end if
      end if
    end if
  end for
  return invalid
end function
sub updateHomeFeature()
  resumes = CreateObject("roSGNode", "ContentNode")
  titles = {}
  for each row in savedMovies()
    if row.position > 0 and row.url <> "" and row.title <> "" and not titles.DoesExist(row.movieKey)
      titles[row.movieKey] = true
      item = resumes.CreateChild("ContentNode")
      item.AddFields({movieKey: row.movieKey, resumePosition: row.position, savedStudioId: row.studioId, progress: 0.0})
      item.url = row.url
      item.title = row.title
      item.hdPosterUrl = row.poster
      item.streamFormat = "hls"
      item.shortDescriptionLine1 = "Resume at " + movieTimeLabel(row.position)
      if resumes.GetChildCount() >= 3 then exit for
    end if
  end for
  stableListContent(m.homeResumes, resumes, "url")
  m.homeResumes.visible = resumes.GetChildCount() > 0
  m.homeContinue.visible = m.homeResumes.visible
  m.top.findNode("homeResumeHeading").visible = m.homeResumes.visible
  m.top.findNode("homeResumeAccent").visible = m.homeResumes.visible
  rows = []
  if m.guideRows <> invalid then rows = m.guideRows
  if rows.Count() = 0 and m.channels.content <> invalid then rows = m.channels.content.GetChildren(-1, 0)
  rows = rankHomeRows(rows, "url", m.homeSeed, m.homeLiveRanks)
  pick = invalid
  if rows.Count() > 0 then pick = rows[0]
  promo = homeCampaignChannel(rows, m.homeCampaigns, CreateObject("roDateTime").AsSeconds())
  if promo <> invalid then pick = promo
  m.homeWatch.visible = pick <> invalid
  m.homeAllChannels.visible = rows.Count() > 0
  previews = CreateObject("roSGNode", "ContentNode")
  popular = false
  for each channel in rows
    display = guideFeature(channel)
    item = previews.CreateChild("ContentNode")
    item.title = display.title
    episode = Instr(1, item.title, " · ")
    if episode > 1 then item.title = Left(item.title, episode - 1)
    item.url = channel.url
    item.hdPosterUrl = display.thumbnail
    if item.hdPosterUrl = "" then item.hdPosterUrl = display.artwork.Replace("size=backdrop", "size=poster")
    item.shortDescriptionLine1 = channel.title + " · CH " + channel.shortDescriptionLine1
    item.AddFields({progress: display.fraction})
    if channel.homeScore <> invalid then popular = popular or channel.homeScore > 0
    if previews.GetChildCount() >= 5 then exit for
  end for
  stableListContent(m.homeChannels, previews, "url")
  m.top.findNode("homeLiveHeading").text = "Discover Live TV"
  if popular then m.top.findNode("homeLiveHeading").text = "The Community Is Watching"
  m.homePickUrl = ""
  m.homeSummaryText = "Explore Rewind Cinema and live community channels."
  if pick <> invalid
    m.homePickUrl = pick.url
    feature = guideFeature(pick)
    m.top.findNode("homeEyebrow").text = "LIVE NOW · COMMUNITY TV"
    if promo <> invalid then m.top.findNode("homeEyebrow").text = "CHRISTMAS SPOTLIGHT · LIVE"
    title = feature.title
    episode = Instr(1, title, " · ")
    if episode > 1 then title = Left(title, episode - 1)
    m.top.findNode("homeTitle").text = title
    m.top.findNode("homeProgress").width = 780 * feature.fraction
    m.top.findNode("homeCaption").text = pick.title + " · CH " + pick.shortDescriptionLine1
    m.homeSummaryText = feature.summary
    if promo <> invalid then m.homeSummaryText = "Holiday movies and specials. A little Christmas magic, live."
    if m.homeSummaryText = "" then m.homeSummaryText = "Tune in with the community. Find your next favorite."
    m.top.findNode("homeArt").uri = feature.artwork
  else
    m.top.findNode("homeEyebrow").text = "THE COMMUNITY DIAL"
    m.top.findNode("homeTitle").text = "Your next favorite is waiting."
    m.top.findNode("homeCaption").text = "Explore Rewind Cinema while live Studios reconnect."
    m.top.findNode("homeArt").uri = ""
    m.top.findNode("homeProgress").width = 0
  end if
  m.top.findNode("homeSummary").text = m.homeSummaryText
end sub
sub requestCatalog()
  if m.catalogLoading then return
  m.catalogLoading = true
  task = CreateObject("roSGNode", "CatalogTask") : task.url = "https://channelforge-vps.tailb58ce4.ts.net/directory/v1/catalog" : task.fallbackUrl = "https://raw.githubusercontent.com/dethkorex/Public_ChannelForge/main/directory/catalog.json" : task.observeField("content", "catalogLoaded")
  if m.directoryRows <> invalid
    task.previousRows = m.directoryRows
    task.hasPrevious = true
  end if
  m.catalogTask = task
  task.control = "run"
end sub
sub catalogLoaded(event as object)
  if not currentTask(event, m.catalogTask) then return
  m.catalogLoading = false
  m.directoryRows = m.catalogTask.rows
  if type(m.catalogTask.homeCampaigns) = "roArray" then m.homeCampaigns = m.catalogTask.homeCampaigns
  root = event.GetData()
  if m.pairBase <> "" then addPaired(root, m.pairBase)
  m.creators.content = root
  loadHomeMovies()
  renderStudioChips()
  if m.deepLink <> invalid
    if m.deepLink.phase <> "directory" then return
    if openLinkedStudio(root) then return
    showHome()
  end if
  selected = -1
  wantedStudio = ""
  if not m.guide.visible and m.liveItem <> invalid and m.liveItem.sourceStudioId <> invalid then wantedStudio = m.liveItem.sourceStudioId
  for index = 0 to root.GetChildCount() - 1
    creator = root.GetChild(index)
    if wantedStudio <> ""
      if studioKey(creator) = wantedStudio then selected = index
    else if (m.creatorId <> "" and creator.studioId = m.creatorId) or creator.url = m.creatorUrl
      selected = index
    end if
  end for
  if selected < 0 and not m.guide.visible then closeRemovedStudio()
  if root.GetChildCount() > 0
    if selected < 0 then selected = 0
    m.creators.jumpToItem = selected
    if m.guide.visible
      loadCreator(selected)
      collectOtherStudioGuides(selected)
    else if m.resolvingMovie and m.activeMovie <> invalid and not m.ejectingMovie
      m.resolvingMovie = false
      refreshMovieAddress(m.activeMovie, m.movieStudioId)
      restartMovie()
    else if m.resolvingLive
      creator = root.GetChild(selected)
      if creator.statusUrl <> invalid and creator.statusUrl <> ""
        m.guideStatusUrl = creator.statusUrl + "?guide=brief"
        refreshOnAirGuide()
      else
        m.resolvingLive = false
        restartLive()
      end if
    else if m.liveItem <> invalid and not m.retryPending and m.video.state = "playing"
      refreshOnAirGuide()
    end if
    return
  end if
  clearStudio()
  m.guideRows = []
  updateHomeFeature()
  if m.catalogTask.stale
    m.status.text = "Directory unavailable. Retrying automatically."
  else
    m.status.text = "No studios are registered."
  end if
  if not m.home.visible and not m.continuePage.visible then m.updates.SetFocus(true)
end sub
function currentTask(event as object, task as dynamic) as boolean
  if task = invalid then return false
  return event.GetRoSGNode().IsSameNode(task)
end function
sub cancelContentTask(task as dynamic)
  if task = invalid then return
  task.unobserveField("content")
  task.control = "stop"
end sub
sub clearStudio()
  cancelContentTask(m.playlistTask)
  cancelContentTask(m.vaultTask)
  cancelContentTask(m.onAirGuideTask)
  m.playlistTask = invalid
  m.vaultTask = invalid
  m.onAirGuideTask = invalid
  m.channels.content = invalid
  m.vault.content = invalid
  m.selectedMovie = invalid
  m.movieKeys = {}
  m.creatorUrl = ""
  m.creatorId = ""
  m.guideStatusUrl = ""
  m.top.findNode("movieDetails").visible = false
  m.moreMovies.visible = false
end sub
sub closeRemovedStudio()
  hideLiveControls()
  releaseLiveViewer()
  finishDiagnosticStall()
  m.liveItem = invalid
  m.resolvingLive = false
  m.resolvingMovie = false
  m.retryPending = false
  m.activeMovie = invalid
  m.guide.visible = true
  m.video.control = "stop"
  m.video.visible = false
  m.bufferPanel.visible = false
  m.liveRetryTimer.control = "stop"
  m.upcomingTimer.control = "stop"
  m.programBoundaryTimer.control = "stop"
  m.tapeTimer.control = "stop"
  m.top.findNode("tapeMotion").visible = false
  m.ejectingMovie = false
  clearPlaybackDeadline()
  hideChannelBanner()
end sub
sub showPairing()
  dialog = CreateObject("roSGNode", "KeyboardDialog")
  dialog.title = "Optional direct Creator pairing"
  dialog.message = "Normally public studios appear automatically. Enter a Creator HTTPS URL only when direct recovery is needed."
  dialog.buttons = ["PAIR", "CANCEL"]
  dialog.observeField("buttonSelected", "pairingSelected")
  presentDialog(dialog)
end sub
sub pairingSelected()
  dialog = m.top.dialog
  if dialog = invalid then return
  if dialog.buttonSelected = 0
    base = dialog.text.Trim()
    while right(base, 1) = "/"
      base = left(base, len(base) - 1)
    end while
    suffix = "/api/public/channels"
    if len(base) > len(suffix) and right(base, len(suffix)) = suffix then base = left(base, len(base) - len(suffix))
    if left(base, 8) <> "https://"
      dialog.message = "Pairing URLs must begin with https://. Check the address and retry."
      return
    else
      registry = CreateObject("roRegistrySection", "ChannelForge")
      registry.Write("creator_url", base)
      registry.Flush()
      dialog.close = true
      connectPaired(base)
      return
    end if
  end if
  dialog.close = true
  focusSystemButton()
end sub
sub connectPaired(base as string)
  m.pairBase = base
  root = m.creators.content
  if root = invalid then root = CreateObject("roSGNode", "ContentNode")
  index = addPaired(root, base)
  m.creators.content = root
  m.creators.jumpToItem = index
  m.home.visible = false
  m.studioPicker.SetFocus(true)
  loadCreator(index)
end sub
function addPaired(root as object, base as string) as integer
  for index = 0 to root.GetChildCount() - 1
    if root.GetChild(index).url = base + "/exports/channels.m3u" then return index
  end for
  creator = root.CreateChild("ContentNode")
  creator.title = "Paired Creator"
  creator.description = "Direct secure pairing"
  creator.url = base + "/exports/channels.m3u"
  creator.AddField("statusUrl", "string", false)
  creator.statusUrl = base + "/api/public/channels"
  creator.shortDescriptionLine2 = base + "/api/public/vault"
  return root.GetChildCount() - 1
end function
sub creatorSelected()
  cancelDeepLink()
  loadCreator(m.creators.itemSelected)
end sub
sub loadCreator(index as integer)
  if m.creators.content = invalid then return
  creator = m.creators.content.GetChild(index)
  if creator = invalid then return
  id = ""
  if creator.studioId <> invalid then id = creator.studioId
  switched = m.creatorUrl <> creator.url or m.creatorId <> id
  if switched and (id = "" or m.creatorId <> id) then clearStudio()
  m.creatorId = id
  m.creatorUrl = creator.url
  m.status.text = "Loading " + creator.title + "…"
  task = CreateObject("roSGNode", "PlaylistTask") : task.url = creator.url
  task.sourceStudio = creator
  m.guideStatusUrl = ""
  if creator.statusUrl <> invalid and creator.statusUrl <> ""
    task.fallbackUrl = creator.url
    task.url = creator.statusUrl + "?guide=extended"
    task.onlineCatalog = true
    m.guideStatusUrl = creator.statusUrl + "?guide=brief"
  end if
  cancelContentTask(m.playlistTask)
  task.observeField("content", "playlistLoaded")
  m.playlistTask = task
  task.control = "run"
  if switched or m.vault.content = invalid
    m.selectedMovie = invalid
    m.top.findNode("movieDetails").visible = false
    m.top.findNode("movieEmpty").visible = true
    m.moreMovies.visible = false
    cancelContentTask(m.vaultTask)
    vaultTask = CreateObject("roSGNode", "VaultTask") : vaultTask.url = creator.shortDescriptionLine2 : vaultTask.observeField("content", "vaultLoaded")
    vaultTask.filters = m.movieFilters
    m.vaultTask = vaultTask
    vaultTask.control = "run"
  end if
end sub
sub loadHomeMovies()
  if m.creators.content = invalid then return
  rows = m.creators.content.GetChildren(-1, 0)
  ranks = {}
  rows = rankHomeRows(rows, "url", m.homeSeed, ranks)
  sources = [] : signature = ""
  for each creator in rows
    if creator.shortDescriptionLine2 <> ""
      sources.Push({id: studioKey(creator), url: creator.shortDescriptionLine2})
      signature += creator.shortDescriptionLine2 + Chr(10)
      if sources.Count() >= 4 then exit for
    end if
  end for
  now = CreateObject("roDateTime").AsSeconds()
  if signature = m.homeCatalogKey and m.homeCatalogAt <> invalid
    if now - m.homeCatalogAt < 300 then return
  end if
  m.homeCatalogKey = signature : m.homeCatalogAt = now
  cancelContentTask(m.homeVaultTask)
  task = CreateObject("roSGNode", "HomeCatalogTask")
  task.sources = sources : task.seed = m.homeSeed
  task.observeField("content", "homeVaultLoaded")
  m.homeVaultTask = task : task.control = "run"
end sub
sub homeVaultLoaded(event as object)
  if not currentTask(event, m.homeVaultTask) then return
  content = m.homeVaultTask.content
  if content = invalid then return
  choices = rankHomeRows(content.GetChildren(-1, 0), "movieKey", m.homeSeed, m.homeMovieRanks)
  root = CreateObject("roSGNode", "ContentNode")
  popular = false
  for each item in choices
    root.AppendChild(item.Clone(true))
    popular = popular or item.homeScore > 0
    if root.GetChildCount() >= 5 then exit for
  end for
  m.top.findNode("homeRewindHeading").text = "Discover a Movie"
  if popular then m.top.findNode("homeRewindHeading").text = "Popular in Rewind"
  stableListContent(m.homeMovies, root, "movieKey")
end sub
sub vaultLoaded(event as object)
  if not currentTask(event, m.vaultTask) then return
  if not m.vaultTask.loaded
    m.moreMovies.text = "RETRY MOVIES"
    m.moreMovies.visible = true
    return
  end if
  if m.vaultTask.offset = 0
    m.movieGenres = m.vaultTask.genres
    m.movieRatings = m.vaultTask.ratings
    if m.movieFilters.kids_only = "1"
      m.status.text = "Kids only · known ratings through age 16"
    else
      m.status.text = m.vaultTask.total.ToStr() + " movies"
    end if
    genre = "All genres"
    rating = "All ratings"
    if m.movieFilters.genre <> "" then genre = m.movieFilters.genre
    if m.movieFilters.rating <> "" then rating = m.movieFilters.rating
    m.top.findNode("movieGenre").text = genre
    m.top.findNode("movieRating").text = rating
  end if
  if m.vaultTask.offset = 0 or m.vault.content = invalid
    m.vault.content = m.vaultTask.content
    m.movieKeys = {}
    for index = 0 to m.vault.content.GetChildCount() - 1
      m.movieKeys[m.vault.content.GetChild(index).movieKey] = true
    end for
  else
    current = m.vault.content
    page = m.vaultTask.content
    for index = 0 to page.GetChildCount() - 1
      movie = page.GetChild(index)
      if not m.movieKeys.DoesExist(movie.movieKey)
        m.movieKeys[movie.movieKey] = true
        entry = current.CreateChild("ContentNode")
        entry.AddFields({movieKey: movie.movieKey})
        if movie.landscapeArtwork <> invalid then entry.AddFields({landscapeArtwork: movie.landscapeArtwork})
        entry.title = movie.title
        entry.hdPosterUrl = movie.hdPosterUrl
        entry.description = movie.description
        entry.url = movie.url
        entry.streamFormat = movie.streamFormat
        entry.length = movie.length
        entry.shortDescriptionLine1 = movie.shortDescriptionLine1
      end if
    end for
    if m.guide.visible and not m.home.visible and m.moreMovies.HasFocus() and (m.libraryPresentation = invalid or m.libraryPresentation.visible) then m.vault.SetFocus(true)
  end if
  m.moreMovies.visible = m.vaultTask.nextOffset > 0
  m.moreMovies.text = "MORE MOVIES"
end sub
sub loadMoreMovies()
  if m.vaultTask = invalid then return
  offset = m.vaultTask.offset
  if m.vaultTask.loaded then offset = m.vaultTask.nextOffset
  if offset < 0 then return
  m.moreMovies.visible = false
  task = CreateObject("roSGNode", "VaultTask")
  task.url = m.vaultTask.url
  task.filters = m.movieFilters
  cancelContentTask(m.vaultTask)
  task.offset = offset
  task.observeField("content", "vaultLoaded")
  m.vaultTask = task
  task.control = "run"
end sub
sub movieDecadeSelected(event as object)
  values = ["", "60s", "70s", "80s", "90s", "2000s", "recent"]
  index = Int(Val(Mid(event.GetRoSGNode().id, 12)))
  m.movieFilters.decade = values[index]
  reloadMovieFilters()
end sub
sub searchMovies()
  panel = CreateObject("roSGNode", "KeyboardDialog")
  panel.title = "Search movies"
  panel.text = m.movieFilters.q
  panel.buttons = ["Search", "Clear", "Cancel"]
  panel.observeField("buttonSelected", "movieSearchSelected")
  presentDialog(panel)
end sub
sub movieSearchSelected()
  if m.top.dialog = invalid then return
  choice = m.top.dialog.buttonSelected
  value = m.top.dialog.text.Trim()
  m.top.dialog = invalid
  if choice = 2 then return
  m.movieFilters.q = ""
  if choice = 0 then m.movieFilters.q = Left(value, 240)
  reloadMovieFilters()
end sub
sub chooseMovieGenre()
  chooseMovieMetadata("genre")
end sub
sub chooseMovieRating()
  chooseMovieMetadata("rating")
end sub
sub toggleKidsMovies()
  button = m.top.findNode("movieKids")
  if m.movieFilters.kids_only = "1"
    m.movieFilters.kids_only = "0"
    button.text = "Kids only · 16 & under"
    button.accent = ""
  else
    m.movieFilters.kids_only = "1"
    button.text = "✓ Kids only · 16 & under"
    button.accent = "green"
  end if
  reloadMovieFilters()
end sub
sub chooseMovieMetadata(kind as string)
  if m.vaultTask = invalid then return
  m.movieFilterKind = kind
  options = m.movieGenres
  title = "All genres"
  if kind = "rating" then options = m.movieRatings : title = "All ratings"
  if options = invalid then options = []
  m.movieMetadataChoices = [""]
  buttons = [title]
  for each value in options
    m.movieMetadataChoices.Push(value)
    buttons.Push(value)
  end for
  buttons.Push("Cancel")
  panel = viewerDialog()
  panel.title = title
  panel.buttons = buttons
  panel.observeField("buttonSelected", "movieMetadataSelected")
  presentDialog(panel)
end sub
sub movieMetadataSelected()
  if m.top.dialog = invalid then return
  choice = m.top.dialog.buttonSelected
  m.top.dialog = invalid
  if choice >= m.movieMetadataChoices.Count() then return
  m.movieFilters[m.movieFilterKind] = m.movieMetadataChoices[choice]
  reloadMovieFilters()
end sub
sub reloadMovieFilters()
  if m.vaultTask = invalid then return
  task = CreateObject("roSGNode", "VaultTask")
  task.url = m.vaultTask.url
  task.filters = m.movieFilters
  task.observeField("content", "vaultLoaded")
  cancelContentTask(m.vaultTask)
  m.vaultTask = task
  m.selectedMovie = invalid
  m.vault.content = CreateObject("roSGNode", "ContentNode")
  m.top.findNode("movieDetails").visible = false
  m.moreMovies.visible = false
  m.status.text = "Finding movies…"
  task.control = "run"
end sub
sub playlistLoaded(event as object)
  if not currentTask(event, m.playlistTask) then return
  m.lastGuideUrl = m.creatorUrl
  firstGuide = m.channels.content = invalid
  storeStudioGuide(m.playlistTask)
  if m.homeWatch <> invalid then updateHomeFeature()
  m.status.text = m.playlistTask.content.GetChildCount().ToStr() + " channels ready"
  if m.catalogTask <> invalid and m.catalogTask.stale then m.status.text += " • Directory incomplete"
  if m.playlistTask.stale then m.status.text = "Studio unavailable. No channels ready."
  ' Network results never move focus out of a menu/toolbar the viewer is using.
  updateGuideArtwork()
  playLinkedChannel()
end sub
function studioKey(creator as object) as string
  if creator.studioId <> invalid and creator.studioId <> "" then return creator.studioId
  return creator.url
end function
sub collectOtherStudioGuides(selected as integer)
  for each task in m.additionalGuideTasks
    cancelContentTask(task)
  end for
  m.additionalGuideTasks = []
  m.guideQueue = []
  m.guideQueueNext = 0
  m.guideLoadsActive = 0
  for index = 0 to m.creators.content.GetChildCount() - 1
    if index <> selected then m.guideQueue.Push(m.creators.content.GetChild(index))
  end for
  pumpStudioGuides()
end sub
sub pumpStudioGuides()
  while m.guideLoadsActive < 3 and m.guideQueueNext < m.guideQueue.Count()
    creator = m.guideQueue[m.guideQueueNext]
    m.guideQueueNext++
    task = CreateObject("roSGNode", "PlaylistTask")
    task.sourceStudio = creator
    task.url = creator.url
    if creator.statusUrl <> invalid and creator.statusUrl <> ""
      task.fallbackUrl = creator.url
      task.url = creator.statusUrl + "?guide=extended"
      task.onlineCatalog = true
    end if
    task.observeField("content", "additionalGuideLoaded")
    m.additionalGuideTasks.Push(task)
    m.guideLoadsActive++
    task.control = "run"
  end while
end sub
sub additionalGuideLoaded(event as object)
  task = event.GetRoSGNode()
  accepted = false
  for each pending in m.additionalGuideTasks
    if task.IsSameNode(pending) then accepted = true : exit for
  end for
  if not accepted then return
  task.unobserveField("content")
  storeStudioGuide(task)
  m.guideLoadsActive--
  pumpStudioGuides()
end sub
sub storeStudioGuide(task as object)
  if task.sourceStudio = invalid or task.content = invalid then return
  creator = task.sourceStudio
  m.studioGuides[studioKey(creator)] = {creator: creator, content: task.content}
  m.guideRows = []
  for each source in m.creators.content.GetChildren(-1, 0)
    snapshot = m.studioGuides[studioKey(source)]
    if snapshot <> invalid
      for each channel in snapshot.content.GetChildren(-1, 0)
        item = channel.Clone(true)
        item.AddFields({sourceStudioId: studioKey(source), sourceStudioName: source.title, sourceStatusUrl: source.statusUrl})
        m.guideRows.Push(item)
      end for
    end if
  end for
  if m.channels.content = invalid then m.channels.content = CreateObject("roSGNode", "ContentNode")
  numbered = []
  for each row in m.guideRows
    numbered.Push({position: Val(row.shortDescriptionLine1), item: row})
  end for
  numbered.SortBy("position")
  m.guideRows = []
  for each row in numbered
    m.guideRows.Push(row.item)
  end for
  applyGuideSort()
  updateHomeFeature()
end sub
sub toggleGuideSort()
  m.sortByRating = not m.sortByRating
  m.guideSort.text = "SORT: CHANNEL"
  if m.sortByRating then m.guideSort.text = "SORT: RATING"
  applyGuideSort()
end sub
sub applyGuideSort()
  root = m.channels.content
  if root = invalid or m.guideRows = invalid then return
  ordered = []
  if m.sortByRating
    for rank = 1 to 10
      for each channel in m.guideRows
        if channel.ratingRank = rank then ordered.Push(channel)
      end for
    end for
  else
    ordered = m.guideRows
  end if
  filtered = []
  moment = CreateObject("roDateTime").AsSeconds()
  if m.scheduleHour <> invalid then moment += m.scheduleHour * 3600
  for each channel in ordered
    matches = m.guideSearch = "" or Instr(1, LCase(channel.title), m.guideSearch) > 0
    if not matches and channel.programs <> invalid
      for each program in channel.programs
        if program.title <> invalid and Instr(1, LCase(program.title), m.guideSearch) > 0 then matches = true : exit for
      end for
    end if
    if m.guideStudioFilter <> "" and channel.sourceStudioId <> m.guideStudioFilter then matches = false
    if matches
      item = channel.Clone(true)
      item.AddFields({guideMoment: moment})
      filtered.Push(item)
    end if
  end for
  focusedUrl = ""
  previous = root.GetChild(m.channels.itemFocused)
  if previous <> invalid then focusedUrl = previous.url
  replacement = CreateObject("roSGNode", "ContentNode")
  replacement.AppendChildren(filtered)
  target = 0
  for index = 0 to replacement.GetChildCount() - 1
    if replacement.GetChild(index).url = focusedUrl then target = index : exit for
  end for
  m.channels.content = replacement
  m.channels.jumpToItem = target
  updateGuideArtwork()
end sub
sub vaultSelected()
  if m.vault.content = invalid then return
  item = m.vault.content.GetChild(m.vault.itemSelected)
  if item = invalid then return
  revealMovie(item)
end sub
sub revealMovie(item as object)
  cancelDeepLink()
  playMenuSound()
  m.selectedMovie = item
  m.top.findNode("movieTitle").text = item.title
  m.top.findNode("moviePoster").uri = item.hdPosterUrl
  m.top.findNode("movieSummary").text = item.description
  m.top.findNode("movieDetails").visible = true
  m.top.findNode("movieEmpty").visible = false
  m.insertMovie.SetFocus(true)
end sub
sub insertSelectedMovie()
  item = m.selectedMovie
  if item = invalid then return
  playMenuSound()
  studioId = m.creatorId
  if item.savedStudioId <> invalid and item.savedStudioId <> "" then studioId = item.savedStudioId
  startCinemaMovie(item, resumePositionFor(studioId, item.movieKey), studioId, false)
end sub
sub refreshMovieAddress(item as object, studioId as string)
  if studioId = "" or m.creators.content = invalid then return
  root = m.creators.content
  suffix = "/api/public/vault"
  path = Instr(9, item.url, "/vault/")
  if path <= 0 or Instr(path, item.url, "?") > 0 then return
  for index = 0 to root.GetChildCount() - 1
    creator = root.GetChild(index)
    endpoint = creator.shortDescriptionLine2
    if creator.studioId = studioId and Right(endpoint, Len(suffix)) = suffix
      item.url = Left(endpoint, Len(endpoint) - Len(suffix)) + Mid(item.url, path)
      return
    end if
  end for
end sub
sub startCinemaMovie(item as object, position as float, studioId as string, direct as boolean)
  releaseLiveViewer()
  resetPlaybackDiagnostics("movie")
  hideLiveControls()
  m.video.enableUI = false
  m.activeMovie = item
  m.moviePosition = position
  m.bookmarkCheckpoint = CreateObject("roTimespan")
  m.bookmarkCheckpoint.Mark()
  m.movieActivityClock = invalid
  m.movieCompleted = false
  m.movieStudioId = studioId
  refreshMovieAddress(item, studioId)
  item.playStart = position
  m.movieRetries = 0
  m.retryPending = false
  m.resolvingLive = false
  m.resolvingMovie = false
  m.skipPreferredRelay = false
  clearPlaybackDeadline()
  m.liveItem = invalid
  m.liveRetryTimer.control = "stop"
  m.upcomingTimer.control = "stop"
  m.programBoundaryTimer.control = "stop"
  hideChannelBanner()
  showBuffering("CONNECTING TO THE STUDIO", item.title)
  m.video.content = playbackContent(item, false, false) : m.video.visible = true : m.guide.visible = false : m.playbackInput.SetFocus(true)
  if direct
    m.video.control = "play"
    startPlaybackDeadline()
  else
    m.video.control = "prebuffer"
    animateTape(true)
  end if
end sub
sub animateTape(inserting as boolean)
  if m.activeMovie = invalid then return
  if not inserting then finishDiagnosticStall() : hideLiveControls()
  m.ejectingMovie = not inserting
  m.crtWaiting = false
  m.crtLit = false
  m.top.findNode("crtLight").opacity = 0
  m.top.findNode("tapeTitle").text = m.activeMovie.title
  m.top.findNode("tapeArtwork").uri = m.activeMovie.hdPosterUrl
  m.top.findNode("tapeMotion").visible = true
  m.top.findNode("insertTapeMotion").control = "stop"
  m.top.findNode("ejectTapeMotion").control = "stop"
  if inserting
    m.top.findNode("insertTapeMotion").control = "start"
    m.tapeTimer.duration = 1.85
  else
    saveMoviePosition(m.movieCompleted)
    clearPlaybackDeadline()
    m.resolvingMovie = false
    m.retryPending = false
    m.liveRetryTimer.control = "stop"
    m.video.control = "pause"
    m.top.findNode("ejectTapeMotion").control = "start"
    m.tapeTimer.duration = 0.89
  end if
  m.tapeTimer.control = "stop"
  m.tapeTimer.control = "start"
end sub
sub tapeMotionDone()
  if m.ejectingMovie
    m.top.findNode("tapeMotion").visible = false
    clearPlaybackDeadline()
    m.ejectingMovie = false
    m.activeMovie = invalid
    m.video.visible = false
    m.guide.visible = true
    m.bufferPanel.visible = false
    m.video.control = "stop"
    if m.continuePage.visible
      showContinueWatching()
    else if m.top.findNode("movieDetails").visible
      selectCatalogPresentation(true, true)
      m.insertMovie.SetFocus(true)
    else
      selectCatalogPresentation(true, true)
      m.vault.SetFocus(true)
    end if
  else if m.crtLit = true
    m.top.findNode("tapeMotion").visible = false
    m.crtLit = false
    if m.activeMovie <> invalid then m.playbackInput.SetFocus(true)
  else if not m.guide.visible and m.activeMovie <> invalid
    m.crtWaiting = true
    m.video.control = "play"
    m.playbackInput.SetFocus(true)
    startPlaybackDeadline()
  end if
end sub
sub checkUpdates()
  if m.updateTask <> invalid and m.updateTask.result = "" then return
  task = CreateObject("roSGNode", "UpdateTask") : task.observeField("result", "updateLoaded") : m.updateTask = task
  m.updates.text = "UPDATES  •  CHECKING…"
  task.control = "run"
end sub
sub updateLoaded()
  m.updates.text = m.updateButtonLabel
  showUpdateDialog(m.updateTask.releaseTag, m.updateTask.notes, m.updateTask.result)
end sub
sub showUpdateDialog(releaseTag as string, notes as string, status as string)
  dialog = viewerDialog()
  dialog.title = "What's new in " + releaseTag
  if releaseTag = ""
    dialog.title = "Roku updates"
  end if
  if status <> "" and notes <> "" then status = status + Chr(10) + Chr(10)
  dialog.message = status + notes
  dialog.buttons = ["DONE"]
  dialog.observeField("buttonSelected", "dismissUpdateNotes")
  presentDialog(dialog)
end sub
sub dismissUpdateNotes()
  if m.top.dialog <> invalid then m.top.dialog.close = true
  focusSystemButton()
end sub
sub channelSelected()
  cancelDeepLink()
  playChannel(m.channels.itemSelected)
end sub
sub playChannel(index as integer)
  if m.channels.content = invalid or m.channels.content.GetChildCount() = 0 then return
  selectCatalogPresentation(false, true)
  if index < 0 then index = m.channels.content.GetChildCount() - 1
  if index >= m.channels.content.GetChildCount() then index = 0
  m.channels.jumpToItem = index
  item = m.channels.content.GetChild(index)
  clearPlaybackDeadline()
  m.resolvingLive = false
  m.retryPending = false
  cancelContentTask(m.onAirGuideTask)
  m.onAirGuideTask = invalid
  if item.availability = "offline"
    closeRemovedStudio()
    m.status.text = item.title + " is currently offline."
    m.channels.SetFocus(true)
    return
  end if
  m.liveRetryTimer.control = "stop"
  releaseLiveViewer()
  resetPlaybackDiagnostics("live")
  m.video.enableUI = false
  m.liveItem = item
  m.liveTuneAt = CreateObject("roTimespan")
  if item.sourceStatusUrl <> invalid and item.sourceStatusUrl <> "" then m.guideStatusUrl = item.sourceStatusUrl + "?guide=brief"
  m.checkingOffline = false
  m.liveRetries = 0
  m.skipPreferredRelay = false
  m.liveProgramStop = 0
  updateLiveProgramStop()
  showBuffering("CONNECTING TO THE STUDIO", item.title)
  m.video.content = playbackContent(item, false, item.continuous = true) : m.video.visible = true : m.video.control = "play" : m.guide.visible = false : m.playbackInput.SetFocus(true)
  startPlaybackDeadline()
  showLivePlaybackControls()
end sub
sub videoStateChanged()
  state = m.video.state
  m.video.disableScreenSaver = m.video.visible and not m.guide.visible and not m.ejectingMovie and (state = "playing" or state = "buffering")
  if m.guide.visible or m.ejectingMovie or m.resolvingLive or m.resolvingMovie or m.retryPending then return
  if m.diagnosticClock <> invalid
    if state = "buffering" and m.diagnosticFirst >= 0
      if m.diagnosticBuffer = invalid
        m.diagnosticBuffer = CreateObject("roTimespan")
        m.diagnosticStalls++
      end if
    else
      finishDiagnosticStall()
    end if
  end if
  if state = "playing"
    startPlaybackDeadline()
    m.inBuffer = false
  else if state = "buffering"
    startPlaybackDeadline()
    if not m.inBuffer then m.rebufferCount++
    m.inBuffer = true
    m.stableSeconds = 0
    m.waitingForVideo = true
    if m.video.content <> invalid then showBuffering("BUFFERING VIDEO", m.video.content.title)
  else if state = "finished" and m.liveItem <> invalid
    clearPlaybackDeadline()
    if m.liveItem.continuous = true
      endAt = m.liveItem.airUntil
      if endAt <> invalid and endAt > 0 and endAt <= CreateObject("roDateTime").AsSeconds()
        m.programBoundaryTimer.control = "stop"
        showBuffering("BROADCAST FINISHED", "Press Back to return to the guide.")
      else
        playbackTimedOut()
      end if
    else
      scheduleNextProgram()
    end if
  else if state = "finished" and m.activeMovie <> invalid and not m.ejectingMovie
    m.movieCompleted = true
    animateTape(false)
  else if state = "paused"
    clearPlaybackDeadline()
  else if state = "error"
    playbackTimedOut()
  end if
end sub
sub startPlaybackDeadline()
  if m.lastProgress <> invalid then return
  m.lastProgress = CreateObject("roTimespan")
  m.windowStarted = CreateObject("roTimespan")
  m.windowMedia = 0
  m.stableSeconds = 0
  m.rebufferCount = 0
  m.inBuffer = false
  m.lastPosition = m.video.position
  m.waitingForVideo = true
  m.progressTimer.control = "start"
end sub
sub clearPlaybackDeadline()
  m.progressTimer.control = "stop"
  m.lastProgress = invalid
  m.waitingForVideo = false
end sub
sub checkPlaybackProgress()
  if m.guide.visible or m.ejectingMovie or m.lastProgress = invalid then return
  if m.diagnosticClock <> invalid
    retries = m.liveRetries
    if m.diagnosticKind = "movie" then retries = m.movieRetries
    m.top.alphaHealth = {retries: retries, width: m.displayWidth, height: m.displayHeight, sdk: m.osMajor, kind:m.diagnosticKind, delivery_path:m.diagnosticPath, stalls:m.diagnosticStalls,
      stall_ms:diagnosticStallTime(), first_progress_ms:m.diagnosticFirst}
  end if
  if m.lastProgress.TotalSeconds() >= 20
    playbackTimedOut()
    return
  end if
  elapsed = m.windowStarted.TotalSeconds()
  if elapsed >= 20
    if m.rebufferCount >= 2 and m.windowMedia < elapsed / 2
      playbackTimedOut()
      return
    end if
    m.windowStarted.Mark()
    m.windowMedia = 0
    m.rebufferCount = 0
  end if
end sub
sub playbackTimedOut()
  clearPlaybackDeadline()
  if m.crtWaiting = true then m.top.findNode("tapeMotion").visible = false
  m.crtWaiting = false
  if m.guide.visible or m.ejectingMovie or m.retryPending or m.resolvingLive or m.resolvingMovie then return
  m.liveRetryTimer.control = "stop"
  m.programBoundaryTimer.control = "stop"
  m.upcomingTimer.control = "stop"
  m.video.control = "stop"
  if m.usingPreferredRelay = true
    m.skipPreferredRelay = true
    if m.activeMovie <> invalid then restartMovie()
    if m.liveItem <> invalid then restartLive()
    return
  end if
  if scheduleMovieRetry() then return
  if m.liveItem <> invalid and m.liveRetries < 2
    m.liveRetries = m.liveRetries + 1
    m.retryPending = true
    showBuffering("RECONNECTING TO THE STUDIO", m.liveItem.title)
    m.liveRetryTimer.duration = m.liveRetries * 2
    m.liveRetryTimer.control = "start"
    return
  end if
  showBuffering("THE STUDIO DID NOT DELIVER VIDEO", "Press OK to retry or Back for the guide.")
  if m.liveItem <> invalid
    m.checkingOffline = true
    refreshOnAirGuide()
  end if
end sub
sub trackPlaybackPosition()
  if m.video.state <> "playing" or m.guide.visible or m.ejectingMovie or m.lastProgress = invalid then return
  position = m.video.position
  delta = position - m.lastPosition
  if delta < -1 or delta > m.lastProgress.TotalSeconds() + 3
    ' Seeking or an HLS timestamp discontinuity establishes a new baseline.
    m.lastPosition = position
    m.stableSeconds = 0
    return
  end if
  if delta < 0.25 then return
  if m.diagnosticClock <> invalid
    if m.diagnosticFirst < 0 then m.diagnosticFirst = m.diagnosticClock.TotalMilliseconds()
    m.diagnosticPosition = position
    finishDiagnosticStall()
  end if
  completeAppLaunch()
  m.lastPosition = position
  m.lastProgress.Mark()
  m.windowMedia += delta
  m.stableSeconds += delta
  if m.activeMovie <> invalid
    m.moviePosition = position
    if m.movieActivityClock = invalid or m.movieActivityClock.TotalSeconds() >= 15 then refreshMovieActivity()
    if m.bookmarkCheckpoint <> invalid and m.bookmarkCheckpoint.TotalSeconds() >= 60
      saveMoviePosition(false)
      m.bookmarkCheckpoint.Mark()
    end if
  end if
  if m.stableSeconds >= 30
    m.liveRetries = 0
    m.movieRetries = 0
  end if
  if m.waitingForVideo
    m.waitingForVideo = false
    m.bufferPanel.visible = false
    if m.liveItem <> invalid then showChannelBanner(m.liveItem)
    if m.upcomingDue then showUpcomingBanner()
    if m.crtWaiting = true and m.activeMovie <> invalid
      m.crtWaiting = false
      m.crtLit = true
      m.top.findNode("crtLight").opacity = 0.65
      m.tapeTimer.duration = 0.35
      m.tapeTimer.control = "start"
    end if
  end if
end sub
sub refreshMovieActivity()
  content = m.video.content
  if content <> invalid and content.url <> invalid then sendMovieActivity(content.url)
end sub
sub releaseLiveViewer()
  address = m.top.liveDepartureUrl
  if address = "" then return
  m.top.liveDepartureUrl = ""
  m.departureTask = CreateObject("roSGNode", "MovieActivityTask")
  m.departureTask.url = address
  m.departureTask.control = "RUN"
end sub
sub sendMovieActivity(address as string)
  path = Instr(9, address, "/vault/")
  if path <= 0 then return
  id = Mid(address, path + 7, 24)
  if Len(id) <> 24 or Mid(address, path + 31, 6) <> ".m3u8?" then return
  if m.movieActivityClock = invalid then m.movieActivityClock = CreateObject("roTimespan")
  m.movieActivityClock.Mark()
  m.movieActivityTask = CreateObject("roSGNode", "MovieActivityTask")
  m.movieActivityTask.url = Left(address, path - 1) + "/api/public/origin?viewing=" + id + "&viewer=" + m.viewerLease
  m.movieActivityTask.control = "RUN"
end sub
function scheduleMovieRetry() as boolean
  if m.activeMovie = invalid or m.guide.visible or m.ejectingMovie then return false
  if m.movieRetries >= 2 then return false
  m.movieRetries = m.movieRetries + 1
  m.retryPending = true
  showBuffering("RECONNECTING TO THE MOVIE", m.activeMovie.title)
  m.liveRetryTimer.duration = m.movieRetries * 2
  m.liveRetryTimer.control = "start"
  return true
end function
sub resumePlayback()
  if m.guide.visible or m.ejectingMovie then return
  m.retryPending = false
  if m.activeMovie = invalid
    if m.liveItem = invalid then return
    if m.liveRetries > 0 and m.creatorId <> ""
      m.resolvingLive = true
      requestCatalog()
    else
      continueLive()
    end if
    return
  end if
  if m.movieRetries > 0 and m.creatorId <> ""
    m.resolvingMovie = true
    requestCatalog()
  else
    restartMovie()
  end if
end sub
sub restartMovie()
  if m.activeMovie = invalid or m.guide.visible or m.ejectingMovie then return
  clearPlaybackDeadline()
  item = CreateObject("roSGNode", "ContentNode")
  item.url = m.activeMovie.url
  item.streamFormat = m.activeMovie.streamFormat
  item.title = m.activeMovie.title
  item.playStart = m.moviePosition
  m.video.content = playbackContent(item, true, false)
  m.video.control = "play"
  startPlaybackDeadline()
end sub
sub scheduleNextProgram()
  if m.liveItem = invalid or m.guide.visible then return
  m.upcomingTimer.control = "stop"
  m.programBoundaryTimer.control = "stop"
  if m.liveItem.continuous = true
    updateLiveProgramStop()
    refreshOnAirGuide()
    return
  end if
  showBuffering("LOADING THE NEXT PROGRAM", m.liveItem.title)
  remaining = m.liveProgramStop - CreateObject("roDateTime").AsSeconds()
  m.liveRetryTimer.duration = 1
  if remaining > 0 then m.liveRetryTimer.duration = remaining + 1
  m.liveRetryTimer.control = "stop"
  m.liveRetryTimer.control = "start"
end sub
sub showBuffering(title as string, detail as string)
  m.bufferTitle.text = title
  m.bufferDetails.text = detail
  m.bufferPanel.visible = true
end sub
sub hideChannelBanner()
  m.top.findNode("banner").visible = false
  m.top.findNode("bannerLogo").visible = false
  m.top.findNode("bannerBg").visible = false
end sub
sub showChannelBanner(item as object)
  ' Background progress and guide updates must not reveal or refocus controls.
  if m.liveControls.visible then refreshLiveControls()
end sub
sub updateLiveProgramStop()
  previousStop = m.liveProgramStop
  m.liveProgramStop = 0
  m.upcomingTimer.control = "stop"
  m.programBoundaryTimer.control = "stop"
  if m.liveItem = invalid or m.liveItem.programs = invalid then return
  now = CreateObject("roDateTime").AsSeconds()
  for index = 0 to m.liveItem.programs.Count() - 1
    program = m.liveItem.programs[index]
    if program.start_epoch_ms <> invalid and program.stop_epoch_ms <> invalid
      if program.start_epoch_ms / 1000# <= now and program.stop_epoch_ms / 1000# > now
        m.liveProgramStop = program.stop_epoch_ms / 1000#
        if previousStop <> m.liveProgramStop
          m.upcomingDue = false
          m.upcomingShown = false
        end if
        m.programBoundaryTimer.duration = m.liveProgramStop - now + 1.7
        m.programBoundaryTimer.control = "start"
        if index + 1 < m.liveItem.programs.Count()
          lead = (program.stop_epoch_ms - program.start_epoch_ms) / 3000#
          if lead > 45 then lead = 45
          delay = m.liveProgramStop - now - lead
          if delay < 1 then delay = 1
          m.upcomingTimer.duration = delay
          m.upcomingTimer.control = "start"
        end if
        return
      end if
    end if
  end for
end sub

sub showUpcomingBanner()
  m.upcomingDue = true
  if not m.upcomingShown and m.liveItem <> invalid and not m.guide.visible and m.video.state = "playing"
    m.upcomingShown = true
    showChannelBanner(m.liveItem)
  end if
end sub

sub refreshOnAirGuide()
  if m.guideStatusUrl = invalid or m.guideStatusUrl = "" then return
  cancelContentTask(m.onAirGuideTask)
  task = CreateObject("roSGNode", "PlaylistTask")
  task.url = m.guideStatusUrl
  task.fallbackUrl = m.creatorUrl
  task.onlineCatalog = true
  task.observeField("content", "onAirGuideLoaded")
  m.onAirGuideTask = task
  task.control = "run"
end sub

sub onAirGuideLoaded(event as object)
  if not currentTask(event, m.onAirGuideTask) or m.liveItem = invalid or m.guide.visible then return
  guideContent = m.onAirGuideTask.content
  resolving = m.resolvingLive
  m.resolvingLive = false
  for index = 0 to guideContent.GetChildCount() - 1
    channel = guideContent.GetChild(index)
    if (channel.channelId <> "" and channel.channelId = m.liveItem.channelId) or channel.url = m.liveItem.url
      if channel.availability = "offline"
        if m.onAirGuideTask.catalogAvailable then channelOffline()
        return
      end if
      if m.checkingOffline then return
      if m.liveItem.sourceStudioId <> invalid
        channel.AddFields({sourceStudioId: m.liveItem.sourceStudioId, sourceStudioName: m.liveItem.sourceStudioName, sourceStatusUrl: m.liveItem.sourceStatusUrl})
      end if
      m.liveItem = channel
      updateLiveProgramStop()
      if resolving then restartLive()
      if m.video.state = "playing" then showChannelBanner(m.liveItem)
      return
    end if
  end for
  if m.onAirGuideTask.catalogAvailable
    channelOffline()
  else if resolving
    restartLive()
  end if
end sub
sub channelOffline()
  hideLiveControls()
  clearPlaybackDeadline()
  m.retryPending = false
  m.liveRetryTimer.control = "stop"
  m.programBoundaryTimer.control = "stop"
  m.upcomingTimer.control = "stop"
  m.video.control = "stop"
  showBuffering("THIS CHANNEL IS OFFLINE", "Press OK to check again or Back for the guide.")
end sub

sub continueLive()
  if m.liveItem = invalid or m.guide.visible then return
  updateLiveProgramStop()
  refreshOnAirGuide()
  restartLive()
end sub
sub restartLive()
  if m.liveItem = invalid or m.guide.visible then return
  clearPlaybackDeadline()
  item = CreateObject("roSGNode", "ContentNode")
  item.url = m.liveItem.url
  item.title = m.liveItem.title
  item.streamFormat = m.liveItem.streamFormat
  item = playbackContent(item, m.liveRetries > 0, m.liveItem.continuous = true)
  m.video.control = "stop"
  m.video.content = item
  m.video.control = "play"
  startPlaybackDeadline()
end sub
function playbackContent(item as object, recovering as boolean, live as boolean) as object
  address = item.url
  m.usingPreferredRelay = false
  if m.skipPreferredRelay <> true and m.relayRoute <> invalid
    alternate = preferredRelayUrl(item.url, m.relayRoute)
    if alternate <> item.url
      address = alternate
      m.usingPreferredRelay = true
    end if
  end if
  selected = CreateObject("roSGNode", "ContentNode")
  selected.title = item.title
  selected.streamFormat = item.streamFormat
  if item.playStart <> invalid then selected.playStart = item.playStart
  if item.length <> invalid and item.length > 0 then selected.length = item.length
  selected.url = address
  if m.diagnosticClock <> invalid
    m.diagnosticPath = "direct"
    if Instr(1, address, ".lhr.life/") > 0 then m.diagnosticPath = "legacy-tunnel"
    if Left(address, Len("https://channelforge-vps.tailb58ce4.ts.net/")) = "https://channelforge-vps.tailb58ce4.ts.net/" then m.diagnosticPath = "managed-vps"
  end if
  configureHls(selected, recovering, live)
  return selected
end function
function preferredRelayUrl(url as string, pilot as string) as string
  separator = Instr(1, pilot, "=")
  if separator < 2 or separator = Len(pilot) then return url
  registered = "https://" + Left(pilot, separator - 1) + "/"
  if Left(url, Len(registered)) <> registered then return url
  path = Mid(url, Len(registered))
  if Left(path, 11) <> "/broadcast/" and Left(path, 6) <> "/live/" and Left(path, 7) <> "/vault/" then return url
  return "https://" + Mid(pilot, separator + 1) + path
end function
sub configureHls(item as object, recovering as boolean, live as boolean)
  item.HttpCertificatesFile = "common:/certs/ca-bundle.crt"
  item.live = live
  if m.diagnosticKind = "live" and m.viewerLease <> invalid
    route = CreateObject("roRegex", "^(https?://[^/?]+(?:/studio/[a-f0-9]{16})?)/(?:live/([a-zA-Z0-9_-]+)\.m3u8|broadcast/([a-zA-Z0-9_-]+)/(?:master|firetv)\.m3u8)(?:\?|$)", "")
    match = route.Match(item.url)
    if match.Count() = 4
      id = match[2]
      if id = "" then id = match[3]
      m.top.liveDepartureUrl = match[1] + "/api/public/origin?leaving=" + id + "&viewer=" + m.viewerLease
    end if
  end if
  if m.viewerLease <> invalid and (Instr(1, item.url, "/broadcast/") > 0 or Instr(1, item.url, "/live/") > 0 or Instr(1, item.url, "/vault/") > 0)
    if Instr(1, item.url, "viewer=") = 0
      separator = "?"
      if Instr(1, item.url, "?") > 0 then separator = "&"
      item.url = item.url + separator + "viewer=" + m.viewerLease
    end if
  end if
  if live or Instr(1, item.url, "/vault/") > 0
    ' Roku measures bandwidth after startup and may use every advertised variant.
    initialKibps = 800
    if recovering then initialKibps = 320
    if m.qualityKbps <> invalid and (m.qualityKbps = 400 or m.qualityKbps = 1000)
      separator = "?"
      if Instr(1, item.url, "?") > 0 then separator = "&"
      item.url += separator + "max_kbps=" + m.qualityKbps.ToStr()
      if m.qualityKbps = 400 then initialKibps = 390
    end if
    item.AdaptiveMaxStartBitrate = initialKibps
  end if
end sub
function onKeyEvent(key as string, press as boolean) as boolean
  if not press then return false
  if m.top.dialog <> invalid then return false
  if m.drawer <> invalid and m.drawer.visible
    if key = "back" or key = "left" then toggleDrawer() : return true
    return false
  end if
  if m.guide.visible and m.favoritesPage.visible
    if key = "back" then showHome() : return true
    if m.sideItems.HasFocus()
      if key = "right"
        if m.favoriteChannels.content <> invalid and m.favoriteChannels.content.GetChildCount() > 0 then m.favoriteChannels.SetFocus(true) else m.top.findNode("favoritesBrowse").SetFocus(true)
        return true
      end if
      return false
    end if
    if key = "left" and m.favoriteChannels.HasFocus() and m.favoriteChannels.itemFocused MOD 3 = 0 then m.sideItems.SetFocus(true) : return true
    if key = "down" and m.favoriteChannels.HasFocus() and m.favoriteChannels.content <> invalid and m.favoriteChannels.itemFocused + 3 >= m.favoriteChannels.content.GetChildCount() then m.top.findNode("favoritesBrowse").SetFocus(true) : return true
    if key = "left" and m.top.findNode("favoritesBrowse").HasFocus() then m.sideItems.SetFocus(true) : return true
    if key = "up" and m.top.findNode("favoritesBrowse").HasFocus() and m.favoriteChannels.content <> invalid and m.favoriteChannels.content.GetChildCount() > 0 then m.favoriteChannels.SetFocus(true) : return true
    return false
  end if
  if m.liveControls.visible
    restartControlsIdleTimer()
    if m.activeMovie <> invalid
      if key = "play" then toggleMoviePause() : return true
      if key = "fastforward" then seekMovie(30) : return true
      if key = "rewind" or key = "replay" then seekMovie(-30) : return true
    end if
    if key = "back" then hideLiveControls() : m.playbackInput.SetFocus(true) : return true
    for index = 0 to m.liveControlButtons.Count() - 1
      if m.liveControlButtons[index].HasFocus()
        if key = "left" and index > 0 then m.liveControlButtons[index - 1].SetFocus(true) : return true
        if key = "right" and index < m.liveControlButtons.Count() - 1 then m.liveControlButtons[index + 1].SetFocus(true) : return true
      end if
    end for
    return false
  end if
  if m.systemPage.visible
    if key = "options" then showAdvancedSystem() : return true
    if key = "back" then showHome() : return true
    if m.sideItems.HasFocus()
      if key = "right" then m.systemButtons[0].SetFocus(true) : return true
      return false
    end if
    for index = 0 to m.systemButtons.Count() - 1
      if m.systemButtons[index].HasFocus()
        if key = "left" then m.sideItems.SetFocus(true) : return true
        if key = "up" and index > 0 then m.systemButtons[index - 1].SetFocus(true) : return true
        if key = "down" and index < m.systemButtons.Count() - 1 then m.systemButtons[index + 1].SetFocus(true) : return true
      end if
    end for
    return false
  end if
  if m.home.visible and key = "back" then m.top.exitRequested = true : return true
  if m.guide.visible and m.sideItems.HasFocus()
    if key = "right"
      focusPageContent()
      return true
    end if
    if key = "up" and m.sideItems.itemFocused = 0 then m.homeMenu.SetFocus(true) : return true
    return false
  end if
  if m.home.visible and key = "left" and (m.homeWatch.HasFocus() or (m.homeLive.HasFocus() and not m.homeWatch.visible))
    m.sideItems.SetFocus(true)
    return true
  end if
  if m.continuePage.visible and key = "left" and m.continueMovies.HasFocus() and m.continueMovies.itemFocused MOD 3 = 0
    m.sideItems.SetFocus(true)
    return true
  end if
  if key = "back" and m.deepLink <> invalid then showHome() : return true
  if m.home <> invalid and m.home.visible
    hasChannels = m.homeChannels.content <> invalid and m.homeChannels.content.GetChildCount() > 0
    hasMovies = m.homeMovies.content <> invalid and m.homeMovies.content.GetChildCount() > 0
    if m.homeCategories <> invalid and m.homeCategories.HasFocus()
      if key = "left" and m.homeCategories.itemFocused = 0 then m.sideItems.SetFocus(true) : return true
      if key = "right" and m.homeCategories.itemFocused = 6 then return true
      if key = "up" then m.homeLive.SetFocus(true) : return true
      if key = "down"
        if hasChannels then m.homeChannels.SetFocus(true) else m.homeCinema.SetFocus(true)
        return true
      end if
      return false
    end if
    if key = "down" and (m.homeWatch.HasFocus() or m.homeLive.HasFocus()) and m.homeCategories <> invalid
      m.homeCategories.SetFocus(true)
      return true
    end if
    if key = "right" and m.homeMenu.HasFocus() then m.updates.SetFocus(true) : return true
    if key = "left" and m.updates.HasFocus() then m.homeMenu.SetFocus(true) : return true
    if key = "left" and m.homeLive.HasFocus() and m.homeWatch.visible then m.homeWatch.SetFocus(true) : return true
    if key = "right" and m.homeWatch.HasFocus() then m.homeLive.SetFocus(true) : return true
    if key = "up" and (m.homeWatch.HasFocus() or m.homeLive.HasFocus()) then m.homeMenu.SetFocus(true) : return true
    if key = "down" and (m.homeMenu.HasFocus() or m.updates.HasFocus()) then m.homeLive.SetFocus(true) : return true
    if key = "left" and ((m.homeChannels.HasFocus() and m.homeChannels.itemFocused = 0) or (m.homeMovies.HasFocus() and m.homeMovies.itemFocused = 0) or (m.homeResumes.HasFocus() and m.homeResumes.itemFocused = 0)) then m.sideItems.SetFocus(true) : return true
    if key = "right" and m.homeChannels.HasFocus() and m.homeChannels.itemFocused = m.homeChannels.content.GetChildCount() - 1 then m.homeAllChannels.SetFocus(true) : return true
    if m.homeAllChannels.HasFocus()
      if key = "left" then m.homeChannels.SetFocus(true) : return true
      if key = "up" then m.homeCategories.SetFocus(true) : return true
      if key = "down"
        if hasMovies then m.homeMovies.SetFocus(true) else m.homeCinema.SetFocus(true)
        return true
      end if
    end if
    if key = "up" and m.homeChannels.HasFocus() then m.homeCategories.SetFocus(true) : return true
    if key = "down" and (m.homeWatch.HasFocus() or m.homeLive.HasFocus() or m.homeChannels.HasFocus())
      if hasChannels and not m.homeChannels.HasFocus()
        m.homeChannels.SetFocus(true)
      else if hasMovies
        m.homeMovies.SetFocus(true)
      else
        m.homeCinema.SetFocus(true)
      end if
      return true
    end if
    if key = "left" and m.homeCinema.HasFocus() and hasMovies then m.homeMovies.SetFocus(true) : return true
    if key = "right" and m.homeMovies.HasFocus() and hasMovies and m.homeMovies.itemFocused = m.homeMovies.content.GetChildCount() - 1 then m.homeCinema.SetFocus(true) : return true
    if key = "up" and (m.homeMovies.HasFocus() or m.homeCinema.HasFocus())
      if hasChannels then m.homeChannels.SetFocus(true) else m.homeLive.SetFocus(true)
      return true
    end if
    if key = "down" and (m.homeMovies.HasFocus() or m.homeCinema.HasFocus())
      if m.homeResumes.visible then m.homeResumes.SetFocus(true)
      return true
      return true
    end if
    if key = "up" and (m.homeResumes.HasFocus() or m.homeContinue.HasFocus())
      if hasMovies then m.homeMovies.SetFocus(true) else m.homeCinema.SetFocus(true)
      return true
    end if
    if key = "right" and m.homeResumes.HasFocus() and m.homeResumes.itemFocused = m.homeResumes.content.GetChildCount() - 1 then m.homeContinue.SetFocus(true) : return true
    if key = "left" and m.homeContinue.HasFocus() and m.homeResumes.visible then m.homeResumes.SetFocus(true) : return true
    return false
  end if
  if m.guide.visible and m.continuePage.visible
    if key = "back" then showHome() : return true
    if key = "up" and m.continueMovies.HasFocus() and m.continueMovies.itemFocused < 3 then m.homeMenu.SetFocus(true) : return true
    if key = "left" and m.top.findNode("continueBrowse").HasFocus() then m.sideItems.SetFocus(true) : return true
    if key = "right" and m.homeMenu.HasFocus() then m.updates.SetFocus(true) : return true
    if key = "left" and m.updates.HasFocus() then m.homeMenu.SetFocus(true) : return true
    if key = "down" and (m.homeMenu.HasFocus() or m.updates.HasFocus()) then focusPageContent() : return true
    return false
  end if
  if m.guide.visible = false
    if m.activeMovie <> invalid and not m.ejectingMovie and key = "play"
      toggleMoviePause()
      return true
    end if
    if key = "options" and not m.ejectingMovie then showPlaybackQuality() : return true
    if key = "OK" and m.bufferPanel.visible and (m.retryPending or m.resolvingLive or m.resolvingMovie) then return true
    if key = "OK" and m.bufferPanel.visible and not m.waitingForVideo and m.activeMovie <> invalid and not m.ejectingMovie and not m.top.findNode("tapeMotion").visible
      m.movieRetries = 1
      resumePlayback()
      return true
    end if
    if key = "OK" and m.bufferPanel.visible and not m.waitingForVideo and m.liveItem <> invalid
      m.checkingOffline = false
      m.liveRetries = 1
      resumePlayback()
      return true
    end if
    if m.activeMovie <> invalid and not m.ejectingMovie
      if key = "OK" then showLivePlaybackControls() : return true
      if key = "fastforward" or key = "right" then seekMovie(30) : return true
      if key = "rewind" or key = "replay" or key = "left" then seekMovie(-30) : return true
    end if
    if key = "OK" and m.liveItem <> invalid
      if m.liveTuneAt <> invalid and m.liveTuneAt.TotalMilliseconds() < 250 then return true
      showLivePlaybackControls()
      return true
    end if
    if key = "back"
      if m.activeMovie <> invalid
        finishDiagnosticStall()
        if not m.ejectingMovie then animateTape(false)
        return true
      end if
      returnFromLivePlayback()
      return true
    end if
    if m.liveItem <> invalid
      if key = "up" then playChannel(m.channels.itemFocused + 1) : return true
      if key = "down" then playChannel(m.channels.itemFocused - 1) : return true
    end if
  end if
  if key = "back" and m.guide.visible and m.home <> invalid then showHome() : return true
  if m.guide.visible
    if key = "options" and m.channels.HasFocus() then toggleChannelFavorite() : return true
    if m.livePresentation.visible
      for index = 0 to m.guideToolbar.Count() - 1
        if m.guideToolbar[index].HasFocus()
          if key = "left"
            if index = 0 then m.sideItems.SetFocus(true) else m.guideToolbar[index - 1].SetFocus(true)
            return true
          end if
          if key = "right" and index < m.guideToolbar.Count() - 1 then m.guideToolbar[index + 1].SetFocus(true) : return true
          if key = "up" then m.updates.SetFocus(true) : return true
          if key = "down" then m.studioChips.SetFocus(true) : return true
        end if
      end for
      if m.studioChips.HasFocus()
        if key = "up" then m.guideToolbar[0].SetFocus(true) : return true
        if key = "down" then m.channels.SetFocus(true) : return true
        if key = "left" and m.studioChips.rowItemFocused[1] = 0 then m.sideItems.SetFocus(true) : return true
      end if
      if m.channels.HasFocus() and (key = "left" or key = "right")
        change = 240
        if key = "left" then change = -240
        m.guideScrollX += change
        if m.guideScrollX < 0 then m.guideScrollX = 0 : m.sideItems.SetFocus(true)
        if m.guideScrollX > 710 then m.guideScrollX = 710
        m.top.findNode("guideScrollContent").translation = [-m.guideScrollX, 0]
        return true
      end if
    end if
    header = [m.homeMenu, m.updates]
    for index = 0 to header.Count() - 1
      if header[index].HasFocus()
        if key = "right"
          for target = index + 1 to header.Count() - 1
            if header[target].visible then header[target].SetFocus(true) : return true
          end for
          return true
        end if
        if key = "left"
          for target = index - 1 to 0 step -1
            if header[target].visible then header[target].SetFocus(true) : return true
          end for
          return true
        end if
        if key = "down"
          focusPageContent()
          return true
        end if
      end if
    end for
    if m.libraryPresentation.visible
      if m.cinemaStudios.HasFocus()
        if key = "up" then m.updates.SetFocus(true) : return true
        if key = "down" then m.movieFilterButtons[0].SetFocus(true) : return true
        if key = "left" and m.cinemaStudios.rowItemFocused[1] = 0 then m.sideItems.SetFocus(true) : return true
      end if
      for index = 0 to m.movieFilterButtons.Count() - 1
        if m.movieFilterButtons[index].HasFocus()
          if key = "left"
            if index = 0 then m.sideItems.SetFocus(true) else m.movieFilterButtons[index - 1].SetFocus(true)
            return true
          end if
          if key = "right" and index < m.movieFilterButtons.Count() - 1 then m.movieFilterButtons[index + 1].SetFocus(true) : return true
          if key = "down" then m.vault.SetFocus(true) : return true
          if key = "up" then m.cinemaStudios.SetFocus(true) : return true
        end if
      end for
      if key = "left" and m.vault.HasFocus() then m.sideItems.SetFocus(true) : return true
      if key = "right" and m.vault.HasFocus() and m.selectedMovie <> invalid then m.insertMovie.SetFocus(true) : return true
      if key = "left" and m.insertMovie.HasFocus() then m.vault.SetFocus(true) : return true
      if key = "up" and m.vault.HasFocus() and m.vault.itemFocused <= 0 then m.movieFilterButtons[0].SetFocus(true) : return true
      if key = "up" and m.moreMovies.HasFocus() then m.vault.SetFocus(true) : return true
      if key = "down" and m.vault.HasFocus() and m.moreMovies.visible and m.vault.content <> invalid
        if m.vault.itemFocused = m.vault.content.GetChildCount() - 1 then m.moreMovies.SetFocus(true) : return true
      end if
    else
      if key = "left" and m.channels.HasFocus() then toggleDrawer() : return true
      if key = "up" and m.channels.HasFocus() and m.channels.itemFocused <= 0 then m.guideSort.SetFocus(true) : return true
    end if
  end if
  return false
end function

function viewerDialog() as object
  dialog = CreateObject("roSGNode", "Dialog")
  dialog.backgroundUri = "pkg:/images/panel.9.png"
  dialog.titleColor = "0x53efffff"
  dialog.messageColor = "0xeaf8ffff"
  titleFont = CreateObject("roSGNode", "Font")
  titleFont.uri = "pkg:/fonts/Roboto-Bold.ttf"
  titleFont.size = 34
  dialog.titleFont = titleFont
  messageFont = CreateObject("roSGNode", "Font")
  messageFont.uri = "pkg:/fonts/Roboto-Regular.ttf"
  messageFont.size = 26
  dialog.messageFont = messageFont
  buttons = dialog.buttonGroup
  buttons.iconUri = ""
  buttons.focusedIconUri = ""
  buttons.textColor = "0xb7c8e5ff"
  buttons.focusedTextColor = "0xffffffff"
  buttons.focusBitmapUri = "pkg:/images/button-focus.9.png"
  buttons.focusFootprintBitmapUri = "pkg:/images/button-normal.9.png"
  buttons.textFont = messageFont
  buttons.focusedTextFont = messageFont
  return dialog
end function
sub stableListContent(list as object, content as object, key as string)
  position = list.itemFocused
  if position = invalid or position < 0 then position = 0
  identity = ""
  if list.content <> invalid
    previous = list.content.GetChild(position)
    if previous <> invalid and previous[key] <> invalid then identity = previous[key]
  end if
  target = position
  if identity <> ""
    for index = 0 to content.GetChildCount() - 1
      candidate = content.GetChild(index)
      if candidate[key] = identity then target = index : exit for
    end for
  end if
  if target >= content.GetChildCount() then target = content.GetChildCount() - 1
  list.content = content
  if target >= 0 then list.jumpToItem = target
end sub

sub focusPageContent()
  if m.home.visible
    if m.homeWatch.visible then m.homeWatch.SetFocus(true) else m.homeLive.SetFocus(true)
  else if m.systemPage.visible
    m.systemButtons[0].SetFocus(true)
  else if m.continuePage.visible
    if m.continueMovies.content <> invalid and m.continueMovies.content.GetChildCount() > 0 then m.continueMovies.SetFocus(true) else m.top.findNode("continueBrowse").SetFocus(true)
  else if m.favoritesPage.visible
    if m.favoriteChannels.content <> invalid and m.favoriteChannels.content.GetChildCount() > 0 then m.favoriteChannels.SetFocus(true) else m.top.findNode("favoritesBrowse").SetFocus(true)
  else if m.libraryPresentation.visible
    if m.vault.content <> invalid and m.vault.content.GetChildCount() > 0 then m.vault.SetFocus(true) else m.top.findNode("movieSearch").SetFocus(true)
  else
    if m.channels.content <> invalid and m.channels.content.GetChildCount() > 0 then m.channels.SetFocus(true) else m.top.findNode("scanChannels").SetFocus(true)
  end if
end sub

sub presentDialog(panel as object)
  ' Dialog applies its system defaults when attached to the Scene.
  m.top.dialog = panel
  buttons = panel.buttonGroup
  buttons.textColor = "0xb7c8e5ff"
  buttons.focusedTextColor = "0xffffffff"
  buttons.focusBitmapUri = "pkg:/images/button-focus.9.png"
  buttons.focusFootprintBitmapUri = "pkg:/images/button-normal.9.png"
  buttons.iconUri = ""
  buttons.focusedIconUri = ""
  for each button in buttons.GetChildren(-1, 0)
    if button.Subtype() = "Button" then button.focusedTextColor = "0xffffffff"
  end for
end sub

sub toggleMoviePause()
  if m.activeMovie = invalid or m.ejectingMovie then return
  if m.video.state = "paused" then m.video.control = "resume" else m.video.control = "pause"
  showLivePlaybackControls()
  m.liveControlButtons[2].SetFocus(true)
end sub
sub seekMovie(delta as float)
  if m.activeMovie = invalid or m.ejectingMovie then return
  target = m.moviePosition + delta
  if m.seekTarget <> invalid then target = m.seekTarget + delta
  if target < 0 then target = 0
  if m.activeMovie.length > 0 and target >= m.activeMovie.length then target = m.activeMovie.length - 1
  ' A growing movie playlist can seek only within the video already prepared.
  if m.video.duration > 1 and target >= m.video.duration then target = m.video.duration - 1
  m.seekTarget = target
  if not m.top.findNode("seekPreview").visible then m.seekWasPlaying = m.video.state = "playing"
  if m.seekWasPlaying then m.video.control = "pause"
  showLivePlaybackControls()
  m.top.findNode("seekPreview").visible = true
  m.top.findNode("seekCaption").text = "Loading preview · " + movieTimeLabel(target)
  m.top.findNode("seekFrame").visible = false
  m.top.findNode("seekFrame").uri = moviePreviewUrl(m.activeMovie.url, m.viewerLease, Int(target))
  m.top.findNode("seekCommitTimer").control = "stop"
  m.top.findNode("seekCommitTimer").control = "start"
  m.top.findNode("seekPreviewTimer").control = "stop"
  m.top.findNode("seekPreviewTimer").duration = 12
  m.top.findNode("seekPreviewTimer").control = "start"
end sub

function moviePreviewUrl(address as string, viewer as string, target as integer) as string
  pattern = CreateObject("roRegex", "^(https?://[^/?]+(?:/studio/[a-f0-9]{16})?)/vault/([a-f0-9]{24})\.m3u8(?:\?|$)", "")
  match = pattern.Match(address)
  if match.Count() <> 3 then return ""
  return match[1] + "/api/public/movie-art?type=Frame&id=" + match[2] + "&at=" + target.ToStr() + "&viewer=" + viewer
end function
sub moviePreviewLoaded()
  if m.seekTarget = invalid then return
  frame = m.top.findNode("seekFrame")
  if frame.loadStatus = "ready"
    print "[ChannelForge] Movie seek preview ready"
    frame.visible = true
    m.top.findNode("seekCaption").text = "Seek · " + movieTimeLabel(m.seekTarget)
  end if
  if frame.loadStatus = "failed"
    print "[ChannelForge] Movie seek preview unavailable"
    m.top.findNode("seekCaption").text = "Preview unavailable · " + movieTimeLabel(m.seekTarget)
  end if
  if frame.loadStatus = "ready" or frame.loadStatus = "failed"
    timer = m.top.findNode("seekPreviewTimer")
    timer.control = "stop"
    timer.duration = 3
    timer.control = "start"
  end if
end sub
sub commitMovieSeek()
  if m.activeMovie = invalid or m.ejectingMovie or m.seekTarget = invalid then return
  m.video.seek = m.seekTarget
  if m.seekWasPlaying then m.video.control = "resume"
end sub
sub hideMoviePreview()
  if m.seekTarget <> invalid and m.seekWasPlaying and m.activeMovie <> invalid and not m.ejectingMovie
    if m.video.state = "paused" then m.video.control = "resume"
  end if
  m.top.findNode("seekPreview").visible = false
  m.seekTarget = invalid
  m.top.findNode("seekFrame").uri = ""
  m.top.findNode("seekCommitTimer").control = "stop"
  m.top.findNode("seekPreviewTimer").control = "stop"
end sub
