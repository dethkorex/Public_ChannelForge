"""Read published schedule data for explicitly matched external channels."""

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from concurrent.futures import ThreadPoolExecutor
from gzip import GzipFile
from io import BytesIO
import json
from hashlib import sha256
import csv
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

# The mapping names a specific feed. Other Al Jazeera channels have distinct schedules.
SOURCE = "https://raw.githubusercontent.com/sasagr/aljazeera-epg/main/aljazeera.xml"
XMLTV_ID = "aljazeera.english"
VIEWER_ID = "iptv-f96bc5715826b1ad1a99"
MAX_XML = 1024 * 1024
ATLAS_SOURCE = "https://broadcastatlas.com/guide.xml.gz"
MAPPING_BASE = "https://raw.githubusercontent.com/iptv-org/epg/master/sites/i.mjh.nz/"
REGIONAL_GUIDE_BASE = "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/"
SHARED_SOURCE = "https://raw.githubusercontent.com/dethkorex/Public_ChannelForge/main/directory/program-guide.json"
XUMO_MAPPING = "https://raw.githubusercontent.com/iptv-org/epg/master/sites/xumo.tv/xumo.tv.channels.xml"
XUMO_GUIDE = "https://valencia-app-mds.xumo.com/v2/epg/10006"
# Some channels moved in the current Xumo lineup. Channel IDs still gate every match.
XUMO_CURRENT_OFFSETS = {
    "99951318": 250, "99951328": 200, "99951344": 350, "99951545": 350, "99991121": 400, "99991742": 400,
    "99951409": 200,
    "99951376": 300,
}
XUMO_FEED_ALIASES = {
    "99951318": "AmericanNinjaWarrior.us@SD",
    "99951344": "JoelOsteenNetwork.us@HD",
    "99951409": "BarkTV.us@SD",
    "99991651": "NBCLXHome.us@HD",
}
MAX_ATLAS_GZIP = 8 * MAX_XML
MAX_ATLAS_XML = 48 * MAX_XML
PLEX_US_ALIASES = {
    "6a1610bebdf296985fd95603-69d80ed5db43551137a2ff86": "OnPatrolLive.us@HD",
    "6a1610bebdf296985fd95603-64f0d3ddc2bc9b9001d46ea4": "ReelzFamousInfamous.us@HD",
}
SAMSUNG_US_ALIASES = {"USBC44000226R": "bonappetit.us@SD"}
# Exact Pluto stream IDs, including feeds missing an upstream XMLTV alias.
PLUTO_FEED_ALIASES = {
    "PlutoTV/us#6452c814939a590008567a3b": "90sKids.us@SD",
    "PlutoTV/us#5ebc8688f3697d00072f7cf8": "BellatorMMA.us@SD",
    "PlutoTV/us#5e9f2c05172a0f0007db4786": "CBSSportsHQ.us@SD",
    "PlutoTV/ca#62bdb7f0db2eb30007376d4d": "Cheers.us@CA",
    "PlutoTV/us#61f33318210549000806a530": "ClassicMovieWesterns.us@SD",
    "PlutoTV/us#5efbd29e4aa26700076c0d06": "CSI.us@SD",
    "PlutoTV/us#62f54c11b3af68000702c304": "CSIMiami.us@SD",
    "PlutoTV/us#62f54c6439183b000769fb8f": "CSINY.us@SD",
    "PlutoTV/ca#62bdaf3470f09a000714a2f6": "Degrassi.us@US",
    "PlutoTV/ca#62e951258a26d40007b3034c": "DoraTV.us@CA",
    "PlutoTV/us#56171fafada51f8004c4b40f": "ForeverKids.us@SD",
    "PlutoTV/ca#62f4f90e39183b000769f12b": "Frasier.us@CA",
    "PlutoTV/ca#677f927554f43dad4b3258aa": "GarfieldandFriends.us@US",
    "PlutoTV/us#60f75771dfc72a00071fd0e0": "Gunsmoke.us@SD",
    "PlutoTV/us#5f7794162a4559000781fc12": "HappyDays.us@SD",
    "PlutoTV/us#6450209d939a5900084dba1d": "iCarly.us@SD",
    "PlutoTV/us#5db0ad56edc89300090d2ebb": "KidsMovieClub.us@SD",
    "PlutoTV/us#60fb01a24795a6000762fe83": "LEGOKidsTV.us@SD",
    "PlutoTV/us#5e66968a70f34c0007d050be": "MLB.us@SD",
    "PlutoTV/us#5ca672f515a62078d2ec0ad2": "MTVPlutoTV.us@US",
    "PlutoTV/us#5ced7d5df64be98e07ed47b6": "NFLChannel.us@SD",
    "PlutoTV/us#5ca6748a37b88b269472dad9": "NickJrPlutoTV.us@US",
    "PlutoTV/us#5ca673e0d0bd6c2689c94ce3": "NickelodeonPlutoTV.us@SD",
    "PlutoTV/us#5cb0cae7a461406ffe3f5213": "ParamountMovieChannel.us@SD",
    "PlutoTV/ca#62ea3c2e4823db00072788ed": "PlutoTVActionMovies.us@CA",
    "PlutoTV/ca#62ea3d24b8e02600071fa296": "PlutoTVComedyMovies.us@CA",
    "PlutoTV/us#6036e7c385749f00075dbd3b": "PlutoTVGameShows.us@SD",
    "PlutoTV/us#5a4d35dfa5c02e717a234f86": "PlutoTVHistory.us@US",
    "PlutoTV/us#569546031a619b8f07ce6e25": "PlutoTVHorror.us@US",
    "PlutoTV/us#5bb3fea0f711fd76340eebff": "PlutoTVMilitary.us@SD",
    "PlutoTV/us#5ba3fb9c4b078e0f37ad34e8": "PlutoTVSpotlight.us@SD",
    "PlutoTV/us#5b4e94282d4ec87bdcbb87cd": "PlutoTVWesterns.us@US",
    "PlutoTV/us#5f21ea08007a49000762d349": "SmithsonianChannelSelects.us@SD",
    "PlutoTV/us#5efbd39f8c4ce900075d7698": "StarTrek.us@US",
    "PlutoTV/us#65c69bbfd77d450008c7ffee": "StarTrekDeepSpaceNine.us@SD",
    "PlutoTV/us#695c32e61ca20bb8ca802eb9": "StarTrekTheNextGeneration.us@SD",
    "PlutoTV/us#634dacf51d90320007fcd5fa": "StarTrekVoyager.us@SD",
    "PlutoTV/us#5d81607ab737153ea3c1c80e": "TheAddamsFamily.us@SD",
    "PlutoTV/us#60f75178e7f8aa0007e9c259": "TheAndyGriffithShow.us@SD",
    "PlutoTV/ca#6565fefdc917a50008485cc6": "TheBeverlyHillbillies.us@CA",
    "PlutoTV/us#643f035d5a0cd50008361534": "ThePriceIsRight.us@HD",
    "PlutoTV/ca#64c220e15dc1660008a79c96": "ThePriceIsRightTheBarkerEra.us@SD",
    "PlutoTV/us#5ef3977e5d773400077de284": "ThreesCompany.us@SD",
    "PlutoTV/us#5d0c16d686454ead733d08f8": "TotallyTurtles.us@US",
    "PlutoTV/us#5d14fc31252d35decbc4080b": "YoMTV.us@SD"
}
PLUTO_FEED_ALIASES.update({
    "PlutoTV/us#68487fb3f212bedacf5a53e3": "50CentAction.us@SD",
    "PlutoTV/us#5f4d878d3d19b30007d2e782": "70sCinema.us@SD",
    "PlutoTV/us#5ca525b650be2571e3943c63": "80sRewind.us@SD",
    "PlutoTV/us#5f4d86f519358a00072b978e": "90sThrowback.us@SD",
    "PlutoTV/gb#5e8db96bccae160007c71eec": "Andromeda.us@UK",
    "PlutoTV/us#60a3d889a5b3690008dc7fe8": "BarRescue.us@SD",
    "PlutoTV/us#69d7ebff029c431826bd328e": "BattlestarGalactica.us@SD",
    "PlutoTV/ca#62bdae69a47b6c00076af298": "Baywatch.us@US",
    "PlutoTV/us#68e9913c4a666b9054849832": "Bonanza.us@SD",
    "PlutoTV/us#561c5b0dada51f8004c4d855": "ClassicMoviesChannel.us@SD",
    "PlutoTV/us#5f15e32b297f96000768f928": "ClassicTVComedy.us@SD",
    "PlutoTV/us#61325d18f5166c00081b84e0": "ClassicTVFamilies.us@US",
    "PlutoTV/ca#64f8a949f5b5e4000862467c": "ComedyCentralAnimation.us@SD",
    "PlutoTV/us#5f77939a630f530007dde654": "FamilyTies.us@SD",
    "PlutoTV/us#58e55b14ad8e9c364d55f717": "FlicksofFury.us@SD",
    "PlutoTV/ca#62ea45010d0611000839868c": "GordonRamsaysHellsKitchen.us@SD",
    "PlutoTV/us#68939e206727ec919bb39061": "HogansHeroes.us@SD",
    "PlutoTV/us#634f3011f4fff20007431641": "ILoveLucy.us@SD",
    "PlutoTV/us#60807fd5db701400078219c2": "InkMaster.us@SD",
    "PlutoTV/ca#66a105f4a79dea0008aa5e0f": "JAG.us@CA",
    "PlutoTV/ca#66bb3212fe11e5000883ea6b": "MarriedwithChildren.us@UK",
    "PlutoTV/us#60f754f98185580007eb0754": "Matlock.us@SD",
    "PlutoTV/us#5f77977bd924d80007eee60c": "MissionImpossible.us@SD",
    "PlutoTV/ca#654ca7f92c1d3300086b608c": "Nicktoons.us@CA",
    "PlutoTV/us#5d14fb6c84dd37df3b4290c5": "PeppaPig.us@SD",
    "PlutoTV/us#6197086891ddd4000739941a": "PerryMason.us@SD",
    "PlutoTV/us#561d7d484dc7c8770484914a": "PlutoTVAction.us@US",
    "PlutoTV/us#69d7ebb726eeec84158e28cb": "PlutoTVAdventure.us@US",
    "PlutoTV/us#5c665db3e6c01b72c4977bc2": "PlutoTVCultFilms.us@US",
    "PlutoTV/ca#69a9ae4d3bd16a4ed04240d7": "PlutoTVRetroActionMovies.us@CA",
    "PlutoTV/ca#6408b41b83f58900081d91ad": "PlutoTVRetroKid.us@CA",
    "PlutoTV/ca#66166cb1307fa30008f275e7": "PlutoTVSciFi.us@CA",
    "PlutoTV/us#563a970aa1a1f7fe7c9daad7": "PlutoTVScience.us@US",
    "PlutoTV/us#67352ed93a61d4000881f9fa": "PlutoTVTheTwilightZone.us@SD",
    "PlutoTV/gb#66f137cb483d460008ece053": "RugbyPassTV.uk@SD",
    "PlutoTV/us#60d39387706fe50007fda8e8": "PBRRidePass.us@SD",
    "PlutoTV/ca#63f87d057533d80008ab9549": "SpongeBobSquarePants.us@CA",
    "PlutoTV/ca#62bdb1c5e25122000798ac79": "SouthPark.us@CA",
    "PlutoTV/us#5e825550e758c700077b0aef": "TheRifleman.us@SD",
    "PlutoTV/us#664e640a0120f40008be4582": "TheWildWildWest.us@SD",
    "PlutoTV/us#5d40bebc5e3d2750a2239d7e": "TVLandDrama.us@SD",
    "PlutoTV/us#5c2d64ffbdf11b71587184b8": "TVLandSitcoms.us@SD",
    "PlutoTV/us#633354b63df9700007f6a1b7": "SitcomLegends.us@SD",
    "PlutoTV/ca#688a44cf5d73ec0a3f49718b": "WeedsNurseJackie.us@SD"
})

_lock = Lock()
_checked = float("-inf")
_programs = {}


def matched_programs(data, now, feed_ids, plex_region=False):
    data = data.replace(b'<!DOCTYPE tv SYSTEM "xmltv.dtd">', b'', 1)
    if b"<!DOCTYPE" in data.upper():
        raise ValueError("Unsupported XMLTV document")
    root = ElementTree.fromstring(data)
    if root.tag != "tv":
        raise ValueError("Unexpected XMLTV document")
    if plex_region:
        suffixes = {}
        for channel in root.iterfind("channel"):
            channel_id = channel.get("id", "")
            if re.fullmatch(r"[0-9a-f]{24}-[0-9a-f]{24}", channel_id):
                suffixes.setdefault(channel_id.split("-", 1)[1], []).append(channel_id)
        feed_ids = {
            suffixes[suffix][0]: viewer
            for channel_id, viewer in feed_ids.items()
            if (suffix := channel_id.partition("-")[2]) in suffixes and len(suffixes[suffix]) == 1
        } | feed_ids
    programmes = {}
    for node in root.iterfind("programme"):
        viewer_id = feed_ids.get(node.get("channel"))
        if viewer_id is None:
            continue
        try:
            start = datetime.strptime(node.get("start", ""), "%Y%m%d%H%M%S %z").astimezone(timezone.utc)
            stop = datetime.strptime(node.get("stop", ""), "%Y%m%d%H%M%S %z").astimezone(timezone.utc)
        except ValueError:
            continue
        title = (node.findtext("title") or "").strip()
        if not title or stop <= start or stop <= now - timedelta(hours=1) or start >= now + timedelta(days=1):
            continue
        programmes.setdefault(viewer_id, []).append({
            "title": title[:180], "start": start.isoformat(), "stop": stop.isoformat(),
            "start_epoch_ms": int(start.timestamp()) * 1000,
            "stop_epoch_ms": int(stop.timestamp()) * 1000,
        })
    return {key: sorted(rows, key=lambda row: row["start"])[:150] for key, rows in programmes.items()}


def xmltv_programs(data, now):
    return matched_programs(data, now, {XMLTV_ID: VIEWER_ID}).get(VIEWER_ID, [])


def feed_mapping(catalog):
    return {
        f'{station["station"]}@{station["feed"]}': station["id"]
        for page in sorted(Path(catalog).glob("[0-9]*.json"))
        for station in json.loads(page.read_text(encoding="utf-8"))
        if station.get("station") and station.get("feed")
    }


def atlas_schedule(feed_ids, now):
    with urlopen(ATLAS_SOURCE, timeout=12) as response:
        compressed = response.read(MAX_ATLAS_GZIP + 1)
    if len(compressed) > MAX_ATLAS_GZIP:
        raise ValueError("XMLTV download too large")
    with GzipFile(fileobj=BytesIO(compressed)) as guide:
        data = guide.read(MAX_ATLAS_XML + 1)
    if len(data) > MAX_ATLAS_XML:
        raise ValueError("XMLTV document too large")
    return matched_programs(data, now, feed_ids)


def fetch_bounded(url, limit, timeout=8):
    with urlopen(url, timeout=timeout) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Guide response too large")
    return data


def additional_schedules(feed_ids, now):
    candidates = {}
    errors = (OSError, EOFError, ValueError, ElementTree.ParseError)
    def mapping_for(provider):
        try:
            data = fetch_bounded(f"{MAPPING_BASE}i.mjh.nz_{provider}.channels.xml", 4 * MAX_XML)
            if b"<!DOCTYPE" in data.upper():
                return None
            return ElementTree.fromstring(data)
        except errors:
            return None

    # Independent public mapping lookups should not serialize nine timeouts.
    # map preserves provider preference while bounding connections and memory.
    providers = ("plex", "pluto", "roku", "samsung", "au", "nz", "pbs", "metv", "hgtvgo")
    with ThreadPoolExecutor(max_workers=3) as workers:
        mappings = list(workers.map(mapping_for, providers))
    for mapping in mappings:
        if mapping is None:
            continue
        for item in mapping.iter("channel"):
            variant = item.get("xmltv_id", "")
            viewer = feed_ids.get(variant)
            path, _, remote_id = item.get("site_id", "").partition("#")
            if viewer is None or item.get("lang") != "en" or not remote_id:
                continue
            if not re.fullmatch(r"[a-zA-Z0-9_]+(?:/[a-zA-Z0-9_]+){1,3}", path):
                continue
            country = variant.partition("@")[0].rsplit(".", 1)[-1]
            market = path.rsplit("/", 1)[1]
            if market not in ("all", "epg", "gb" if country == "uk" else country):
                continue
            candidates.setdefault(path, {})[remote_id] = viewer

    for source, feed in PLUTO_FEED_ALIASES.items():
        if feed in feed_ids:
            path, guide_id = source.split("#", 1)
            candidates.setdefault(path, {})[guide_id] = feed_ids[feed]

    for guide_id, feed in PLEX_US_ALIASES.items():
        if feed in feed_ids:
            candidates.setdefault("Plex/us", {})[guide_id] = feed_ids[feed]
    for guide_id, feed in SAMSUNG_US_ALIASES.items():
        if feed in feed_ids:
            candidates.setdefault("SamsungTVPlus/us", {})[guide_id] = feed_ids[feed]
    if "TalkTV.uk@SD" in feed_ids:
        candidates.setdefault("SamsungTVPlus/gb", {})["GB1200006IV"] = feed_ids["TalkTV.uk@SD"]
    # This US-owned channel's catalog variant explicitly identifies its UK feed.
    if "SoReal.us@UK" in feed_ids:
        candidates.setdefault("SamsungTVPlus/gb", {})["GBBD1100009M9"] = feed_ids["SoReal.us@UK"]
    if "StingrayHolidayscapes.ca@HD" in feed_ids:
        candidates.setdefault("SamsungTVPlus/ca", {})["CA4000013R"] = feed_ids["StingrayHolidayscapes.ca@HD"]
    if "EurovisionSport.uk@Europe" in feed_ids:
        candidates.setdefault("Plex/gb", {})["64305451fc3be5947773c339-69c416084906b54471aab101"] = feed_ids["EurovisionSport.uk@Europe"]
    if "FIFAPlusWomen.uk@English" in feed_ids:
        candidates.setdefault("SamsungTVPlus/gb", {})["GB3800009F0"] = feed_ids["FIFAPlusWomen.uk@English"]

    def load(item):
        path, matches = item
        try:
            data = fetch_bounded(f"{REGIONAL_GUIDE_BASE}{path}.xml", MAX_ATLAS_XML)
            return matched_programs(data, now, matches, plex_region=path.startswith("Plex/"))
        except errors:
            return {}

    schedules = {}
    with ThreadPoolExecutor(max_workers=3) as workers:
        for results in workers.map(load, sorted(candidates.items())):
            for viewer, programs in results.items():
                schedules.setdefault(viewer, programs)
    return schedules


