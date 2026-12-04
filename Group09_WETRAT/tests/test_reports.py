"""Tests that saved sessions reach the dashboards and the clinical PDF with the right values."""
from datetime import datetime

import pytest

import core.remote_server as rs
import gui.doctor_storage as ds
import plank_coach as pk
import single_leg_stance_coach as sls
import squat_coach as sq
import walking_coach as wk

NOW = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture(autouse=True)
def files_in_tmp(tmp_path, monkeypatch):
    sources = [(name, str(tmp_path / f"{key}.csv")) for name, key in ds.EXERCISE_KEY_MAP.items()]
    for module in (ds, rs):   # remote_server imported its own reference to the list
        monkeypatch.setattr(module, "TRIAL_CSV_SOURCES", sources)
    monkeypatch.setattr(ds, "PRESCRIPTIONS_DB_PATH", str(tmp_path / "prescriptions_db.json"))
    return dict(sources)


def write_sessions(paths, squat_status="PASS", walk_status="IDEAL_UPRIGHT"):
    """One saved session per exercise, written by the coaches' own CSV recorders."""
    sq.SquatCsvRecorder(paths["Bodyweight Squat"]).add(
        sq.SquatRepRecord(1, NOW, "RIGHT", 92.0, 20.0, 2.5, squat_status))
    pk.PlankCsvRecorder(paths["Plank Hold"]).write(
        pk.PlankSetRecord(1, NOW, "Toes", "LEFT", 30.0, 28.0, 179.0, "IDEAL_STRAIGHT"))
    sls.TrialCsvRecorder(paths["Single-Leg Stance"]).write(
        sls.StanceTrialRecord(1, NOW, "LEFT", "RIGHT", 12.0, 10.0, 3.0, "IDEAL_BALANCE"))
    wk.WalkingCsvRecorder(paths["Walking Posture"]).write(
        wk.WalkingPassRecord(1, NOW, "Walk (RIGHT)", 20.0, 18.0, 30, 90.0, 4.0, walk_status))


def test_saved_values_reach_the_clinical_summary(files_in_tmp):
    assert ds.build_patient_clinical_summary("demo", is_primary=True)["total_sessions"] == 0
    write_sessions(files_in_tmp)
    summary = ds.build_patient_clinical_summary("demo", is_primary=True)
    rows = {t["exercise"]: t for t in summary["trials"]}
    assert (rows["Bodyweight Squat"]["reps_hold"], rows["Bodyweight Squat"]["angle_val"]) == ("Rep #1", 92.0)
    assert (rows["Plank Hold"]["reps_hold"], rows["Plank Hold"]["angle_val"]) == ("28.0s hold", 179.0)
    assert (rows["Single-Leg Stance"]["reps_hold"], rows["Single-Leg Stance"]["angle_val"]) == ("10.0s hold", 3.0)
    assert (rows["Walking Posture"]["reps_hold"], rows["Walking Posture"]["angle_val"]) == ("30 steps", 4.0)
    assert summary["accuracy_pct"] == 100.0 and summary["posture_alerts"] == 0


def test_posture_warnings_are_marked_for_review(files_in_tmp):
    write_sessions(files_in_tmp, squat_status="LEAN_WARN", walk_status="COMPLETED_WITH_ALERT")
    summary = ds.build_patient_clinical_summary("demo", is_primary=True)
    review = sorted(t["exercise"] for t in summary["trials"] if t["status"] == "REVIEW")
    assert review == ["Bodyweight Squat", "Walking Posture"]
    assert summary["posture_alerts"] == 2

    web = rs._load_patient_records_for_web("demo")   # the remote dashboard reads the same values
    plank = next(t for t in web["trials"] if t["exercise"] == "Plank Hold")
    assert (plank["result"], plank["angle_num"], plank["status"]) == ("28.0s hold", 179.0, "PASS")


def test_clinical_pdf_is_created(files_in_tmp, tmp_path):
    write_sessions(files_in_tmp)
    summary = ds.build_patient_clinical_summary("demo", is_primary=True)
    out = tmp_path / "report.pdf"
    ok, msg = ds.export_patient_clinical_pdf(str(out), {"full_name": "Dr. Demo"}, summary)
    assert ok, msg
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and b"Plank Hold | 28.0s hold" in data
