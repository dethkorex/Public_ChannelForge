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

function kidsMovieRating(value as dynamic) as boolean
  if GetInterface(value, "ifString") = invalid then return false
  rating = UCase(value.Trim())
  prefix = CreateObject("roRegex", "^(US|USA|MPAA|GB|UK|AU|CA|NZ|DE|FR)[: -]+", "")
  rating = prefix.Replace(rating, "")
  spacing = CreateObject("roRegex", "[- _]+", "")
  rating = spacing.ReplaceAll(rating, "")
  for each allowed in ["G", "PG", "PG13", "TVY", "TVY7", "TVY7FV", "TVG", "TVPG", "TV14", "U", "UC", "12A", "14A", "M", "M15+", "MA15+"]
    if rating = allowed then return true
  end for
  age = CreateObject("roRegex", "^(FSK|R)?([0-9]|1[0-6])[+]?$", "")
  return age.IsMatch(rating)
end function
