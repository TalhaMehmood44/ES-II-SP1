"""Tests the squat rep counter: start gesture, depth rule, torso-lean rule and CSV logging."""
import csv

import pytest

import squat_coach as sq
from conftest import squat_pose


@pytest.fixture
def session(tmp_path):
    rec = sq.SquatCsvRecorder(str(tmp_path / "squat_trials.csv"))
    return sq.SquatSession(speech=None, recorder=rec)


def start_exercise(s):
    """Stand up, raise both arms forward and hold them there until the session is READY."""
    s.update(squat_pose(arms_forward=True), dt=0.2)
    s.update(squat_pose(arms_forward=True), dt=0.2)  # 0.4 s >= HANDS_HOLD_START_SEC (0.35 s)
    assert s.state == "READY"


def do_rep(s, depths, lean=10.0, dt=0.3):
    for k in depths:
        s.update(squat_pose(knee_flex_deg=k, torso_lean_deg=lean), dt=dt)


def test_start_needs_a_person_and_held_raised_hands(session):
    session.update(None, dt=0.1)
    assert session.state == "NO PERSON"
    session.update(squat_pose(arms_forward=False), dt=0.1)
    assert session.state == "RAISE HANDS"
    session.update(squat_pose(arms_forward=True), dt=0.2)
    session.update(squat_pose(arms_forward=False), dt=0.2)   # dropped too early: timer resets
    session.update(squat_pose(arms_forward=True), dt=0.2)
    assert session.state == "RAISE HANDS"


def test_full_depth_reps_are_counted_and_logged(session, tmp_path):
    start_exercise(session)
    do_rep(session, [50, 90, 60, 10])   # down -> parallel -> up -> standing
    do_rep(session, [50, 95, 60, 10])
    assert session.rep_count == 2
    assert session.state == "READY"

    with open(tmp_path / "squat_trials.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["Status"] for r in rows] == ["PASS", "PASS"]
    assert float(rows[0]["Peak knee flexion (deg)"]) == pytest.approx(90, abs=0.5)


def test_shallow_or_rushed_squats_are_not_counted(session):
    start_exercise(session)
    do_rep(session, [50, 70, 10])                # never reaches 80 deg knee flexion
    assert session.rep_count == 0
    assert "SHALLOW" in session.banner_text
    do_rep(session, [50, 90, 60, 10], dt=0.1)    # 0.4 s total < MIN_SQUAT_REP_SEC (0.8 s)
    assert session.rep_count == 0


def test_forward_lean_alerts_and_is_logged(session, tmp_path):
    start_exercise(session)
    do_rep(session, [50, 90], lean=55.0)   # > 48 deg: depth is not accepted while leaning
    assert session.state == "DESCENDING"
    assert session.banner_level == "alert"

    do_rep(session, [90])                  # straighten up, reach depth
    do_rep(session, [60, 10], lean=55.0)   # lean again on the way up
    assert session.rep_count == 1
    with open(tmp_path / "squat_trials.csv", newline="") as f:
        assert next(csv.DictReader(f))["Status"] == "LEAN_WARN"
