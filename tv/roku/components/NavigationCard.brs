sub itemChanged()
  if m.observedItem <> invalid then m.observedItem.unobserveField("active")
  m.observedItem = m.top.itemContent
  if m.observedItem <> invalid then m.observedItem.observeField("active", "paint")
  paint()
end sub
sub paint()
  item = m.top.itemContent
  if item = invalid then return
  background = m.top.findNode("background")
  label = m.top.findNode("title")
  background.width = m.top.width
  background.visible = m.top.focusPercent > 0.5 or item.active = true
  label.width = m.top.width - 54
  label.text = item.title
  m.top.findNode("icon").uri = item.hdPosterUrl
  if background.visible then label.color = "0xffffffff" else label.color = "0xb7c8e5ff"
end sub
