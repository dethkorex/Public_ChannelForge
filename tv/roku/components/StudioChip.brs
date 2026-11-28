sub paint()
  item = m.top.itemContent
  if item = invalid then return
  m.top.findNode("title").text = item.title
  m.top.findNode("title").color = "0xeaf8ffff"
  if item.active = true then m.top.findNode("title").color = "0xfff088ff"
  if m.top.itemHasFocus
    m.top.findNode("background").uri = "pkg:/images/button-focus.9.png"
  else
    m.top.findNode("background").uri = "pkg:/images/button-normal.9.png"
  end if
end sub
