"""Build the shared player guide from published XMLTV feeds."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from providers.iptv_guide import feed_mapping, refresh_schedule


MAX_GUIDE_BYTES = 786432


def retain_available_listings(output, by_channel, viewer_ids, now_ms, end_ms, remaining_bytes):
    """Keep still-airing and upcoming listings for channels absent from the refresh."""
    if not output.is_file() or output.stat().st_size > MAX_GUIDE_BYTES:
        return
    try:
        previous = json.loads(output.read_text(encoding="utf-8")).get("schedules", {})
    except (OSError, ValueError, AttributeError):
        return
    if not isinstance(previous, dict):
        return
    for key, rows in previous.items():
        if key in by_channel or key not in viewer_ids or not isinstance(rows, list):
            continue
        available = [
            row for row in rows
            if isinstance(row, dict) and isinstance(row.get("title"), str)
            and type(row.get("start_epoch_ms")) is int and type(row.get("stop_epoch_ms")) is int
            and row["start_epoch_ms"] < min(row["stop_epoch_ms"], end_ms)
            and row["stop_epoch_ms"] > now_ms
        ]
        if not available:
            continue
        entry_bytes = len(json.dumps({key: available}, ensure_ascii=True, separators=(",", ":"))) - 1
        if entry_bytes <= remaining_bytes:
            by_channel[key] = available
            remaining_bytes -= entry_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path, help="IPTV catalog directory or JSON feed-to-viewer ID mapping")
    parser.add_argument("output", type=Path)
    parser.add_argument("--regional-cache", type=Path)
    args = parser.parse_args()
    feed_ids = feed_mapping(args.catalog) if args.catalog.is_dir() else json.loads(args.catalog.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    schedules = refresh_schedule(feed_ids, now, include_regional=True)
    if args.regional_cache and args.regional_cache.is_file():
        regional = json.loads(args.regional_cache.read_text(encoding="utf-8"))
        for key, rows in regional.items():
            schedules.setdefault(key, rows)
    if len(schedules) < 2:
        raise SystemExit("The multi-channel XMLTV source is unavailable. Retaining the previous guide.")
    begin = int((now - timedelta(hours=1)).timestamp()) * 1000
    end = int((now + timedelta(hours=12)).timestamp()) * 1000
    by_channel = {
        key: [{"title": row["title"], "start_epoch_ms": row["start_epoch_ms"], "stop_epoch_ms": row["stop_epoch_ms"]}
              for row in rows if row["stop_epoch_ms"] > begin and row["start_epoch_ms"] < end]
        for key, rows in schedules.items() if key in feed_ids.values()
    }
    by_channel = {key: rows for key, rows in by_channel.items() if rows}
    guide = {"generated_at": int(now.timestamp()), "schedules": by_channel}
    payload = json.dumps(guide, ensure_ascii=True, separators=(",", ":")) + "\n"
    if len(payload) > MAX_GUIDE_BYTES:
        raise SystemExit("The compact guide exceeds the player download budget.")
    retain_available_listings(
        args.output, by_channel, set(feed_ids.values()), int(now.timestamp() * 1000), end,
        MAX_GUIDE_BYTES - len(payload),
    )
    payload = json.dumps(guide, ensure_ascii=True, separators=(",", ":")) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    stage = args.output.with_suffix(".tmp")
    stage.write_text(payload, encoding="utf-8")
    stage.replace(args.output)
    print(f"{len(by_channel)} matched channels, {len(payload)} bytes")


if __name__ == "__main__":
    main()
