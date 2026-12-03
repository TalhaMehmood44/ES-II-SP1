import hashlib
import json
import os
from typing import Dict, Optional, Tuple
from core.report_exporter import export_history_report, load_unified_trials

USERS_DB_PATH = "patients_db.json"


def _hash_pw(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _load_db() -> Dict[str, dict]:
    if not os.path.isfile(USERS_DB_PATH):
        return {}
    try:
        with open(USERS_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_db(db: Dict[str, dict]) -> None:
    with open(USERS_DB_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2)


def register_patient(
    username: str,
    password: str,
    full_name: str,
    gender: str,
    dob: str,
    height_cm: str,
    weight_kg: str,
) -> Tuple[bool, str, Optional[dict]]:
    uname = username.strip()
    if not uname or not password.strip():
        return False, "Username and password are required.", None

    db = _load_db()
    if uname.lower() in {k.lower() for k in db}:
        return False, "Username already exists. Please choose another or sign in.", None

    record = {
        "username": uname,
        "password_hash": _hash_pw(password.strip()),
        "profile": {
            "full_name": full_name.strip() or uname,
            "gender": gender.strip() or "-",
            "dob": dob.strip() or "-",
            "height_cm": height_cm.strip() or "-",
            "weight_kg": weight_kg.strip() or "-",
        },
    }
    db[uname] = record
    _save_db(db)
    return True, "Account created successfully.", record


def authenticate_patient(username: str, password: str) -> Tuple[bool, str, Optional[dict]]:
    uname = username.strip()
    db = _load_db()
    for key, rec in db.items():
        if key.lower() == uname.lower():
            if rec.get("password_hash") == _hash_pw(password.strip()):
                return True, "Login successful.", rec
            return False, "Incorrect password.", None
    return False, "Account not found. Please register first.", None


def load_exercise_history():
    return load_unified_trials("ALL")
