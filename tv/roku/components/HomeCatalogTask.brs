sub init()
  m.top.functionName = "load"
end sub
sub load()
  root = CreateObject("roSGNode", "ContentNode")
  seen = {}
  match = CreateObject("roRegex", "[^[:alnum:]]+", "")
  if type(m.top.sources) = "roArray"
    for each source in m.top.sources
      for each order in ["popular", "added"]
        joiner = "?"
        if Instr(1, source.url, "?") > 0 then joiner = "&"
        encoder = CreateObject("roUrlTransfer")
        payload = homeRequest(source.url + joiner + "limit=12&sort=" + order + "&seed=" + encoder.Escape(m.top.seed))
        if type(payload) = "roAssociativeArray" and type(payload.items) = "roArray"
          for each row in payload.items
            if type(row) = "roAssociativeArray" and row.type = "movie" and not prohibitedAdultMedia(row)
              if GetInterface(row.title, "ifString") <> invalid and GetInterface(row.stream_url, "ifString") <> invalid
                year = ""
                if row.year <> invalid then year = row.year.ToStr()
                key = match.ReplaceAll(LCase(row.title), " ").Trim() + "|" + year
                score = 0
                if type(row.audience) = "roAssociativeArray"
                  if row.audience.recent_plays <> invalid then score = Int(row.audience.recent_plays)
                end if
                if not seen.DoesExist(key) or score > seen[key].homeScore
                  node = CreateObject("roSGNode", "ContentNode")
                  node.AddFields({movieKey: key, savedStudioId: source.id, homeScore: score, addedAt: 0.0, landscapeArtwork: ""})
                  node.title = row.title : node.url = row.stream_url : node.streamFormat = "hls"
                  node.shortDescriptionLine1 = year
                  if row.summary <> invalid then node.description = row.summary
                  if row.poster_url <> invalid then node.hdPosterUrl = row.poster_url
                  if row.backdrop_url <> invalid then node.landscapeArtwork = row.backdrop_url.Replace("size=backdrop", "size=poster")
                  if row.duration_ms <> invalid then node.length = Int(row.duration_ms / 1000#)
                  if row.added_at <> invalid then node.addedAt = row.added_at
                  seen[key] = node
                end if
              end if
            end if
          end for
        end if
      end for
    end for
  end if
  for each key in seen.Keys()
    root.AppendChild(seen[key])
  end for
  m.top.content = root
end sub
function homeRequest(address as string) as dynamic
  transfer = CreateObject("roUrlTransfer")
  transfer.SetCertificatesFile("common:/certs/ca-bundle.crt")
  transfer.EnableEncodings(true)
  transfer.SetUrl(address)
  port = CreateObject("roMessagePort")
  transfer.SetMessagePort(port)
  if not transfer.AsyncGetToString() then return invalid
  response = wait(2500, port)
  if response = invalid
    transfer.AsyncCancel()
    return invalid
  end if
  if response.GetResponseCode() <> 200 then return invalid
  return ParseJson(response.GetString())
end function
