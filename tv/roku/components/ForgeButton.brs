sub init()
  m.top.observeField("focusedChild", "paint")
  paint()
end sub

sub paint()
  surface = m.top.findNode("surface")
  label = m.top.findNode("label")
  if surface = invalid or label = invalid then return
  surface.width = m.top.width
  surface.height = m.top.height
  label.width = m.top.width - 16
  label.height = m.top.height
  label.translation = [8, 0]
  label.text = m.top.text
  label.font.size = 26
  skin = "button-normal"
  if m.top.HasFocus()
    skin = "button-focus"
  end if
  label.color = "0xeaf8ffff"
  if m.top.accent = "cyan" or m.top.accent = "green"
    skin = "button-primary"
    if m.top.accent = "green" then skin = "button-green"
    if m.top.HasFocus() then skin += "-focus"
    label.color = "0x061d17ff"
  end if
  surface.uri = "pkg:/images/" + skin + ".9.png"
  hamburger = m.top.findNode("hamburger")
  hamburger.visible = m.top.text = "☰"
  hamburger.translation = [(m.top.width - 34) / 2, (m.top.height - 28) / 2]
  label.visible = not hamburger.visible
  icon = m.top.findNode("playIcon")
  icon.visible = Left(m.top.text, 1) = "▶"
  icon.translation = [12, (m.top.height - 20) / 2]
  icon.blendColor = "0xffffffff"
  if icon.visible
    label.text = Mid(m.top.text, 2).Trim()
    label.translation = [30, 0]
    label.width = m.top.width - 38
    if m.top.accent <> "" then icon.blendColor = "0x061d17ff"
  end if
  subtitle = m.top.findNode("subtitle")
  subtitle.visible = m.top.subtitle <> ""
  if subtitle.visible
    label.horizAlign = "left"
    label.vertAlign = "top"
    label.translation = [76, 17]
    label.height = 38
    label.width = m.top.width - 100
    label.font.size = 32
    subtitle.text = m.top.subtitle
    subtitle.translation = [76, 55]
    subtitle.width = m.top.width - 100
    subtitle.height = 30
  end if
end sub

function onKeyEvent(key as string, press as boolean) as boolean
  if key <> "OK" then return false
  if press then m.top.buttonSelected = m.top.buttonSelected + 1
  return true
end function
