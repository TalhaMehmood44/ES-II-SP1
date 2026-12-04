# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - SHARED CLINICAL STORAGE, AUTH & PROTOCOL ENGINE
======================================================================
- Backward-compatible clinician authentication for all existing and new
  `doctors_db.json` accounts.
- Normalizes every protocol item to include BOTH `name` & `exercise` and
  BOTH `rule` & `rules` so `screen_doctor_dashboard.py` and the untouched
  `screen_dashboard.py` (Patient Portal) stay 100% compatible.
- Standalone pure binary PDF 1.4 clinical report generator.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import secrets
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from core.settings import setting

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def project_path(*parts: str) -> str:
    return os.path.join(PROJECT_ROOT, *parts)


DOCTORS_DB_PATH = project_path("doctors_db.json")
LEGACY_DOCTORS_DB_PATH = project_path("doctors.json")
USERS_DB_PATH = project_path("users_db.json")
PATIENTS_DB_PATH = project_path("patients_db.json")
PRESCRIPTIONS_DB_PATH = project_path("prescriptions_db.json")
ACTIVE_PATIENT_PATH = project_path("active_patient.json")

TRIAL_CSV_SOURCES: List[Tuple[str, str]] = [
    ("Single-Leg Stance", project_path("single_leg_stance_trials.csv")),
    ("Bodyweight Squat", project_path("squat_trials.csv")),
    ("Plank Hold", project_path("plank_trials.csv")),
    ("Walking Posture", project_path("walking_trials.csv")),
]

EXERCISE_KEY_MAP: Dict[str, str] = {
    "Single-Leg Stance": "sls",
    "Bodyweight Squat": "squat",
    "Plank Hold": "plank",
    "Walking Posture": "walking",
}

DEFAULT_PROTOCOL: List[Dict[str, Any]] = [
    {
        "key": "sls",
        "name": "Single-Leg Stance",
        "exercise": "Single-Leg Stance",
        "enabled": True,
        "sets": 3,
        "target": "20s hold",
        "rule": f"Spine tilt <= {setting('exercises.single_leg_stance.max_spine_tilt_deg', 10.0):.0f} deg; eyes forward",
        "rules": f"Spine tilt <= {setting('exercises.single_leg_stance.max_spine_tilt_deg', 10.0):.0f} deg; eyes forward",
    },
    {
        "key": "squat",
        "name": "Bodyweight Squat",
        "exercise": "Bodyweight Squat",
        "enabled": True,
        "sets": 3,
        "target": "10 reps",
        "rule": f"Slow controlled tempo; knee flexion >= {setting('exercises.squat.target_depth_deg', 80.0):.0f} deg",
        "rules": f"Slow controlled tempo; knee flexion >= {setting('exercises.squat.target_depth_deg', 80.0):.0f} deg",
    },
    {
        "key": "plank",
        "name": "Plank Hold",
        "exercise": "Plank Hold",
        "enabled": True,
        "sets": 2,
        "target": "30s hold",
        "rule": f"Straight body line {setting('exercises.plank.min_body_angle_deg', 166.0):.0f}-{setting('exercises.plank.max_body_angle_deg', 194.0):.0f} deg",
        "rules": f"Straight body line {setting('exercises.plank.min_body_angle_deg', 166.0):.0f}-{setting('exercises.plank.max_body_angle_deg', 194.0):.0f} deg",
    },
    {
        "key": "walking",
        "name": "Walking Posture",
        "exercise": "Walking Posture",
        "enabled": True,
        "sets": 2,
        "target": "15 steps",
        "rule": "Upright torso; steady gait cadence",
        "rules": "Upright torso; steady gait cadence",
    },
]


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        s = str(val).strip().replace("s", "").replace("°", "").replace("%", "")
        return float(s) if s else default
    except Exception:
        return default


