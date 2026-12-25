"""Manual cuts: timestamps, clip length, and clip count become exact ranges."""

import pytest

from core.manual_cuts import ManualCutError, clean_manual, parse_instructions, parse_time, plan_cuts


class Body:
    def __init__(self, **kwargs):
        self.from_time = kwargs.get("from_time")
        self.to_time = kwargs.get("to_time")
        self.clip_duration = kwargs.get("clip_duration")
        self.clip_count = kwargs.get("clip_count")
        self.cuts = kwargs.get("cuts")
        self.crop = kwargs.get("crop")


def test_parse_time_accepts_seconds_and_clocks():
    assert parse_time(90) == 90
    assert parse_time("90.5") == 90.5
    assert parse_time("1:30") == 90
    assert parse_time("1:02:03") == 3723


def test_five_clips_of_twenty_seconds_from_one_minute():
    spec = clean_manual(Body(from_time="1:00", to_time="3:00", clip_duration=20, clip_count=5))
    assert plan_cuts(spec, duration=488) == [
        (60.0, 80.0),
        (80.0, 100.0),
        (100.0, 120.0),
        (120.0, 140.0),
        (140.0, 160.0),
    ]


def test_window_alone_is_one_clip():
    spec = clean_manual(Body(from_time="0:10", to_time="0:40"))
    assert plan_cuts(spec, duration=100) == [(10.0, 40.0)]


def test_count_without_duration_splits_the_window_evenly():
    spec = clean_manual(Body(from_time=0, to_time=30, clip_count=3))
    assert plan_cuts(spec, duration=30) == [(0.0, 10.0), (10.0, 20.0), (20.0, 30.0)]


def test_explicit_cuts_are_used_as_given():
    spec = clean_manual(Body(cuts=[{"start": "1:10", "end": "1:25"}, [200, 230]]))
    assert plan_cuts(spec, duration=488) == [(70.0, 85.0), (200.0, 230.0)]


def test_too_many_seconds_for_the_window_is_refused():
    spec = clean_manual(Body(from_time="1:00", to_time="2:00", clip_duration=30, clip_count=5))
    with pytest.raises(ManualCutError, match="need 150s"):
        plan_cuts(spec, duration=488)


def test_instructions_become_exact_cuts():
    spec = parse_instructions("from 1:00 to 3:00 make 5 clips of 20 seconds, no captions, letterbox")
    assert spec["mode"] == "manual"
    assert spec["from_time"] == 60
    assert spec["to_time"] == 180
    assert spec["clip_count"] == 5
    assert spec["clip_duration"] == 20
    assert spec["captions"] is False
    assert spec["crop"] == "letterbox"


def test_instructions_with_a_subject_stay_inside_the_window():
    spec = parse_instructions("from 2:00 to 4:00 make 3 clips of 15 seconds about sixes and wickets")
    assert spec["mode"] == "guided"
    assert spec["focus"] == "sixes wickets"
    assert spec["from_time"] == 120
    assert spec["clip_count"] == 3


def test_a_cut_past_the_end_of_the_video_is_refused():
    spec = clean_manual(Body(cuts=[{"start": 10, "end": 20}]))
    with pytest.raises(ManualCutError, match="past the end"):
        plan_cuts(spec, duration=15)
