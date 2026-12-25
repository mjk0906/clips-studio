"""Manual cuts: the person names the window, the clip length, and how many.

The normal pipeline watches the whole video and picks moments. This module
is the other path: "5 clips of 20 seconds, from 1:00 to 3:00", or an
explicit list of start/end times. No model decides the ranges.

Times may be seconds (90, "90.5") or a clock ("1:30", "1:02:03").
"""

from __future__ import annotations

import re
from typing import Any

MAX_CLIPS = 50
MIN_CLIP_SECONDS = 1.0

_CLOCK = re.compile(
    r"^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$"
)
_SECONDS = re.compile(r"^\d+(?:\.\d+)?$")


class ManualCutError(ValueError):
    """The requested cuts cannot be made from this video."""


def parse_time(value: Any) -> float:
    """Turn a timestamp into seconds.

    90, "90", "1:30" and "1:02:03" are all accepted. A bare number is
    seconds, so 1:30 is 90 seconds, not 1.30.
    """
    if isinstance(value, bool) or value is None:
        raise ManualCutError(f"not a timestamp: {value!r}")
    if isinstance(value, (int, float)):
        seconds = float(value)
        if seconds < 0 or seconds != seconds:  # NaN
            raise ManualCutError(f"not a timestamp: {value!r}")
        return seconds
    text = str(value).strip()
    if not text:
        raise ManualCutError("a timestamp cannot be empty")
    if _SECONDS.fullmatch(text):
        return float(text)
    match = _CLOCK.fullmatch(text)
    if not match:
        raise ManualCutError(
            f"not a timestamp: {value!r}. Use seconds (90) or a clock (1:30 or 1:02:03)."
        )
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    secs = float(match.group(3))
    if minutes >= 60 or secs >= 60:
        raise ManualCutError(f"not a timestamp: {value!r}")
    return hours * 3600 + minutes * 60 + secs


def clock(seconds: float) -> str:
    """Seconds as m:ss or h:mm:ss, for titles and error messages."""
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def wants_manual(body: Any) -> bool:
    """True when the request named a window, a clip size, a count, or cuts."""
    return any(
        getattr(body, name, None) not in (None, "", [])
        for name in ("from_time", "to_time", "clip_duration", "clip_count", "cuts")
    )


_FILLER = {
    "a", "an", "the", "and", "or", "of", "to", "from", "for", "with", "without",
    "please", "make", "made", "clip", "clips", "video", "videos", "second",
    "seconds", "sec", "secs", "minute", "minutes", "each", "every", "about",
    "around", "between", "start", "end", "starting", "ending", "at", "in",
    "on", "me", "my", "this", "that", "those", "these", "want", "need",
    "give", "cut", "cuts", "only", "just", "then", "into", "using", "use",
    "caption", "captions", "letterbox", "center", "centre", "track", "crop",
    "whole", "frame", "keep", "show",
}

_RANGE = re.compile(
    r"(?:from|between)\s+(\d+(?::\d{1,2}){0,2}(?:\.\d+)?)\s+(?:to|and|-)\s+"
    r"(\d+(?::\d{1,2}){0,2}(?:\.\d+)?)",
    re.I,
)
_DASH_RANGE = re.compile(
    r"(?<!\d)(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–]\s*(\d{1,2}:\d{2}(?::\d{2})?)(?!\d)"
)
_COUNT = re.compile(r"\b(\d+)\s+clips?\b", re.I)
_DURATION = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b(?:\s+(?:each|long|clips?))?",
    re.I,
)
_NO_CAPTIONS = re.compile(r"\b(?:no|without)\s+captions?\b", re.I)
_YES_CAPTIONS = re.compile(r"\b(?:with|burn)\s+captions?\b", re.I)
_CROP = re.compile(r"\b(letterbox|center|centre|track)\b", re.I)


