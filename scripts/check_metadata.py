#!/usr/bin/env python3
"""Read-only logo checks and optional weekly XMLTV mapping audit."""
import argparse
import collections
import concurrent.futures
import datetime
import gzip
import io
import json
import pathlib
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))
REPORT = ROOT / "reports" / "metadata.json"

def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "Personal-IPTV-monitor/0.3 (GitHub; personal playlist)"})
    with urllib.request.urlopen(req, timeout=20) as res:
        data = res.read(limit + 1)
        if len(data) > limit:
            raise ValueError("response too large")
        return data, res.headers.get_content_type()

def logo(c):
    row = {"position": c["position"], "name": c["name"]}
    if not c.get("logo"):
        return dict(row, status="missing")
    try:
        data, mime = fetch(c["logo"], 3_000_000)
        valid = data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff") or data[:6] in (b"GIF87a", b"GIF89a") or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
        return dict(row, status="image_downloaded" if valid else "unexpected_image", mime=mime, bytes=len(data))
    except Exception as e:
        return dict(row, status="error", error=str(e)[:200])

def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())

def epg():
    data, mime = fetch(CONFIG["epg"]["url"], 12_000_000)
    if data.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
            data = gz.read(100_000_001)
    if len(data) > 100_000_000:
        raise ValueError("XML too large")
    root = ET.fromstring(data)
    if root.tag != "tv":
        raise ValueError("not XMLTV")
    programmes = collections.Counter()
    first_start = {}
    last_stop = {}
    for p in root.findall("programme"):
        key = p.get("channel")
        programmes[key] += 1
        start = p.get("start", "")
        stop = p.get("stop", "")
        if start:
            first_start[key] = min(first_start.get(key, start), start)
        if stop:
            last_stop[key] = max(last_stop.get(key, stop), stop)
    rows = []
    for c in CONFIG["channels"]:
        aliases = {norm(a) for a in c.get("epg_aliases", [])}
        found = []
        for entry in root.findall("channel"):
            names = [e.text or "" for e in entry.findall("display-name")]
            if entry.get("id") == c["id"] or any(norm(n) in aliases for n in names):
                key = entry.get("id")
                found.append({"id": key, "names": names, "programmes": programmes[key],
                              "first_start": first_start.get(key), "last_stop": last_stop.get(key)})
        rows.append({"position": c["position"], "name": c["name"], "candidates": found,
                     "exact_id_match": any(x["id"] == c["id"] for x in found)})
    return {"status": "parsed", "channels": rows, "mime": mime}

def regional_epg():
    c = next(c for c in CONFIG["channels"] if c["position"] == 9)
    try:
        data, mime = fetch(c["epg_alternative"]["url"], 2_000_000)
        if data.startswith(b"\x1f\x8b"):
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
                data = gz.read(10_000_001)
        if len(data) > 10_000_000:
            raise ValueError("regional XML too large")
        root = ET.fromstring(data)
        if root.tag != "tv":
            raise ValueError("not XMLTV")
        channels = [{"id": ch.get("id"), "names": [n.text for n in ch.findall("display-name")],
                     "programmes": sum(p.get("channel") == ch.get("id") for p in root.findall("programme"))}
                    for ch in root.findall("channel")]
        return {"status": "parsed", "channels": channels, "mime": mime}
    except Exception as e:
        return {"status": "error", "error": str(e)[:200]}

def alternate_epg():
    data, mime = fetch(CONFIG["epg"]["alternate"]["url"], 24_000_000)
    if data.startswith(b"\x1f\x8b"):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
            data = gz.read(150_000_001)
    if len(data) > 150_000_000:
        raise ValueError("XML too large")
    root = ET.fromstring(data)
    if root.tag != "tv":
        raise ValueError("not XMLTV")
    ids = {x.get("id"): [n.text for n in x.findall("display-name")] for x in root.findall("channel")}
    counts = collections.Counter()
    last_stop = {}
    for p in root.findall("programme"):
        key = p.get("channel")
        counts[key] += 1
        stop = p.get("stop", "")
        if stop:
            last_stop[key] = max(last_stop.get(key, stop), stop)
    return {"status": "parsed", "mime": mime, "channels": [
        {"name": c["name"], "id": c["epg_alternate_mapping"]["id"],
         "display_names": ids.get(c["epg_alternate_mapping"]["id"], []),
         "programmes": counts[c["epg_alternate_mapping"]["id"]],
         "last_stop": last_stop.get(c["epg_alternate_mapping"]["id"])}
        for c in CONFIG["channels"] if c.get("epg_alternate_mapping")
    ]}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epg", action="store_true")
    args = parser.parse_args()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        logos = list(pool.map(logo, CONFIG["channels"]))
    result = {"checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "logos": logos}
    if args.epg:
        try:
            result["epg"] = epg()
        except Exception as e:
            result["epg"] = {"status": "error", "error": str(e)[:200]}
    else:
        result["epg"] = {"status": "skipped_weekly_limit"}
    if args.epg:
        result["regional_epg"] = regional_epg()
    if args.epg and CONFIG["epg"].get("alternate"):
        try:
            result["alternate_epg"] = alternate_epg()
        except Exception as e:
            result["alternate_epg"] = {"status": "error", "error": str(e)[:200]}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
