"""Tests the single-leg balance coach: which leg is lifted, the spine rule and trial saving."""
import csv

import pytest

import single_leg_stance_coach as sls
from conftest import SCALE, FakeSpeech, standing_pose


@pytest.fixture
def session(tmp_path):
    return sls.SingleLegStanceSession(FakeSpeech(), sls.TrialCsvRecorder(str(tmp_path / "stance.csv")))


def feed(s, pose, seconds, dt=0.5, t0=0.0):
    t = t0
    for _ in range(int(round(seconds / dt))):
        t += dt
        s.update(pose, now=t, dt=dt, w=SCALE, h=SCALE, mirror=False)
    return t


def test_detects_lifted_leg_and_facing_direction(session):
    def metrics(pose):
        return session.compute_metrics(pose, SCALE, SCALE, mirror=False)

    for leg in ("LEFT", "RIGHT"):
        m = metrics(standing_pose(lift_leg=leg))
        assert m.lifted_leg == leg
        assert m.support_knee_deg == pytest.approx(0.0, abs=0.5)   # standing leg straight
    assert metrics(standing_pose()).lifted_leg == "NONE"
    assert metrics(standing_pose(lift_leg="LEFT", lift=0.01)).lifted_leg == "NONE"   # wobble
    assert metrics(standing_pose(face_right=True)).facing_dir == "RIGHT"
    assert metrics(standing_pose(face_right=False)).facing_dir == "LEFT"


def test_upright_hold_then_touch_down_saves_a_trial(session, tmp_path):
    t = feed(session, standing_pose(lift_leg="RIGHT"), seconds=1.0)   # < 1.5 s: not saved
    t = feed(session, standing_pose(), seconds=0.5, t0=t)
    assert session.trial_count == 0

    t = feed(session, standing_pose(lift_leg="LEFT"), seconds=2.0, t0=t)
    assert session.form_status == "GOOD"
    feed(session, standing_pose(), seconds=0.5, t0=t)                  # foot back down
    assert session.trial_count == 1
    with open(tmp_path / "stance.csv", newline="") as f:
        row = next(csv.DictReader(f))
    assert row["Lifted leg"] == "LEFT"
    assert row["Status"] == "IDEAL_BALANCE"


def test_leaning_pauses_the_hold_and_no_trial_is_saved(session):
    t = feed(session, standing_pose(lean_deg=15, lift_leg="LEFT"), seconds=2.0)
    assert session.form_status == "BAD"
    assert "LEANING FORWARD" in session.status_banner
    assert session.correct_duration_sec == 0.0
    feed(session, standing_pose(), seconds=0.5, t0=t)
    assert session.trial_count == 0