def xumo_schedule(feed_ids, now):
    errors = (OSError, ValueError, ElementTree.ParseError)
    try:
        data = fetch_bounded(XUMO_MAPPING, 2 * MAX_XML)
        if b"<!DOCTYPE" in data.upper():
            return {}
        source = ElementTree.fromstring(data)
    except errors:
        return {}
    offsets = {}
    for row in source.iter("channel"):
        offset, _, station = row.get("site_id", "").partition("#")
        viewer = feed_ids.get(XUMO_FEED_ALIASES.get(station, row.get("xmltv_id")))
        if viewer and row.get("lang") == "en" and offset.isdecimal() and station.isdecimal():
            offsets.setdefault(XUMO_CURRENT_OFFSETS.get(station, int(offset)), {})[station] = viewer
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    block = begin.replace(hour=begin.hour // 6 * 6, minute=0, second=0, microsecond=0)
    items = []
    while block < end:
        items.extend((block, offset, mapping) for offset, mapping in offsets.items())
        block += timedelta(hours=6)

    def load(item):
        block, offset, mapping = item
        address = f"{XUMO_GUIDE}/{block:%Y%m%d}/{block.hour // 6}.json?f=asset.title&limit=50&offset={offset}"
        try:
            payload = json.loads(fetch_bounded(address, 2 * MAX_XML))
        except errors:
            return {}
        results = {}
        for channel in payload.get("channels", []):
            viewer = mapping.get(str(channel.get("channelId")))
            if not viewer:
                continue
            for slot in channel.get("schedule", []):
                asset = payload.get("assets", {}).get(slot.get("assetId"), {})
                title = str(asset.get("title") or "").strip()[:180]
                try:
                    start = datetime.fromisoformat(slot["start"]).astimezone(timezone.utc)
                    stop = datetime.fromisoformat(slot["end"]).astimezone(timezone.utc)
                except (KeyError, TypeError, ValueError):
                    continue
                if not title or stop <= start or stop <= begin or start >= end:
                    continue
                key = int(start.timestamp()) * 1000
                results.setdefault(viewer, {})[key] = {
                    "title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000,
                }
        return results

    schedules = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(load, items):
            for viewer, rows in result.items():
                schedules.setdefault(viewer, {}).update(rows)
    return {viewer: [rows[start] for start in sorted(rows)] for viewer, rows in schedules.items()}


TELVUE_GUIDES = (
    ("ScottsdaleChannel11.us@SD", "https://svnguide.scottsdaleaz.gov", 1, "Scottsdale Video Network"),
    ("LLBNHisLight.us@SD", "https://hislighthd.hostedbroadcasting.com", 3, "Channel 1"),
    ("AFTV.us@SD", "https://cbb.accessfram.tv:50447", 1, "AFTV Channel"),
    ("DerryTV17.us@SD", "https://playout.derrycam.org:5443", 1, "Ch16 Government"),
    ("DerryTV23.us@SD", "https://playout.derrycam.org:5443", 2, "Ch22 Public"),
    ("BATVPublicChannel.us@SD", "https://billerica.telvuera.com", 1, "Public"),
    ("BATVEducationalChannel.us@SD", "https://billerica.telvuera.com", 2, "Education"),
    ("BATVGovernmentChannel.us@SD", "https://billerica.telvuera.com", 3, "Government"),
    ("BestofBATVChannel.us@SD", "https://billerica.telvuera.com", 5, "HD Channel"),
    ("NatickPublicAccessChannel.us@SD", "http://71.162.115.60:81", 1, "Access Channel"),
    ("NatickEducationChannel.us@SD", "http://71.162.115.60:81", 2, "Education Channel"),
    ("NatickGovernmentChannel.us@SD", "http://71.162.115.60:81", 3, "Government Channel"),
    ("BerksCommunityTV.us@SD", "https://berks.telvuera.com", 1, "BCTV"),
    ("LeominsterTVEducational.us@SD", "https://schedules.leominster.tv:8443", 2, "LEAC"),
    ("LeominsterTVGovernment.us@SD", "https://schedules.leominster.tv:8443", 3, "LEGO"),
    ("AccessNashua.us@SD", "https://streaming.nashuanh.gov", 1, "Public"),
    ("NashuaETV.us@SD", "https://streaming.nashuanh.gov", 2, "Education"),
    ("GovernmentTV16.us@SD", "https://streaming.nashuanh.gov", 3, "Government"),
)


def telvue_schedule(feed_ids, now, feed, origin, number, name):
    viewer = feed_ids.get(feed)
    if not viewer:
        return {}
    try:
        request = Request(f"{origin}/xml/schedule?channel={number}&limit=100&hours=36",
                          headers={"User-Agent": "Mozilla/5.0"})
        data = fetch_bounded(request, MAX_XML)
        if b"<!DOCTYPE" in data.upper():
            return {}
        root = ElementTree.fromstring(data)
    except (OSError, ValueError, ElementTree.ParseError):
        return {}
    if root.tag != "schedule" or root.findtext("title") != name or root.findtext("number") != str(number):
        return {}
    rows = {}
    for event in root.iterfind("event"):
        try:
            start = parsedate_to_datetime(event.findtext("start_datetime", ""))
            stop = parsedate_to_datetime(event.findtext("end_datetime", ""))
        except (TypeError, ValueError):
            continue
        title = event.findtext("program", "").strip()[:180]
        if not title or start.utcoffset() is None or stop.utcoffset() is None:
            continue
        if stop <= start or stop <= now - timedelta(hours=1) or start >= now + timedelta(hours=24):
            continue
        key = int(start.timestamp()) * 1000
        rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
    return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}


def phillycam_schedule(feed_ids, now):
    viewer = feed_ids.get("PhillyCAM.us@SD")
    if not viewer:
        return {}
    local = now.astimezone(ZoneInfo("America/New_York"))
    programmes = {}
    for day in (local.date(), local.date() + timedelta(days=1)):
        try:
            html = fetch_bounded(f"https://phillycam.org/schedules?month={day}", 2 * MAX_XML).decode("utf-8")
            heading = re.search(r'class="date-heading"[^>]*>\s*<h3>([^<]+)</h3>', html)
            if not heading or datetime.strptime(heading[1].strip(), "%A, %B %d, %Y").date() != day:
                continue
        except (OSError, ValueError):
            continue
        for entry in re.split(r'<div class="airing-date">', html)[1:]:
            label = re.search(r'class="tv-series">(.*?)</span>', entry, re.S)
            if not label:
                continue
            title = unescape(re.sub(r"<[^>]+>", "", label[1])).strip().removesuffix(" -").strip()
            try:
                clock = datetime.strptime(entry.split("</div>", 1)[0].strip(), "%I:%M %p").time()
            except ValueError:
                continue
            if title:
                programmes[datetime.combine(day, clock, local.tzinfo)] = title
    ordered = sorted(programmes)
    rows = [{"title": programmes[start][:180], "start_epoch_ms": int(start.timestamp()) * 1000,
             "stop_epoch_ms": int(stop.timestamp()) * 1000}
            for start, stop in zip(ordered, ordered[1:])
            if stop - start <= timedelta(hours=6) and stop > now - timedelta(hours=1)
            and start < now + timedelta(hours=24)]
    return {viewer: rows} if rows else {}


def ion_plus_schedule(feed_ids, now):
    viewer = feed_ids.get("IONPlus.us@East")
    if not viewer:
        return {}
    eastern = now.astimezone(ZoneInfo("America/New_York"))
    first = eastern.date() - timedelta(days=1)
    last = eastern.date() + timedelta(days=1)
    address = ("https://api.scrippscloud.com/scheduler/schedules/v2/ion_plus"
               f"?ordering=start_ts_parse&start_date__range={first},{last}&limit=100&offset=0")
    try:
        payload = json.loads(fetch_bounded(address, 2 * MAX_XML))
    except (OSError, ValueError):
        return {}
    cutoff = int((now - timedelta(hours=1)).timestamp())
    horizon = int((now + timedelta(hours=24)).timestamp())
    rows = {}
    for item in payload.get("results", []):
        if item.get("network") != "ION_PLUS":
            continue
        start, stop = item.get("start_ts_parse"), item.get("end_ts_parse")
        title = str(item.get("program") or "").strip()[:180]
        if title and isinstance(start, int) and isinstance(stop, int) and stop > max(start, cutoff) and start < horizon:
            rows[start] = {"title": title, "start_epoch_ms": start * 1000, "stop_epoch_ms": stop * 1000}
    return {viewer: [rows[start] for start in sorted(rows)]} if rows else {}


def cna_schedule(feed_ids, now):
    viewer = feed_ids.get("CNAInternational.sg@SD")
    if not viewer:
        return {}
    try:
        payload = json.loads(fetch_bounded("https://www.channelnewsasia.com/static/cnai.json", 4 * MAX_XML))
    except (OSError, ValueError):
        return {}
    singapore = ZoneInfo("Asia/Singapore")
    rows = {}
    for listing in payload.get("TVlistings", []):
        if listing.get("channel") != "CNAI":
            continue
        for item in listing.get("programmes", []):
            try:
                start = datetime.strptime(f"{item['Sch_date']} {item['Start_time']}", "%Y%m%d %H:%M").replace(tzinfo=singapore)
                hours, minutes = divmod(int(item["Duration"]), 100)
            except (KeyError, TypeError, ValueError):
                continue
            stop = start + timedelta(hours=hours, minutes=minutes)
            title = str(item.get("Title") or "").strip()[:180]
            if title and minutes < 60 and stop > max(start, now - timedelta(hours=1)) and start < now + timedelta(hours=24):
                key = int(start.timestamp()) * 1000
                rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
    return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}


def trt_world_schedule(feed_ids, now):
    viewer = feed_ids.get("TRTWorld.tr@SD")
    if not viewer:
        return {}
    try:
        page = fetch_bounded("https://www.trt.net.tr/yayin-akisi?gun=0&kanal=trt-1", 8 * MAX_XML).decode("utf-8")
        heading = page.index("TRT WORLD Yay")
        section = page[heading:page.index("<h2", heading + 10)]
    except (OSError, ValueError):
        return {}
    entries = re.findall(r'class="livestream-time">\s*([^<]+)</span>\s*<span class="livestream-title">([^<]+)', section)
    if len(entries) < 10 or entries[0][0].strip() != "03.00":
        return {}
    # TRT displays the UTC broadcast day on a UTC+3 clock, starting at 03:00.
    day = now.astimezone(timezone.utc).date()
    if f"{day}T00:00:00.000Z" not in page:
        return {}
    local_zone = ZoneInfo("Europe/Istanbul")
    points = []
    try:
        for clock, title in entries:
            at = datetime.strptime(clock.strip(), "%H.%M").time()
            date = day + timedelta(days=at.hour < 3)
            stamp = datetime.combine(date, at, local_zone)
            points.append((stamp, unescape(title).strip()[:180]))
    except ValueError:
        return {}
    rows = [{"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
             "stop_epoch_ms": int(stop.timestamp()) * 1000}
            for (start, title), (stop, _) in zip(points, points[1:])
            if title and start < stop and stop > now - timedelta(hours=1)]
    return {viewer: rows} if rows else {}


def bbc_south_asia_schedule(feed_ids, now):
    viewer = feed_ids.get("BBCNews.uk@SouthAsia")
    if not viewer:
        return {}
    starts = {}
    for offset in (-1, 0, 1):
        day = now.astimezone(timezone.utc).date() + timedelta(days=offset)
        try:
            source = fetch_bounded(f"https://www.bbc.co.uk/schedules/p00fzl9n/{day:%Y/%m/%d}", 2 * MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        if "BBC News South Asia Schedule" not in source or f'{day}T06:00:00+00:00' not in source:
            continue
        entries = re.split(r'<h3 class="broadcast__time[^"]*"[^>]+content="([^"]+)"[^>]*>', source)
        for timestamp, entry in zip(entries[1::2], entries[2::2]):
            title = re.search(r'<span class="programme__title[^"]*">\s*<span>([^<]+)</span>', entry)
            if not title:
                continue
            try:
                stamp = datetime.fromisoformat(timestamp)
            except ValueError:
                continue
            if stamp.utcoffset() is not None:
                starts[stamp] = unescape(title[1]).strip()[:180]
    ordered = sorted(starts)
    rows = [{"title": starts[start], "start_epoch_ms": int(start.timestamp()) * 1000,
             "stop_epoch_ms": int(stop.timestamp()) * 1000}
            for start, stop in zip(ordered, ordered[1:])
            if starts[start] and stop - start <= timedelta(hours=4)
            and stop > now - timedelta(hours=1) and start < now + timedelta(hours=24)]
    return {viewer: rows} if rows else {}


STINGRAY_CANADA = {
    "524947": ("StingrayTikTokRadio.ca@HD", "tiktokradioonstingray"),
    "524956": ("StingrayNothinBut90s.ca@SD", "stingraynothinbut90s"),
    "524975": ("StingrayRockAlternative.ca@SD", "stingrayalternative"),
}


def stingray_canada_schedule(feed_ids, now):
    try:
        compressed = fetch_bounded("https://epg.pw/xmltv/epg_CA.xml.gz", 8 * MAX_XML)
        with GzipFile(fileobj=BytesIO(compressed)) as stream:
            data = stream.read(MAX_ATLAS_XML + 1)
        if len(data) > MAX_ATLAS_XML or b"<!DOCTYPE" in data.upper():
            return {}
        root = ElementTree.fromstring(data)
        matches = {}
        for channel in root.iterfind("channel"):
            key = channel.get("id")
            if key not in STINGRAY_CANADA:
                continue
            feed, expected = STINGRAY_CANADA[key]
            if feed in feed_ids and any(re.sub(r"[^a-z0-9]", "", name.text.casefold()) == expected
                                        for name in channel.findall("display-name") if name.text):
                matches[key] = feed_ids[feed]
        return matched_programs(data, now, matches)
    except (OSError, EOFError, ValueError, ElementTree.ParseError):
        return {}


CABLECAST_GUIDES = {
    "reflect-detroit-vod.cablecast.tv": {
        1: "DetroitChannel10.us@SD", 2: "DetroitChannel21.us@SD",
        3: "DetroitChannel22.us@SD", 4: "DetroitChannel68.us@SD",
    },
    "reflect-stream-bronxnet.cablecast.tv": {
        1: "BXOmni.us@SD", 3: "BXArts.us@SD", 4: "BXCulture.us@SD",
        5: "BXInform.us@SD", 6: "BXInspire.us@SD",
    },
    "reflect-channel18vod-springfield-il-us.cablecast.tv": {2: "Channel18GAC.us@SD"},
    "reflect-montgomerycommunitymedia.cablecast.tv": {
        1: "Access19.us@SD", 2: "MontgomeryChannel.us@SD",
    },
    "reflect-tuolumne.cablecast.tv": {1: "AccessTuolumne.us@SD"},
    "reflect-greater-clackamas-county-tv.cablecast.tv": {1: "WillametteFallsMediaCenter.us@SD"},
    "reflect-brookline-interactive-group.cablecast.tv": {
        1: "BIGCommunityChannel.us@SD", 2: "BIGCivicChannel.us@SD",
    },
    "reflect-huntingtonbeach.cablecast.tv": {1: "HBTV.us@SD"},
    "reflect-vod-fcgov.cablecast.tv": {1: "FCTV.us@SD"},
    "reflect-channel36-la.cablecast.tv": {1: "LA36.us@SD"},
    "reflect-vod-cmac.cablecast.tv": {1: "CMAC1.us@SD", 2: "CMAC2.us@SD", 3: "CMAC3.us@SD"},
    "reflect-fcpublicmedia.cablecast.tv": {1: "FCPublicMedia.us@SD"},
    "reflect-stlucie-ps-fl.cablecast.tv": {1: "StLuciePublicSchools.us@SD"},
    "reflect-hudsonctv.cablecast.tv": {
        1: "HCTVPublicAccessChannel.us@SD", 2: "HCTVEducationalAccessChannel.us@SD",
        3: "HCTVGovernmentChannel.us@SD",
    },
    "reflect-temecula.cablecast.tv": {1: "TemeculaTV.us@SD"},
    "reflect-lake-havasu.cablecast.tv": {1: "LakeHavasuCity4.us@SD"},
    "reflect-champaign.cablecast.tv": {1: "CGTV.us@SD"},
}


def cablecast_schedule(feed_ids, now):
    schedules = {}
    schedules.update(scvtv_schedule(feed_ids, now))
    # The catalog's COStv entry serves IRCTV stream-1; match the actual stream,
    # not the unrelated city-name abbreviation.
    schedules.update(dated_cablecast_schedule(feed_ids, now, "irctv.cablecast.tv", 1, "COStv.us@SD", "America/New_York", cloud=True))
    for host, feed in (("concordca.cablecast.tv", "ConcordTV.us@SD"), ("buenapark.cablecast.tv", "BPTV.us@SD")):
        schedules.update(dated_cablecast_schedule(feed_ids, now, host, 1, feed, "America/Los_Angeles", cloud=True))
    for host, site, feed in (
        ("reflect-monroe-public-access.cablecast.tv", 1, "MonroeCommunityMediaPublicAccessChannel.us@SD"),
        ("reflect-monroe-public-access.cablecast.tv", 2, "MonroeCommunityMediaEducationChannel.us@SD"),
        ("reflect-monroe-mi-ci.cablecast.tv", 1, "CityofMonroeGovernmentChannel.us@SD"),
    ):
        schedules.update(dated_cablecast_schedule(feed_ids, now, host, site, feed, "America/New_York"))
    for host, sites in CABLECAST_GUIDES.items():
        schedules.update(cablecast_site_schedules(host, sites, feed_ids, now))
    return schedules


def scvtv_schedule(feed_ids, now):
    return dated_cablecast_schedule(feed_ids, now, "frontdoor.scvtv.com", 1, "SCVTV.us@SD", "America/Los_Angeles")


def dated_cablecast_schedule(feed_ids, now, host, site, feed, zone, cloud=False):
    viewer = feed_ids.get(feed)
    if not viewer:
        return {}
    day = now.astimezone(ZoneInfo(zone)).date()
    rows = {}
    for offset in (0, 1):
        date = day + timedelta(days=offset)
        url = (f"https://{host}/cablecastapi/publicsitedata/schedule"
               f"?site={site}&currentDay={date.isoformat()}")
        if cloud:
            url = "https://cloud.cablecast.tv/api/publicsitedata/schedule?" + urlencode({"host": host, "site": site, "currentDay": date.isoformat()})
        try:
            items = json.loads(fetch_bounded(url, 2 * MAX_XML))["scheduleItems"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or str(item.get("siteId")) != str(site) or item.get("channelId") != site or item.get("deleted"):
                continue
            try:
                start = datetime.fromisoformat(item["runDateTime"])
                stop = datetime.fromisoformat(item["endDateTime"])
                title = item["title"].strip()[:180]
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if not title or not start.tzinfo or not stop.tzinfo:
                continue
            if not (start < stop and start < now + timedelta(hours=13) and stop > now - timedelta(hours=1)):
                continue
            key = int(start.timestamp() * 1000)
            rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000)}
    return {viewer: [rows[key] for key in sorted(rows)[:240]]} if rows else {}


