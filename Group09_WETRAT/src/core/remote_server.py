# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - FLASK REMOTE SERVER & CLOUDFLARE TUNNEL CONTROLLER
=========================================================================
- Uses Python's single-threaded `wsgiref.simple_server` to serve the Flask
  remote dashboard without spawning per-request OS threads alongside Tkinter/X11.
- Uses pure non-blocking socket inspection (never `fork()`/`subprocess`) to
  detect the LAN IP so Ubuntu X11/audio mutexes remain completely safe.
"""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from flask import Flask, jsonify, render_template, request

from core.live_telemetry_bridge import TELEMETRY_BRIDGE
from gui.doctor_storage import (
    PROJECT_ROOT,
    TRIAL_CSV_SOURCES,
    _safe_float,
    get_doctor_recommendations,
    get_patient_assigned_exercises,
    project_path,
)

REMOTE_CONFIG_PATH = project_path("remote_share_config.json")
TEMPLATES_DIR = os.path.join(PROJECT_ROOT, "templates")
DEFAULT_PORT = 5000

_CACHED_LAN_IP: str = ""
_CACHED_LAN_IP_TS: float = 0.0


class _QuietWSGIHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class _ReusableWSGIServer(WSGIServer):
    allow_reuse_address = True


def get_local_lan_ip() -> str:
    """Returns the local Wi-Fi/LAN IPv4 using pure sockets (no subprocess fork)."""
    global _CACHED_LAN_IP, _CACHED_LAN_IP_TS
    now = time.time()
    if _CACHED_LAN_IP and (now - _CACHED_LAN_IP_TS) < 30.0:
        return _CACHED_LAN_IP

    detected_ip = ""
    for target in (("8.8.8.8", 80), ("1.1.1.1", 80), ("192.168.1.1", 80)):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.25)
            sock.connect(target)
            ip = sock.getsockname()[0]
            sock.close()
            if ip and not ip.startswith("127."):
                detected_ip = ip
                break
        except Exception:
            continue

    if not detected_ip:
        try:
            host_ip = socket.gethostbyname(socket.gethostname())
            if host_ip and not host_ip.startswith("127."):
                detected_ip = host_ip
        except Exception:
            pass

    _CACHED_LAN_IP = detected_ip or "127.0.0.1"
    _CACHED_LAN_IP_TS = now
    return _CACHED_LAN_IP


def _load_or_create_api_key() -> str:
    if os.path.isfile(REMOTE_CONFIG_PATH):
        try:
            with open(REMOTE_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("api_key"):
                return str(data["api_key"]).strip()
        except Exception:
            pass

    new_key = secrets.token_urlsafe(24)
    _save_api_key(new_key)
    return new_key


def _save_api_key(api_key: str) -> None:
    try:
        with open(REMOTE_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"api_key": api_key, "port": DEFAULT_PORT}, f, indent=2)
    except Exception:
        pass


def _load_patient_records_for_web(username: str) -> Dict[str, Any]:
    """Reads all recorded CSV trials, doctor-assigned exercises & recommendations."""
    target = (username or "").strip().lower()
    trials: List[Dict[str, Any]] = []
    total_reps_accum = 0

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

                    raw_dt = str(
                        row.get("Date and time") or row.get("Timestamp") or row.get("Date") or "--"
                    ).strip()
                    side_mode = str(row.get("Facing direction") or row.get("Foot / Side") or "RIGHT").strip()

                    if ex_name == "Single-Leg Stance":
                        valid_dur = _safe_float(
                            row.get("Correct-posture duration (s)")
                            or row.get("Hold duration (s)")
                            or row.get("Duration (s)"),
                            0.0,
                        )
                        tot_dur = _safe_float(row.get("Total airborne duration (s)"), valid_dur)
                        disp_dur = valid_dur if valid_dur > 0.0 else tot_dur
                        ang = _safe_float(row.get("Max spine tilt (deg)"), 4.0)
                        result_txt = f"{disp_dur:.1f}s hold"
                        angle_txt = f"{ang:.1f}° tilt"
                        norm_angle = round(ang, 1)
                        assessment_default = "Good Balance" if ang <= 10.0 else "Elevated Sway"
                    elif ex_name == "Bodyweight Squat":
                        rep_n = int(_safe_float(row.get("Rep number"), 1.0))
                        ang = _safe_float(row.get("Peak knee flexion (deg)"), 85.0)
                        total_reps_accum += 1
                        result_txt = f"Rep #{rep_n}"
                        angle_txt = f"{ang:.1f}° knee"
                        norm_angle = round(ang, 1)
                        assessment_default = "Optimal Depth" if ang >= 80.0 else "Shallow Squat"
                    elif ex_name == "Plank Hold":
                        valid_dur = _safe_float(
                            row.get("Correct-posture duration (s)")
                            or row.get("Hold duration (s)")
                            or row.get("Duration (s)"),
                            0.0,
                        )
                        tot_dur = _safe_float(row.get("Total hold duration (s)"), valid_dur)
                        disp_dur = valid_dur if valid_dur > 0.0 else tot_dur
                        ang = _safe_float(row.get("Mean body angle (deg)"), 178.0)
                        result_txt = f"{disp_dur:.1f}s hold"
                        angle_txt = f"{ang:.1f}° line"
                        norm_angle = round(ang, 1)
                        assessment_default = "Aligned Core" if 166.0 <= ang <= 194.0 else "Hip Sag / Pike"
                    else:
                        steps = int(_safe_float(row.get("Steps") or row.get("Step count"), 0.0))
                        ang = _safe_float(row.get("Mean spine tilt (deg)"), 3.5)
                        total_reps_accum += max(1, steps)
                        result_txt = f"{steps} steps"
                        angle_txt = f"{ang:.1f}° tilt"
                        norm_angle = round(ang, 1)
                        assessment_default = "Steady Gait" if ang <= 10.0 else "Forward Lean"

                    status_raw = str(row.get("Status") or "PASS").strip()
                    passed = (
                        "PASS" in status_raw.upper()
                        or "VALID" in status_raw.upper()
                        or "GOOD" in status_raw.upper()
                    )
                    trials.append(
                        {
                            "raw_dt": raw_dt,
                            "exercise": ex_name,
                            "result": result_txt,
                            "angle": angle_txt,
                            "angle_num": norm_angle,
                            "side": side_mode,
                            "status": "PASS" if passed else "REVIEW",
                            "assessment": assessment_default if passed else f"Review ({assessment_default})",
                        }
                    )
        except Exception:
            continue

    trials.sort(key=lambda r: r["raw_dt"], reverse=True)
    sls_cnt = sum(1 for t in trials if t["exercise"] == "Single-Leg Stance")
    sq_cnt = sum(1 for t in trials if t["exercise"] == "Bodyweight Squat")
    pl_cnt = sum(1 for t in trials if t["exercise"] == "Plank Hold")
    wk_cnt = sum(1 for t in trials if t["exercise"] == "Walking Posture")
    pass_cnt = sum(1 for t in trials if t["status"] == "PASS")
    review_cnt = len(trials) - pass_cnt
    acc = round((pass_cnt / len(trials)) * 100.0, 1) if trials else 0.0

    assigned_exercises = get_patient_assigned_exercises(username)
    doctor_recs = get_doctor_recommendations(username)

    return {
        "total_sessions": len(trials),
        "total_reps": total_reps_accum if total_reps_accum > 0 else sq_cnt,
        "balance_holds": sls_cnt + pl_cnt,
        "accuracy_pct": acc,
        "pass_count": pass_cnt,
        "review_count": review_cnt,
        "by_exercise": {
            "Single-Leg Stance": sls_cnt,
            "Bodyweight Squat": sq_cnt,
            "Plank Hold": pl_cnt,
            "Walking Posture": wk_cnt,
        },
        "assigned_exercises": assigned_exercises,
        "doctor_recommendations": doctor_recs,
        "trials": trials[:60],
    }


class RemoteShareManager:
    """Controls the local Flask WSGI server and Cloudflare Tunnel (`cloudflared`)."""

    def __init__(self, port: int = DEFAULT_PORT) -> None:
        self.port = port
        self.api_key: str = _load_or_create_api_key()
        self._server_started: bool = False
        self._server_thread: Optional[threading.Thread] = None
        self._httpd: Optional[WSGIServer] = None

        self._cf_proc: Optional[subprocess.Popen] = None
        self._cf_thread: Optional[threading.Thread] = None
        self._cf_public_base: str = ""
        self._cf_status: str = "Stopped"
        self._lock = threading.Lock()

        self.app = self._create_flask_app()

    def _is_authorized(self) -> bool:
        provided = (request.args.get("key") or request.headers.get("X-API-Key") or "").strip()
        return bool(provided) and secrets.compare_digest(provided, self.api_key)

    def _create_flask_app(self) -> Flask:
        log = logging.getLogger("werkzeug")
        log.setLevel(logging.ERROR)

        app = Flask(__name__, template_folder=TEMPLATES_DIR)

        @app.route("/")
        def index():
            if not self._is_authorized():
                return (
                    "<body style='background:#090D16;color:#F87171;font-family:sans-serif;padding:40px;'>"
                    "<h2>401 Unauthorized — Missing or Invalid Share Key</h2>"
                    "<p style='color:#94A3B8;'>Ask the patient to share their full WETRAT Remote Link including <code>?key=...</code>.</p>"
                    "</body>",
                    401,
                )
            return render_template("patient_remote.html", api_key=self.api_key)

        @app.route("/api/dashboard")
        def api_dashboard():
            if not self._is_authorized():
                return jsonify({"error": "Unauthorized"}), 401
            patient = TELEMETRY_BRIDGE.get_patient()
            records = _load_patient_records_for_web(patient.get("username", ""))
            live = TELEMETRY_BRIDGE.get_live_snapshot()
            return jsonify(
                {
                    "patient": patient,
                    "records": records,
                    "presence": live["presence"],
                    "last_seen": live["last_seen"],
                }
            )

        @app.route("/api/live")
        def api_live():
            if not self._is_authorized():
                return jsonify({"error": "Unauthorized"}), 401
            return jsonify(TELEMETRY_BRIDGE.get_live_snapshot())

        return app

    def ensure_flask_running(self) -> None:
        with self._lock:
            if self._server_started:
                return
            self._server_started = True

        def _run():
            try:
                httpd = make_server(
                    "0.0.0.0",
                    self.port,
                    self.app,
                    server_class=_ReusableWSGIServer,
                    handler_class=_QuietWSGIHandler,
                )
                with self._lock:
                    self._httpd = httpd
                print(f"[WETRAT Remote] Dashboard server listening on http://0.0.0.0:{self.port}")
                httpd.serve_forever(poll_interval=0.25)
            except Exception as exc:
                print(f"[WETRAT Remote] Server notice: {exc}")

        self._server_thread = threading.Thread(target=_run, daemon=True, name="wetrat-wsgi-server")
        self._server_thread.start()

    def stop_server(self) -> None:
        with self._lock:
            httpd = self._httpd
            self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:
                pass

    def regenerate_key(self) -> str:
        with self._lock:
            self.api_key = secrets.token_urlsafe(24)
            _save_api_key(self.api_key)
            return self.api_key

    def get_same_network_url(self) -> str:
        self.ensure_flask_running()
        ip = get_local_lan_ip()
        return f"http://{ip}:{self.port}/?key={self.api_key}"

    def get_different_network_url(self) -> Tuple[str, str]:
        with self._lock:
            if self._cf_public_base:
                return self._cf_status, f"{self._cf_public_base}/?key={self.api_key}"
            return self._cf_status, ""

    def start_cloudflare_tunnel(self) -> Tuple[bool, str]:
        self.ensure_flask_running()
        cf_bin = shutil.which("cloudflared") or (
            "/usr/local/bin/cloudflared" if os.path.isfile("/usr/local/bin/cloudflared") else None
        )
        if not cf_bin:
            with self._lock:
                self._cf_status = "cloudflared not installed"
            return False, (
                "cloudflared is not installed yet.\n"
                "Run in terminal:\n"
                "wget -O /tmp/cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb && sudo dpkg -i /tmp/cloudflared.deb"
            )

        with self._lock:
            if self._cf_proc is not None and self._cf_proc.poll() is None:
                return True, "Cloudflare Tunnel is already running."
            self._cf_public_base = ""
            self._cf_status = "Connecting to Cloudflare..."

        def _tunnel_worker():
            try:
                proc = subprocess.Popen(
                    [cf_bin, "tunnel", "--url", f"http://127.0.0.1:{self.port}"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                with self._lock:
                    self._cf_proc = proc

                url_pattern = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")
                if proc.stdout is not None:
                    for line in proc.stdout:
                        m = url_pattern.search(line)
                        if m:
                            with self._lock:
                                self._cf_public_base = m.group(0)
                                self._cf_status = "Connected (HTTPS)"
                proc.wait()
            except Exception as exc:
                with self._lock:
                    self._cf_status = f"Error: {exc}"
            finally:
                with self._lock:
                    self._cf_public_base = ""
                    if self._cf_status == "Connected (HTTPS)":
                        self._cf_status = "Stopped"

        self._cf_thread = threading.Thread(target=_tunnel_worker, daemon=True, name="wetrat-cloudflared")
        self._cf_thread.start()
        time.sleep(0.2)
        return True, "Starting Cloudflare Tunnel..."

    def stop_cloudflare_tunnel(self) -> None:
        with self._lock:
            proc = self._cf_proc
            self._cf_proc = None
            self._cf_public_base = ""
            self._cf_status = "Stopped"
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


REMOTE_SHARE_MANAGER = RemoteShareManager(port=DEFAULT_PORT)
