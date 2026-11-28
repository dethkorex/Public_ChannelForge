sub paint()
  item = m.top.itemContent
  if item = invalid or m.top.width < 165 then return
  width = m.top.width
  artWidth = Int(width * 0.43)
  left = artWidth + 14
  captionWidth = width - left - 12
  outline = m.top.findNode("outline")
  outline.width = width
  outline.height = m.top.height
  if m.top.itemHasFocus then outline.uri = "pkg:/images/card-cyan.9.png" else outline.uri = "pkg:/images/card-frame.9.png"
  m.top.findNode("card").width = width - 4
  m.top.findNode("card").height = m.top.height - 4
  m.top.findNode("art").width = artWidth
  m.top.findNode("art").height = m.top.height - 4
  title = m.top.findNode("title")
  title.width = captionWidth
  title.text = item.title
  title.font.size = 24
  title.translation = [left, 17]
  caption = m.top.findNode("caption")
  caption.width = captionWidth
  caption.text = item.shortDescriptionLine1
  caption.font.size = 21
  caption.translation = [left, 50]
  m.top.findNode("art").uri = item.hdPosterUrl
  m.top.findNode("track").width = captionWidth
  m.top.findNode("track").translation = [left, m.top.height - 26]
  m.top.findNode("track").visible = item.progress > 0
  m.top.findNode("progress").width = captionWidth * item.progress
  m.top.findNode("progress").translation = [left, m.top.height - 26]
end sub
