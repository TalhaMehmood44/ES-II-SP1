"""Tests the walking coach: spine-lean zones, step counting, cadence and pass status."""
import csv

import pytest

import walking_coach as wk
from conftest import SCALE, FakeSpeech, standing_pose


def new_session(path="walking.csv"):
    return wk.WalkingSession(FakeSpeech(), wk.WalkingCsvRecorder(path))


def test_back_angle_zones():
    # Limits: <= 5 deg ideal, <= 10 deg mild, > 10 deg alert.
    for lean, zone in [(0, "IDEAL"), (4, "IDEAL"), (7, "MILD"), (15, "BAD")]:
        m = new_session().compute_metrics(standing_pose(lean_deg=lean), SCALE, SCALE, mirror=False)
        assert m.back_angle_deg == pytest.approx(lean, abs=0.5)
        assert m.back_zone == zone
        assert m.head_up_ok


def step(leg):
    m = wk.WalkingMetrics()
    if leg == "LEFT":
        m.left_step_score = 0.3
    elif leg == "RIGHT":
        m.right_step_score = 0.3
    return m


def test_step_counting_and_cadence():
    s = new_session()
    for i, leg in enumerate(["LEFT", "RIGHT", "LEFT", "RIGHT"]):
        m = step(leg)
        s._update_steps(m, now=i * 0.5)
    assert s.step_count == 4
    assert m.cadence_spm == pytest.approx(120.0)   # one step every 0.5 s

    s = new_session()
    s._update_steps(step("LEFT"), now=0.0)
    s._update_steps(step("RIGHT"), now=0.1)        # < 0.32 s after the last step: camera jitter
    s._update_steps(step("LEFT"), now=1.0)         # same leg as the last counted step: not new
    s._update_steps(step(None), now=2.0)           # standing still
    assert s.step_count == 1


def test_pass_status_rules(tmp_path):
    cases = [
        ([2.0, 3.0], False, "IDEAL_UPRIGHT"),
        ([7.0, 8.0], False, "COMPLETED_MILD_LEAN"),
        ([2.0, 3.0], True, "COMPLETED_WITH_ALERT"),
    ]
    for i, (samples, had_alert, status) in enumerate(cases):
        path = tmp_path / f"walk{i}.csv"
        s = new_session(str(path))
        s.step_count, s.walk_duration_sec = 6, 3.0
        s._back_samples, s._had_alert = samples, had_alert
        s.finalize()
        row = next(csv.DictReader(open(path, newline="")))
        assert row["Status"] == status
        assert row["Cadence (steps/min)"] == "120.0"

    short = new_session(str(tmp_path / "short.csv"))
    short.step_count, short.walk_duration_sec = 2, 1.0   # too short to be a pass
    short.finalize()
    assert short.pass_count == 0
