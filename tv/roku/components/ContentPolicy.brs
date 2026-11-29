' Only explicit pornography metadata is prohibited. Ordinary R/TV-MA films remain supported.
function prohibitedAdultMedia(item as dynamic) as boolean
  if type(item) <> "roAssociativeArray" then return false
  rating = item.content_rating
  if rating = invalid then rating = item.OfficialRating
  if rating = invalid then rating = item.channel_rating
  if GetInterface(rating, "ifString") <> invalid
    rating = UCase(rating.Trim())
    prefix = CreateObject("roRegex", "^(US|USA|MPAA)[: -]+", "")
    rating = prefix.Replace(rating, "")
    for each value in ["X", "XX", "XXX", "X-RATED", "XXX-RATED", "R18", "18XXX", "PORN", "PORNOGRAPHIC"]
      if rating = value then return true
    end for
  end if
  for each flag in ["is_adult", "adult", "IsAdult", "pornographic"]
    if type(item[flag]) = "Boolean" or type(item[flag]) = "roBoolean"
      if item[flag] then return true
    end if
  end for
  for each field in ["genres", "tags", "program_tags"]
    values = item[field]
    if GetInterface(values, "ifString") <> invalid then values = [values]
    if type(values) = "roArray"
      for each value in values
        if GetInterface(value, "ifString") <> invalid
          value = LCase(value.Trim())
          for each explicit in ["porn", "pornography", "pornographic", "adult entertainment", "hardcore pornography", "hentai"]
            if value = explicit then return true
          end for
        end if
      end for
    end if
  end for
  return false
end function
