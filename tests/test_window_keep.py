"""Window trimming must keep the same duration floor as scoring and manual cuts.

core/pipeline.py imports numpy and OpenCV, which CI does not install. The
function itself needs neither, so it is loaded from source.
"""

import ast
from pathlib import Path

import pytest

from core.manual_cuts import MIN_CLIP_SECONDS
from core.models import ClipCandidate

ROOT = Path(__file__).resolve().parent.parent


def _load_keep_inside_window():
    source = (ROOT / "core" / "pipeline.py").read_text(encoding="utf-8")
    module = ast.parse(source)
    fn = next(
        node for node in module.body
        if isinstance(node, ast.FunctionDef) and node.name == "_keep_inside_window"
    )
    namespace = {"MIN_CLIP_SECONDS": MIN_CLIP_SECONDS}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "core/pipeline.py", "exec"), namespace)
    return namespace["_keep_inside_window"]


keep_inside_window = _load_keep_inside_window()


def clip(start, end, score=80):
    return ClipCandidate(start, end, score)


def kept_lengths(candidates, window, duration, config):
    kept = keep_inside_window(candidates, window, duration, config)
    return [round(c.end - c.start, 2) for c in kept]


def test_window_keeps_the_manual_cut_minimum():
    """A 0.6s remainder used to survive because the floor was min_duration - 0.5."""
    config = {"clips": {"min_duration": MIN_CLIP_SECONDS}}
    window = {"from": 0.0, "to": 10.0}

    assert kept_lengths([clip(0.0, 0.6)], window, 10.0, config) == []
    assert kept_lengths([clip(0.0, MIN_CLIP_SECONDS)], window, 10.0, config) == [MIN_CLIP_SECONDS]


def test_window_keeps_clips_scoring_already_allowed():
    """Scoring keeps min_duration - 1s. A 9.2s clip inside the window must stay."""
    config = {"clips": {"min_duration": 10}}
    window = {"from": 0.0, "to": 30.0}

    assert kept_lengths([clip(1.0, 10.2)], window, 30.0, config) == [9.2]
    assert kept_lengths([clip(1.0, 10.0)], window, 30.0, config) == [9.0]
    assert kept_lengths([clip(1.0, 9.9)], window, 30.0, config) == []


def test_window_drops_a_trimmed_remainder_below_the_floor():
    config = {"clips": {"min_duration": 10}}

    # 0-12 trimmed to 3.5-12 is 8.5s, under the 9s floor.
    assert kept_lengths([clip(0.0, 12.0)], {"from": 3.5, "to": 12.0}, 30.0, config) == []
    # 0-12 trimmed to 2.5-12 is 9.5s, still long enough.
    assert kept_lengths([clip(0.0, 12.0)], {"from": 2.5, "to": 12.0}, 30.0, config) == [9.5]


def test_window_must_be_a_dict():
    """A truthy non-dict used to reach .get() and crash with AttributeError."""
    config = {"clips": {"min_duration": 10}}
    with pytest.raises(ValueError, match="dict"):
        keep_inside_window([clip(0.0, 12.0)], True, 30.0, config)
