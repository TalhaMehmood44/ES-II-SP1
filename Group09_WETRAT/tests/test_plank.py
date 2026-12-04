"""Tests the plank coach: straight-line angle, sag / pike alerts and when a set is saved."""
import csv

import pytest

import plank_coach as pk
from conftest import SCALE, FakeSpeech, plank_pose


@pytest.fixture
def speech():
    return FakeSpeech()


@pytest.fixture
def session(tmp_path, speech):
    return pk.PlankSession(speech, pk.PlankCsvRecorder(str(tmp_path / "plank_trials.csv")))


def hold(s, pose, seconds, dt=0.5):
    t = 0.0
    for _ in range(int(round(seconds / dt))):
        t += dt
        s.update(pose, now=t, dt=dt, w=SCALE, h=SCALE, mirror=False)


def angle(hip_drop):
    s = pk.PlankSession(FakeSpeech(), pk.PlankCsvRecorder("unused.csv"))
    return s.compute_metrics(plank_pose(hip_drop), SCALE, SCALE, mirror=False)


def test_body_line_angle_straight_sag_and_pike():
    straight = angle(0.0)
    assert straight.body_angle_deg == pytest.approx(180.0, abs=0.5)
    assert straight.neck_aligned and straight.facing_dir == "LEFT"   # head on the left
    assert angle(+0.06).body_angle_deg < pk.PLANK_IDEAL_MIN_DEG       # hips sag
    assert angle(-0.06).body_angle_deg > pk.PLANK_IDEAL_MAX_DEG       # hips pike


def test_good_hold_is_saved_only_after_two_seconds(session, tmp_path):
    hold(session, plank_pose(0.0), seconds=1.0)
    session.update(None, now=5.0, dt=0.5, w=SCALE, h=SCALE, mirror=False)   # gets up too early
    assert session.set_count == 0                                            # 1 s < MIN_PLANK_SET_SEC
    assert session.correct_duration_sec == 0.0                              # not carried into the next set

    hold(session, plank_pose(0.0), seconds=2.5)
    assert session.form_status == "GOOD"
    session.update(None, now=10.0, dt=0.5, w=SCALE, h=SCALE, mirror=False)   # gets up
    assert session.set_count == 1
    with open(tmp_path / "plank_trials.csv", newline="") as f:
        row = next(csv.DictReader(f))
    assert row["Status"] == "IDEAL_STRAIGHT"
    assert float(row["Valid hold (s)"]) == pytest.approx(2.5)                # not 1 s + 2.5 s


def test_sagging_hips_are_flagged_and_not_counted(session, speech):
    hold(session, plank_pose(+0.06), seconds=2.0)
    assert session.form_status == "BAD"
    assert "SAGGING" in session.status_banner
    assert session.correct_duration_sec == 0.0
    assert any("sagging" in s.lower() for s in speech.said)