def parse_instructions(text: str) -> dict:
    """Read one instruction sentence into cut settings.

    "from 1:00 to 3:00 make 5 clips of 20 seconds, no captions" becomes
    exact cuts. Leftover words such as "sixes and wickets" become a focus,
    and the scorer then picks moments only inside that window.
    """
    raw = " ".join(str(text or "").split())
    if not raw:
        raise ManualCutError("instructions cannot be empty")
    spec: dict[str, Any] = {"instructions": raw}
    cuts = []
    for match in _DASH_RANGE.finditer(raw):
        start, end = parse_time(match.group(1)), parse_time(match.group(2))
        if end > start:
            cuts.append((start, end))
    window = _RANGE.search(raw)
    if window:
        spec["from_time"] = parse_time(window.group(1))
        spec["to_time"] = parse_time(window.group(2))
    elif len(cuts) == 1 and not _COUNT.search(raw) and not _DURATION.search(raw):
        spec["cuts"] = cuts
    elif len(cuts) > 1:
        spec["cuts"] = cuts
    count = _COUNT.search(raw)
    if count:
        spec["clip_count"] = int(count.group(1))
    duration = _DURATION.search(raw)
    if duration:
        spec["clip_duration"] = float(duration.group(1))
    if _NO_CAPTIONS.search(raw):
        spec["captions"] = False
    elif _YES_CAPTIONS.search(raw):
        spec["captions"] = True
    crop = _CROP.search(raw)
    if crop:
        word = crop.group(1).lower()
        spec["crop"] = "center" if word == "centre" else word

    leftover = _DASH_RANGE.sub(" ", raw)
    leftover = _RANGE.sub(" ", leftover)
    leftover = _COUNT.sub(" ", leftover)
    leftover = _DURATION.sub(" ", leftover)
    leftover = _NO_CAPTIONS.sub(" ", leftover)
    leftover = _YES_CAPTIONS.sub(" ", leftover)
    leftover = _CROP.sub(" ", leftover)
    words = [
        w for w in re.findall(r"[A-Za-z][A-Za-z'-]*", leftover)
        if w.lower() not in _FILLER
    ]
    if words:
        spec["focus"] = " ".join(words)
        spec["mode"] = "guided"
    else:
        spec["mode"] = "manual"
    if spec["mode"] == "manual" and not any(
        key in spec for key in ("from_time", "to_time", "clip_duration", "clip_count", "cuts")
    ):
        raise ManualCutError(
            "Say the timestamps or the clip size, for example: "
            "from 1:00 to 3:00 make 5 clips of 20 seconds"
        )
    return spec


def merge_instruction_fields(body: Any) -> Any:
    """Fill empty timestamp fields from an instructions sentence."""
    text = getattr(body, "instructions", None)
    if not text:
        return body
    parsed = parse_instructions(text)
    for key in ("from_time", "to_time", "clip_duration", "clip_count", "cuts", "crop"):
        if getattr(body, key, None) in (None, "", []) and key in parsed:
            setattr(body, key, parsed[key])
    if getattr(body, "captions", None) is None and "captions" in parsed:
        body.captions = parsed["captions"]
    if getattr(body, "focus", None) in (None, "") and parsed.get("focus"):
        body.focus = parsed["focus"]
    body._instruction_mode = parsed["mode"]
    return body


def clean_manual(body: Any) -> dict:
    """Read the manual-cut fields off a request. Raises ManualCutError."""
    spec: dict[str, Any] = {}
    if getattr(body, "from_time", None) not in (None, ""):
        spec["from_time"] = parse_time(body.from_time)
    if getattr(body, "to_time", None) not in (None, ""):
        spec["to_time"] = parse_time(body.to_time)
    if getattr(body, "clip_duration", None) is not None:
        duration = float(body.clip_duration)
        if duration < MIN_CLIP_SECONDS:
            raise ManualCutError(f"clip_duration must be at least {MIN_CLIP_SECONDS:g} seconds")
        spec["clip_duration"] = duration
    if getattr(body, "clip_count", None) is not None:
        count = int(body.clip_count)
        if count < 1 or count > MAX_CLIPS:
            raise ManualCutError(f"clip_count must be between 1 and {MAX_CLIPS}")
        spec["clip_count"] = count
    raw_cuts = getattr(body, "cuts", None)
    if raw_cuts:
        spec["cuts"] = [_clean_cut(item, index) for index, item in enumerate(raw_cuts, start=1)]
        if len(spec["cuts"]) > MAX_CLIPS:
            raise ManualCutError(f"at most {MAX_CLIPS} cuts")
    crop = getattr(body, "crop", None)
    if crop:
        crop = str(crop).strip().lower()
        if crop not in ("letterbox", "center", "track"):
            raise ManualCutError("crop must be letterbox, center, or track")
        spec["crop"] = crop
    if spec.get("from_time") is not None and spec.get("to_time") is not None:
        if spec["to_time"] <= spec["from_time"]:
            raise ManualCutError("to_time must be after from_time")
    if not spec:
        raise ManualCutError("no manual cut settings were given")
    return spec


