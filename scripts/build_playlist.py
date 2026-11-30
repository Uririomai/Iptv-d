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
assert len(channels) >= 20
assert [c["position"] for c in channels] == list(range(1, len(channels) + 1))
assert len({c["id"] for c in channels}) == len(channels)
mode = cfg.get("playlist_format", "extended")
lines = ['#EXTM3U url-tvg="' + cfg["epg"]["url"] + '"' if mode == "extended_xmltv" else "#EXTM3U"]
for c in channels:
    primary = [s for s in c["sources"] if s["role"] == "primary"]
    assert len(primary) <= 1
    if not primary:
        continue
    line = '#EXTINF:-1'
    if mode == "extended_xmltv":
        if c.get("epg_mapping"):
            line += ' tvg-id="' + c["epg_mapping"]["id"] + '"'
        if c["logo"]:
            line += ' tvg-logo="' + c["logo"] + '"'
    elif mode == "extended":
        line += ' tvg-id="' + c["id"] + '"'
        if c["logo"]:
            line += ' tvg-logo="' + c["logo"] + '"'
    if mode != "minimal" and c.get("group"):
        line += ' group-title="' + c["group"] + '"'
    lines.extend([line + "," + c["name"], primary[0]["url"]])
output = "\n".join(lines) + "\n"
path = root / cfg["playlist"]
if args.write:
    path.write_text(output, encoding="utf-8")
else:
    if path.read_text(encoding="utf-8") != output:
        raise SystemExit("Playlist/config mismatch; review before --write")
    print("Playlist matches configuration.")
