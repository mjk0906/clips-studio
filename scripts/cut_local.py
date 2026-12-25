#!/usr/bin/env python3
"""Cut a local video into clips of a chosen length and time range.

The engine must already be running on http://127.0.0.1:8765.

Examples:
  python scripts/cut_local.py /app/inbox/match.mp4 --from 1:00 --to 3:00 --count 5 --duration 20
  python scripts/cut_local.py /app/inbox/match.mp4 --cut 1:10-1:25 --cut 3:20-3:40
  python scripts/cut_local.py /app/inbox/match.mp4 --from 0:30 --to 1:30 --duration 15 --no-captions
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

API = "http://127.0.0.1:8765"


def _post(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as res:
            return json.loads(res.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode()
        raise SystemExit(f"{path} failed ({e.code}): {detail}") from e
    except urllib.error.URLError as e:
        raise SystemExit(
            "The engine is not running on http://127.0.0.1:8765. "
            "Start it with: docker compose up --no-build engine ollama"
        ) from e


def _get(path: str):
    with urllib.request.urlopen(API + path, timeout=30) as res:
        return json.loads(res.read().decode())


def _parse_cut(text: str) -> dict:
    if "-" not in text:
        raise argparse.ArgumentTypeError("a cut looks like 1:10-1:25")
    start, end = text.split("-", 1)
    return {"start": start.strip(), "end": end.strip()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Cut a local video at the times you choose")
    parser.add_argument("path", help="video path inside the engine, e.g. /app/inbox/match.mp4")
    parser.add_argument("--from", dest="from_time", help="window start, seconds or 1:30")
    parser.add_argument("--to", dest="to_time", help="window end, seconds or 3:00")
    parser.add_argument("--duration", type=float, help="length of each clip, in seconds")
    parser.add_argument("--count", type=int, help="how many clips to make")
    parser.add_argument("--cut", action="append", type=_parse_cut, default=[],
                        help="one exact clip, start-end. Repeat for more.")
    parser.add_argument("--instructions", default="",
                        help='one sentence, e.g. "from 1:00 to 3:00 make 5 clips of 20 seconds, no captions"')
    parser.add_argument("--title", default="")
    parser.add_argument("--channel", default="me")
    parser.add_argument("--crop", choices=["letterbox", "center", "track"], default="letterbox")
    parser.add_argument("--no-captions", action="store_true", help="skip transcription; much faster")
    parser.add_argument("--force", action="store_true", help="cut again even if this file was clipped before")
    args = parser.parse_args()

    body = {
        "path": args.path,
        "title": args.title,
        "channel": args.channel,
        "crop": args.crop,
        "force": True,
    }
    if args.no_captions:
        body["captions"] = False
    elif not args.instructions:
        body["captions"] = True
    if args.from_time:
        body["from_time"] = args.from_time
    if args.to_time:
        body["to_time"] = args.to_time
    if args.duration is not None:
        body["clip_duration"] = args.duration
    if args.count is not None:
        body["clip_count"] = args.count
    if args.cut:
        body["cuts"] = args.cut
    if args.instructions:
        body["instructions"] = args.instructions
    if not any(k in body for k in ("from_time", "to_time", "clip_duration", "clip_count", "cuts", "instructions")):
        raise SystemExit("Say what to cut: --instructions, --from/--to, --duration, --count, or --cut.")

    queued = _post("/videos/local", body)
    if queued.get("already_processed"):
        body["force"] = True
        queued = _post("/videos/local", body)
    job_id = queued.get("job_id")
    video_id = queued.get("video_id")
    if not job_id:
        raise SystemExit(f"nothing was queued: {queued}")
    _post("/queue/resume", {})
    print(f"Job {job_id} started for {video_id}")

    while True:
        job = _get(f"/jobs/{job_id}")
        status = job.get("status")
        print(f"  {status}")
        if status in ("done", "failed", "cancelled"):
            break
        time.sleep(5)

    if status != "done":
        log = _get(f"/jobs/{job_id}/log")
        print(log.get("log") or job.get("error") or status)
        return 1

    clips = _get(f"/videos/{video_id}/clips")
    print(f"{len(clips)} clip(s):")
    for clip in clips:
        print(f"  {clip['start_s']:.1f}s - {clip['end_s']:.1f}s  {clip.get('path', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
