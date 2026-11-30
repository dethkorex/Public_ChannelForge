sub paint()
  if m.top.itemContent = invalid then return
  m.top.findNode("label").text = m.top.itemContent.title
  m.top.findNode("icon").text = m.top.itemContent.shortDescriptionLine1
  if m.top.itemHasFocus
    m.top.findNode("frame").uri = "pkg:/images/button-focus.9.png"
  else
    m.top.findNode("frame").uri = "pkg:/images/button-normal.9.png"
  end if
end sub
