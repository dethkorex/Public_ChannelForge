"""Refresh official current-program feeds without re-fetching the full catalog."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from providers.iptv_guide import whiplash_schedule

MAX_GUIDE_BYTES = 786432


def refresh(mapping_path, guide_path, regional_path):
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    guide = json.loads(guide_path.read_text(encoding="utf-8"))
    regional = json.loads(regional_path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    fresh = whiplash_schedule(mapping, now)
    if not fresh or all(guide.get("schedules", {}).get(key) == rows and regional.get(key) == rows
                        for key, rows in fresh.items()):
        return 0
    allowed = set(mapping.values())
    schedules = guide.setdefault("schedules", {})
    count = 0
    for key, rows in fresh.items():
        if key not in allowed or not rows:
            continue
        schedules[key] = rows
        regional[key] = rows
        count += 1
    if not count:
        return 0
    guide["generated_at"] = int(now.timestamp())
    pack = lambda data: json.dumps(data, ensure_ascii=True, separators=(",", ":")) + "\n"
    payload = pack(guide)
    if len(payload.encode()) > MAX_GUIDE_BYTES:
        raise ValueError("Guide exceeds player download budget")
    for path, text in ((guide_path, payload), (regional_path, pack(regional))):
        temporary = path.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("guide", type=Path)
    parser.add_argument("regional", type=Path)
    args = parser.parse_args()
    print(f"{refresh(args.mapping, args.guide, args.regional)} current-program feeds refreshed")
