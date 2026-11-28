sub init()
  m.poster = m.top.findNode("poster")
  m.poster.observeField("loadStatus", "posterChanged")
end sub
sub changed()
  item = m.top.itemContent
  if item = invalid then return
  m.top.findNode("initial").text = Left(item.title, 1)
  m.fallback = item.hdPosterUrl
  art = m.fallback
  if item.landscapeArtwork <> invalid and item.landscapeArtwork <> "" then art = item.landscapeArtwork
  if art = m.fallback
    m.poster.loadDisplayMode = "scaleToFit"
  else
    m.poster.loadDisplayMode = "scaleToZoom"
  end if
  m.poster.uri = art
  m.top.findNode("title").text = item.title
  m.top.findNode("title").font.size = 22
  layout()
end sub
sub layout()
  width = m.top.width
  height = m.top.height
  if width < 100 or height < 50 or m.poster = invalid then return
  m.top.findNode("outline").width = width
  m.top.findNode("outline").height = height
  m.poster.width = width - 4
  m.poster.height = height - 4
  m.top.findNode("initial").width = width - 4
  m.top.findNode("initial").height = height - 4
  m.top.findNode("body").width = width - 4
  m.top.findNode("body").height = height - 4
  m.top.findNode("tag").width = width - 72
  m.top.findNode("tag").translation = [9, height - 43]
  m.top.findNode("badge").translation = [width - 57, height - 41]
  m.top.findNode("badgeText").translation = [width - 57, height - 41]
  label = m.top.findNode("title")
  label.width = width - 78
  label.translation = [15, height - 43]
end sub
sub posterChanged()
  if m.poster.loadStatus = "failed" and m.fallback <> invalid and m.poster.uri <> m.fallback
    m.poster.loadDisplayMode = "scaleToFit"
    m.poster.uri = m.fallback
  end if
end sub

sub focused()
  outline = m.top.findNode("outline")
  if m.top.itemHasFocus then outline.uri = "pkg:/images/card-focus.9.png" else outline.uri = "pkg:/images/card-gold.9.png"
end sub
