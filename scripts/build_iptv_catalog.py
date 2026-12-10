"""Snapshot playlist metadata for the TV clients. This never requests a stream."""

import argparse
import hashlib
import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

PLAYLIST = "https://iptv-org.github.io/iptv/index.m3u"
ENGLISH_PLAYLIST = "https://iptv-org.github.io/iptv/languages/eng.m3u"
PAGE_SIZE = 80
MAX_PLAYLIST_BYTES = 8 * 1024 * 1024
VERIFIED_STREAMS = Path(__file__).resolve().parents[1] / "providers" / "iptv-org-verified.json"
CATALOG_POLICY = Path(__file__).resolve().parents[1] / "providers" / "iptv-catalog-policy.json"
# Publisher descriptions identify non-English programming despite the upstream English tag.
ENGLISH_METADATA_EXCLUSIONS = {
    "CineRomantico.us", "IciRadioCanadaTele.ca", "PanjabTV.uk", "StingrayRomanceLatino.ca",
    "StingrayTodaysKPop.ca", "StingrayTodaysLatinPop.ca", "UniMas.us", "VevoLatino.us",
    "YuGiOhenespanol.us",
}
PUBLIC_HOST = re.compile(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z][a-z0-9-]*", re.I)
ATTRIBUTE = re.compile(r'([\w-]+)="([^"]*)"')


def stream_format(address, options):
    try:
        parsed = urlsplit(address)
        host = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        return ""
    if parsed.scheme != "https" or parsed.username is not None or port not in (443, None) or options:
        return ""
    try:
        ipaddress.ip_address(host)
        return ""
    except ValueError:
        pass
    if not PUBLIC_HOST.fullmatch(host) or host.endswith((".local", ".internal", ".localhost", ".home.arpa")):
        return ""
    path = parsed.path.lower()
    if ".m3u8" in path:
        return "hls"
    if path.endswith(".mp4"):
        return "mp4"
    return ""


def parse_playlist(payload):
    lines = payload.decode("utf-8-sig").splitlines()
    if not lines or not lines[0].startswith("#EXTM3U"):
        raise ValueError("Expected an IPTV M3U playlist.")
    entries = []
    pending = None
    options = False
    seen = set()
    for line in lines[1:]:
        line = line.strip()
        if line.startswith("#EXTINF:"):
            # Commas in a quoted M3U attribute belong to the attribute.
            prefix = re.match(r'^#EXTINF:(?:[^",]|"[^"]*")*,(.*)$', line)
            pending = (prefix[1].strip()[:160], dict(ATTRIBUTE.findall(line[:prefix.start(1)]))) if prefix else None
            options = False
        elif line.startswith(("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP")):
            options = True
        elif line and not line.startswith("#") and pending:
            name, attributes = pending
            pending = None
            if not name:
                name = attributes.get("tvg-id", "").strip() or "Unnamed channel"
            identity, _, feed = attributes.get("tvg-id", "").partition("@")
            identity = identity[:120]
            if (identity, line) in seen:
                continue
            seen.add((identity, line))
            key = "iptv-" + hashlib.sha256(f"{identity}\n{line}".encode()).hexdigest()[:20]
            kind = stream_format(line, options)
            entries.append({"id": key, "station": identity, "feed": feed[:120], "name": name,
                            "url": line if kind else "", "format": kind})
    return sorted(entries, key=lambda row: (row["name"].casefold(), row["id"]))


def read_playlist(address):
    request = Request(address, headers={"User-Agent": "ChannelForge-catalog/1"})
    with urlopen(request, timeout=15) as response:
        if response.geturl() != address:
            raise ValueError("The playlist changed hosts.")
        payload = response.read(MAX_PLAYLIST_BYTES + 1)
    if len(payload) > MAX_PLAYLIST_BYTES:
        raise ValueError("The IPTV playlist exceeds the catalog size limit.")
    return parse_playlist(payload)


def eligible_stations(policy):
    """Require the exact English feed and exclude adult/religious programming."""
    metadata = {}
    for name in ("channels", "feeds"):
        with urlopen(f"https://iptv-org.github.io/api/{name}.json", timeout=15) as response:
            payload = response.read(18 * 1024 * 1024 + 1)
        if len(payload) > 18 * 1024 * 1024:
            raise ValueError("Channel metadata exceeds the catalog size limit.")
        metadata[name] = json.loads(payload)
    blocked_categories = set(policy["excluded_categories"])
    blocked = set(policy["excluded_stations"]) | ENGLISH_METADATA_EXCLUSIONS
    allowed = {row["id"] for row in metadata["channels"] if row["id"] not in blocked
               and row.get("is_nsfw") is False
               and row.get("country") in policy["allowed_countries"]
               and not blocked_categories.intersection(row.get("categories", []))}
    return {(row["channel"], row["id"]) for row in metadata["feeds"]
            if row["channel"] in allowed and row.get("languages") == policy["require_feed_languages"]}


def build(output, *, discovery=False):
    discovered = read_playlist(PLAYLIST if discovery else ENGLISH_PLAYLIST)
    if discovery:
        entries = discovered
    else:
        policy = json.loads(CATALOG_POLICY.read_text(encoding="utf-8"))
        eligible = eligible_stations(policy)
        approved = set(json.loads(VERIFIED_STREAMS.read_text(encoding="utf-8"))["stream_ids"])
        entries = [{**row, "name": re.sub(r"\s+\(\d+p\)$", "", row["name"])}
                   for row in discovered if row["id"] in approved and row["url"]
                   and (row["station"], row["feed"]) in eligible
                   and row["station"] not in ENGLISH_METADATA_EXCLUSIONS]
    if not entries:
        raise ValueError("The IPTV playlist is empty.")
    output.mkdir(parents=True, exist_ok=True)
    pages = []
    for offset in range(0, len(entries), PAGE_SIZE):
        rows = entries[offset:offset + PAGE_SIZE]
        pages.append(f"{rows[0]['name']} – {rows[-1]['name']}")
        path = output / f"{len(pages)}.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        temporary.replace(path)
    index = {"total": len(entries), "discovered": len(discovered), "playable": sum(bool(row["url"]) for row in entries),
             "source": "https://github.com/iptv-org/iptv", "pages": pages}
    temporary = output / "index.tmp"
    temporary.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(output / "index.json")
    if not discovery and output.resolve() == (Path(__file__).resolve().parents[1] / "assets" / "iptv-org").resolve():
        live = Path(__file__).resolve().parents[1] / "directory" / "tv-catalog.json"
        live.parent.mkdir(parents=True, exist_ok=True)
        replacement = live.with_suffix(".tmp")
        replacement.write_text(json.dumps({"revision": int(__import__("time").time()), "channels": entries},
                                         ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        replacement.replace(live)

    print(f"{len(entries)} entries across {len(pages)} pages, {index['playable']} compatible HTTPS URLs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--discovery", action="store_true", help="Write untested entries to a separate QA catalog.")
    args = parser.parse_args()
    bundled = Path(__file__).resolve().parents[1] / "assets" / "iptv-org"
    output = args.output or (Path("build/iptv-discovery") if args.discovery else bundled)
    if args.discovery and output.resolve().is_relative_to(bundled):
        parser.error("The discovery catalog must stay outside bundled assets.")
    build(output, discovery=args.discovery)