def cablecast_site_schedules(host, sites, feed_ids, now):
    schedules = {}
    start_window, stop_window = now - timedelta(hours=1), now + timedelta(hours=13)
    for site, feed in sites.items():
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        url = f"https://{host}/internetchannel/?site={site}"
        try:
            html = fetch_bounded(url, 2 * MAX_XML).decode("utf-8")
            encoded = html.split('"scheduleItems":', 1)[1].lstrip()
            items, _ = json.JSONDecoder().raw_decode(encoded)
        except (OSError, ValueError, IndexError):
            continue
        if not isinstance(items, list):
            continue
        channel_id = 2 if feed == "WillametteFallsMediaCenter.us@SD" else site
        programmes = {}
        for item in items:
            if (
                not isinstance(item, dict) or item.get("siteId") != site
                or item.get("channelId") != channel_id or item.get("deleted")
            ):
                continue
            title = item.get("title")
            if not isinstance(title, str) or not title.strip():
                continue
            try:
                start = datetime.fromisoformat(item["runDateTime"])
                stop = datetime.fromisoformat(item["endDateTime"])
            except (KeyError, TypeError, ValueError):
                continue
            if start.tzinfo is None or stop.tzinfo is None or not (start < stop and start < stop_window and stop > start_window):
                continue
            key = int(start.timestamp() * 1000)
            programmes[key] = {
                "title": title.strip()[:180], "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000),
            }
        if programmes:
            schedules[viewer] = [programmes[key] for key in sorted(programmes)[:240]]
    return schedules


def english_club_schedule(feed_ids, now):
    viewer = feed_ids.get("EnglishClubTV.uk@SD")
    if not viewer:
        return {}
    try:
        html = fetch_bounded("https://english-club.tv/channels/schedule/", 2 * MAX_XML).decode("utf-8")
        calendar, schedule = html.split('<div id="page_schedule">', 1)
    except (OSError, ValueError):
        return {}
    dates = re.findall(r'class="up_text">[^<]+<br>(\d\d\.\d\d\.\d{4})', calendar)
    days = re.split(r'<div\s+class="box[^"]*"[^>]*>', schedule)[1:]
    if len(dates) != 7 or len(days) != len(dates):
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    programmes = []
    for date, day in zip(dates, days):
        slots = []
        for clock, raw_title in re.findall(r"<div class='stroka'[^>]*>\s*<b>(\d\d:\d\d)</b>\s*([^<]+)", day):
            try:
                start = datetime.strptime(f"{date} {clock}", "%d.%m.%Y %H:%M").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            title = unescape(raw_title).strip()[:180]
            if title:
                slots.append((start, title))
        for (start, title), (stop, _) in zip(slots, slots[1:]):
            if start < end and stop > begin and timedelta(0) < stop - start <= timedelta(hours=2):
                programmes.append({
                    "title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                    "stop_epoch_ms": int(stop.timestamp()) * 1000,
                })
    return {viewer: programmes} if programmes else {}


