"""Collect current regional XMLTV listings for exact national feed matches."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree

from providers.iptv_guide import feed_mapping


COUNTRIES = {
    "au": "australia", "ca": "canada", "in": "india", "uk": "unitedkingdom",
    "us": "unitedstates", "nz": "newzealand", "za": "southafrica", "sg": "singapore",
    "jm": "jamaica", "tt": "trinidad", "ke": "kenya", "kr": "korea", "ie": "ireland",
    "pk": "pakistan", "fr": "france", "pl": "poland", "nl": "netherlands",
    "de": "germany", "pt": "portugal", "qa": "qatar", "ae": "uae",
}
SIMULCASTS = {"Channel4.uk@UK"}
REGIONAL_ALIASES = {
    "in": {
        "CNNNews18..in": "CNNNews18.in@SD",
        "INDIATODAY.in": "IndiaToday.in@SD",
        "REPUBLICTV.in": "RepublicTV.in@SD",
    },
    "us": {
        "AAndECrime360.us": "Crime360.us@SD",
        "MADEHomeMadeNation.us": "HomeMadeNation.us@SD",
        "YTAYoutooAmerica.us": "YTATV.us@SD",
        "ACETV.us": "AceTV.us@KCKSLD",
        "AWEPlus.us": "AWEPlus.us@KPVMLD",
        "Cornerstone.us": "CornerstoneTV.us@SD",
        "DENVR8.us": "Denver8TV.us@SD",
        "ABCWTXLTallahasseeFL.us": "ABC.us@WTXLTV",
        "CBSWHIODaytonOH.us": "CBS.us@WHIOTV",
        "CNNInternationalNorthAmerica.us": "CNNInternational.us@NorthAmerica",
        "FOXKRIVHOUSTONTX.us": "Fox.us@KRIV",
        "KSCNDT.us": "ScientologyNetwork.us@KSCNTV",
        "KTOODT.us": "KTOO360TV.us@KTOOTV",
        "KVTNDT.us": "KVTNDT251.us@HD",
        "KPVMLD.us": "StoryTelevision.us@KPVMLD",
        "NBCWNYTAlbanyNY.us": "NBC.us@WNYT",
        "PBSKidsLocalKHETDT3HonoluluHI.us": "PBSKidsHawaii.us@SD",
        "PBSKidsWestStream.us": "PBSKidsPacific.us@SD",
        "WNABDT.us": "Roar.us@WTVF",
        "WVVHCD.us": "WVVHCD181.us@HD",
        "TYTTheYoungTurks.us": "TheYoungTurks.us@SD",
    },
    "ca": {
        "CAAmazingDiscoveries.ca": "AmazingDiscoveriesTV.ca@SD",
        "CAGamePlus.ca": "GamePlus.ca@SD",
        "CITYNEWS247TORONTO.ca": "CityNewsToronto.ca@SD",
        "CITYNEWS247VANCOUVER.ca": "CityNewsVancouver.ca@SD",
        "CP24HD.ca": "CP24.ca@SD",
        "NTVSTJOHN.ca": "NTV.ca@CJONDT",
        "StingrayDJazz.ca": "StingrayDJAZZ.ca@SD",
    },
}
BAD_TITLES = {"channel no longer available", "no programming information", "off air", "to be announced"}
READ_SIZE = 128 * 1024
MAX_XML_SIZE = 256 * 1024 * 1024
MAX_US_XML_SIZE = 512 * 1024 * 1024


def station_ids(mapping, country):
    exact = {
        station: viewer
        for feed_id, viewer in mapping.items()
        for station, _, variant in [feed_id.partition("@")]
        if station.endswith("." + country) and (variant in {"SD", "HD", "UHD"} or feed_id in SIMULCASTS)
    }
    return exact | {source: mapping[variant] for source, variant in REGIONAL_ALIASES.get(country, {}).items()
                    if variant in mapping}


def programme(element, first, last):
    try:
        start = datetime.strptime(element.get("start", ""), "%Y%m%d%H%M%S %z").astimezone(timezone.utc)
        stop = datetime.strptime(element.get("stop", ""), "%Y%m%d%H%M%S %z").astimezone(timezone.utc)
    except ValueError:
        return None
    title = (element.findtext("title") or "").strip()[:180]
    if stop <= start or stop <= first or start >= last or not title or title.casefold() in BAD_TITLES:
        return None
    return {"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
            "stop_epoch_ms": int(stop.timestamp()) * 1000}


def parse_schedule(stream, ids, now, *, max_xml_size=MAX_XML_SIZE):
    parser = ElementTree.XMLPullParser(("start", "end"))
    first, last = now - timedelta(hours=1), now + timedelta(hours=36)
    root = None
    programmes = {}
    size = 0
    prolog = stream.read(READ_SIZE)
    if b"<!DOCTYPE" in prolog.upper():
        prolog = prolog.replace(b'<!DOCTYPE tv SYSTEM "xmltv.dtd">', b"", 1)
        if b"<!DOCTYPE" in prolog.upper():
            raise ValueError("Unsupported XMLTV document type")
    chunk = prolog
    while chunk:
        size += len(chunk)
        if size > max_xml_size:
            raise ValueError("Regional guide exceeds the download budget")
        parser.feed(chunk)
        for event, element in parser.read_events():
            if root is None:
                if event != "start" or element.tag != "tv":
                    raise ValueError("Invalid XMLTV root")
                root = element
            elif event == "end" and element.tag in {"programme", "channel"}:
                viewer = ids.get(element.get("channel")) if element.tag == "programme" else None
                if viewer:
                    row = programme(element, first, last)
                    if row is not None:
                        programmes.setdefault(viewer, []).append(row)
                root.remove(element)
        if root is None:
            raise ValueError("Missing XMLTV root")
        chunk = stream.read(READ_SIZE)
    parser.close()
    return {
        viewer: sorted(rows, key=lambda row: row["start_epoch_ms"])[:240]
        for viewer, rows in programmes.items()
    }


def collect(mapping, now):
    def load(country):
        matches = station_ids(mapping, country)
        if not matches:
            return {}
        address = f"https://www.open-epg.com/files/{COUNTRIES[country]}.xml.gz"
        try:
            with urlopen(address, timeout=18) as response, gzip.GzipFile(fileobj=response) as stream:
                return parse_schedule(stream, matches, now,
                    max_xml_size=MAX_US_XML_SIZE if country == "us" else MAX_XML_SIZE)
        except (OSError, EOFError, ValueError, ElementTree.ParseError) as error:
            print(f"Regional guide for {country} unavailable ({type(error).__name__}).")
            return {}

    schedules = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(load, COUNTRIES):
            schedules.update(result)
    broadcaster_feeds = (
        ("FTFSports.us@SD", "FTFLive.com", "https://1622862207.rsc.cdn77.org/FTF/ftf_schedule.xml"),
        ("LacrosseTV.us@SD", "LSN", "https://1840769862.rsc.cdn77.org/FTF/lsn_schedule.xml"),
    )
    for feed, source, address in broadcaster_feeds:
        if feed not in mapping:
            continue
        try:
            with urlopen(address, timeout=12) as response:
                schedules.update(parse_schedule(response, {source: mapping[feed]}, now, max_xml_size=500_000))
        except (OSError, EOFError, ValueError, ElementTree.ParseError) as error:
            print(f"Broadcaster guide for {feed} unavailable ({type(error).__name__}).")
    return schedules


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    mapping = feed_mapping(args.catalog) if args.catalog.is_dir() else json.loads(args.catalog.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    fresh = collect(mapping, now)
    if not fresh:
        raise SystemExit("Regional sources returned no listings. Retaining the previous data.")
    try:
        previous = json.loads(args.output.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    cutoff = int((now - timedelta(hours=1)).timestamp()) * 1000
    missing = {key: [row for row in rows if row["stop_epoch_ms"] > cutoff]
               for key, rows in previous.items() if key not in fresh}
    fresh.update({key: rows for key, rows in missing.items() if rows})
    stage = args.output.with_suffix(".tmp")
    stage.write_text(json.dumps(fresh, ensure_ascii=True, separators=(",", ":")) + "\n", encoding="utf-8")
    stage.replace(args.output)
    print(f"Regional XMLTV listings for {len(fresh)} stations.")


if __name__ == "__main__":
    main()
