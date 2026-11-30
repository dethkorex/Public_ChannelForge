sub init()
  m.poster = m.top.findNode("art")
  m.poster.observeField("loadStatus", "artChanged")
end sub
sub paint()
  item = m.top.itemContent
  if item = invalid or m.poster = invalid then return
  width = m.top.width : height = m.top.height
  for each id in ["body", "art", "outline"]
    node = m.top.findNode(id)
    node.width = width - 4 : node.height = height - 4
  end for
  outline = m.top.findNode("outline")
  outline.width = width : outline.height = height
  if m.top.itemHasFocus then outline.uri = "pkg:/images/card-cyan.9.png" else outline.uri = "pkg:/images/card-frame.9.png"
  art = item.hdPosterUrl
  if item.landscapeArtwork <> invalid and item.landscapeArtwork <> "" then art = item.landscapeArtwork
  m.poster.uri = art
  m.top.findNode("shade").translation = [2, height - 68]
  m.top.findNode("shade").width = width - 4 : m.top.findNode("shade").height = 66
  m.top.findNode("title").translation = [12, height - 64]
  m.top.findNode("title").width = width - 24 : m.top.findNode("title").height = 30
  m.top.findNode("title").text = item.title
  m.top.findNode("caption").translation = [12, height - 35]
  m.top.findNode("caption").width = width - 24 : m.top.findNode("caption").height = 26
  m.top.findNode("caption").text = item.shortDescriptionLine1
  m.top.findNode("play").translation = [width - 36, 10]
  fraction = 0.0
  if item.progress <> invalid then fraction = item.progress
  m.top.findNode("track").translation = [12, height - 9]
  m.top.findNode("track").width = width - 24 : m.top.findNode("track").visible = fraction > 0
  m.top.findNode("progress").translation = [12, height - 9]
  m.top.findNode("progress").width = (width - 24) * fraction
end sub
sub artChanged()
  item = m.top.itemContent
  if item = invalid then return
  if m.poster.loadStatus = "failed" and m.poster.uri <> item.hdPosterUrl
    m.poster.loadDisplayMode = "scaleToZoom"
    m.poster.uri = item.hdPosterUrl
  end if
end sub