def rakuten_schedule(feed_ids, now):
    sources = {
        "NTDTVEnglish.us@USA": ("ntd-tv", "uk"),
        "Strongman.us@UK": ("strongman-champions-league", "uk"),
        "BuzzfeedUnsolved.pl@FAST": ("filmrise-buzzfeed-unsolved", "pl"),
        "WorldPokerTour.us@Poland": ("world-poker-tour", "pl"),
        "GloryKickboxing.us@Poland": ("glory-kickboxing", "pl"),
        "LoneStar.us@Poland": ("lone-star-new", "pl"),
        "PeopleAreAwesome.us@Poland": ("people-are-awesome-new", "pl"),
        "RakutenViki.us@Poland": ("rakuten-viki-new", "pl"),
        "MedTV.mt@SD": ("med-tv", "it"),
    }
    begin = now.replace(minute=0, second=0, microsecond=0)
    end = begin + timedelta(hours=20)
    query = {
        "device_identifier": "web",
        "device_stream_audio_quality": "2.0", "device_stream_hdr_type": "NONE",
        "device_stream_video_quality": "FHD", "epg_duration_minutes": 360, "per_page": 50,
        "epg_starts_at": begin.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "epg_starts_at_timestamp": int(begin.timestamp()),
        "epg_ends_at": end.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "epg_ends_at_timestamp": int(end.timestamp()),
    }
    markets = {"uk": (18, "en"), "pl": (277, "pl"), "it": (36, "it")}
    schedules = {}
    for feed, (channel, market) in sources.items():
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        classification, locale = markets[market]
        params = urlencode(dict(query, classification_id=classification, locale=locale, market_code=market))
        try:
            data = json.loads(fetch_bounded(f"https://gizmo.rakuten.tv/v3/live_channels/{channel}?{params}", MAX_XML))
            station = data["data"]
            if station.get("id") != channel:
                continue
            events = station["live_programs"]
        except (AttributeError, OSError, KeyError, TypeError, ValueError):
            continue
        programmes = {}
        for event in events:
            try:
                start = datetime.fromisoformat(event["starts_at"])
                stop = datetime.fromisoformat(event["ends_at"])
                title = event["title"].strip()[:180]
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if title and start.tzinfo and stop.tzinfo and start < stop and start < end and stop > begin:
                key = int(start.timestamp()) * 1000
                programmes[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
        if programmes:
            schedules[viewer] = [programmes[key] for key in sorted(programmes)]
    return schedules


def shalom_world_schedule(feed_ids, now):
    viewer = feed_ids.get("ShalomWorld.us@NorthAmerica")
    if not viewer:
        return {}
    eastern = ZoneInfo("America/New_York")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    first_day = (begin.astimezone(eastern) - timedelta(hours=6)).date()
    last_day = (end.astimezone(eastern) - timedelta(hours=6)).date()
    programmes = {}
    for offset in range((last_day - first_day).days + 1):
        day = first_day + timedelta(days=offset)
        url = f"https://www.tvpassport.com/tv-listings/stations/shalom-world/32663/{day}"
        try:
            html = fetch_bounded(url, 2 * MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        for tag in re.findall(r'<div id="itemheader\d+"[^>]+>', html):
            attrs = dict(re.findall(r'data-([a-zA-Z]+)="([^"]*)"', tag))
            if attrs.get("callsign") != "Shalom":
                continue
            try:
                start = datetime.fromisoformat(attrs["st"]).replace(tzinfo=eastern)
                stop = start + timedelta(minutes=int(attrs["duration"]))
                title = unescape(attrs["showName"]).strip()[:180]
            except (KeyError, ValueError):
                continue
            if title and start < stop and start < end and stop > begin:
                key = int(start.timestamp()) * 1000
                programmes[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
    return {viewer: [programmes[key] for key in sorted(programmes)]} if programmes else {}


def ewtn_africa_asia_schedule(feed_ids, now):
    viewer = feed_ids.get("EWTN.us@AfricaAsia")
    if not viewer:
        return {}
    try:
        url = f"https://origin.ewtn.com/tv/schedule/africa-asia/{now.date().isoformat()}"
        html = fetch_bounded(url, 2 * MAX_XML).decode("utf-8")
    except (OSError, ValueError):
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    programmes = {}
    for row in html.split('<div class="schedule__link">'):
        timing = re.search(r'data-kind="entry" data-datetime="([^"]+Z)" data-endtime="([^"]+Z)"', row)
        title = re.search(r'<div class="schedule__title">\s*([^<]+)</div>', row)
        if not timing or not title:
            continue
        try:
            start, stop = (datetime.fromisoformat(value) for value in timing.groups())
        except ValueError:
            continue
        name = unescape(title[1]).strip()[:180]
        if name and start < stop and start < end and stop > begin:
            key = int(start.timestamp()) * 1000
            programmes[key] = {"title": name, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
    return {viewer: [programmes[key] for key in sorted(programmes)]} if programmes else {}


def kpvm_prime_schedule(feed_ids, now):
    return station_ott_schedule(feed_ids, now, "KPVMLD251.us@HD", "1992039760", "kpvm-prime-tv",
                                "KPVM Prime TV", "America/Los_Angeles")


def station_ott_schedule(feed_ids, now, feed, number, slug, label, timezone_name):
    viewer = feed_ids.get(feed)
    if not viewer:
        return {}
    local_zone = ZoneInfo(timezone_name)
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    first_day, last_day = begin.astimezone(local_zone).date(), end.astimezone(local_zone).date()
    entries = {}
    for offset in range((last_day - first_day).days + 2):
        day = first_day + timedelta(days=offset)
        url = f"https://www.ontvtonight.com/guide/listings/channel/{number}/{slug}.html?dt={day}"
        try:
            data = fetch_bounded(url, 2 * MAX_XML)
            if data.startswith(b"\x1f\x8b"):
                with GzipFile(fileobj=BytesIO(data)) as stream:
                    data = stream.read(2 * MAX_XML + 1)
            if len(data) > 2 * MAX_XML:
                continue
            html = data.decode("utf-8")
        except (OSError, EOFError, ValueError):
            continue
        if not re.search(rf'<option value="{day}"\s+selected\s*>', html) or f'<title>{label} TV Schedule' not in html:
            continue
        for row in html.split("<tr>"):
            airing = re.search(r'class="thin ott-channel-time">([^<]+)', row)
            title = re.search(r'class="thin ott-channel-show__title">\s*<a[^>]*>\s*([^<]+)', row)
            if not airing or not title:
                continue
            date_note = re.search(r'class="ott-channel-date-note">(\d{4}-\d\d-\d\d)<', row)
            try:
                local_day = datetime.fromisoformat(date_note[1]).date() if date_note else day
                local_time = datetime.strptime(airing[1].strip(), "%I:%M %p").time()
            except ValueError:
                continue
            entries[datetime.combine(local_day, local_time, tzinfo=local_zone)] = unescape(title[1]).strip()[:180]
    starts = sorted(entries)
    programmes = [
        {"title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
         "stop_epoch_ms": int(stop.timestamp()) * 1000}
        for start, stop in zip(starts, starts[1:])
        if entries[start] and start < end and stop > begin and stop - start <= timedelta(hours=6)
    ]
    return {viewer: programmes} if programmes else {}


def mpt_create_schedule(feed_ids, now):
    viewer = feed_ids.get("Create.us@WMPT")
    if not viewer:
        return {}
    eastern = ZoneInfo("America/New_York")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    first_day, last_day = begin.astimezone(eastern).date(), end.astimezone(eastern).date()
    programmes = {}
    for offset in range((last_day - first_day).days + 1):
        day = first_day + timedelta(days=offset)
        try:
            html = fetch_bounded(f"https://proweb.myersinfosys.com/mptv/day?date={day}", 2 * MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        if f'id="dateHidden" value="{day}"' not in html:
            continue
        channel = re.search(r'channel="MPT2">(.*?)(?=<div class="channel-row channel-row__|\Z)', html, re.S)
        if not channel:
            continue
        for row in re.split(r"<div class='channel-row__block'\b|<div class='channel-row__block' ", channel[1]):
            airing = re.search(r"<strong>(\d{1,2}:\d\d[ap]m)</strong>", row, re.I)
            duration = re.search(r"data-duration='(\d+)'", row)
            title = re.search(r"class='channel-row__block--title'>\s*([^<]+)", row)
            if not airing or not duration or not title:
                continue
            start = datetime.combine(day, datetime.strptime(airing[1], "%I:%M%p").time(), tzinfo=eastern)
            stop = start + timedelta(seconds=int(duration[1]))
            name = unescape(title[1]).strip()[:180]
            if name and start < stop and start < end and stop > begin:
                key = int(start.timestamp()) * 1000
                programmes[key] = {"title": name, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
    return {viewer: [programmes[key] for key in sorted(programmes)]} if programmes else {}


def bek_schedule(feed_ids, now):
    match = {
        "BEKNews.us@SD": ("BEK Stream", {"Statewide"}),
        "BEKSports.us@West": ("Sports", {"West", "Statewide"}),
    }
    if not match.keys() & feed_ids.keys():
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    query = {"startDate": begin.isoformat(), "endDate": end.isoformat()}
    filters = ("subcategory", "team", "dma", "channel", "eventType", "streaming", "location",
               "staffing", "sponsors", "archive", "tvProvider", "tvProviderChannel")
    query.update({f"{name}Filter": {"filters": [], "_isAnd": False} for name in filters})
    request = Request(
        "https://api.bek.coop/api/public/events/search?searchText=&exactDates=true&size=300",
        data=json.dumps(query).encode("utf-8"), headers={"Content-Type": "application/json"},
    )
    try:
        events = json.loads(fetch_bounded(request, 2 * MAX_XML))["events"]
    except (OSError, KeyError, TypeError, ValueError):
        return {}
    schedules = {}
    for feed, (channel, markets) in match.items():
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        programmes = {}
        for event in events:
            if event.get("dma") not in markets or channel not in (event.get("channels") or []):
                continue
            try:
                start = datetime.fromisoformat(event["startDateTime"])
                stop = datetime.fromisoformat(event["endDateTime"])
                title = event["title"].strip()[:180]
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if not title or not (start < stop and start < end and stop > begin):
                continue
            key = int(start.timestamp()) * 1000
            programmes.setdefault(key, {
                "title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000),
            })
        if programmes:
            schedules[viewer] = [programmes[key] for key in sorted(programmes)]
    return schedules


def outdoor_america_schedule(feed_ids, now):
    viewer = feed_ids.get("OutdoorAmerica.us@SD")
    if not viewer:
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    eastern = ZoneInfo("America/New_York")
    first_day, last_day = begin.astimezone(eastern).date(), end.astimezone(eastern).date()
    programmes = {}
    for offset in range((last_day - first_day).days + 1):
        day = first_day + timedelta(days=offset)
        try:
            html = fetch_bounded(f"https://www.outdooramerica.com/schedule/{day}", 2 * MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        for document in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
            try:
                data = json.loads(document)
                for node in data.get("@graph", []):
                    if node.get("@type") != "ItemList":
                        continue
                    for listing in node.get("itemListElement", []):
                        event = listing.get("item", {})
                        if event.get("@type") != "BroadcastEvent":
                            continue
                        title = event["name"].strip()[:180]
                        start = datetime.fromisoformat(event["startDate"])
                        stop = datetime.fromisoformat(event["endDate"])
                        if title and start < stop and start < end and stop > begin:
                            key = int(start.timestamp() * 1000)
                            programmes[key] = {
                                "title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000),
                            }
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
    return {viewer: [programmes[key] for key in sorted(programmes)]} if programmes else {}


def tvokids_schedule(feed_ids, now):
    viewer = feed_ids.get("TVOKids.ca@SD")
    if not viewer:
        return {}
    eastern = ZoneInfo("America/Toronto")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    first_day, last_day = begin.astimezone(eastern).date(), end.astimezone(eastern).date()
    programmes = []
    for offset in range((last_day - first_day).days + 1):
        day = first_day + timedelta(days=offset)
        try:
            html = fetch_bounded(f"https://www.tvokids.com/preschool/schedule/{day}", 2 * MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        entries = {}
        for row in re.split(r'<div class="views-row views-row-\d+', html):
            airing = re.search(r'class="date-display-single">([^<]+)</span>', row)
            series = re.search(r'class="sched-main-content sched-series-title">([^<]+)</div>', row)
            if not airing or not series:
                continue
            try:
                time = datetime.strptime(airing[1].strip(), "%I:%M %p").time()
            except ValueError:
                continue
            title = unescape(series[1]).strip()[:180]
            if title:
                entries[datetime.combine(day, time, tzinfo=eastern)] = title
        starts = sorted(entries)
        for start, stop in zip(starts, starts[1:]):
            if start < end and stop > begin and stop - start <= timedelta(hours=3):
                programmes.append({
                    "title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
                    "stop_epoch_ms": int(stop.timestamp()) * 1000,
                })
    return {viewer: programmes} if programmes else {}


def accessvision_schedule(feed_ids, now):
    channels = ((1, "AccessVisionChannel16.us@SD", "613"),
                (2, "AccessVisionChannel17.us@SD", "614"))
    local = ZoneInfo("America/Detroit")
    first = (now - timedelta(hours=1)).astimezone(local).date()
    last = (now + timedelta(hours=24)).astimezone(local).date()
    schedules = {}
    for number, feed, stream_id in channels:
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        rows = {}
        for offset in range((last - first).days + 1):
            day = first + timedelta(days=offset)
            selected = datetime.combine(day, datetime.min.time(), tzinfo=local)
            request = Request("https://accessvision.tv/api/rss-page-widgets/151/fetch-with-options",
                data=json.dumps({"channel_id": number, "date": selected.isoformat()}).encode(),
                headers={"Content-Type": "application/json", "Accept": "application/json",
                         "Referer": "https://accessvision.tv/program-schedule"})
            try:
                data = json.loads(fetch_bounded(request, MAX_XML))
            except (OSError, ValueError):
                continue
            if not isinstance(data, list):
                continue
            for event in data:
                if event.get("stream_url") != f"https://videoplayer.telvue.com/player/nLAw9JV5_hXZrsKc9WFG0XWqFD8TOSoq/stream/{stream_id}":
                    continue
                try:
                    start = datetime.fromisoformat(event["start_datetime"])
                    stop = datetime.fromisoformat(event["end_datetime"])
                    title = event["program"].strip()[:180]
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
                if start.utcoffset() is None or stop.utcoffset() is None:
                    continue
                if title and start < stop and stop > now - timedelta(hours=1) and start < now + timedelta(hours=24):
                    key = int(start.timestamp()) * 1000
                    rows[key] = {"title": title, "start_epoch_ms": key,
                                 "stop_epoch_ms": int(stop.timestamp()) * 1000}
        if rows:
            schedules[viewer] = [rows[key] for key in sorted(rows)]
    return schedules


def llbn_word_schedule(feed_ids, now):
    viewer = feed_ids.get("LLBNHisWord.us@SD")
    if not viewer:
        return {}
    fixed_pacific = timezone(timedelta(hours=-8))
    day = (now - timedelta(hours=1)).astimezone(fixed_pacific).date()
    end_day = (now + timedelta(hours=24)).astimezone(fixed_pacific).date()
    query = urlencode({"page": "schedule", "channels[]": "4",
        "date": f"{day.month}-{day.day}-{day.year}..{end_day.month}-{end_day.day}-{end_day.year}",
        "time": "", "view": "list", "timeZone": "-8:00", "saveForm": "1"})
    try:
        html = fetch_bounded("https://satellite.hermens.us/?" + query, MAX_XML).decode("utf-8")
    except (OSError, ValueError):
        return {}
    if '<option value="-8:00" selected="selected">' not in html:
        return {}
    starts = {}
    for section in html.split('<h4>')[1:]:
        heading, _, body = section.partition('</h4>')
        date = re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})$', heading)
        channel = re.search(r'<h5>.*?>([^<>]+)</a></h5>', body, re.S)
        if not date or not channel or unescape(channel[1]).strip() != "LLBN His Word":
            continue
        try:
            local_day = datetime.strptime(date[1], "%B %d, %Y").date()
        except ValueError:
            continue
        listing = body.partition('<ul id="schedule_ul">')[2].partition('</ul>')[0]
        for item in re.findall(r'<li>(.*?)</li>', listing, re.S):
            clock = re.search(r'class="time">([^<]+)<', item)
            if not clock:
                continue
            try:
                start = datetime.combine(local_day, datetime.strptime(clock[1], "%I:%M%p").time(), tzinfo=fixed_pacific)
            except ValueError:
                continue
            title = " ".join(unescape(text).strip() for text in re.findall(
                r'<span class="(?:series|number|title)">([^<]*)</span>', item) if text.strip())[:180]
            if title:
                starts[start] = title
    ordered = sorted(starts)
    rows = [{"title": starts[start], "start_epoch_ms": int(start.timestamp()) * 1000,
             "stop_epoch_ms": int(stop.timestamp()) * 1000}
            for start, stop in zip(ordered, ordered[1:])
            if start < now + timedelta(hours=24) and stop > now - timedelta(hours=1)
            and timedelta(0) < stop - start <= timedelta(hours=4)]
    return {viewer: rows} if rows else {}


def zee_english_news_schedule(feed_ids, now):
    channels = {"0-9-261": ("News9Live.in@SD", "News 9"),
                "0-9-9z5942784": ("NDTVProfit.in@SD", "NDTV Profit")}
    ids = [key for key, (feed, _) in channels.items() if feed in feed_ids]
    if not ids:
        return {}
    request = Request("https://gwapi.zee5.com/v1/epg?" + urlencode({
        "channels": ",".join(ids), "start": 0, "end": 1, "page_size": 500}),
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.zee5.com/"})
    try:
        data = json.loads(fetch_bounded(request, 2 * MAX_XML))
    except (OSError, ValueError):
        return {}
    schedules = {}
    for channel in data.get("items", []):
        match = channels.get(channel.get("id"))
        if not match or channel.get("title") != match[1] or match[0] not in feed_ids:
            continue
        rows = {}
        for event in channel.get("items", []):
            if event.get("channel", {}).get("id") != channel["id"] or "en" not in event.get("languages", []):
                continue
            try:
                start = datetime.fromisoformat(event["start_time"])
                stop = datetime.fromisoformat(event["end_time"])
                title = event["title"].strip()[:180]
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if start.utcoffset() is None or stop.utcoffset() is None:
                continue
            if title and start < stop and stop > now - timedelta(hours=1) and start < now + timedelta(hours=24):
                key = int(start.timestamp()) * 1000
                rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
        if rows:
            schedules[feed_ids[match[0]]] = [rows[key] for key in sorted(rows)]
    return schedules


def smart_lifestyle_schedule(feed_ids, now):
    """Use a visually verified weekly PDF only while its published bytes match."""
    viewer = feed_ids.get("SmartLifeStyleTV.us@SD")
    if not viewer:
        return {}
    try:
        snapshot = json.loads(Path(__file__).with_name("smart_lifestyle_schedule.json").read_text(encoding="utf-8"))
        data = fetch_bounded(snapshot["source"], MAX_XML)
        if sha256(data).hexdigest() != snapshot["sha256"]:
            return {}
        local = ZoneInfo(snapshot["timezone"])
    except (OSError, KeyError, ValueError):
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=24)
    first = begin.astimezone(local).date()
    rows = []
    for offset in range(3):
        day = first + timedelta(days=offset)
        for event in snapshot["sunday_first"][(day.weekday() + 1) % 7]:
            midnight = datetime.combine(day, datetime.min.time(), tzinfo=local)
            start = midnight + timedelta(minutes=event["minute"])
            stop = start + timedelta(minutes=event["duration"])
            if start < end and stop > begin:
                rows.append({"title": event["title"], "start_epoch_ms": int(start.timestamp()) * 1000,
                             "stop_epoch_ms": int(stop.timestamp()) * 1000})
    return {viewer: rows} if rows else {}


def vsin_schedule(feed_ids, now):
    viewer = feed_ids.get("VSiN.us@SD")
    if not viewer:
        return {}
    request = Request("https://vsin.com/shows/show-schedule/", headers={"User-Agent": "Mozilla/5.0"})
    try:
        html = fetch_bounded(request, MAX_XML).decode("utf-8")
    except (OSError, ValueError):
        return {}
    if "All times Eastern (ET)" not in html:
        return {}
    eastern = ZoneInfo("America/New_York")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=24)
    first = begin.astimezone(eastern).date() - timedelta(days=1)
    entries = []
    for offset in range(4):
        day = first + timedelta(days=offset)
        weekday = day.weekday()
        section = "saturday" if weekday == 5 else "sunday" if weekday == 6 else "weekdays"
        part = html.partition(f'<section id="{section}"')[2].partition('</section>')[0]
        for article in re.findall(r'<article class="tl-row">(.*?)</article>', part, re.S):
            text = " ".join(unescape(re.sub(r"<[^>]+>", " ", article)).split())
            if "SiriusXM" in text:
                continue
            if ("Fridays" in text and weekday != 4 or "Thursdays" in text and "until" not in text and weekday != 3
                    or "Wednesdays" in text and weekday != 2 or "Mon â€“ Wed" in text and weekday > 2
                    or "Mon â€“ Thu" in text and weekday > 3):
                continue
            clock = re.search(r'class="tl-time">(\d+:\d+ [AP]M) â€“ (\d+:\d+ [AP]M)<', article)
            title = re.search(r'<h3>(.*?)</h3>', article, re.S)
            if not clock or not title:
                continue
            try:
                start = datetime.combine(day, datetime.strptime(clock[1], "%I:%M %p").time(), tzinfo=eastern)
                finish = "8:00 PM" if weekday == 3 and "Thursdays: until 8:00 PM" in text else clock[2]
                stop = datetime.combine(day, datetime.strptime(finish, "%I:%M %p").time(), tzinfo=eastern)
            except ValueError:
                continue
            if stop <= start:
                stop += timedelta(days=1)
            if start < end and stop > begin and stop - start <= timedelta(hours=6):
                entries.append({"title": unescape(re.sub(r"<[^>]+>", "", title[1])).strip()[:180],
                                "start_epoch_ms": int(start.timestamp()) * 1000,
                                "stop_epoch_ms": int(stop.timestamp()) * 1000})
    rows = [row for row in entries if not any(other is not row and
            other["start_epoch_ms"] < row["stop_epoch_ms"] and
            row["start_epoch_ms"] < other["stop_epoch_ms"] for other in entries)]
    return {viewer: sorted(rows, key=lambda row: row["start_epoch_ms"])} if rows else {}


def olelo_schedule(feed_ids, now):
    """Read the dated four-channel grid embedded by Olelo's official site."""
    channels = {f"OLELO{number}": feed_ids.get(f"Olelo{number}.us@SD")
                for number in (49, 53, 54, 55)}
    local = ZoneInfo("Pacific/Honolulu")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    first = begin.astimezone(local).date()
    last = end.astimezone(local).date()
    schedules = {}
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        try:
            html = fetch_bounded(f"https://proweb.myersinfosys.com/olelo/day?date={day}", MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        if not re.search(rf'<option value="{day}" selected="true">', html):
            continue
        if '<option value="Pacific/Honolulu" selected="true">' not in html:
            continue
        for section in html.split('<div class="channel-row channel-row__dark" channel="')[1:]:
            viewer = channels.get(section.partition('"')[0])
            if not viewer:
                continue
            for block in section.split("<div class='channel-row__block' ")[1:]:
                clock = re.search(r'<strong>([0-9:]+[ap]m)</strong>', block)
                duration = re.search(r"data-duration='([0-9]+)'", block)
                title = re.search(r"class='channel-row__block--title'>\s*([^<]+)", block)
                if not clock or not duration or not title:
                    continue
                try:
                    start = datetime.combine(day, datetime.strptime(clock[1], "%I:%M%p").time(), tzinfo=local)
                    stop = start + timedelta(seconds=int(duration[1]))
                except ValueError:
                    continue
                name = unescape(title[1]).strip()[:180]
                if name and start < end and stop > begin and start < stop <= start + timedelta(hours=12):
                    key = int(start.timestamp()) * 1000
                    schedules.setdefault(viewer, {})[key] = {"title": name, "start_epoch_ms": key,
                        "stop_epoch_ms": int(stop.timestamp()) * 1000}
    return {viewer: [rows[key] for key in sorted(rows)] for viewer, rows in schedules.items()}


def lexmedia_schedule(feed_ids, now):
    viewer = feed_ids.get("LGTV.us@SD")
    if not viewer:
        return {}
    try:
        request = Request("https://www.lexmedia.org/programming/schedule/", headers={"User-Agent": "Mozilla/5.0"})
        html = fetch_bounded(request, MAX_XML).decode("utf-8")
        table = re.search(r'<table class="chmfeed" id="channel-tbl-3">(.*?)</table>', html, re.S)
        zone = ZoneInfo("America/New_York")
    except (OSError, ValueError, KeyError):
        return {}
    if not table:
        return {}
    entries = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table[1], re.S):
        date = re.search(r'<td class="item_date">([^<]+)<br/>([^<]+)</td>', row)
        title = re.search(r'<td class="item_title">([^<]+)</td>', row)
        if not date or not title:
            continue
        try:
            start = datetime.strptime(date[1] + " " + date[2], "%B %d, %Y %I:%M %p").replace(tzinfo=zone)
        except ValueError:
            continue
        entries[start] = unescape(title[1]).strip()[:180]
    starts = sorted(entries)
    rows = [
        {"title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
         "stop_epoch_ms": int(stop.timestamp()) * 1000}
        for start, stop in zip(starts, starts[1:])
        if start < now + timedelta(hours=13) and stop > now - timedelta(hours=1)
        and stop - start <= timedelta(hours=6)
    ]
    return {viewer: rows} if rows else {}


def it_is_written_schedule(feed_ids, now):
    viewer = feed_ids.get("ItIsWrittenTV.us@SD")
    if not viewer:
        return {}
    try:
        html = fetch_bounded("https://itiswritten.tv/", MAX_XML).decode("utf-8")
        encoded = html.split('"schedules":', 1)[1].lstrip()
        events, _ = json.JSONDecoder().raw_decode(encoded)
    except (OSError, ValueError, IndexError):
        return {}
    if not isinstance(events, list):
        return {}
    rows = []
    for event in events:
        try:
            start = datetime.fromisoformat(event["start_time"])
            duration = int(event["duration"])
            title = (event.get("program") or event["title"]).strip()[:180]
            stop = start + timedelta(seconds=duration)
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        if title and start.tzinfo and 0 < duration <= 14400 and start < now + timedelta(hours=13) and stop > now - timedelta(hours=1):
            rows.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                         "stop_epoch_ms": int(stop.timestamp()) * 1000})
    return {viewer: sorted(rows, key=lambda row: row["start_epoch_ms"])} if rows else {}


def floracing_schedule(feed_ids, now):
    viewer = feed_ids.get("FloRacing.us@HD")
    if not viewer:
        return {}
    url = ("https://docs.google.com/spreadsheets/d/e/"
           "2PACX-1vTODizwIZdGrjsBP0-lqPmoPN7Y8gyuH5NltxbS7sl8AarWbj_1h1Hszdmw2FsOHCHIsoFmB883iGM3/"
           "pub?gid=833673382&single=true&output=csv")
    try:
        data = fetch_bounded(url, MAX_XML).decode("utf-8")
        zone = ZoneInfo("America/Chicago")
    except (OSError, ValueError, KeyError):
        return {}
    rows = []
    for row in csv.reader(data.splitlines()):
        if len(row) != 4 or not row[1].strip():
            continue
        try:
            start = datetime.strptime(row[0] + " " + row[2], "%m/%d/%Y %I:%M %p").replace(tzinfo=zone)
            stop = datetime.strptime(row[0] + " " + row[3], "%m/%d/%Y %I:%M %p").replace(tzinfo=zone)
        except ValueError:
            continue
        if start < stop and start < now + timedelta(hours=13) and stop > now - timedelta(hours=1):
            rows.append({"title": row[1].strip()[:180], "start_epoch_ms": int(start.timestamp()) * 1000,
                         "stop_epoch_ms": int(stop.timestamp()) * 1000})
    return {viewer: sorted(rows, key=lambda row: row["start_epoch_ms"])} if rows else {}


def glc_schedule(feed_ids, now):
    viewer = feed_ids.get("GodsLearningChannel.us@KPCBDT")
    if not viewer:
        return {}
    try:
        request = Request("https://www.glc.us.com/schedule/", headers={"User-Agent": "Mozilla/5.0"})
        html = fetch_bounded(request, 2 * MAX_XML).decode("utf-8")
        zone = ZoneInfo("America/Chicago")
    except (OSError, ValueError, KeyError):
        return {}
    parts = re.split(
        r'<span class="accordion-item__title">\s*(Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday)\s*</span>',
        html,
    )
    weekly = dict(zip(parts[1::2], parts[2::2]))
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    rows = []
    for offset in range(-1, 2):
        day = now.astimezone(zone).date() + timedelta(days=offset)
        for times, title in re.findall(r"<strong>([^<]+)</strong>(.*?)</p>", weekly.get(day.strftime("%A"), ""), re.S):
            try:
                first, last = times.split(" - ")
                start = datetime.combine(day, datetime.strptime(first.strip(), "%I:%M %p").time(), tzinfo=zone)
                stop = datetime.combine(day, datetime.strptime(last.strip(), "%I:%M %p").time(), tzinfo=zone)
            except ValueError:
                continue
            if stop <= start:
                stop += timedelta(days=1)
            title = unescape(re.sub(r"<[^>]*>", "", title)).strip()[:180]
            if title and start < end and stop > begin and stop - start <= timedelta(hours=4):
                rows.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                             "stop_epoch_ms": int(stop.timestamp()) * 1000})
    rows.sort(key=lambda row: row["start_epoch_ms"])
    # Publish only slots with no contradictory overlapping entry in the official timetable.
    clean = [row for row in rows if not any(
        other is not row and other["start_epoch_ms"] < row["stop_epoch_ms"]
        and other["stop_epoch_ms"] > row["start_epoch_ms"] for other in rows
    )]
    return {viewer: clean} if clean else {}


def mad_river_schedule(feed_ids, now):
    eastern = ZoneInfo("America/New_York")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    today = now.astimezone(eastern).date()
    days = {
        (day.strftime("%A, %b") + f" {day.day}"): day
        for offset in range(-1, 3) if (day := today + timedelta(days=offset))
    }
    schedules = {}
    for number in (44, 45):
        viewer = feed_ids.get(f"MRVTVChannel{number}.us@SD")
        if not viewer:
            continue
        try:
            request = Request(f"https://mrvtv.com/tv-schedules/channel-{number}/",
                              headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
            html = fetch_bounded(request, 2 * MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        entries = {}
        for tab, label in re.findall(r'data-tab="(tab-\d+)">([^<]+)</div>', html):
            day = days.get(label.strip())
            if not day:
                continue
            table = re.search(rf'<div id="{tab}" class="tab-content[^"]*">(.*?)</table>', html, re.S)
            if not table:
                continue
            for airing, title in re.findall(
                r'<td class="time">([^<]+)</td>\s*<td class="video-title">([^<]+)</td>', table[1],
            ):
                try:
                    time = datetime.strptime(airing.strip(), "%I:%M %p").time()
                except ValueError:
                    continue
                start = datetime.combine(day, time, tzinfo=eastern).astimezone(timezone.utc)
                entries[start] = unescape(title).strip()[:180]
        starts = sorted(entries)
        rows = [
            {"title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
             "stop_epoch_ms": int(stop.timestamp()) * 1000}
            for start, stop in zip(starts, starts[1:])
            if entries[start] and start < end and stop > begin and stop - start <= timedelta(hours=5)
        ]
        if rows:
            schedules[viewer] = rows
    return schedules


def elevation_stirr_schedule(feed_ids, now):
    viewer = feed_ids.get("ElevationChurchNetwork.us@HD")
    if not viewer:
        return {}
    url = "https://www.caigi.app/channel/stirr/elevation-church.html"
    try:
        request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
        html = fetch_bounded(request, MAX_XML).decode("utf-8")
    except (OSError, ValueError):
        return {}
    programmes = {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    for metadata in re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        try:
            graph = json.loads(metadata)["@graph"]
        except (ValueError, TypeError, KeyError):
            continue
        for event in graph:
            try:
                if (event.get("@type") != "BroadcastEvent"
                        or event.get("publishedOn", {}).get("@id") != url.replace("www.", "") + "#service"):
                    continue
                start = datetime.fromisoformat(event["startDate"])
                stop = datetime.fromisoformat(event["endDate"])
                title = event["name"].strip()[:180]
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
            if title and start.tzinfo and stop.tzinfo and start < min(stop, end) and stop > begin:
                key = int(start.timestamp()) * 1000
                programmes[key] = {"title": title, "start_epoch_ms": key,
                                   "stop_epoch_ms": int(stop.timestamp()) * 1000}
    return {viewer: [programmes[key] for key in sorted(programmes)]} if programmes else {}


def pbs_kids_regional_schedule(feed_ids, now):
    """PBS KIDS uses its national clock schedule in each regional feed's zone."""
    feeds = {"PBSKidsAlaska.us@SD": "America/Anchorage", "PBSKidsMountain.us@SD": "America/Denver"}
    selected = {feed: zone for feed, zone in feeds.items() if feed in feed_ids}
    if not selected:
        return {}
    query = "query getStationTVListings($station_callsign: String!, $date: String!) { tvSchedulesFeeds(station_callsign: $station_callsign, date: $date) { short_name listings { episode_title minutes start_time title } } }"
    dates = {now.astimezone(ZoneInfo(zone)).date() + timedelta(days=offset)
             for zone in selected.values() for offset in (0, 1)}
    listings = {}
    for day in sorted(dates):
        try:
            body = json.dumps({"query": query, "variables": {"station_callsign": "PBSKIDS247", "date": day.strftime("%Y%m%d")}}).encode()
            request = Request("https://graph.services.pbskids.org", data=body,
                              headers={"Content-Type": "application/json", "Origin": "https://pbskids.org"})
            data = json.loads(fetch_bounded(request, MAX_XML))
            schedule = data["data"]["tvSchedulesFeeds"]
            if len(schedule) == 1 and schedule[0]["short_name"] == "Kids 24/7":
                listings[day] = schedule[0]["listings"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    result = {}
    for feed, zone_name in selected.items():
        zone = ZoneInfo(zone_name)
        rows = {}
        for day, slots in listings.items():
            for slot in slots:
                try:
                    clock, minutes = slot["start_time"], slot["minutes"]
                    title = slot["title"].strip()
                    if not title or not isinstance(clock, str) or not re.fullmatch(r"[0-2][0-9][0-5][0-9]", clock):
                        continue
                    if type(minutes) not in (int, float) or not 0 < minutes <= 180:
                        continue
                    start = datetime.combine(day, datetime.strptime(clock, "%H%M").time(), zone)
                    stop = start + timedelta(minutes=minutes)
                    if start >= now + timedelta(hours=13) or stop <= now - timedelta(hours=1):
                        continue
                    subtitle = slot.get("episode_title", "")
                    if isinstance(subtitle, str) and subtitle.strip():
                        title += " \u00b7 " + subtitle.strip()
                    key = int(start.timestamp() * 1000)
                    rows[key] = {"title": title[:180], "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000)}
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        ordered = [rows[key] for key in sorted(rows)]
        clean = [row for row in ordered if not any(other is not row and row["start_epoch_ms"] < other["stop_epoch_ms"]
                 and other["start_epoch_ms"] < row["stop_epoch_ms"] for other in ordered)]
        if clean:
            result[feed_ids[feed]] = clean
    return result


def belmont_schedule(feed_ids, now):
    viewer = feed_ids.get("BMCHDTV.us@SD")
    if not viewer:
        return {}
    try:
        data = json.loads(Path(__file__).with_name("belmont_schedule.json").read_text(encoding="utf-8"))
        expires = datetime.fromisoformat(data["expires_at"])
        if not expires.tzinfo or now >= expires:
            return {}
        zone = ZoneInfo("America/New_York")
        entries = sorted((datetime.fromisoformat(day + "T" + clock).replace(tzinfo=zone), title)
                         for day, slots in data["days"].items() for clock, title in slots)
        rows = []
        for (start, title), (stop, _) in zip(entries, entries[1:]):
            if not title or not timedelta(0) < stop - start <= timedelta(hours=6):
                continue
            if start < now + timedelta(hours=13) and stop > now - timedelta(hours=1) and stop <= expires:
                rows.append({"title": title[:180], "start_epoch_ms": int(start.timestamp() * 1000),
                             "stop_epoch_ms": int(stop.timestamp() * 1000)})
        return {viewer: rows} if rows else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def lakewood_schedule(feed_ids, now):
    viewer = feed_ids.get("CityTVLakewood.us@SD")
    if not viewer:
        return {}
    try:
        data = json.loads(Path(__file__).with_name("lakewood_schedule.json").read_text(encoding="utf-8"))
        expires = datetime.fromisoformat(data["expires_at"])
        if not expires.tzinfo or now >= expires:
            return {}
        zone = ZoneInfo("America/Los_Angeles")
        rows = {}
        for day, entries in data["days"].items():
            midnight = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=zone)
            for half in (0, 12):
                starts = [(midnight + timedelta(hours=half + int(clock[:2]), minutes=int(clock[3:])), title)
                          for clock, title in entries]
                for index, (start, title) in enumerate(starts):
                    stop = starts[index + 1][0] if index + 1 < len(starts) else midnight + timedelta(hours=half + 12)
                    if title and start < min(stop, now + timedelta(hours=13)) and stop > now - timedelta(hours=1) and stop <= expires:
                        key = int(start.timestamp() * 1000)
                        rows[key] = {"title": title[:180], "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000)}
        return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def charlotte_schedule(feed_ids, now):
    viewer = feed_ids.get("CCTV.us@SD")
    if not viewer:
        return {}
    try:
        data = json.loads(Path(__file__).with_name("charlotte_schedule.json").read_text(encoding="utf-8"))
        expires = datetime.fromisoformat(data["expires_at"])
        if not expires.tzinfo or now >= expires:
            return {}
        zone = ZoneInfo(data["timezone"])
        programmes = {}
        for date, extra in data["days"].items():
            date = datetime.strptime(date, "%Y-%m-%d").date()
            for clock, minutes, title in data["common"] + extra:
                if type(minutes) is not int or not 0 < minutes <= 420 or not isinstance(title, str) or not title.strip():
                    continue
                start = datetime.combine(date, datetime.strptime(clock, "%H:%M").time(), zone)
                stop = start + timedelta(minutes=minutes)
                if start < min(stop, now + timedelta(hours=13)) and stop <= expires and stop > now - timedelta(hours=1):
                    key = int(start.timestamp() * 1000)
                    programmes[key] = {"title": title[:180], "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000)}
        return {viewer: [programmes[key] for key in sorted(programmes)]} if programmes else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def brevard_schedule(feed_ids, now):
    viewer = feed_ids.get("BrevardGovernmentAccessTV.us@SD")
    if not viewer:
        return {}
    try:
        data = json.loads(Path(__file__).with_name("brevard_schedule.json").read_text(encoding="utf-8"))
        verified = datetime.fromisoformat(data["verified_at"])
        expires = datetime.fromisoformat(data["expires_at"])
        if not verified.tzinfo or not expires.tzinfo or not (verified <= now < expires <= verified + timedelta(days=7)):
            return {}
        zone = ZoneInfo(data["timezone"])
        day = now.astimezone(zone).date()
        programmes = {}
        for offset in (-1, 0, 1):
            date = day + timedelta(days=offset)
            entries = data["daily"] + data["weekdays"][str((date.weekday() + 1) % 7)]
            for clock, minutes, title in entries:
                if type(minutes) is not int or not 0 < minutes <= 240 or not isinstance(title, str) or not title.strip():
                    continue
                start = datetime.combine(date, datetime.strptime(clock, "%H:%M").time(), zone)
                stop = start + timedelta(minutes=minutes)
                if verified <= start < min(stop, now + timedelta(hours=13)) and stop <= expires and stop > now - timedelta(hours=1):
                    key = int(start.timestamp() * 1000)
                    programmes[key] = {"title": title[:180], "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000)}
        return {viewer: [programmes[key] for key in sorted(programmes)]} if programmes else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def stingray_samsung_schedule(feed_ids, now):
    channels = {
        "ZenLIFEbyStingray.ca@HD": "zenlife-by-stingray",
        "MovieMusicbyStingray.ca@HD": "stingray-movie-music",
        "StingrayHolidayHits.ca@SD": "stingray-greatest-holiday-hits",
    }
    schedules = {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    for feed, slug in channels.items():
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        try:
            request = Request(f"https://whatsonfreetv.com/channel/{slug}", headers={
                "User-Agent": "Mozilla/5.0", "Accept": "text/html",
            })
            html = fetch_bounded(request, MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            continue
        rows = {}
        for title, start, stop in re.findall(
            r'data-show="([^"]+)" data-start="([^"]+)" data-end="([^"]+)" data-platform="Samsung TV Plus"',
            html,
        ):
            try:
                start = datetime.fromisoformat(start)
                stop = datetime.fromisoformat(stop)
            except ValueError:
                continue
            if not (start.tzinfo and stop.tzinfo and start < min(stop, end) and stop > begin):
                continue
            key = int(start.timestamp()) * 1000
            rows[key] = {"title": unescape(title).strip()[:180], "start_epoch_ms": key,
                         "stop_epoch_ms": int(stop.timestamp()) * 1000}
        if rows:
            schedules[viewer] = [rows[key] for key in sorted(rows)]
    return schedules


def cricket_gold_schedule(feed_ids, now):
    viewer = feed_ids.get("CricketGold.au@SD")
    if not viewer:
        return {}
    try:
        data = fetch_bounded("https://i.mjh.nz/au/Sydney/epg.xml", MAX_ATLAS_XML)
        return matched_programs(data, now, {"mjh-cricketgold-fast": viewer})
    except (OSError, ValueError, ElementTree.ParseError):
        return {}


def akc_breeds_schedule(feed_ids, now):
    viewer = feed_ids.get("AKCTVMeettheBreeds.us@SD")
    if not viewer:
        return {}
    url = ("https://api.akctvcontrol.com/b-tv-api/get-skej-data/campaign_id/2061/"
           "broadcast_id/139/custom-feed-title/Schedule/feed-type/epg-tabs/hours/24")
    try:
        guide = json.loads(fetch_bounded(url, MAX_XML))
        zone = ZoneInfo("America/New_York")
        generated = datetime.fromtimestamp(guide["blive-web-cache"]["last_write_time"], zone)
        entries = guide["entry"]
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return {}
    if not isinstance(entries, list) or abs(generated - now) > timedelta(minutes=15):
        return {}
    end = now + timedelta(hours=13)
    day = generated.date()
    previous = None
    programmes = []
    for entry in entries:
        try:
            details = entry["extensions"]
            start_time = datetime.strptime(details["readable_start_time"].upper(), "%I:%M%p").time()
            stop_time = datetime.strptime(details["readable_end_time"].upper(), "%I:%M%p").time()
            title = entry["title"].strip()[:180]
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
        if previous is None and details.get("now_next_label") == "ON NOW" and start_time > generated.time():
            day -= timedelta(days=1)
        if previous is not None and start_time < previous:
            if previous.hour != 23 or start_time.hour != 0:
                break
            day += timedelta(days=1)
        previous = start_time
        start = datetime.combine(day, start_time, tzinfo=zone)
        stop_day = day + timedelta(days=stop_time < start_time)
        stop = datetime.combine(stop_day, stop_time, tzinfo=zone)
        if start >= end:
            break
        if title and stop > now and stop > start:
            programmes.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                               "stop_epoch_ms": int(stop.timestamp()) * 1000})
    return {viewer: programmes} if programmes else {}


def world_harvest_schedule(feed_ids, now):
    viewer = feed_ids.get("WorldHarvestTV.us@SD")
    if not viewer:
        return {}
    try:
        request = Request("https://wht.tv/tv-guide/", headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
        html = fetch_bounded(request, 2 * MAX_XML).decode("utf-8")
        zone = ZoneInfo("America/New_York")
    except (OSError, ValueError, KeyError):
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    entries = {}
    blocks = re.split(r'<li\b[^>]*\bdata-showdate="(\d{8})"[^>]*>', html)
    for day, block in zip(blocks[1::2], blocks[2::2]):
        entry = block.split("</li>", 1)[0]
        airing = re.search(
            r'class="large-date">(\d{1,2}:\d{2})<span class="am-pm">([ap])\s'
            r'<span class="select_timezone">ET</span>', entry,
        )
        title = re.search(r'class="title titan-show-searchable">([^<]+)</div>', entry)
        if not (airing and title):
            continue
        try:
            start = datetime.strptime(f"{day} {airing[1]} {airing[2].upper()}M", "%Y%m%d %I:%M %p")
        except ValueError:
            continue
        start = start.replace(tzinfo=zone).astimezone(timezone.utc)
        entries[start] = unescape(title[1]).strip()[:180]
    starts = sorted(entries)
    rows = [
        {"title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
         "stop_epoch_ms": int(stop.timestamp()) * 1000}
        for start, stop in zip(starts, starts[1:])
        if entries[start] and stop > begin and start < end and stop - start <= timedelta(hours=4)
    ]
    return {viewer: rows} if rows else {}


def amazing_facts_schedule(feed_ids, now):
    viewer = feed_ids.get("AmazingFactsTV.us@SD")
    if not viewer:
        return {}
    try:
        data = fetch_bounded("https://www.amazingfacts.org/feed/programming-guide", MAX_XML)
        return matched_programs(data, now, {"AFTV": viewer})
    except (OSError, ValueError, ElementTree.ParseError):
        return {}


def catholic_tv_schedule(feed_ids, now):
    viewer = feed_ids.get("CatholicTV.us@SD")
    if not viewer:
        return {}
    try:
        html = fetch_bounded("https://www.catholictv.org/schedule", 5 * MAX_XML).decode("utf-8")
        zone = ZoneInfo("America/New_York")
    except (OSError, ValueError, KeyError):
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    cells = re.findall(r'<h5 fs-list-field="(?:title|show)"[^>]*>([^<]+)</h5>', html)
    entries = {}
    day = local_time = None
    for cell in cells:
        value = unescape(cell).strip()
        date = re.fullmatch(r"([A-Za-z]+ \d{1,2})(?:st|nd|rd|th)(, \d{4})", value)
        airing = re.fullmatch(r"\d{1,2}:\d{2} [ap]m", value, re.I)
        try:
            if date:
                day = datetime.strptime(date[1] + date[2], "%B %d, %Y").date()
                local_time = None
            elif airing:
                local_time = datetime.strptime(value.upper(), "%I:%M %p").time()
            elif day and local_time and value:
                start = datetime.combine(day, local_time, tzinfo=zone).astimezone(timezone.utc)
                entries[start] = value[:180]
                local_time = None
        except ValueError:
            day = local_time = None
    starts = sorted(entries)
    rows = [
        {"title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
         "stop_epoch_ms": int(stop.timestamp()) * 1000}
        for start, stop in zip(starts, starts[1:])
        if stop > begin and start < end and stop - start <= timedelta(hours=4)
    ]
    return {viewer: rows} if rows else {}


def atxn_schedule(feed_ids, now, calendar=None):
    viewers = {number: feed_ids.get(f"ATXN{number}.us@SD") for number in ("1", "2")}
    if not any(viewers.values()):
        return {}
    if calendar is None:
        try:
            calendar = fetch_bounded(
                "https://calendar.google.com/calendar/ical/cityofaustintv%40gmail.com/public/basic.ics",
                16 * MAX_XML, timeout=30,
            ).decode("utf-8")
        except (OSError, ValueError):
            return {}
    central = ZoneInfo("America/Chicago")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    schedules = {}
    calendar = re.sub(r"\r?\n[ \t]", "", calendar)
    for event in re.findall(r"BEGIN:VEVENT\r?\n(.*?)\r?\nEND:VEVENT", calendar, re.S):
        if not re.search(r"^STATUS:CONFIRMED\r?$", event, re.M):
            continue
        dates = dict((field, (kind, stamp)) for field, kind, stamp in re.findall(
            r"^(DTSTART|DTEND)(;TZID=America/Chicago)?:([0-9]{8}T[0-9]{6}Z?)\r?$", event, re.M,
        ))
        if len(dates) != 2:
            continue
        try:
            times = []
            for field in ("DTSTART", "DTEND"):
                kind, stamp = dates[field]
                zone = timezone.utc if stamp.endswith("Z") else central if kind else None
                if zone is None:
                    break
                times.append(datetime.strptime(stamp.rstrip("Z"), "%Y%m%dT%H%M%S").replace(tzinfo=zone))
            if len(times) != 2:
                continue
            start, stop = times
        except ValueError:
            continue
        if not (start < min(stop, end) and stop > begin):
            continue
        title = re.search(r"^SUMMARY:(.+)", event, re.M)
        if not title:
            continue
        label = re.search(r"\s*[-/]\s*ATXN\s*([123](?:\s*&\s*[123])*)\b", title[1], re.I)
        if not label:
            continue
        name = title[1][:label.start()].strip().replace(r"\,", ",")[:180]
        if not name:
            continue
        row = {"title": name, "start_epoch_ms": int(start.timestamp()) * 1000,
               "stop_epoch_ms": int(stop.timestamp()) * 1000}
        for number in re.findall(r"\d", label[1]):
            viewer = viewers.get(number)
            if viewer:
                schedules.setdefault(viewer, {})[row["start_epoch_ms"]] = row
    return {viewer: [rows[key] for key in sorted(rows)] for viewer, rows in schedules.items()}


def ntv_schedule(feed_ids, now):
    zone = ZoneInfo("America/St_Johns")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    wanted = {begin.astimezone(zone).date(), end.astimezone(zone).date()}
    schedules = {}
    for feed, channel in (("NTV.ca@CJONDT", "ntv"), ("NTVPlus.ca@SD", "ntv-plus")):
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        try:
            page = fetch_bounded("https://ntv.ca/schedules/", 2 * MAX_XML).decode("utf-8")
        except (OSError, ValueError):
            return schedules
        shortcode = re.search(r'name="param_shortcode" value="([^"]+)"', page)
        if not shortcode:
            return schedules
        entries = {}
        # The plugin represents the local schedule date as midnight UTC.
        for date in sorted(wanted | {max(wanted) + timedelta(days=1)}):
            midnight = datetime.combine(date, datetime.min.time(), tzinfo=timezone.utc)
            request = Request("https://ntv.ca/wp-admin/admin-ajax.php", data=urlencode({
                "action": "extvs_get_schedule_simple",
                "param_shortcode": unescape(shortcode[1]),
                "date": int(midnight.timestamp()),
                "chanel": channel,
            }).encode())
            try:
                html = json.loads(fetch_bounded(request, MAX_XML)).get("html", "")
            except (OSError, ValueError, AttributeError):
                continue
            if not isinstance(html, str):
                continue
            for row in re.split(r"<tr\b", html)[1:]:
                time = re.search(r'class="extvs-table1-time"><span>([^<]+)</span>', row)
                title = re.search(r'<h3>([^<]+)</h3>', row)
                if not (time and title):
                    continue
                try:
                    local = datetime.strptime(time[1].strip().upper(), "%I:%M %p").time()
                except ValueError:
                    continue
                start = datetime.combine(date, local, tzinfo=zone).astimezone(timezone.utc)
                entries[start] = unescape(title[1]).strip()[:180]
        starts = sorted(entries)
        programmes = [
            {"title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
             "stop_epoch_ms": int(stop.timestamp()) * 1000}
            for start, stop in zip(starts, starts[1:])
            if start < end and stop > begin and stop - start <= timedelta(hours=5)
        ]
        if programmes:
            schedules[viewer] = programmes
    return schedules


def nactv_schedule(feed_ids, now):
    viewer = feed_ids.get("NACTV.ca@SD")
    if not viewer:
        return {}
    try:
        html = fetch_bounded("https://nactv.tv/tvlisting/", 2 * MAX_XML).decode("utf-8")
        zone = ZoneInfo("America/Winnipeg")
    except (OSError, ValueError, KeyError):
        return {}
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    local_day = now.astimezone(zone).date()
    # The station omits the year. Match only nearby calendar dates and verify the weekday.
    dates = {}
    for offset in range(-2, 4):
        date = local_day + timedelta(days=offset)
        dates[(date.strftime("%a").lower(), date.strftime("%b").lower(), date.day)] = date
    day = None
    entries = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.S | re.I):
        cells = [
            " ".join(unescape(re.sub(r"<[^>]+>", "", cell)).split())
            for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S | re.I)
        ]
        if len(cells) == 1:
            heading = re.fullmatch(r"([A-Za-z]{3})[A-Za-z]*\.?\s+([A-Za-z]{3})\.?\s+(\d{1,2})", cells[0])
            if heading:
                day = dates.get((heading[1].lower(), heading[2].lower(), int(heading[3])))
        elif day and len(cells) == 2 and cells[1]:
            try:
                time = datetime.strptime(cells[0], "%I:%M %p").time()
            except ValueError:
                continue
            start = datetime.combine(day, time, tzinfo=zone).astimezone(timezone.utc)
            entries[start] = cells[1][:180]
    starts = sorted(entries)
    programmes = [
        {"title": entries[start], "start_epoch_ms": int(start.timestamp()) * 1000,
         "stop_epoch_ms": int(stop.timestamp()) * 1000}
        for start, stop in zip(starts, starts[1:])
        if start < end and stop > begin and stop - start <= timedelta(hours=14)
    ]
    return {viewer: programmes} if programmes else {}


def citynews_schedule(feed_ids, now):
    markets = {
        "toronto": ("citynews_toronto", "America/Toronto", ("Toronto",)),
        "calgary": ("citynews_ab", "America/Edmonton", ("Calgary", "Edmonton")),
        "vancouver": ("citynews_bc", "America/Vancouver", ("Vancouver",)),
    }
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    schedules = {}
    for market, (region, timezone_name, cities) in markets.items():
        viewers = [feed_ids.get(f"CityNews{city}.ca@SD") for city in cities]
        if not any(viewers):
            continue
        try:
            html = fetch_bounded(f"https://{market}.citynews.ca/video/", 4 * MAX_XML).decode("utf-8")
            zone = ZoneInfo(timezone_name)
        except (OSError, ValueError, KeyError):
            continue
        days = re.split(
            rf'<div class="cn-schedule-mobile-day[^"]*" data-date-region="(\d{{4}}-\d{{2}}-\d{{2}})-{region}"',
            html,
        )
        programmes = {}
        for date, page in zip(days[1::2], days[2::2]):
            for block in re.split(r'<div class="cn-schedule-accordion-item\b', page)[1:]:
                airing = re.search(r'class="cn-schedule-time-slot">\s*([^<]+)</span>', block)
                title = re.search(r'<h3 class="cn-schedule-accordion-heading"[^>]*>([^<]+)</h3>', block)
                duration = re.search(r'class="cn-schedule-duration">\s*(\d+) minutes?\s*</p>', block)
                if not (airing and title and duration):
                    continue
                try:
                    start = datetime.strptime(f"{date} {airing[1].strip()}", "%Y-%m-%d %I:%M %p")
                    start = start.replace(tzinfo=zone).astimezone(timezone.utc)
                except ValueError:
                    continue
                minutes = int(duration[1])
                if not 0 < minutes <= 1440:
                    continue
                stop = start + timedelta(minutes=minutes)
                if start < end and stop > begin:
                    programmes[start] = {
                        "title": unescape(title[1]).strip()[:180],
                        "start_epoch_ms": int(start.timestamp()) * 1000,
                        "stop_epoch_ms": int(stop.timestamp()) * 1000,
                    }
        if programmes:
            for viewer in filter(None, viewers):
                schedules[viewer] = [programmes[start] for start in sorted(programmes)]
    return schedules


def network_schedule(feed_ids, now):
    eastern = ZoneInfo("America/New_York")
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    schedules = {}
    sources = (
        ("INSP.us@SD", "https://www.insp.com/insp-schedule/data/local_schedule.json"),
        ("SonyMovies.us@SD", "https://asv-gsn-proxy.vercel.app/api/sonymovies/get_show_schedule.json"),
    )
    for feed, url in sources:
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        try:
            payload = json.loads(fetch_bounded(url, 4 * MAX_XML))
            if feed == "INSP.us@SD":
                days = payload["ET"]
                dates = ((now.astimezone(eastern).date() + timedelta(days=day)).isoformat() for day in (-1, 0, 1, 2))
                data = [(row["EasternTime"], row["program"]) for date in dates for row in days.get(date, [])]
            else:
                data = [(row["STARTDATETIME"], row["EPISODESERIESTITLE"]) for row in payload]
            entries = sorted({datetime.fromisoformat(start).replace(tzinfo=eastern): title for start, title in data}.items())
        except (OSError, KeyError, TypeError, ValueError):
            continue
        programmes = [
            {"title": title.strip()[:180], "start_epoch_ms": int(start.timestamp()) * 1000,
             "stop_epoch_ms": int(stop.timestamp()) * 1000}
            for (start, title), (stop, _) in zip(entries, entries[1:])
            if start < end and stop > begin and isinstance(title, str) and title.strip()
            and 0 < (stop.timestamp() - start.timestamp()) <= 6 * 3600
        ]
        if programmes:
            schedules[viewer] = programmes
    return schedules


def arirang_schedule(feed_ids, now):
    viewer = feed_ids.get("ArirangTV.kr@HD")
    if not viewer:
        return {}
    from scripts.import_regional_guides import parse_schedule

    try:
        data = fetch_bounded(
            "https://raw.githubusercontent.com/acidjesuz/EPGTalk/master/UK_guide.xml.gz", 16 * MAX_XML,
        )
        with GzipFile(fileobj=BytesIO(data)) as stream:
            return parse_schedule(stream, {"I72.119081.schedulesdirect.org": viewer}, now)
    except (OSError, EOFError, ValueError, ElementTree.ParseError):
        return {}


def epgpw_us_schedule(feed_ids, now):
    channel_ids = {"AXSTV.us@SD": "464771", "SalemNewsChannel.us@SD": "501743",
                   "KTOO360TV.us@KTOOTV": "469821"}
    from scripts.import_regional_guides import parse_schedule

    schedules = {}
    for feed, xml_id in channel_ids.items():
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        try:
            data = fetch_bounded(f"https://epg.pw/api/epg.xml?channel_id={xml_id}", MAX_XML)
            schedules.update(parse_schedule(BytesIO(data), {xml_id: viewer}, now))
        except (OSError, ValueError, ElementTree.ParseError):
            continue
    return schedules


def toon_time_schedule(feed_ids, now):
    viewer = feed_ids.get("ToonTime.us@SD")
    if not viewer:
        return {}
    try:
        url = "https://www.vidiyo.com/guide?language=&view=now&watching=toon-time"
        page = fetch_bounded(Request(url, headers={"User-Agent": "Mozilla/5.0"}), 2 * MAX_XML).decode("utf-8")
        parts = []
        for raw in re.findall(r'self\.__next_f\.push\((\[.*?\])\)</script>', page, re.S):
            try:
                item = json.loads(raw)
                if len(item) > 1 and item[0] == 1 and isinstance(item[1], str):
                    parts.append(item[1])
            except (ValueError, TypeError):
                continue
        flight = ''.join(parts)
        marker = re.search(r'"initialWatchingStream":', flight)
        if not marker:
            return {}
        payload = json.JSONDecoder().raw_decode(flight[marker.end():])[0]
        if (payload["channel"]["slug"] != "toon-time" or payload["channel"]["name"] != "Toon Time"
                or payload["hlsUrl"] != "https://playout.vidiyo.com/api/v1/streams/m9a4ueygv2dtetpxmjicauwey8mn3e0c/master.m3u8"):
            return {}
        events = [payload.get("now")] + payload.get("upcoming", [])
    except (OSError, ValueError, TypeError, KeyError):
        return {}
    rows = {}
    for event in events:
        try:
            block, item = event["block"], event["item"]
            if block["kind"] != "content" or block["channelId"] != payload["channel"]["id"] or not item:
                continue
            title = item["title"].strip()[:180]
            start = datetime.fromisoformat(block["startsAt"].replace('Z', '+00:00'))
            stop = datetime.fromisoformat(block["endsAt"].replace('Z', '+00:00'))
            if title and start.tzinfo and stop.tzinfo and start < stop and stop > now and start < now + timedelta(hours=24):
                key = int(start.timestamp() * 1000)
                rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000)}
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}


def rally_tv_schedule(feed_ids, now):
    viewer = feed_ids.get("RallyTV.us@SD")
    if not viewer:
        return {}
    try:
        request = Request("https://www.rally.tv/en/epg", headers={"User-Agent": "Mozilla/5.0"})
        page = fetch_bounded(request, 4 * MAX_XML).decode("utf-8")
        parts = []
        for raw in re.findall(r'self\.__next_f\.push\((\[.*?\])\)</script>', page, re.S):
            try:
                item = json.loads(raw)
                if len(item) > 1 and item[0] == 1 and isinstance(item[1], str):
                    parts.append(item[1])
            except (ValueError, TypeError):
                continue
        flight = ''.join(parts)
        marker = re.search(r'"title":"Rally TV",.{0,500}?"type":"epg","cards":', flight)
        if not marker:
            return {}
        events = json.JSONDecoder().raw_decode(flight[marker.end():])[0]
        if not isinstance(events, list) or len(events) > 5000:
            return {}
    except (OSError, ValueError, TypeError):
        return {}
    rows = {}
    for event in events:
        try:
            start = datetime.fromisoformat(event["start_time"].replace('Z', '+00:00'))
            stop = datetime.fromisoformat(event["end_time"].replace('Z', '+00:00'))
            title = event["title"].strip()[:180]
            if title and start.tzinfo and stop.tzinfo and start < stop and stop > now and start < now + timedelta(hours=24):
                key = int(start.timestamp() * 1000)
                rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp() * 1000)}
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}


def awe_international_schedule(feed_ids, now):
    viewer = feed_ids.get("AWEInternational.us@SD")
    if not viewer:
        return {}
    try:
        request = Request("https://awetv.com/iFrameSched/awe-epg.php", headers={"User-Agent": "Mozilla/5.0"})
        page = fetch_bounded(request, 2 * MAX_XML).decode("utf-8")
        marker = re.search(r'"AWE International"\s*:\s*', page)
        if not marker:
            return {}
        events = json.JSONDecoder().raw_decode(page[marker.end():])[0]
        if not isinstance(events, list) or len(events) > 1000:
            return {}
    except (OSError, ValueError, TypeError):
        return {}
    rows = {}
    for event in events:
        try:
            if event.get("channel") != "WIT":
                continue
            start = datetime.fromisoformat(event["scheduleStartDateTime"])
            duration = int(event["durationSeconds"])
            episode = event["episode"]
            show = episode["show"]["title"].strip()
            detail = episode.get("title", "").strip()
            title = (show + (" - " + detail if detail and detail != show else ""))[:180]
            stop = start + timedelta(seconds=duration)
            if show and start.tzinfo and 0 < duration <= 86400 and stop > now and start < now + timedelta(hours=24):
                key = int(start.timestamp()) * 1000
                rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}