# Column names each coach writes (see the FIELDS list of each *CsvRecorder),
# followed by names used by older versions of the app.
_HOLD_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "Single-Leg Stance": ("Valid upright hold (s)", "Correct-posture duration (s)", "Total airborne (s)"),
    "Plank Hold": ("Valid hold (s)", "Correct-posture duration (s)", "Total duration (s)"),
}
_ANGLE_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "Single-Leg Stance": ("Average spine angle (deg)", "Max spine tilt (deg)"),
    "Bodyweight Squat": ("Peak knee flexion (deg)",),
    "Plank Hold": ("Average alignment (deg)", "Mean body angle (deg)"),
    "Walking Posture": ("Average back angle (deg)", "Mean spine tilt (deg)"),
}
# Saved statuses that mean "posture problem": squat LEAN_WARN, walking COMPLETED_WITH_ALERT.
_REVIEW_WORDS = ("WARN", "ALERT", "FAIL", "REVIEW")


def _first_number(row: Dict[str, Any], columns: Tuple[str, ...]) -> Optional[float]:
    for col in columns:
        val = row.get(col)
        if val not in (None, ""):
            try:
                return float(val)
            except ValueError:
                continue
    return None


def read_trial_row(ex_name: str, row: Dict[str, Any]) -> Dict[str, Any]:
    """Reads the values of one saved trial row. The dashboards, the remote dashboard and the
    PDF all use this, so a column rename only needs changing here. A missing angle is None."""
    status = str(row.get("Status") or "").strip().upper()
    return {
        "hold_s": _first_number(row, _HOLD_COLUMNS.get(ex_name, ())) or 0.0,
        "angle": _first_number(row, _ANGLE_COLUMNS.get(ex_name, ())),
        "rep": int(_safe_float(row.get("Rep number"), 1.0)),
        "steps": int(_safe_float(row.get("Step count") or row.get("Steps"), 0.0)),
        "passed": not any(word in status for word in _REVIEW_WORDS),
    }


def format_angle(angle: Optional[float]) -> str:
    return "--" if angle is None else f"{angle:.1f}°"


