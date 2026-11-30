#!/usr/bin/env python3
"""Render approved primary sources in configured order; never use candidates."""
import argparse
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--write", action="store_true", help="Explicitly replace playlist")
args = parser.parse_args()
cfg = json.loads((root / "channels.json").read_text(encoding="utf-8"))
channels = cfg["channels"]
assert [c["position"] for c in channels] == list(range(1, 21))
assert len({c["id"] for c in channels}) == 20
lines = ["#EXTM3U"]
for c in channels:
    primary = [s for s in c["sources"] if s["role"] == "primary"]
    assert len(primary) <= 1
    if not primary:
        continue
    line = '#EXTINF:-1'
    if cfg.get("playlist_format", "extended") == "extended":
        line += ' tvg-id="' + c["id"] + '"'
        if c["logo"]:
            line += ' tvg-logo="' + c["logo"] + '"'
    lines.extend([line + "," + c["name"], primary[0]["url"]])
output = "\n".join(lines) + "\n"
path = root / cfg["playlist"]
if args.write:
    path.write_text(output, encoding="utf-8")
else:
    if path.read_text(encoding="utf-8") != output:
        raise SystemExit("Playlist/config mismatch; review before --write")
    print("Playlist matches configuration.")