def plan_cuts(spec: dict, duration: float) -> list[tuple[float, float]]:
    """The start/end pairs to cut from a video of this length."""
    if duration <= 0:
        raise ManualCutError("the video duration could not be read")

    if spec.get("cuts"):
        planned = []
        for index, (start, end) in enumerate(spec["cuts"], start=1):
            planned.append(_check_range(start, end, duration, f"cut {index}"))
        return planned

    start = float(spec.get("from_time", 0.0))
    end = float(spec["to_time"]) if spec.get("to_time") is not None else float(duration)
    _check_range(start, end, duration, "the requested window")
    window = end - start
    clip_duration = spec.get("clip_duration")
    clip_count = spec.get("clip_count")

    if clip_duration is None and clip_count is None:
        return [(start, end)]

    if clip_duration is None:
        length = window / clip_count
        if length < MIN_CLIP_SECONDS:
            raise ManualCutError(
                f"{clip_count} clips in {clock(start)}-{clock(end)} would each be "
                f"under {MIN_CLIP_SECONDS:g} second"
            )
        return [
            (start + i * length, start + (i + 1) * length if i < clip_count - 1 else end)
            for i in range(clip_count)
        ]

    if clip_count is None:
        cuts = []
        cursor = start
        while cursor + clip_duration <= end + 1e-6:
            cuts.append((cursor, min(cursor + clip_duration, end)))
            cursor += clip_duration
            if len(cuts) > MAX_CLIPS:
                raise ManualCutError(
                    f"that window makes more than {MAX_CLIPS} clips of {clip_duration:g}s. "
                    "Raise clip_duration or set clip_count."
                )
        if not cuts:
            raise ManualCutError(
                f"clip_duration {clip_duration:g}s is longer than the window "
                f"{clock(start)}-{clock(end)} ({window:.1f}s)"
            )
        return cuts

    needed = clip_count * clip_duration
    if needed > window + 0.05:
        raise ManualCutError(
            f"{clip_count} clips of {clip_duration:g}s need {needed:.0f}s, but "
            f"{clock(start)}-{clock(end)} is only {window:.1f}s"
        )
    return [
        (start + i * clip_duration, start + (i + 1) * clip_duration)
        for i in range(clip_count)
    ]


def _clean_cut(item: Any, index: int) -> tuple[float, float]:
    if isinstance(item, dict):
        if "start" not in item or "end" not in item:
            raise ManualCutError(f"cut {index} needs start and end")
        start, end = parse_time(item["start"]), parse_time(item["end"])
    elif isinstance(item, (list, tuple)) and len(item) == 2:
        start, end = parse_time(item[0]), parse_time(item[1])
    else:
        raise ManualCutError(f"cut {index} must be {{start, end}} or [start, end]")
    if end <= start:
        raise ManualCutError(f"cut {index}: end must be after start")
    if end - start < MIN_CLIP_SECONDS:
        raise ManualCutError(f"cut {index} is shorter than {MIN_CLIP_SECONDS:g} second")
    return (start, end)


def _check_range(start: float, end: float, duration: float, label: str) -> tuple[float, float]:
    if start < 0 or end <= start:
        raise ManualCutError(f"{label}: end must be after start")
    if start >= duration:
        raise ManualCutError(
            f"{label} starts at {clock(start)}, past the end of the video ({clock(duration)})"
        )
    if end > duration + 0.25:
        raise ManualCutError(
            f"{label} ends at {clock(end)}, past the end of the video ({clock(duration)})"
        )
    end = min(end, duration)
    if end - start < MIN_CLIP_SECONDS:
        raise ManualCutError(f"{label} is shorter than {MIN_CLIP_SECONDS:g} second")
    return (round(start, 2), round(end, 2))
