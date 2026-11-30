#!/usr/bin/env python3
"""Read-only IPTV diagnostic. Never changes the published playlist."""
import concurrent.futures
import datetime
import json
import pathlib
import subprocess
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = ROOT / "channels.json"
REPORT = ROOT / "reports" / "latest.json"

def inspect_source(source):
    url = source["url"]
    result = {"url": url, "role": source["role"], "manifest": "unknown", "status": "unverified"}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Personal-IPTV-monitor/0.2"})
        with urllib.request.urlopen(req, timeout=12) as response:
            result["http_status"] = response.status
            data = response.read(2_000_001)
        if len(data) > 2_000_000:
            result["status"] = "manifest_too_large"
            return result
        data = data.lstrip(b"\xef\xbb\xbf \r\n\t")
        if data.startswith(b"#EXTM3U") and b"#EXT-X-" in data:
            result["manifest"] = "HLS"
        else:
            try:
                if ET.fromstring(data).tag.split("}")[-1] == "MPD":
                    result["manifest"] = "DASH"
            except ET.ParseError:
                pass
        if result["manifest"] == "unknown":
            result["status"] = "unexpected_manifest"
            return result
    except urllib.error.HTTPError as error:
        result.update(status="manifest_http_error", http_status=error.code)
        return result
    except (OSError, ValueError) as error:
        result.update(status="manifest_network_error", error_type=type(error).__name__)
        return result
    # Reading decoded frames proves more than an HTTP response or stream metadata.
    # Restrict protocols to those needed for ordinary HTTP(S) streams.
    cmd = ["ffprobe", "-v", "error", "-rw_timeout", "12000000",
           "-protocol_whitelist", "http,https,tcp,tls,crypto",
           "-read_intervals", "%+4", "-show_frames", "-show_streams",
           "-show_entries", "stream=codec_type,codec_name,width,height:frame=media_type",
           "-of", "json", url]
    try:
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if run.returncode != 0:
            result["status"] = "probe_failed"
            return result
        probe = json.loads(run.stdout)
        streams = probe.get("streams", [])
        frames = probe.get("frames", [])
        video = sum(x.get("media_type") == "video" for x in frames)
        audio = sum(x.get("media_type") == "audio" for x in frames)
        result.update(streams=streams, decoded_video_frames=video, decoded_audio_frames=audio,
                      status="sample_decoded" if video and audio else
                      "video_only_sample" if video else "no_video_frames")
    except subprocess.TimeoutExpired:
        result["status"] = "probe_timeout"
    except (OSError, ValueError) as error:
        result.update(status="probe_error", error_type=type(error).__name__)
    return result

def inspect_channel(channel):
    return {"position": channel["position"], "name": channel["name"],
            "configuration_status": channel["status"],
            "sources": [inspect_source(s) for s in channel["sources"]
                        if s["role"] in ("primary", "backup") or s.get("probe")],
            "candidate_count": sum(s["role"] == "candidate" for s in channel["sources"])}

def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        channels = list(pool.map(inspect_channel, config["channels"]))
    report = {"checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "scope": "runner network only; short sample, not Samsung playback",
              "channels": channels}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for ch in channels:
        print(ch["name"], ": ", ", ".join(s["status"] for s in ch["sources"]) or "no approved source")
        for source in ch["sources"]:
            print("  ", json.dumps(source, ensure_ascii=False))
    print("Report:", REPORT)

if __name__ == "__main__":
    main()
