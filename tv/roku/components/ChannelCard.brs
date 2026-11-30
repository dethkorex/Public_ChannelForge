function localProgramTime(epochMs as dynamic) as string
  if epochMs = invalid or epochMs <= 0 then return ""
  clock = CreateObject("roDateTime")
  clock.FromSeconds(Int(epochMs / 1000#))
  clock.ToLocalTime()
  return clock.GetHours().ToStr() + ":" + Right("0" + clock.GetMinutes().ToStr(), 2)
end function
sub itemChanged()
  channel = m.top.itemContent
  if channel = invalid then return
  label = "CH " + channel.shortDescriptionLine1
  if channel.channelRating <> invalid and channel.channelRating <> "" then label += "  â€¢  " + channel.channelRating
  m.top.findNode("number").text = label
  m.top.findNode("title").text = channel.title
  art = channel.hdPosterUrl
  now = CreateObject("roDateTime").AsSeconds()
  if channel.guideMoment <> invalid and channel.guideMoment > 0 then now = channel.guideMoment
  current = "Schedule unavailable"
  currentTime = ""
  progress = 0
  upcoming = []
  if channel.programs <> invalid
    for each program in channel.programs
      if program.type <> "interstitial" and program.title <> invalid and program.start_epoch_ms <> invalid and program.stop_epoch_ms <> invalid
        if program.start_epoch_ms / 1000# > now
          upcoming.Push(program)
          if upcoming.Count() = 7 then exit for
        else if program.stop_epoch_ms / 1000# > now
          current = program.title
          currentTime = localProgramTime(program.start_epoch_ms)
          progress = (now - program.start_epoch_ms / 1000#) / ((program.stop_epoch_ms - program.start_epoch_ms) / 1000#)
          for each address in [program.thumbnail_url, program.backdrop_url, program.series_poster_url, program.poster_url]
            if address <> invalid and address <> "" then art = address : exit for
          end for
        end if
      end if
    end for
  end if
  split = Instr(1, current, " · S")
  if split > 1 then current = Left(current, split - 1)
  m.top.findNode("now").text = current
  m.top.findNode("now").font.size = 21
  m.top.findNode("nowTime").text = currentTime
  m.top.findNode("nowTime").font.size = 19
  if art <> invalid and Instr(1, art, "/api/plex/image?") > 0 then art = art.Replace("size=backdrop", "size=poster")
  if m.top.findNode("logo").uri <> art then m.top.findNode("logo").uri = art
  m.top.findNode("progress").width = 176 * progress
  fields = ["next", "later", "laterTwo", "laterThree", "laterFour", "laterFive", "laterSix"]
  for index = 0 to 6
    caption = "â€”" : time = ""
    if index < upcoming.Count()
      program = upcoming[index]
      caption = program.title
      split = Instr(1, caption, " Â· S")
      time = localProgramTime(program.start_epoch_ms)
      if split > 1 then caption = Left(caption, split - 1)
    end if
    m.top.findNode(fields[index]).text = caption
    m.top.findNode(fields[index]).font.size = 21
    m.top.findNode(fields[index] + "Time").text = time
    m.top.findNode(fields[index] + "Time").font.size = 19
  end for
end sub
sub focusChanged()
  if m.top.focusPercent > 0.5 then m.top.findNode("background").uri = "pkg:/images/button-focus.9.png" else m.top.findNode("background").uri = "pkg:/images/button-normal.9.png"
end sub