def fox_radio_schedule(feed_ids, now):
    viewer = feed_ids.get("FoxNewsRadio.us@SD")
    if not viewer:
        return {}
    try:
        page = fetch_bounded("https://premium.foxnewsradio.com/utils/sched/view_js_schedule.php", MAX_XML).decode("utf-8")
    except (OSError, ValueError):
        return {}
    week = {}
    pattern = r'radioArray\[(\d)\]\[\d+\]\s*=\s*new schedule\((\d+),(\d+),"((?:[^"\\]|\\.)*)"'
    for weekday, first, last, encoded in re.findall(pattern, page):
        try:
            headline = re.split(r'<br\s*/?>', json.loads('"' + encoded + '"'), flags=re.I)[0]
            title = unescape(re.sub(r'<[^>]+>', '', headline)).strip()[:180]
            first, last = int(first), int(last)
            start = (first // 100) * 60 + first % 100
            stop = (last // 100) * 60 + last % 100
            if title and first % 100 < 60 and last % 100 < 60 and 0 <= start < stop <= 1440:
                week.setdefault(int(weekday), []).append((start, stop, title))
        except (ValueError, TypeError):
            continue
    zone = ZoneInfo("America/New_York")
    rows = []
    for offset in (0, 1):
        day = now.astimezone(zone).date() + timedelta(days=offset)
        midnight = datetime.combine(day, datetime.min.time(), tzinfo=zone)
        entries = sorted(week.get((day.weekday() + 1) % 7, []))
        for first, last, title in entries:
            if any(first < b and a < last and (a, b, t) != (first, last, title) for a, b, t in entries):
                continue
            start, stop = midnight + timedelta(minutes=first), midnight + timedelta(minutes=last)
            if stop > now and start < now + timedelta(hours=24):
                rows.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                             "stop_epoch_ms": int(stop.timestamp()) * 1000})
    return {viewer: rows} if rows else {}


