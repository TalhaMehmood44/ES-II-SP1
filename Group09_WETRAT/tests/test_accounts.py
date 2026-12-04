"""Tests patient / doctor accounts and doctor-assigned exercise plans (all in a temp folder)."""
import json
import os

import pytest

import gui.doctor_storage as ds
import gui.storage as ps


@pytest.fixture(autouse=True)
def doctor_files_in_tmp(tmp_path, monkeypatch):
    # doctor_storage uses absolute paths inside src/; point them at the temp folder.
    monkeypatch.setattr(ds, "DOCTORS_DB_PATH", str(tmp_path / "doctors_db.json"))
    monkeypatch.setattr(ds, "LEGACY_DOCTORS_DB_PATH", str(tmp_path / "doctors.json"))
    monkeypatch.setattr(ds, "PRESCRIPTIONS_DB_PATH", str(tmp_path / "prescriptions_db.json"))


def test_patient_accounts():
    def register(username="demo_patient", password="pass123"):
        return ps.register_patient(username, password, "Demo Patient", "F", "2000-01-01", "170", "65")

    assert not register("", "x")[0]                      # username and password required
    ok, _, rec = register()
    assert ok and rec["profile"]["full_name"] == "Demo Patient"
    assert "pass123" not in open(ps.USERS_DB_PATH).read()  # stored hashed
    assert not register("Demo_Patient")[0]                # duplicate (case-insensitive)

    assert ps.authenticate_patient("DEMO_PATIENT", "pass123")[0]
    assert ps.authenticate_patient("demo_patient", "wrong") == (False, "Incorrect password.", None)
    assert not ps.authenticate_patient("nobody", "pass123")[0]


def test_doctor_accounts():
    assert not ds.register_doctor("ab", "secret1")[0]       # username too short
    assert not ds.register_doctor("drdemo", "abc")[0]       # password too short
    assert not os.path.exists(ds.DOCTORS_DB_PATH)

    ok, _, rec = ds.register_doctor("drdemo", "secret1", full_name="Dr. Demo")
    assert ok and "password_hash" not in rec and "salt" not in rec
    stored = json.load(open(ds.DOCTORS_DB_PATH))["drdemo"]
    assert "secret1" not in json.dumps(stored) and "$" in stored["password_hash"]   # "<salt>$<sha256>"
    assert not ds.register_doctor("DRDEMO", "secret2")[0]   # duplicate

    ok, msg, rec = ds.authenticate_doctor("DrDemo", "secret1")
    assert ok, msg
    assert rec["full_name"] == "Dr. Demo" and "password_hash" not in rec
    assert not ds.authenticate_doctor("drdemo", "nope")[0]
    assert not ds.authenticate_doctor("unknown", "secret1")[0]


def test_exercise_plans():
    default = ds.get_patient_protocol("demo_patient")
    assert [p["key"] for p in default] == ["sls", "squat", "plank", "walking"]

    ds.save_patient_protocol(
        "Demo_Patient",
        [{"exercise": "Plank Hold", "sets": 4, "target": "45s hold", "enabled": True}],
        assigned_by="Dr. Demo",
    )
    plan = ds.get_patient_protocol("demo_patient")
    assert len(plan) == 1
    assert plan[0]["key"] == "plank" and plan[0]["sets"] == 4 and plan[0]["target"] == "45s hold"
