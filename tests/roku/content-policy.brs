sub main()
  verify(prohibitedAdultMedia({content_rating: "US:XXX"}), "explicit rating blocked")
  verify(prohibitedAdultMedia({tags: ["Pornography"]}), "explicit tags blocked")
  verify(prohibitedAdultMedia({IsAdult: true}), "provider flag blocked")
  verify(not prohibitedAdultMedia({title: "xXx", content_rating: "PG-13"}), "title is not classified as pornography")
  verify(not prohibitedAdultMedia({content_rating: "TV-MA", genres: ["Adult Animation"]}), "mature mainstream content allowed")
  verify(not prohibitedAdultMedia({content_rating: "NC-17"}), "ordinary mature classification allowed")
  print "PASS Roku content policy"
end sub
sub verify(ok as boolean, label as string)
  if not ok
    print "FAILED: "; label
    stop
  end if
end sub