def ace_country_schedule(feed_ids, now):
    viewer = feed_ids.get("ACECountryRadio.us@KPVMLD")
    if not viewer:
        return {}
    try:
        page = fetch_bounded("https://acecountryradio.com/schedule", MAX_XML).decode("utf-8")
    except (OSError, ValueError):
        return {}
    zone = ZoneInfo("America/Los_Angeles")
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    week = {}
    for day, table in re.findall(r'<h6\b[^>]*>\s*(\w+)\s*</h6>\s*<table\b[^>]*>(.*?)</table>', page, re.S):
        if day not in names:
            continue
        entries = []
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S):
            cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)
            if len(cells) < 2:
                continue
            clean = lambda text: unescape(re.sub(r'<[^>]+>', '', text)).strip()
            times = re.fullmatch(r'(\d{1,2}:\d{2}[ap]m)\s*-\s*(\d{1,2}:\d{2}[ap]m)', clean(cells[0]))
            if not times:
                continue
            first, last = [datetime.strptime(value.upper(), "%I:%M%p").time() for value in times.groups()]
            start, stop = first.hour * 60 + first.minute, last.hour * 60 + last.minute
            if stop == 0:
                stop = 1440
            title = clean(cells[1])[:180]
            if title and start < stop:
                entries.append((start, stop, title))
        week[names.index(day)] = [row for row in entries if not any(
            row != other and row[0] < other[1] and other[0] < row[1] for other in entries)]
    rows = []
    for offset in (0, 1):
        day = now.astimezone(zone).date() + timedelta(days=offset)
        midnight = datetime.combine(day, datetime.min.time(), tzinfo=zone)
        for first, last, title in sorted(week.get(day.weekday(), [])):
            start, stop = midnight + timedelta(minutes=first), midnight + timedelta(minutes=last)
            if stop > now and start < now + timedelta(hours=24):
                rows.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                             "stop_epoch_ms": int(stop.timestamp()) * 1000})
    return {viewer: rows} if rows else {}


def pbc_tv_schedule(feed_ids, now):
    """Use only fixed slots in the visually verified monthly broadcaster grid."""
    viewer = feed_ids.get("PBCTVChannel20.us@SD")
    if not viewer:
        return {}
    try:
        snapshot = json.loads(Path(__file__).with_name("pbc_tv_schedule.json").read_text(encoding="utf-8"))
        zone = ZoneInfo(snapshot["timezone"])
        local = now.astimezone(zone)
        if local.strftime("%Y-%m") != snapshot["month"]:
            return {}
        source = fetch_bounded(Request(snapshot["source"], headers={"User-Agent": "Mozilla/5.0"}), 4 * MAX_XML)
        if sha256(source).hexdigest() != snapshot["sha256"]:
            return {}
        rows = []
        for offset in (0, 1):
            day = local.date() + timedelta(days=offset)
            if day.strftime("%Y-%m") != snapshot["month"]:
                continue
            midnight = datetime.combine(day, datetime.min.time(), tzinfo=zone)
            for first, last, title in snapshot["days"][str((day.weekday() + 1) % 7)]:
                start, stop = midnight + timedelta(minutes=first), midnight + timedelta(minutes=last)
                if stop > now and start < now + timedelta(hours=24):
                    rows.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                                 "stop_epoch_ms": int(stop.timestamp()) * 1000})
        return {viewer: rows} if rows else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def lextv_schedule(feed_ids, now):
    """Use dated fixed programmes; open-ended council meetings stay unfilled."""
    viewer = feed_ids.get("LexTV.us@SD")
    if not viewer:
        return {}
    try:
        snapshot = json.loads(Path(__file__).with_name("lextv_schedule.json").read_text(encoding="utf-8"))
        if now.astimezone(ZoneInfo(snapshot["timezone"])).strftime("%Y-%m") != snapshot["month"]:
            return {}
        source = fetch_bounded(snapshot["source"], 4 * MAX_XML)
        if sha256(source).hexdigest() != snapshot["sha256"]:
            return {}
        zone = ZoneInfo(snapshot["timezone"])
        rows = []
        for date, slots in snapshot["dates"].items():
            midnight = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=zone)
            for first, last, title in slots:
                start, stop = midnight + timedelta(minutes=first), midnight + timedelta(minutes=last)
                if stop > now and start < now + timedelta(hours=24):
                    rows.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                                 "stop_epoch_ms": int(stop.timestamp()) * 1000})
        return {viewer: sorted(rows, key=lambda row: row["start_epoch_ms"])} if rows else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def sandiego_schedule(feed_ids, now):
    """Only dated overnight arts blocks with a confirmed next-day end time."""
    viewer = feed_ids.get("CityTVSanDiego.us@SD")
    if not viewer:
        return {}
    try:
        snapshot = json.loads(Path(__file__).with_name("sandiego_schedule.json").read_text(encoding="utf-8"))
        zone = ZoneInfo(snapshot["timezone"])
        first = datetime.fromisoformat(snapshot["first_date"]).replace(tzinfo=zone)
        last = datetime.fromisoformat(snapshot["last_date"]).replace(tzinfo=zone) + timedelta(days=2)
        if now >= last or now + timedelta(hours=24) <= first:
            return {}
        if sha256(fetch_bounded(snapshot["source"], 4 * MAX_XML)).hexdigest() != snapshot["sha256"]:
            return {}
        rows = []
        for date, slots in snapshot["dates"].items():
            midnight = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=zone)
            for begin, end, title in slots:
                start, stop = midnight + timedelta(minutes=begin), midnight + timedelta(minutes=end)
                if stop > now and start < now + timedelta(hours=24):
                    rows.append({"title": title, "start_epoch_ms": int(start.timestamp()) * 1000,
                                 "stop_epoch_ms": int(stop.timestamp()) * 1000})
        return {viewer: sorted(rows, key=lambda row: row["start_epoch_ms"])} if rows else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def talksport_schedule(feed_ids, now):
    viewer = feed_ids.get("talkSPORT.uk@SD")
    if not viewer:
        return {}
    rows = {}
    midnight = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    for offset in (0, 1):
        stamp = int((midnight + timedelta(days=offset)).timestamp())
        try:
            request = Request(f"https://www.freeview.co.uk/api/tv-guide?nid=64257&start={stamp}",
                              headers={"User-Agent": "Mozilla/5.0"})
            payload = json.loads(fetch_bounded(request, 4 * MAX_XML))
            for channel in payload["data"]["programs"]:
                if channel.get("service_id") != "22592" or channel.get("title") != "talkSPORT":
                    continue
                for event in channel.get("events", []):
                    duration = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", event.get("duration", ""))
                    if not duration:
                        continue
                    seconds = sum(int(value or 0) * unit for value, unit in zip(duration.groups(), (3600, 60, 1)))
                    start = datetime.fromisoformat(event["start_time"])
                    title = event["main_title"].strip()[:180]
                    stop = start + timedelta(seconds=seconds)
                    if title and start.tzinfo and 0 < seconds <= 86400 and stop > now and start < now + timedelta(hours=24):
                        key = int(start.timestamp()) * 1000
                        rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}


