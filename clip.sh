#!/bin/bash
# Clip a YouTube video with the local engine.
# Edit YT_URL and INSTRUCTIONS, then run: ./clip.sh

set -euo pipefail

# --- change these two lines ---
YT_URL="https://www.youtube.com/watch?v=VIDEO_ID"
INSTRUCTIONS="from 1:00 to 3:00 make 5 clips of 20 seconds, no captions"
# -----------------------------

PROJECT="/Users/mjk/Desktop/clippingGitRepo/clips-studio"
API="http://127.0.0.1:8765"

cd "$PROJECT"

echo "Starting Docker..."
open -a Docker
for i in $(seq 1 60); do
  if docker info >/dev/null 2>&1; then
    echo "Docker is ready."
    break
  fi
  if [ "$i" -eq 60 ]; then
    echo "Docker did not start. Open Docker Desktop and run ./clip.sh again."
    exit 1
  fi
  sleep 2
done

echo "Starting the clip engine..."
export DOCKER_DEFAULT_PLATFORM=linux/amd64
docker compose pull
docker compose up -d --no-build engine ollama

echo "Waiting for the engine..."
for i in $(seq 1 30); do
  if curl -sf "$API/health" >/dev/null; then
    echo "Engine is ready."
    break
  fi
  if [ "$i" -eq 30 ]; then
    echo "Engine did not start. Check: docker compose logs engine"
    exit 1
  fi
  sleep 2
done

echo "Queueing the YouTube video..."
REPLY=$(curl -s -X POST "$API/jobs" \
  -H "Content-Type: application/json" \
  -d "{\"url\":\"$YT_URL\",\"instructions\":\"$INSTRUCTIONS\",\"force\":true}")
echo "$REPLY"

JOB_ID=$(printf '%s' "$REPLY" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("job_id") or "")')
VIDEO_ID=$(printf '%s' "$REPLY" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("video_id") or "")')

if [ -z "$JOB_ID" ]; then
  echo "The job was not queued."
  exit 1
fi

curl -s -X POST "$API/queue/resume" >/dev/null
echo "Job $JOB_ID is running. Waiting until it finishes..."

POLL_FAILURES=0
MAX_POLL_FAILURES=12

while true; do
  if ! STATUS_JSON=$(curl -sf --max-time 10 "$API/jobs/$JOB_ID"); then
    POLL_FAILURES=$((POLL_FAILURES + 1))
    echo "  could not read job status ($POLL_FAILURES/$MAX_POLL_FAILURES)"
    if [ "$POLL_FAILURES" -ge "$MAX_POLL_FAILURES" ]; then
      echo "Stopped waiting: the engine did not return a job status."
      exit 1
    fi
    sleep 5
    continue
  fi

  STATUS=$(printf '%s' "$STATUS_JSON" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    data = None
status = data.get("status") if isinstance(data, dict) else None
print(status or "")
')

  case "$STATUS" in
    queued|running)
      POLL_FAILURES=0
      echo "  $STATUS"
      ;;
    done)
      echo "  $STATUS"
      break
      ;;
    failed|cancelled)
      echo "Job $STATUS. Log:"
      curl -s "$API/jobs/$JOB_ID/log"
      echo
      exit 1
      ;;
    *)
      POLL_FAILURES=$((POLL_FAILURES + 1))
      echo "  unexpected job status: ${STATUS:-empty} ($POLL_FAILURES/$MAX_POLL_FAILURES)"
      if [ "$POLL_FAILURES" -ge "$MAX_POLL_FAILURES" ]; then
        echo "Stopped waiting: the job response had no usable status."
        echo "$STATUS_JSON"
        exit 1
      fi
      ;;
  esac
  sleep 5
done

echo "Copying clips to my-clips..."
mkdir -p my-clips
docker compose cp engine:/data/clips ./my-clips
echo "Done. Clips are in $PROJECT/my-clips"
if [ -n "$VIDEO_ID" ]; then
  echo "Video id: $VIDEO_ID"
fi
