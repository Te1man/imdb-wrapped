#!/usr/bin/env python3
"""Build data/count.json — tiny snapshot for external change watchers."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_DATA = ROOT / "src" / "data"
PUBLIC_DATA = ROOT / "public" / "data"


def build_count_payload(stats: dict) -> dict:
    rated_ids = stats.get("ratedIds") or []
    profile = stats.get("profile") if isinstance(stats.get("profile"), dict) else {}
    payload: dict = {
        "ratedCount": len(rated_ids),
        "totalRatings": profile.get("totalRatings"),
        "generatedAt": stats.get("generatedAt"),
    }
    last = ((stats.get("allTime") or {}).get("all") or {}).get("last")
    if isinstance(last, dict) and last.get("ratedOn"):
        payload["lastRatedOn"] = last["ratedOn"]
    return payload


def write_count_from_stats(stats: dict) -> list[Path]:
    text = json.dumps(build_count_payload(stats), ensure_ascii=False, separators=(",", ":"))
    SRC_DATA.mkdir(parents=True, exist_ok=True)
    PUBLIC_DATA.mkdir(parents=True, exist_ok=True)
    paths = []
    for dest in (SRC_DATA / "count.json", PUBLIC_DATA / "count.json"):
        dest.write_text(text)
        paths.append(dest)
    return paths


def sync_from_disk() -> int:
    stats_path = SRC_DATA / "stats.json"
    if not stats_path.exists():
        raise SystemExit(f"Missing {stats_path}")
    stats = json.loads(stats_path.read_text())
    paths = write_count_from_stats(stats)
    count = json.loads(paths[0].read_text())
    rated_ids = stats.get("ratedIds") or []
    if count["ratedCount"] != len(rated_ids):
        raise SystemExit(
            f"ratedCount mismatch: count={count['ratedCount']} ratedIds={len(rated_ids)}"
        )
    print(f"Wrote {paths[0].relative_to(ROOT)} ratedCount={count['ratedCount']}", flush=True)
    return 0


def main() -> int:
    return sync_from_disk()


if __name__ == "__main__":
    raise SystemExit(main())