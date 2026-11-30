sub init()
  m.top.functionName = "load"
end sub
sub load()
  root = CreateObject("roSGNode", "ContentNode")
  m.top.nextOffset = -1
  if m.top.url = "" then m.top.loaded = true : m.top.content = root : return
  joiner = "?"
  if Instr(1, m.top.url, "?") > 0 then joiner = "&"
  query = "limit=24&sort=title&offset=" + m.top.offset.ToStr()
  if m.top.recent then query = "limit=6&sort=added"
  if m.top.movieId <> "" then query = "limit=1&id=" + m.top.movieId
  if m.top.filters <> invalid and not m.top.recent and m.top.movieId = ""
    encoder = CreateObject("roUrlTransfer")
    for each name in ["q", "decade", "genre", "rating", "kids_only"]
      value = m.top.filters[name]
      if GetInterface(value, "ifString") <> invalid and value <> "" then query += "&" + name + "=" + encoder.Escape(value)
    end for
  end if
  payload = requestVaultPage(m.top.url + joiner + query)
  cursor = m.top.offset
  if m.top.filters <> invalid
    if m.top.filters.kids_only = "1" and not m.top.recent and m.top.movieId = ""
      for skipped = 0 to 2
        if type(payload) <> "roAssociativeArray" or type(payload.items) <> "roArray" then exit for
        found = false
        for each item in payload.items
          if type(item) = "roAssociativeArray"
            if kidsMovieRating(item.content_rating) and not prohibitedAdultMedia(item) then found = true
          end if
        end for
        if found or payload.movie_filters_version <> invalid or payload.next_offset = invalid then exit for
        if payload.next_offset <= cursor then exit for
        cursor = payload.next_offset
        offsetPattern = CreateObject("roRegex", "offset=[0-9]+", "")
        nextQuery = offsetPattern.Replace(query, "offset=" + cursor.ToStr())
        payload = requestVaultPage(m.top.url + joiner + nextQuery)
      end for
    end if
  end if
  if type(payload) = "roAssociativeArray" and type(payload.items) = "roArray"
    m.top.loaded = true
    if payload.total <> invalid then m.top.total = payload.total
    if type(payload.genres) = "roArray" then m.top.genres = payload.genres
    if type(payload.ratings) = "roArray" then m.top.ratings = payload.ratings
    if payload.next_offset <> invalid and payload.next_offset > m.top.offset then m.top.nextOffset = payload.next_offset
    seen = {}
    match = CreateObject("roRegex", "[^[:alnum:]]+", "")
    for each item in payload.items
      if type(item) = "roAssociativeArray" and (m.top.movieId = "" or item.id = m.top.movieId)
        appendMovie(root, seen, match, item)
      end if
    end for
  end if
  m.top.content = root
end sub
sub appendMovie(root as object, seen as object, match as object, item as dynamic)
  if type(item) <> "roAssociativeArray" or GetInterface(item.title, "ifString") = invalid then return
  if prohibitedAdultMedia(item) then return
  if m.top.filters <> invalid
    if m.top.filters.kids_only = "1" and not m.top.recent and m.top.movieId = ""
      if not kidsMovieRating(item.content_rating) then return
    end if
  end if
  if item.type <> "movie" or item.stream_url = invalid or item.stream_url = "" then return
  year = ""
  if item.year <> invalid then year = item.year.ToStr()
  key = match.ReplaceAll(LCase(item.title), " ").Trim() + "|" + year
  if seen.DoesExist(key) then return
  seen[key] = true
  node = root.CreateChild("ContentNode")
  node.AddFields({movieKey: key})
  landscape = ""
  if item.backdrop_url <> invalid then landscape = item.backdrop_url
  if Instr(1, landscape, "/api/plex/image?") > 0 then landscape = landscape.Replace("size=backdrop", "size=poster")
  node.AddFields({landscapeArtwork: landscape})
  if m.top.recent
    added = false
    if item.added_at <> invalid then added = item.added_at > 0
    node.AddFields({hasAddedDate: added})
  end if
  node.title = item.title
  if item.duration_ms <> invalid then node.length = Int(item.duration_ms / 1000#)
  node.url = item.stream_url
  node.streamFormat = "hls"
  if item.summary <> invalid then node.description = item.summary
  if item.poster_url <> invalid then node.hdPosterUrl = item.poster_url
  node.shortDescriptionLine1 = year
end sub

function requestVaultPage(address as string) as dynamic
  transfer = CreateObject("roUrlTransfer") : transfer.SetCertificatesFile("common:/certs/ca-bundle.crt") : transfer.SetUrl(address)
  transfer.EnableEncodings(true)
  transfer.SetMinimumTransferRate(128, 10)
  port = CreateObject("roMessagePort")
  transfer.SetMessagePort(port)
  payload = invalid
  if transfer.AsyncGetToString()
    response = wait(8000, port)
    if response <> invalid and response.GetResponseCode() = 200
      payload = ParseJson(response.GetString())
    else
      transfer.AsyncCancel()
    end if
  end if
  return payload
end function