def cp24_schedule(feed_ids, now):
    """Read dated CP24 listings with explicit durations and source timezone."""
    return passport_schedule(feed_ids, now, "CP24.ca@SD", "cp24-cablepulse-24/321", "CP24", "America/Toronto")


def passport_schedule(feed_ids, now, feed, station, callsign, local_zone):
    """Only explicitly matched stations may use these dated listings."""
    viewer = feed_ids.get(feed)
    if not viewer:
        return {}
    rows = {}
    for offset in (0, 1):
        day = now.astimezone(ZoneInfo(local_zone)).date() + timedelta(days=offset)
        url = f"https://www.tvpassport.com/tv-listings/stations/{station}/{day}"
        try:
            page = fetch_bounded(Request(url, headers={"User-Agent": "Mozilla/5.0"}), MAX_XML).decode("utf-8")
            selector = re.search(r'<select\b[^>]*id="timezone_selector"[^>]*>(.*?)</select>', page, re.S)
            selected = re.search(r'<option\s+value="([^"]+)"[^>]*\bselected\b', selector[1]) if selector else None
            if not selected:
                continue
            zone = ZoneInfo(selected[1])
            for tag in re.findall(r'<div\b[^>]*\bdata-listDateTime="[^>]+>', page):
                attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
                if attrs.get("data-callsign") != callsign:
                    continue
                start = datetime.strptime(attrs["data-listDateTime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=zone)
                duration = int(attrs["data-duration"])
                title = unescape(attrs.get("data-showName", "")).strip()[:180]
                stop = start + timedelta(minutes=duration)
                if title and 0 < duration <= 1440 and stop > now and start < now + timedelta(hours=24):
                    key = int(start.timestamp()) * 1000
                    rows[key] = {"title": title, "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
        except (OSError, ValueError, KeyError):
            continue
    return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}


def thirty_a_schedule(feed_ids, now):
    """Read the daily calendar still embedded in the broadcaster's schedule page."""
    viewer = feed_ids.get("30ATelevisionChannel.us@SD")
    if not viewer:
        return {}
    calendar = "aG9qZ2xxZDI0bmRjbTZraGJ2c2VnMHVuYThAZ3JvdXAuY2FsZW5kYXIuZ29vZ2xlLmNvbQ"
    address = ("https://calendar.google.com/calendar/ical/"
               "hojglqd24ndcm6khbvseg0una8%40group.calendar.google.com/public/basic.ics")
    try:
        page = fetch_bounded("https://30a-tv.com/schedule/", 512 * 1024).decode("utf-8")
        if calendar not in page:
            return {}
        text = fetch_bounded(address, 256 * 1024).decode("utf-8-sig")
        text = re.sub(r"\r?\n[ \t]", "", text)
        zone = ZoneInfo("America/Chicago")
        day = now.astimezone(zone).date()
        slots = []
        for block in text.split("BEGIN:VEVENT")[1:]:
            fields = {}
            for line in block.split("END:VEVENT", 1)[0].splitlines():
                key, separator, value = line.partition(":")
                if separator:
                    fields[key] = value
            if (fields.get("STATUS") != "CONFIRMED" or "RECURRENCE-ID" in " ".join(fields)
                    or any(key.startswith("EXDATE") for key in fields)):
                continue
            rule = dict(part.split("=", 1) for part in fields.get("RRULE", "").split(";") if "=" in part)
            if rule.get("FREQ") != "DAILY" or set(rule) - {"FREQ", "UNTIL"}:
                continue
            start = datetime.strptime(fields["DTSTART;TZID=America/Chicago"], "%Y%m%dT%H%M%S")
            stop = datetime.strptime(fields["DTEND;TZID=America/Chicago"], "%Y%m%dT%H%M%S")
            duration = stop - start
            if not timedelta(0) < duration <= timedelta(hours=6):
                continue
            until = datetime.strptime(rule["UNTIL"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) if rule.get("UNTIL") else None
            title = fields.get("SUMMARY", "").replace(r"\,", ",").replace(r"\;", ";").strip()
            if not title:
                continue
            for offset in (-1, 0, 1):
                local = datetime.combine(day + timedelta(days=offset), start.time(), zone)
                if local.date() < start.date() or until is not None and local > until:
                    continue
                end = datetime.combine(local.date() + (stop.date() - start.date()), stop.time(), zone)
                begin_utc, end_utc = local.astimezone(timezone.utc), end.astimezone(timezone.utc)
                if end_utc <= now - timedelta(hours=1) or begin_utc >= now + timedelta(hours=24):
                    continue
                slots.append({"title": title[:180], "start_epoch_ms": int(begin_utc.timestamp()) * 1000,
                              "stop_epoch_ms": int(end_utc.timestamp()) * 1000})
        # Conflicting calendar entries are omitted rather than choosing a guess.
        slots = [row for row in slots if not any(
            other is not row and row["start_epoch_ms"] < other["stop_epoch_ms"]
            and other["start_epoch_ms"] < row["stop_epoch_ms"] for other in slots)]
        return {viewer: sorted(slots, key=lambda row: row["start_epoch_ms"])} if slots else {}
    except (OSError, ValueError, KeyError, UnicodeError):
        return {}


def beverly_hills_schedule(feed_ids, now):
    """The city's official BHTV10 page embeds this exact TitanTV lineup."""
    viewer = feed_ids.get("BHTV10.us@SD")
    if not viewer:
        return {}

    def load(path):
        response = json.loads(fetch_bounded("https://titantvguide.com/data/" + path, 2 * MAX_XML))
        data = response["Json"]
        return json.loads(data) if isinstance(data, str) else data

    try:
        lineups = load("lineups/78332")
        lineup = next(row for row in lineups if row.get("LineupName") == "BHTV"
                      and row.get("Description") == "City of Beverly Hills Government Channel")
        identity = lineup["LineupId"]
        if not re.fullmatch(r"[a-f0-9-]{36}", identity):
            return {}
        channels = load(f"channels/78332/{identity}")["Channels"]
        channel = next(row for row in channels if row.get("CallSign") == "BHTV"
                       and row.get("MajorChannel") == 10 and row.get("MinorChannel") == 0)
        index = channel["ChannelIndex"]
        if type(index) is not int or index <= 0:
            return {}
        local_day = now.astimezone(ZoneInfo("America/Los_Angeles")).date()
        rows = {}
        for offset in (0, 1):
            day = local_day + timedelta(days=offset)
            events = load(f"events/78332/{identity}/{day:%Y%m%d}0000/1440/{index}/1")
            for station in events.get("Channels", []):
                if station.get("ChannelIndex") != index:
                    continue
                for block in station.get("Days", []):
                    for event in block.get("Shows", []):
                        title = next((row["Text"] for row in event.get("Title", []) if row.get("Lang") == "eng"), "")
                        if not title or not event.get("EventId"):
                            continue
                        start, stop = (datetime.fromisoformat(event[key]) for key in ("StartTime", "EndTime"))
                        if (start.tzinfo is None or stop.tzinfo is None or not start < stop
                                or stop <= now or start >= now + timedelta(hours=24)):
                            continue
                        first, last = int(start.timestamp()) * 1000, int(stop.timestamp()) * 1000
                        rows[first] = {"title": title.strip()[:180], "start_epoch_ms": first, "stop_epoch_ms": last}
        return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return {}


def telvue_day_rows(html, day, now):
    """TelVue displays minute-rounded starts alongside precise media durations."""
    marker = re.search(r'id=["\']simple_schedule["\']', html)
    if marker is None:
        return []
    content = html[marker.start():]
    heading = re.search(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(\d{1,2}/\d{1,2}/\d{4})", content)
    if heading is None or datetime.strptime(heading[1], "%m/%d/%Y").date() != day:
        return []
    zone = ZoneInfo("America/New_York")
    rows = []
    for block in re.findall(r"<tr\b[^>]*>(.*?)</tr>", content, re.S):
        cells = [unescape(re.sub(r"<[^>]*>", " ", cell)).strip()
                 for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)]
        if len(cells) < 3:
            continue
        clock = re.fullmatch(r"(\d{1,2}:\d{2} [AP]M)( \(previous day\))?", cells[0])
        duration = re.fullmatch(r"(\d{2}):(\d{2}):(\d{2})", cells[2])
        if not clock or not duration or not cells[1]:
            continue
        start_day = day - timedelta(days=bool(clock[2]))
        start = datetime.combine(start_day, datetime.strptime(clock[1], "%I:%M %p").time(), zone)
        seconds = sum(int(value) * scale for value, scale in zip(duration.groups(), (3600, 60, 1)))
        if not 0 < seconds <= 8 * 3600:
            continue
        end = start + timedelta(seconds=seconds)
        rows.append({"title": re.sub(r"\s+", " ", cells[1])[:180],
                     "start_epoch_ms": int(start.timestamp()) * 1000,
                     "stop_epoch_ms": int(end.timestamp()) * 1000})
    rows.sort(key=lambda row: row["start_epoch_ms"])
    for row, following in zip(rows, rows[1:]):
        overlap = row["stop_epoch_ms"] - following["start_epoch_ms"]
        if 0 < overlap < 60000:
            row["stop_epoch_ms"] = following["start_epoch_ms"]
    return [row for row in rows if row["stop_epoch_ms"] > now.timestamp() * 1000
            and row["start_epoch_ms"] < (now + timedelta(hours=24)).timestamp() * 1000
            and not any(other is not row and row["start_epoch_ms"] < other["stop_epoch_ms"]
                        and other["start_epoch_ms"] < row["stop_epoch_ms"] for other in rows)]


def telvue_station_schedules(feed_ids, now):
    schedules = {}
    day = now.astimezone(ZoneInfo("America/New_York")).date()
    stations = (
        ("https://barre-vt.telvuera.com", 1, "CVTVChannel192.us@SD", "Channel 192",
         "https://barre-vt.telvuera.com/external_schedule/simple_day_schedule?id=1"),
        ("https://barre-vt.telvuera.com", 2, "CVTVChannel194.us@SD", "Channel 194",
         "https://barre-vt.telvuera.com/external_schedule/simple_day_schedule?id=2"),
        # The village's HTTPS schedule link redirects to this public legacy guide.
        ("http://whoh-tv.info", 1, "WHOHTV.us@SD", "WHoH-TV",
         "https://www.hohny.gov/195/Current-TV-Schedule"),
    )
    for host, site, feed, label, current_url in stations:
        viewer = feed_ids.get(feed)
        if not viewer:
            continue
        rows = {}
        for offset in (0, 1):
            target = day + timedelta(days=offset)
            try:
                if offset == 0:
                    html = fetch_bounded(current_url, MAX_XML).decode("utf-8")
                    if label not in html:
                        continue
                else:
                    url = (f"{host}/external_schedule/select_calendar_view_day/{site}"
                           f"?day={target.day}&month={target.month}&year={target.year}")
                    text = fetch_bounded(Request(url, headers={"Accept": "text/javascript", "X-Requested-With": "XMLHttpRequest"}), MAX_XML).decode("utf-8")
                    # Decode response strings as data; never execute the returned JavaScript.
                    html = "\n".join(json.loads(encoded) for encoded in re.findall(r'\.replaceWith\(("(?:\\.|[^"\\])*")\)', text))
                for row in telvue_day_rows(html, target, now):
                    rows[row["start_epoch_ms"]] = row
            except (OSError, ValueError, TypeError):
                continue
        if rows:
            schedules[viewer] = [rows[key] for key in sorted(rows)]
    return schedules


def history_asia_schedule(feed_ids, now):
    viewer = feed_ids.get("HistoryAsia.us@SD")
    if not viewer:
        return {}
    try:
        payload = json.loads(fetch_bounded("https://contenthub-api.eco.astro.com.my/channel/144.json", 2 * MAX_XML))
        channel = payload.get("response", {})
        if str(channel.get("id")) != "144" or channel.get("title") != "History HD":
            return {}
        begin = int((now - timedelta(hours=1)).timestamp() * 1000)
        end = int((now + timedelta(hours=13)).timestamp() * 1000)
        rows = {}
        for day in channel.get("schedule", {}).values():
            if not isinstance(day, list):
                continue
            for item in day:
                if not isinstance(item, dict) or "English" not in item.get("language", []):
                    continue
                title = item.get("title")
                if not isinstance(title, str) or not title.strip():
                    continue
                try:
                    start = datetime.fromisoformat(item["eventStartMyt"])
                    stop = datetime.fromisoformat(item["eventEndMyt"])
                    if start.tzinfo is None or stop.tzinfo is None:
                        continue
                    start_ms, stop_ms = int(start.timestamp() * 1000), int(stop.timestamp() * 1000)
                    if not (0 < stop_ms - start_ms <= 6 * 3600000 and stop_ms > begin and start_ms < end):
                        continue
                    rows[(start_ms, stop_ms)] = {"title": title.strip()[:180], "start_epoch_ms": start_ms, "stop_epoch_ms": stop_ms}
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
        return {viewer: [rows[key] for key in sorted(rows)]} if rows else {}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


PLEX_PUBLIC_GUIDES = {
    "SmurfTV.us@SD": "639b8d803f4612cc150a5721",
    "SkwadPlay.us@SD": "5f170d62b898490041b49374",
    "ACLCornholeTV.us@SD": "63504925a97bd70eaef54f01",
    "CampSpoopy.us@SD": "6164a963766ab4f9f57e81b1",
    "Getfactual.us@UK": "6699937717c9985deeb74e39",
    "SparkTVLightLove.us@SD": "614a11bfa6f839154ee3306d",
    "TheGrioTV.us@SD": "5fe27da18cdd46002d85efed",
    "CookingPanda.us@SD": "5f07e9fdf313eb0041bbecda",
    "KNXVTV611.us@HD": "6577ab54f8a8e7d24bc86ed3",
}


def plex_public_schedule(feed_ids, now):
    """Read exact public English feed schedules without any Studio credentials."""
    begin = int((now - timedelta(hours=1)).timestamp() * 1000)
    end = int((now + timedelta(hours=13)).timestamp() * 1000)
    dates = {now.strftime("%Y-%m-%d"), (now + timedelta(hours=13)).strftime("%Y-%m-%d")}
    tasks = [(feed_ids[feed], grid, day) for feed, grid in PLEX_PUBLIC_GUIDES.items()
             if feed in feed_ids for day in sorted(dates)]

    def load(task):
        viewer, grid, day = task
        request = Request("https://epg.provider.plex.tv/grid?" + urlencode({
            "channelGridKey": grid, "date": day,
        }), headers={"x-plex-provider-version": "7.2", "Accept": "application/json"})
        rows = []
        try:
            payload = json.loads(fetch_bounded(request, 2 * MAX_XML))
            metadata = payload.get("MediaContainer", {}).get("Metadata", [])
            if not isinstance(metadata, list):
                return viewer, rows
            for item in metadata:
                if not isinstance(item, dict):
                    continue
                title = item.get("grandparentTitle") or item.get("title")
                if not isinstance(title, str) or not title.strip():
                    continue
                episode = item.get("title")
                if isinstance(episode, str) and episode != title:
                    title += " \u00b7 " + episode
                media_rows = item.get("Media", [])
                if not isinstance(media_rows, list):
                    continue
                for media in media_rows:
                    if not isinstance(media, dict):
                        continue
                    start, stop = media.get("beginsAt"), media.get("endsAt")
                    if type(start) not in (int, float) or type(stop) not in (int, float):
                        continue
                    start, stop = int(start * 1000), int(stop * 1000)
                    if not (0 < stop - start <= 12 * 3600000 and stop > begin and start < end):
                        continue
                    rows.append({"title": title.strip()[:180], "start_epoch_ms": start, "stop_epoch_ms": stop})
        except (OSError, ValueError, TypeError, AttributeError, OverflowError):
            pass
        return viewer, rows

    schedules = {}
    with ThreadPoolExecutor(max_workers=3) as workers:
        for viewer, rows in workers.map(load, tasks):
            schedules.setdefault(viewer, []).extend(rows)
    for viewer in list(schedules):
        unique = {(row["start_epoch_ms"], row["stop_epoch_ms"], row["title"]): row for row in schedules[viewer]}
        merged = []
        for key in sorted(unique):
            row = unique[key]
            if merged and merged[-1]["title"] == row["title"] and merged[-1]["stop_epoch_ms"] == row["start_epoch_ms"]:
                merged[-1]["stop_epoch_ms"] = row["stop_epoch_ms"]
            else:
                merged.append(row.copy())
        schedules[viewer] = merged
        if not schedules[viewer]:
            del schedules[viewer]
    return schedules


PLUTO_PUBLIC_GUIDES = {'50CentAction.us@SD': '68487fb3f212bedacf5a53e3', '70sCinema.us@SD': '5f4d878d3d19b30007d2e782', '80sRewind.us@SD': '5ca525b650be2571e3943c63', '90sKids.us@SD': '6452c814939a590008567a3b', '90sThrowback.us@SD': '5f4d86f519358a00072b978e', 'Andromeda.us@UK': '5e8db96bccae160007c71eec', 'BarRescue.us@SD': '60a3d889a5b3690008dc7fe8', 'BattlestarGalactica.us@SD': '69d7ebff029c431826bd328e', 'Baywatch.us@US': '62bdae69a47b6c00076af298', 'BellatorMMA.us@SD': '5ebc8688f3697d00072f7cf8', 'Bonanza.us@SD': '68e9913c4a666b9054849832', 'CBSSportsHQ.us@SD': '5e9f2c05172a0f0007db4786', 'Cheers.us@CA': '62bdb7f0db2eb30007376d4d', 'ClassicMovieWesterns.us@SD': '61f33318210549000806a530', 'ClassicMoviesChannel.us@SD': '561c5b0dada51f8004c4d855', 'ClassicTVComedy.us@SD': '5f15e32b297f96000768f928', 'ClassicTVFamilies.us@US': '61325d18f5166c00081b84e0', 'ComedyCentralAnimation.us@SD': '64f8a949f5b5e4000862467c', 'Cops.us@SD': '6400bc50953da40008b94668', 'CSI.us@SD': '5efbd29e4aa26700076c0d06', 'CSIMiami.us@SD': '62f54c11b3af68000702c304', 'CSINY.us@SD': '62f54c6439183b000769fb8f', 'DAZNCombat.uk@SD': '64d626ac9b414d000820e2fc', 'Degrassi.us@US': '62bdaf3470f09a000714a2f6', 'DoraTV.us@CA': '62e951258a26d40007b3034c', 'FamilyTies.us@SD': '5f77939a630f530007dde654', 'Farscape.us@SD': '699c1b4c9c3b075ecd513139', 'FlicksofFury.us@SD': '58e55b14ad8e9c364d55f717', 'ForeverKids.us@SD': '56171fafada51f8004c4b40f', 'Frasier.us@CA': '62f4f90e39183b000769f12b', 'GarfieldandFriends.us@US': '677f927554f43dad4b3258aa', 'GordonRamsaysHellsKitchen.us@SD': '62ea45010d0611000839868c', 'Gunsmoke.us@SD': '60f75771dfc72a00071fd0e0', 'HappyDays.us@SD': '5f7794162a4559000781fc12', 'HogansHeroes.us@SD': '68939e206727ec919bb39061', 'ILoveLucy.us@SD': '634f3011f4fff20007431641', 'iCarly.us@SD': '6450209d939a5900084dba1d', 'InkMaster.us@SD': '60807fd5db701400078219c2', 'IronChef.us@US': '682b385876963fba9abf0f26', 'JAG.us@CA': '66a105f4a79dea0008aa5e0f', 'KidsMovieClub.us@SD': '5db0ad56edc89300090d2ebb', 'LEGOKidsTV.us@SD': '60fb01a24795a6000762fe83', 'MarriedwithChildren.us@UK': '66bb3212fe11e5000883ea6b', 'Matlock.us@SD': '60f754f98185580007eb0754', 'MissionImpossible.us@SD': '5f77977bd924d80007eee60c', 'MLB.us@SD': '5e66968a70f34c0007d050be', 'MTVPlutoTV.us@US': '5ca672f515a62078d2ec0ad2', 'NFLChannel.us@SD': '5ced7d5df64be98e07ed47b6', 'NickJrPlutoTV.us@US': '5ca6748a37b88b269472dad9', 'NickelodeonPlutoTV.us@SD': '5ca673e0d0bd6c2689c94ce3', 'Nicktoons.us@CA': '654ca7f92c1d3300086b608c', 'ParamountMovieChannel.us@SD': '5cb0cae7a461406ffe3f5213', 'PBRRidePass.us@SD': '60d39387706fe50007fda8e8', 'PeppaPig.us@SD': '5d14fb6c84dd37df3b4290c5', 'PerryMason.us@SD': '6197086891ddd4000739941a', 'PFLMMA.us@SD': '64f6180130ab3300083d896b', 'PlutoTVAction.us@US': '561d7d484dc7c8770484914a', 'PlutoTVActionMovies.us@CA': '62ea3c2e4823db00072788ed', 'PlutoTVAdventure.us@US': '69d7ebb726eeec84158e28cb', 'PlutoTVComedyMovies.us@CA': '62ea3d24b8e02600071fa296', 'PlutoTVCultFilms.us@US': '5c665db3e6c01b72c4977bc2', 'PlutoTVGameShows.us@SD': '6036e7c385749f00075dbd3b', 'PlutoTVHistory.us@US': '5a4d35dfa5c02e717a234f86', 'PlutoTVHorror.us@US': '569546031a619b8f07ce6e25', 'PlutoTVMilitary.us@SD': '5bb3fea0f711fd76340eebff', 'PlutoTVRetroActionMovies.us@CA': '69a9ae4d3bd16a4ed04240d7', 'PlutoTVRetroKid.us@CA': '6408b41b83f58900081d91ad', 'PlutoTVSciFi.us@CA': '66166cb1307fa30008f275e7', 'PlutoTVScience.us@US': '563a970aa1a1f7fe7c9daad7', 'PlutoTVSpotlight.us@SD': '5ba3fb9c4b078e0f37ad34e8', 'PlutoTVTheTwilightZone.us@SD': '67352ed93a61d4000881f9fa', 'PlutoTVWesterns.us@US': '5b4e94282d4ec87bdcbb87cd', 'RugbyPassTV.uk@SD': '66f137cb483d460008ece053', 'SitcomLegends.us@SD': '633354b63df9700007f6a1b7', 'SmithsonianChannelSelects.us@SD': '5f21ea08007a49000762d349', 'SouthPark.us@CA': '62bdb1c5e25122000798ac79', 'SpongeBobSquarePants.us@CA': '63f87d057533d80008ab9549', 'StarTrek.us@US': '5efbd39f8c4ce900075d7698', 'StarTrekDeepSpaceNine.us@SD': '65c69bbfd77d450008c7ffee', 'StarTrekTheNextGeneration.us@SD': '695c32e61ca20bb8ca802eb9', 'StarTrekVoyager.us@SD': '634dacf51d90320007fcd5fa', 'TheAddamsFamily.us@SD': '5d81607ab737153ea3c1c80e', 'TheAndyGriffithShow.us@SD': '60f75178e7f8aa0007e9c259', 'TheBeverlyHillbillies.us@CA': '6565fefdc917a50008485cc6', 'TheNanny.us@UK': '6391cef9edb23c0008598cee', 'ThePriceIsRight.us@HD': '643f035d5a0cd50008361534', 'ThePriceIsRightTheBarkerEra.us@SD': '64c220e15dc1660008a79c96', 'TheRifleman.us@SD': '5e825550e758c700077b0aef', 'TheWildWildWest.us@SD': '664e640a0120f40008be4582', 'ThreesCompany.us@SD': '5ef3977e5d773400077de284', 'TotallyTurtles.us@US': '5d0c16d686454ead733d08f8', 'TVLandDrama.us@SD': '5d40bebc5e3d2750a2239d7e', 'TVLandSitcoms.us@SD': '5c2d64ffbdf11b71587184b8', 'WeedsNurseJackie.us@SD': '688a44cf5d73ec0a3f49718b', 'YoMTV.us@SD': '5d14fc31252d35decbc4080b'}

def pluto_public_schedule(feed_ids, now):
    """Read schedules matching the exact public Pluto stream ID."""
    begin, end = now - timedelta(hours=1), now + timedelta(hours=13)
    tasks = [(feed_ids[feed], channel) for feed, channel in PLUTO_PUBLIC_GUIDES.items() if feed in feed_ids]
    def load(task):
        viewer, channel = task
        rows = []
        try:
            query = urlencode({"start": begin.isoformat().replace("+00:00", "Z"), "stop": end.isoformat().replace("+00:00", "Z")})
            payload = json.loads(fetch_bounded("https://api.pluto.tv/v2/channels/" + channel + "?" + query, 2 * MAX_XML))
            if payload.get("_id", channel) != channel:
                return viewer, rows
            for item in payload.get("timelines", []):
                if not isinstance(item, dict):
                    continue
                title = item.get("title")
                if not isinstance(title, str) or not title.strip():
                    continue
                start = datetime.fromisoformat(item["start"].replace("Z", "+00:00"))
                stop = datetime.fromisoformat(item["stop"].replace("Z", "+00:00"))
                if start.tzinfo is None or stop.tzinfo is None:
                    continue
                if not (timedelta(0) < stop - start <= timedelta(hours=12) and stop > begin and start < end):
                    continue
                rows.append({"title": title.strip()[:180], "start_epoch_ms": int(start.timestamp()*1000), "stop_epoch_ms": int(stop.timestamp()*1000)})
        except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
            pass
        return viewer, sorted(rows, key=lambda row: row["start_epoch_ms"])
    with ThreadPoolExecutor(max_workers=4) as workers:
        return {viewer: rows for viewer, rows in workers.map(load, tasks) if rows}


WHIPLASH_GUIDES = {"Whiplash.us@HD": "whiplash", "WhiplashII.us@SD": "whiplashii",
                   "WindowTV.us@SD": "windowtv", "Atlas.us@SD": "atlas"}


def whiplash_schedule(feed_ids, now):
    """Official current-program data, without invented future or off-air slots."""
    matches = [(key, feed_ids[feed]) for feed, key in WHIPLASH_GUIDES.items() if feed in feed_ids]
    if not matches:
        return {}
    try:
        request = Request("https://whiplash.cc/api/schedule.php", headers={
            "User-Agent": "Mozilla/5.0", "Referer": "https://whiplash.cc/watch/", "Accept": "application/json"})
        payload = json.loads(fetch_bounded(request, MAX_XML))
        if not isinstance(payload, dict):
            return {}
    except (OSError, ValueError, TypeError):
        return {}
    result = {}
    for key, viewer in matches:
        item = payload.get(key)
        if not isinstance(item, dict):
            continue
        try:
            title = item.get("title")
            if not isinstance(title, str) or not title.strip() or "off-air" in title.lower():
                continue
            start = datetime.fromisoformat(item["start"].replace("Z", "+00:00"))
            stop = datetime.fromisoformat(item["stop"].replace("Z", "+00:00"))
            if start.tzinfo is None or stop.tzinfo is None:
                continue
            if not (start <= now < stop and timedelta(0) < stop-start <= timedelta(hours=12)):
                continue
            subtitle = item.get("sub_title")
            if isinstance(subtitle, str) and subtitle.strip():
                title += " / " + subtitle.strip()
            result[viewer] = [{"title": title.strip()[:180], "start_epoch_ms": int(start.timestamp()*1000),
                               "stop_epoch_ms": int(stop.timestamp()*1000)}]
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            continue
    return result


def frequency_public_schedule(feed_ids, now):
    """Read the public schedules for exact Frequency playout IDs."""
    sources = {
        "RetroCrush.us@SD": (899, "RetroCrush"),
        "AsianCrush.us@SD": (900, "AsianCrush"),
        "MidnightPulp.us@SD": (897, "Midnight Pulp"),
        "AFV.us@SD": (1208, "America's Funniest Home Videos"),
        "OnPatrolLive.us@HD": (1287, "On Patrol: Live"),
        "ReelzFamousInfamous.us@HD": (190, "Reelz Famous & Infamous"),
        "TrueHistory.us@SD": (188, "True History"),
    }

    def load(feed):
        channel_id, name = sources[feed]
        try:
            address = f"https://static.frequency.com/studio/epg/{channel_id}.json"
            data = json.loads(fetch_bounded(address, 4 * MAX_XML))
            channel = data["channel"]
            if channel["id"] != channel_id or channel["name"].casefold() != name.casefold():
                return feed, []
            rows = {}
            for item in data["schedule"]:
                try:
                    start = datetime.fromisoformat(item["start"])
                    stop = datetime.fromisoformat(item["end"])
                    title = item["title"].strip()
                    if not start.tzinfo or not stop.tzinfo or not title or not timedelta(0) < stop - start <= timedelta(hours=12):
                        continue
                    if stop <= now or start >= now + timedelta(hours=24):
                        continue
                    key = int(start.timestamp()) * 1000
                    rows[key] = {"title": title[:180], "start_epoch_ms": key, "stop_epoch_ms": int(stop.timestamp()) * 1000}
                except (AttributeError, KeyError, TypeError, ValueError):
                    continue
            return feed, [rows[key] for key in sorted(rows)]
        except (OSError, KeyError, TypeError, ValueError, AttributeError):
            return feed, []

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {feed_ids[feed]: rows for feed, rows in pool.map(load, sources.keys() & feed_ids.keys()) if rows}


def refresh_schedule(feed_ids, now, include_regional=False):
    schedules = {}
    try:
        schedules = atlas_schedule(feed_ids, now)
    except (OSError, EOFError, ValueError, ElementTree.ParseError):
        pass
    try:
        with urlopen(SOURCE, timeout=5) as response:
            if response.geturl() != SOURCE:
                raise ValueError("Unexpected XMLTV source")
            data = response.read(MAX_XML + 1)
        if len(data) > MAX_XML:
            raise ValueError("XMLTV document too large")
        al_jazeera = xmltv_programs(data, now)
        if al_jazeera and VIEWER_ID in feed_ids.values():
            schedules[VIEWER_ID] = al_jazeera
    except (OSError, ValueError, ElementTree.ParseError):
        pass
    if include_regional:
        schedules.update(telvue_station_schedules(feed_ids, now))
        schedules.update(beverly_hills_schedule(feed_ids, now))
        schedules.update(thirty_a_schedule(feed_ids, now))
        schedules.update(toon_time_schedule(feed_ids, now))
        for station in (
            ("Movies.us@KPVMLD", "1992041053", "kpvm-movies", "KPVM Movies!", "America/Los_Angeles"),
            ("OANPlus.us@KPVMLD", "11708189620", "kpvm-one-america-plus", "KPVM One America Plus", "America/Los_Angeles"),
            ("DistrictofColumbiaNetwork.us@SD", "69028304", "district-of-columbia-network", "District of Columbia Network", "America/New_York"),
            ("SFGovTV.us@SD", "69043475", "sfgov-tv", "SFGOV TV", "America/Los_Angeles"),
            ("CaliforniaMusicChannel.us@SD", "1700934177", "califnoria-music-channel", "Califnoria Music Channel", "America/Los_Angeles"),
        ):
            schedules.update(station_ott_schedule(feed_ids, now, *station))
        schedules.update(rally_tv_schedule(feed_ids, now))
        schedules.update(awe_international_schedule(feed_ids, now))
        schedules.update(fox_radio_schedule(feed_ids, now))
        schedules.update(ace_country_schedule(feed_ids, now))
        schedules.update(pbc_tv_schedule(feed_ids, now))
        schedules.update(lextv_schedule(feed_ids, now))
        schedules.update(sandiego_schedule(feed_ids, now))
        schedules.update(talksport_schedule(feed_ids, now))
        schedules.update(cp24_schedule(feed_ids, now))
        schedules.update(passport_schedule(feed_ids, now, "ESTV.us@SD", "estv-hd/18805", "ES.TV", "America/New_York"))
        schedules.update(passport_schedule(feed_ids, now, "WFTSTV321.us@HD", "abc-wfts-tampa-bay-fl-hd/5719", "WFTS-HD", "America/New_York"))
        schedules.update(passport_schedule(feed_ids, now, "Newsmax2.us@SD", "newsmax2/37081", "NMTV2", "America/New_York"))
        schedules.update(passport_schedule(feed_ids, now, "IONTV.us@East", "ion-eastern-feed/1274", "ION", "America/New_York"))
        schedules.update(passport_schedule(feed_ids, now, "OnTV4U.us@SD", "ontv4u/13142", "ONTV4U", "America/New_York"))
        schedules.update(passport_schedule(feed_ids, now, "RealAmericasVoice.us@KPVMLD",
            "americas-voice-kpvmdl3-las-vegas-nc/18514", "KPVM-LD3", "America/Los_Angeles"))
        schedules.update(passport_schedule(feed_ids, now, "iHolyfieldTV.us@WHPSCD",
            "iholyfield-tv/36049", "iHoly", "America/Detroit"))
        schedules.update(stingray_canada_schedule(feed_ids, now))
        schedules.update(bbc_south_asia_schedule(feed_ids, now))
        schedules.update(trt_world_schedule(feed_ids, now))
        schedules.update(cna_schedule(feed_ids, now))
        schedules.update(ion_plus_schedule(feed_ids, now))
        schedules.update(phillycam_schedule(feed_ids, now))
        schedules.update(cablecast_schedule(feed_ids, now))
        schedules.update(network_schedule(feed_ids, now))
        schedules.update(tvokids_schedule(feed_ids, now))
        schedules.update(citynews_schedule(feed_ids, now))
        schedules.update(nactv_schedule(feed_ids, now))
        schedules.update(ntv_schedule(feed_ids, now))
        schedules.update(atxn_schedule(feed_ids, now))
        schedules.update(catholic_tv_schedule(feed_ids, now))
        schedules.update(amazing_facts_schedule(feed_ids, now))
        schedules.update(world_harvest_schedule(feed_ids, now))
        schedules.update(akc_breeds_schedule(feed_ids, now))
        schedules.update(cricket_gold_schedule(feed_ids, now))
        schedules.update(stingray_samsung_schedule(feed_ids, now))
        schedules.update(brevard_schedule(feed_ids, now))
        schedules.update(charlotte_schedule(feed_ids, now))
        schedules.update(lakewood_schedule(feed_ids, now))
        schedules.update(belmont_schedule(feed_ids, now))
        schedules.update(pbs_kids_regional_schedule(feed_ids, now))
        schedules.update(history_asia_schedule(feed_ids, now))
        schedules.update(elevation_stirr_schedule(feed_ids, now))
        schedules.update(mad_river_schedule(feed_ids, now))
        schedules.update(glc_schedule(feed_ids, now))
        schedules.update(floracing_schedule(feed_ids, now))
        schedules.update(it_is_written_schedule(feed_ids, now))
        schedules.update(lexmedia_schedule(feed_ids, now))
        schedules.update(olelo_schedule(feed_ids, now))
        schedules.update(vsin_schedule(feed_ids, now))
        schedules.update(smart_lifestyle_schedule(feed_ids, now))
        schedules.update(zee_english_news_schedule(feed_ids, now))
        schedules.update(llbn_word_schedule(feed_ids, now))
        schedules.update(accessvision_schedule(feed_ids, now))
        schedules.update(outdoor_america_schedule(feed_ids, now))
        schedules.update(bek_schedule(feed_ids, now))
        schedules.update(mpt_create_schedule(feed_ids, now))
        schedules.update(kpvm_prime_schedule(feed_ids, now))
        schedules.update(ewtn_africa_asia_schedule(feed_ids, now))
        schedules.update(shalom_world_schedule(feed_ids, now))
        schedules.update(rakuten_schedule(feed_ids, now))
        schedules.update(english_club_schedule(feed_ids, now))
        schedules.update(arirang_schedule(feed_ids, now))
        schedules.update(epgpw_us_schedule(feed_ids, now))
        for station in TELVUE_GUIDES:
            schedules.update(telvue_schedule(feed_ids, now, *station))
        schedules.update(additional_schedules({key: viewer for key, viewer in feed_ids.items()
                                               if not any(row.get("stop_epoch_ms", 0) > now.timestamp() * 1000
                                                          for row in schedules.get(viewer, []))}, now))
        schedules.update(xumo_schedule({key: viewer for key, viewer in feed_ids.items()
                                        if not any(row.get("stop_epoch_ms", 0) > now.timestamp() * 1000
                                                          for row in schedules.get(viewer, []))}, now))
        schedules.update(frequency_public_schedule(feed_ids, now))
        schedules.update(plex_public_schedule({key: viewer for key, viewer in feed_ids.items()
                                               if not any(row.get("stop_epoch_ms", 0) > now.timestamp() * 1000
                                                          for row in schedules.get(viewer, []))}, now))
    if include_regional:
        schedules.update(whiplash_schedule({key: viewer for key, viewer in feed_ids.items()
            if not any(row.get("stop_epoch_ms", 0) > now.timestamp()*1000 for row in schedules.get(viewer, []))}, now))
        schedules.update(pluto_public_schedule({key: viewer for key, viewer in feed_ids.items()
                                               if not any(row.get("stop_epoch_ms", 0) > now.timestamp() * 1000
                                                          for row in schedules.get(viewer, []))}, now))
    return schedules

