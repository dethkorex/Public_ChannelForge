sub Main(args as dynamic)
  screen = CreateObject("roSGScreen")
  port = CreateObject("roMessagePort")
  screen.SetMessagePort(port)
  input = CreateObject("roInput")
  input.SetMessagePort(port)
  device = CreateObject("roDeviceInfo")
  device.SetMessagePort(port)
  device.EnableLowGeneralMemoryEvent(true)
  memory = CreateObject("roAppMemoryMonitor")
  if memory <> invalid
    memory.SetMessagePort(port)
    memory.EnableMemoryWarningEvent(true)
    print "[ChannelForge] App memory limits: "; FormatJson(memory.GetChannelMemoryLimit())
  end if
  scene = screen.CreateScene("MainScene")
  screen.Show()
  healthStore = CreateObject("roRegistrySection", "ChannelForgeHealth")
  retryPayload = healthStore.Read("pending")
  healthRetry = invalid
  if retryPayload <> "" then healthRetry = postAlphaReport(retryPayload, port)
  healthClock = CreateObject("roTimespan")
  if type(args) <> "roAssociativeArray" then args = {}
  scene.deepLinkRequest = args
  while true
    message = wait(1000, port)
    if type(message) = "roAppMemoryNotificationEvent" or type(message) = "roAppMemoryMonitorEvent"
      if memory <> invalid
        print "[ChannelForge] Memory percent: "; memory.GetMemoryLimitPercent(); " available KB: "; memory.GetChannelAvailableMemory()
        if memory.GetMemoryLimitPercent() >= 80 then scene.memoryPressure = true
      end if
    else if type(message) = "roDeviceInfoEvent"
      info = message.GetInfo()
      if info.generalMemoryLevel = "low" or info.generalMemoryLevel = "critical" then scene.memoryPressure = true
    end if
    if scene.exitRequested
      sendLiveDeparture(scene.liveDepartureUrl)
      sendAlphaShutdown(scene.alphaHealth)
      screen.Close()
      return
    end if
    if healthClock.TotalSeconds() >= 30
      healthStore.Write("pending", FormatJson(alphaReport(scene.alphaHealth)))
      healthStore.Flush()
      healthClock.Mark()
    end if
    if type(message) = "roUrlEvent" and healthRetry <> invalid
      if message.GetSourceIdentity() = healthRetry.GetIdentity()
        if (message.GetResponseCode() = 200 or message.GetResponseCode() = 204) and healthStore.Read("pending") = retryPayload
          healthStore.Delete("pending")
          healthStore.Flush()
        end if
        print "[ChannelForge] Pending diagnostics HTTP "; message.GetResponseCode()
        healthRetry = invalid
      end if
    end if
    if type(message) = "roSGScreenEvent"
      if message.IsScreenClosed()
        sendLiveDeparture(scene.liveDepartureUrl)
        sendAlphaShutdown(scene.alphaHealth)
        return
      end if
    else if type(message) = "roInputEvent"
      if message.IsInput()
        info = message.GetInfo()
        if type(info) = "roAssociativeArray" and (info.contentId <> invalid or info.mediaType <> invalid)
          scene.deepLinkRequest = info
        end if
      end if
    end if
  end while
end sub

sub sendLiveDeparture(address as dynamic)
  if address = invalid or address = "" then return
  transfer = CreateObject("roUrlTransfer")
  transfer.SetCertificatesFile("common:/certs/ca-bundle.crt")
  transfer.SetUrl(address)
  port = CreateObject("roMessagePort")
  transfer.SetMessagePort(port)
  if transfer.AsyncGetToString()
    if wait(800, port) = invalid then transfer.AsyncCancel()
  end if
end sub

sub sendAlphaShutdown(snapshot as dynamic)
  registry = CreateObject("roRegistrySection", "ChannelForgeHealth")
  payload = FormatJson(alphaReport(snapshot))
  registry.Write("pending", payload)
  registry.Flush()
  port = CreateObject("roMessagePort")
  transfer = postAlphaReport(payload, port)
  if transfer <> invalid
    result = wait(1600, port)
    if result <> invalid then print "[ChannelForge] Shutdown diagnostics HTTP "; result.GetResponseCode()
    if result <> invalid and (result.GetResponseCode() = 200 or result.GetResponseCode() = 204)
      if registry.Read("pending") = payload then registry.Delete("pending") : registry.Flush()
    else
      transfer.AsyncCancel()
    end if
  end if
end sub

function alphaReport(snapshot as dynamic) as object
  app = CreateObject("roAppInfo")
  report = {platform:"roku", component:"tv", app:app.GetValue("channelforge_version"), report_type:"exit"}
  if type(snapshot) = "roAssociativeArray"
    for each field in ["kind", "delivery_path", "stalls", "stall_ms", "first_progress_ms", "retries", "width", "height", "sdk"]
      if snapshot[field] <> invalid then report[field] = snapshot[field]
    end for
  end if
  return report
end function

function postAlphaReport(payload as string, port as object) as dynamic
  report = ParseJson(payload)
  if type(report) <> "roAssociativeArray" or report.platform <> "roku" or report.component <> "tv" then return invalid
  transfer = CreateObject("roUrlTransfer")
  transfer.SetCertificatesFile("common:/certs/ca-bundle.crt")
  transfer.SetUrl("https://channelforge-directory.fresh-anorak.workers.dev/v1/diagnostics/exit")
  transfer.AddHeader("Content-Type", "application/json")
  transfer.SetMessagePort(port)
  clean = {platform:"roku", component:"tv", app:report.app, report_type:"exit"}
  for each field in ["kind", "delivery_path", "stalls", "stall_ms", "first_progress_ms", "retries", "width", "height", "sdk"]
    if report[field] <> invalid then clean[field] = report[field]
  end for
  if transfer.AsyncPostFromString(FormatJson(clean)) then return transfer
  return invalid
end function