def _read_json_file(path: str, default: Any) -> Any:
    if not os.path.isfile(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json_file(path: str, payload: Any) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Clinician Registration & Backward-Compatible Authentication
# ---------------------------------------------------------------------------
def _make_salted_hash(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    use_salt = salt or secrets.token_hex(16)
    digest = hashlib.sha256(f"{use_salt}:{password}".encode("utf-8")).hexdigest()
    return use_salt, f"{use_salt}${digest}"


def _verify_doctor_record_password(password: str, rec: Dict[str, Any]) -> bool:
    stored_hash = str(rec.get("password_hash") or rec.get("hash") or "").strip()
    separate_salt = str(rec.get("salt") or "").strip()
    legacy_plain = str(rec.get("password") or "").strip()

    if stored_hash and "$" in stored_hash:
        salt_part, digest_part = stored_hash.split("$", 1)
        candidates = (
            hashlib.sha256(f"{salt_part}:{password}".encode("utf-8")).hexdigest(),
            hashlib.sha256(f"{salt_part}{password}".encode("utf-8")).hexdigest(),
            hashlib.sha256(f"{password}{salt_part}".encode("utf-8")).hexdigest(),
        )
        for cand in candidates:
            if secrets.compare_digest(cand.lower(), digest_part.lower()):
                return True

    if stored_hash and separate_salt:
        candidates = [
            hashlib.sha256(f"{separate_salt}{password}".encode("utf-8")).hexdigest(),
            hashlib.sha256(f"{separate_salt}:{password}".encode("utf-8")).hexdigest(),
            hashlib.sha256(f"{password}{separate_salt}".encode("utf-8")).hexdigest(),
        ]
        try:
            pbkdf2_hex = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                separate_salt.encode("utf-8"),
                100_000,
            ).hex()
            candidates.append(pbkdf2_hex)
        except Exception:
            pass
        for cand in candidates:
            if secrets.compare_digest(cand.lower(), stored_hash.lower()):
                return True

    if stored_hash:
        sha_only = hashlib.sha256(password.encode("utf-8")).hexdigest()
        if secrets.compare_digest(sha_only.lower(), stored_hash.lower()):
            return True
        if secrets.compare_digest(password, stored_hash):
            return True

    if legacy_plain:
        sha_only = hashlib.sha256(password.encode("utf-8")).hexdigest()
        if secrets.compare_digest(password, legacy_plain) or secrets.compare_digest(
            sha_only.lower(), legacy_plain.lower()
        ):
            return True

    return False


def _load_doctors_map() -> Dict[str, Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {}
    for db_path in (LEGACY_DOCTORS_DB_PATH, DOCTORS_DB_PATH):
        raw = _read_json_file(db_path, None)
        if isinstance(raw, dict):
            source_map = raw.get("doctors") if isinstance(raw.get("doctors"), dict) else raw
            for k, v in source_map.items():
                if isinstance(v, dict):
                    orig_uname = str(v.get("username") or k).strip()
                    if not orig_uname:
                        continue
                    rec = dict(v)
                    rec.setdefault("username", orig_uname)
                    merged[orig_uname.lower()] = rec
        elif isinstance(raw, list):
            for v in raw:
                if isinstance(v, dict) and v.get("username"):
                    orig_uname = str(v["username"]).strip()
                    rec = dict(v)
                    rec["username"] = orig_uname
                    merged[orig_uname.lower()] = rec
    return merged


def _save_doctors_map(doctors_by_lower: Dict[str, Dict[str, Any]]) -> None:
    out: Dict[str, Dict[str, Any]] = {}
    for low_key, rec in doctors_by_lower.items():
        disp_key = str(rec.get("username") or low_key).strip() or low_key
        out[disp_key] = rec
    _write_json_file(DOCTORS_DB_PATH, out)


def register_doctor(
    username: str,
    password: str,
    full_name: str = "",
    license_id: str = "",
    specialty: str = "Physiotherapy & Rehabilitation",
    clinic: str = "WETRAT Clinical Center",
    **_kwargs,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    raw_uname = (username or "").strip()
    low_uname = raw_uname.lower()
    pwd = (password or "").strip()

    if len(raw_uname) < 3:
        return False, "Doctor username must be at least 3 characters.", None
    if len(pwd) < 4:
        return False, "Password must be at least 4 characters.", None

    doctors = _load_doctors_map()
    if low_uname in doctors:
        return False, f"Doctor username '{raw_uname}' already exists. Please Sign In.", None

    display_name = (full_name or "").strip() or f"Dr. {raw_uname}"
    salt, salted_hash = _make_salted_hash(pwd)
    record: Dict[str, Any] = {
        "username": raw_uname,
        "full_name": display_name,
        "license_id": (license_id or "").strip() or "REG-CLINICIAN",
        "specialty": (specialty or "").strip() or "Physiotherapy & Rehabilitation",
        "clinic": (clinic or "").strip() or "WETRAT Clinical Center",
        "salt": salt,
        "password_hash": salted_hash,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    doctors[low_uname] = record
    _save_doctors_map(doctors)

    safe_record = {
        k: v for k, v in record.items() if k not in ("password_hash", "salt", "password", "hash")
    }
    return True, f"Doctor account created for {display_name}.", safe_record


def authenticate_doctor(username: str, password: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    raw_uname = (username or "").strip()
    low_uname = raw_uname.lower()
    pwd = (password or "").strip()

    if not raw_uname or not pwd:
        return False, "Please enter both Doctor Username and Password.", None

    doctors = _load_doctors_map()
    rec = doctors.get(low_uname)
    if not rec:
        return False, f"Doctor account '{raw_uname}' was not found.", None

    if not _verify_doctor_record_password(pwd, rec):
        return False, "Incorrect password for this doctor account.", None

    safe_record = {
        k: v for k, v in rec.items() if k not in ("password_hash", "salt", "password", "hash")
    }
    safe_record.setdefault("username", raw_uname)
    safe_record.setdefault("full_name", f"Dr. {safe_record['username']}")
    safe_record.setdefault("specialty", "Physiotherapy & Rehabilitation")
    safe_record.setdefault("clinic", "WETRAT Clinical Center")
    safe_record.setdefault("license_id", "--")
    return True, f"Welcome back, {safe_record['full_name']}.", safe_record


# ---------------------------------------------------------------------------
# Patient Roster & Active Patient Tracking
# ---------------------------------------------------------------------------
def set_active_patient(user_data: Optional[Dict[str, Any]]) -> None:
    if isinstance(user_data, dict):
        _write_json_file(ACTIVE_PATIENT_PATH, user_data)


def get_active_patient() -> Dict[str, Any]:
    raw = _read_json_file(ACTIVE_PATIENT_PATH, {})
    return raw if isinstance(raw, dict) else {}


def load_all_patients() -> List[Dict[str, Any]]:
    patients_by_user: Dict[str, Dict[str, Any]] = {}

    for db_path in (USERS_DB_PATH, PATIENTS_DB_PATH):
        raw = _read_json_file(db_path, None)
        if isinstance(raw, dict):
            for k, v in raw.items():
                if isinstance(v, dict):
                    uname = str(v.get("username") or k).strip()
                    if not uname:
                        continue
                    key = uname.lower()
                    patients_by_user[key] = {
                        "username": uname,
                        "full_name": str(v.get("full_name") or v.get("name") or uname),
                        "gender": str(v.get("gender") or "--"),
                        "dob": str(v.get("dob") or "--"),
                        "height_cm": str(v.get("height_cm") or v.get("height") or "--"),
                        "weight_kg": str(v.get("weight_kg") or v.get("weight") or "--"),
                    }
        elif isinstance(raw, list):
            for v in raw:
                if isinstance(v, dict) and v.get("username"):
                    uname = str(v["username"]).strip()
                    key = uname.lower()
                    patients_by_user[key] = {
                        "username": uname,
                        "full_name": str(v.get("full_name") or v.get("name") or uname),
                        "gender": str(v.get("gender") or "--"),
                        "dob": str(v.get("dob") or "--"),
                        "height_cm": str(v.get("height_cm") or v.get("height") or "--"),
                        "weight_kg": str(v.get("weight_kg") or v.get("weight") or "--"),
                    }

    for _ex_name, csv_path in TRIAL_CSV_SOURCES:
        if not os.path.isfile(csv_path):
            continue
        try:
            with open(csv_path, "r", encoding="utf-8", errors="ignore") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if not isinstance(row, dict):
                        continue
                    uname = str(row.get("Patient") or row.get("Username") or "").strip()
                    if uname and uname.lower() not in patients_by_user:
                        patients_by_user[uname.lower()] = {
                            "username": uname,
                            "full_name": uname,
                            "gender": "--",
                            "dob": "--",
                            "height_cm": "--",
                            "weight_kg": "--",
                        }
        except Exception:
            continue

    active = get_active_patient()
    if active.get("username"):
        a_uname = str(active["username"]).strip()
        if a_uname.lower() not in patients_by_user:
            patients_by_user[a_uname.lower()] = {
                "username": a_uname,
                "full_name": str(active.get("full_name") or a_uname),
                "gender": str(active.get("gender") or "--"),
                "dob": str(active.get("dob") or "--"),
                "height_cm": str(active.get("height_cm") or "--"),
                "weight_kg": str(active.get("weight_kg") or "--"),
            }

    return sorted(patients_by_user.values(), key=lambda p: p["username"].lower())


def stamp_untagged_csv_rows(username: Optional[str] = None) -> None:
    active = get_active_patient()
    tag = (username or active.get("username") or "").strip()
    if not tag:
        return

    for _ex_name, csv_path in TRIAL_CSV_SOURCES:
        if not os.path.isfile(csv_path):
            continue
        try:
            with open(csv_path, "r", encoding="utf-8", errors="ignore", newline="") as f:
                reader = csv.DictReader(f)
                fieldnames = list(reader.fieldnames or [])
                if not fieldnames:
                    continue
                rows = list(reader)

            if "Patient" not in fieldnames:
                fieldnames.append("Patient")

            changed = False
            for r in rows:
                if not str(r.get("Patient") or "").strip():
                    r["Patient"] = tag
                    changed = True

            if changed:
                with open(csv_path, "w", encoding="utf-8", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(rows)
        except Exception:
            continue


# ---------------------------------------------------------------------------
# Prescriptions, Assigned Exercises & Doctor Recommendations
# ---------------------------------------------------------------------------
def _normalize_protocol_item(item: Dict[str, Any]) -> Dict[str, Any]:
    title = str(item.get("exercise") or item.get("name") or "Single-Leg Stance").strip()
    rule_txt = str(
        item.get("rule") or item.get("rules") or "Maintain proper posture alignment"
    ).strip()
    return {
        "key": EXERCISE_KEY_MAP.get(title, "sls"),
        "name": title,
        "exercise": title,
        "enabled": bool(item.get("enabled", True)),
        "sets": max(1, int(_safe_float(item.get("sets"), 3.0))),
        "target": str(item.get("target") or "Standard Target").strip(),
        "rule": rule_txt,
        "rules": rule_txt,
    }


def _load_prescriptions_db() -> Dict[str, Any]:
    raw = _read_json_file(PRESCRIPTIONS_DB_PATH, {})
    return raw if isinstance(raw, dict) else {}


def _save_prescriptions_db(data: Dict[str, Any]) -> None:
    _write_json_file(PRESCRIPTIONS_DB_PATH, data)


def get_patient_protocol(username: str) -> List[Dict[str, Any]]:
    key = (username or "").strip().lower()
    db = _load_prescriptions_db()
    entry = db.get(key) if isinstance(db.get(key), dict) else {}
    proto = entry.get("protocol")
    if isinstance(proto, list) and proto:
        return [_normalize_protocol_item(p) for p in proto if isinstance(p, dict)]
    return [_normalize_protocol_item(item) for item in DEFAULT_PROTOCOL]


def save_patient_protocol(
    username: str,
    protocol: List[Dict[str, Any]],
    assigned_by: str = "Attending Clinician",
    note: str = "",
) -> None:
    key = (username or "").strip().lower()
    if not key:
        return
    normalized = [_normalize_protocol_item(p) for p in protocol if isinstance(p, dict)]
    db = _load_prescriptions_db()
    entry = db.get(key) if isinstance(db.get(key), dict) else {}
    entry["protocol"] = normalized
    entry["assigned_by"] = assigned_by
    entry["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db[key] = entry
    _save_prescriptions_db(db)
    if note and note.strip():
        save_doctor_recommendation(key, note.strip(), doctor_name=assigned_by)


def get_doctor_recommendations(username: str) -> List[Dict[str, Any]]:
    key = (username or "").strip().lower()
    db = _load_prescriptions_db()
    entry = db.get(key) if isinstance(db.get(key), dict) else {}
    recs = entry.get("recommendations")
    if not isinstance(recs, list):
        return []
    out: List[Dict[str, Any]] = []
    for r in recs:
        if isinstance(r, dict):
            note_val = str(r.get("note") or r.get("text") or "").strip()
            doc_val = str(r.get("doctor") or r.get("doctor_name") or "Attending Clinician").strip()
            focus_val = str(r.get("focus") or r.get("focus_exercise") or "General Rehabilitation").strip()
            ts_val = str(r.get("timestamp") or r.get("date") or "").strip()
            out.append(
                {
                    "timestamp": ts_val,
                    "date": ts_val,
                    "doctor": doc_val,
                    "doctor_name": doc_val,
                    "focus": focus_val,
                    "focus_exercise": focus_val,
                    "note": note_val,
                    "text": note_val,
                }
            )
    return out


def save_doctor_recommendation(
    username: str,
    note_text: str,
    doctor_name: str = "Attending Clinician",
    focus_exercise: str = "General Rehabilitation",
    **_kwargs,
) -> None:
    key = (username or "").strip().lower()
    cleaned = (note_text or _kwargs.get("note") or "").strip()
    if not key or not cleaned:
        return
    doc_disp = (doctor_name or _kwargs.get("doctor") or "Attending Clinician").strip()
    focus_disp = (focus_exercise or _kwargs.get("focus") or "General Rehabilitation").strip()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    db = _load_prescriptions_db()
    entry = db.get(key) if isinstance(db.get(key), dict) else {}
    recs = entry.get("recommendations") if isinstance(entry.get("recommendations"), list) else []
    recs.insert(
        0,
        {
            "timestamp": now_str,
            "date": now_str,
            "doctor": doc_disp,
            "doctor_name": doc_disp,
            "focus": focus_disp,
            "focus_exercise": focus_disp,
            "note": cleaned,
            "text": cleaned,
        },
    )
    entry["recommendations"] = recs[:30]
    db[key] = entry
    _save_prescriptions_db(db)


def _count_patient_exercise_completions(username: str) -> Dict[str, int]:
    target = (username or "").strip().lower()
    counts: Dict[str, int] = {ex: 0 for ex, _ in TRIAL_CSV_SOURCES}
    for ex_name, csv_path in TRIAL_CSV_SOURCES:
        if not os.path.isfile(csv_path):
            continue
        try:
            with open(csv_path, "r", encoding="utf-8", errors="ignore") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if not isinstance(row, dict):
                        continue
                    row_user = str(row.get("Patient") or row.get("Username") or "").strip().lower()
                    if row_user and target and row_user != target:
                        continue
                    counts[ex_name] = counts.get(ex_name, 0) + 1
        except Exception:
            continue
    return counts


def get_patient_assigned_exercises(username: str) -> List[Dict[str, Any]]:
    db = _load_prescriptions_db()
    key = (username or "").strip().lower()
    entry = db.get(key) if isinstance(db.get(key), dict) else {}
    assigned_by = str(entry.get("assigned_by") or "Assigned Clinician")
    updated_at = str(entry.get("updated_at") or "Current Plan")

    protocol = get_patient_protocol(username)
    counts = _count_patient_exercise_completions(username)
    assigned: List[Dict[str, Any]] = []

    for item in protocol:
        if not isinstance(item, dict) or item.get("enabled", True) is False:
            continue
        ex_name = str(item.get("exercise") or item.get("name") or "").strip()
        if not ex_name:
            continue
        target_sets = max(1, int(_safe_float(item.get("sets"), 3.0)))
        done = counts.get(ex_name, 0)
        if done >= target_sets:
            status = "COMPLETED"
        elif done > 0:
            status = "IN PROGRESS"
        else:
            status = "ASSIGNED"

        rule_txt = str(item.get("rule") or item.get("rules") or "Maintain proper posture alignment")
        assigned.append(
            {
                "key": EXERCISE_KEY_MAP.get(ex_name, "sls"),
                "name": ex_name,
                "exercise": ex_name,
                "sets": target_sets,
                "target": str(item.get("target") or "Standard Target"),
                "rule": rule_txt,
                "rules": rule_txt,
                "completed_count": done,
                "status": status,
                "assigned_by": assigned_by,
                "updated_at": updated_at,
            }
        )
    return assigned


# ---------------------------------------------------------------------------
# Comprehensive Clinical Summary for Doctor Dashboard & PDF Export
# ---------------------------------------------------------------------------
def build_patient_clinical_summary(
    patient_or_username: Any,
    is_primary: bool = False,
    **_kwargs,
) -> Dict[str, Any]:
    if isinstance(patient_or_username, dict):
        patient = dict(patient_or_username)
        username = str(patient.get("username") or "").strip()
    else:
        username = str(patient_or_username or "").strip()
        patient = {"username": username, "full_name": username}
        for p in load_all_patients():
            if p["username"].lower() == username.lower():
                patient = dict(p)
                break

    target = username.lower()
    trials: List[Dict[str, Any]] = []

    for ex_name, csv_path in TRIAL_CSV_SOURCES:
        if not os.path.isfile(csv_path):
            continue
        try:
            with open(csv_path, "r", encoding="utf-8", errors="ignore") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if not isinstance(row, dict):
                        continue
                    row_user = str(row.get("Patient") or row.get("Username") or "").strip().lower()
                    if row_user:
                        if target and row_user != target:
                            continue
                    elif not is_primary and target:
                        continue

                    raw_dt = str(
                        row.get("Date and time") or row.get("Timestamp") or row.get("Date") or "--"
                    ).strip()
                    side = str(row.get("Facing direction") or row.get("Walking direction") or row.get("Foot / Side") or "RIGHT").strip()

                    vals = read_trial_row(ex_name, row)
                    if ex_name == "Bodyweight Squat":
                        reps_hold = f"Rep #{vals['rep']}"
                    elif ex_name == "Walking Posture":
                        reps_hold = f"{vals['steps']} steps"
                    else:
                        reps_hold = f"{vals['hold_s']:.1f}s hold"
                    peak_angle = format_angle(vals["angle"])
                    angle_val = round(vals["angle"] or 0.0, 1)
                    passed = vals["passed"]
                    trials.append(
                        {
                            "date": raw_dt.split(" ")[0],
                            "datetime": raw_dt,
                            "raw_dt": raw_dt,
                            "exercise": ex_name,
                            "reps_hold": reps_hold,
                            "metric": reps_hold,
                            "peak_angle": peak_angle,
                            "angle_val": angle_val,
                            "side": side,
                            "status": "PASS" if passed else "REVIEW",
                        }
                    )
        except Exception:
            continue

    trials.sort(key=lambda r: r["raw_dt"], reverse=True)
    total_sessions = len(trials)
    pass_cnt = sum(1 for t in trials if t["status"] == "PASS")
    alerts_cnt = total_sessions - pass_cnt
    acc_pct = round((pass_cnt / total_sessions) * 100.0, 1) if total_sessions else 0.0

    chrono = list(reversed(trials[-12:]))
    acc_series: List[float] = []
    angle_series: List[float] = []
    running_pass = 0
    for idx, t in enumerate(chrono, start=1):
        if t["status"] == "PASS":
            running_pass += 1
        acc_series.append(round((running_pass / idx) * 100.0, 1))
        angle_series.append(float(t["angle_val"]))

    protocol = get_patient_protocol(username)
    active_proto_cnt = sum(1 for p in protocol if isinstance(p, dict) and p.get("enabled", True))

    return {
        "patient": patient,
        "total_sessions": total_sessions,
        "accuracy_pct": acc_pct,
        "active_protocol_count": active_proto_cnt,
        "posture_alerts": alerts_cnt,
        "acc_series": acc_series,
        "angle_series": angle_series,
        "protocol": protocol,
        "recommendations": get_doctor_recommendations(username),
        "trials": trials,
    }


def export_patient_clinical_pdf(
    output_path: str,
    doctor_info: Dict[str, Any],
    summary: Dict[str, Any],
) -> Tuple[bool, str]:
    patient = summary.get("patient", {})
    trials = summary.get("trials", [])
    protocol = summary.get("protocol", [])
    lines: List[str] = [
        "WETRAT POSTURE COACH - CLINICAL REHABILITATION REPORT",
        "=" * 64,
        f"Patient: {patient.get('full_name', patient.get('username', 'Patient'))} (@{patient.get('username', '')})",
        f"Vitals: Gender={patient.get('gender', '--')} | DOB={patient.get('dob', '--')} | Height={patient.get('height_cm', '--')} cm | Weight={patient.get('weight_kg', '--')} kg",
        f"Generated By: {doctor_info.get('full_name', 'Clinician')} on {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"Total Sessions: {summary.get('total_sessions', 0)} | Accuracy: {summary.get('accuracy_pct', 0)}% | Alerts: {summary.get('posture_alerts', 0)}",
        "",
        "DOCTOR ASSIGNED EXERCISE PROTOCOL:",
    ]
    for p in protocol:
        if isinstance(p, dict) and p.get("enabled", True):
            ex_label = p.get("exercise") or p.get("name") or ""
            r_label = p.get("rule") or p.get("rules") or ""
            lines.append(
                f"  - {ex_label}: {p.get('sets', 3)} sets x {p.get('target', '')} ({r_label})"
            )
    lines.append("")
    lines.append("RECENT SESSION HISTORY:")
    for t in trials[:35]:
        lines.append(
            f"  {t.get('raw_dt', t.get('date', ''))} | {t.get('exercise', '')} | {t.get('reps_hold', '')} | {t.get('peak_angle', '')} | {t.get('status', '')}"
        )

    try:
        page_lines = lines[:48]
        escaped = [
            ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            for ln in page_lines
        ]
        stream_cmds = ["BT", "/F1 9 Tf", "40 750 Td", "14 TL"]
        for ln in escaped:
            stream_cmds.append(f"({ln}) Tj T*")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

        objs = [
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
            f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("ascii") + stream_bytes + b"\nendstream\nendobj\n",
            b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        ]
        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objs:
            offsets.append(len(pdf))
            pdf.extend(obj)
        xref_pos = len(pdf)
        pdf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
        for off in offsets[1:]:
            pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        pdf.extend(
            f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        with open(output_path, "wb") as f:
            f.write(pdf)
        return True, f"Clinical PDF exported to:\n{output_path}"
    except Exception as exc:
        return False, f"Failed to write PDF: {exc}"
