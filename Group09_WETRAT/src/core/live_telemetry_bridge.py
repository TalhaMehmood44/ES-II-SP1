# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - PRIVACY-SAFE TELEMETRY & LANDMARK BRIDGE
===============================================================
- Raw camera frames and facial pixels NEVER leave the local device.
- Streams ONLY anonymized body landmarks (indices 11..32) when the patient
  is actively inside an exercise screen.
- Tracks patient presence (`OFFLINE`, `ONLINE_STANDBY`, `EXERCISING`) so
  when a patient logs out, remote viewers see an OFFLINE / WAITING notice
  while still being able to inspect the patient's stats and records.
"""
from __future__ import annotations

import math
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np


def _angle_3pts(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    ba = a - b
    bc = c - b
    norm_ba = float(np.linalg.norm(ba))
    norm_bc = float(np.linalg.norm(bc))
    if norm_ba < 1e-6 or norm_bc < 1e-6:
        return 0.0
    cos_val = float(np.dot(ba, bc) / (norm_ba * norm_bc))
    cos_val = max(-1.0, min(1.0, cos_val))
    return round(math.degrees(math.acos(cos_val)), 1)


def _trunk_tilt_deg(shoulder_mid: np.ndarray, hip_mid: np.ndarray) -> float:
    dx = float(shoulder_mid[0] - hip_mid[0])
    dy = float(hip_mid[1] - shoulder_mid[1])
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return 0.0
    return round(abs(math.degrees(math.atan2(dx, max(1e-6, dy)))), 1)


class LiveTelemetryBridge:
    """Thread-safe state store shared between Tkinter GUI and Flask Remote Server."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._patient: Dict[str, Any] = {
            "username": "patient",
            "full_name": "Patient User",
            "gender": "--",
            "dob": "--",
            "height_cm": "--",
            "weight_kg": "--",
        }
        self._logged_in: bool = False
        self._exercise_active: bool = False
        self._exercise_name: str = "Offline"
        self._last_seen: str = "--"
        self._session_started_at: str = ""
        self._pose_detected: bool = False
        self._landmarks: List[Dict[str, float]] = []
        self._last_frame_ts: float = 0.0
        self._biomechanics: Dict[str, Any] = {
            "status": "OFFLINE",
            "trunk_angle_deg": 0.0,
            "knee_angle_deg": 0.0,
            "updated_at": "--",
        }

    def set_patient(self, user_data: Optional[Dict[str, Any]]) -> None:
        if not isinstance(user_data, dict):
            return
        with self._lock:
            self._patient = {
                "username": str(user_data.get("username") or "patient"),
                "full_name": str(user_data.get("full_name") or user_data.get("username") or "Patient User"),
                "gender": str(user_data.get("gender") or "--"),
                "dob": str(user_data.get("dob") or "--"),
                "height_cm": str(user_data.get("height_cm") or user_data.get("height") or "--"),
                "weight_kg": str(user_data.get("weight_kg") or user_data.get("weight") or "--"),
            }
            self._logged_in = True
            self._last_seen = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def set_logged_in(self, logged_in: bool) -> None:
        """
        Updates online/offline status without clearing `_patient` so remote
        viewers can still inspect historical stats after the patient logs out.
        """
        with self._lock:
            self._logged_in = bool(logged_in)
            if not self._logged_in:
                self._exercise_active = False
                self._exercise_name = "Offline"
                self._pose_detected = False
                self._landmarks = []
                self._last_seen = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self._biomechanics = {
                    "status": "OFFLINE",
                    "trunk_angle_deg": 0.0,
                    "knee_angle_deg": 0.0,
                    "updated_at": self._last_seen,
                }
            else:
                self._last_seen = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                if not self._exercise_active:
                    self._biomechanics["status"] = "STANDBY"

    def get_patient(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._patient)

    def set_exercise_mode(self, active: bool, exercise_name: str) -> None:
        with self._lock:
            if active:
                self._logged_in = True
                self._exercise_active = True
                self._exercise_name = exercise_name
                self._session_started_at = datetime.now().strftime("%H:%M:%S")
                self._last_seen = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self._biomechanics["status"] = "ACTIVE — WAITING FOR POSE"
            else:
                self._exercise_active = False
                self._exercise_name = exercise_name if self._logged_in else "Offline"
                self._pose_detected = False
                self._landmarks = []
                self._last_seen = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self._biomechanics = {
                    "status": "STANDBY" if self._logged_in else "OFFLINE",
                    "trunk_angle_deg": 0.0,
                    "knee_angle_deg": 0.0,
                    "updated_at": datetime.now().strftime("%H:%M:%S"),
                }

    def push_pose_frame(self, pose_frame: Any, frame_shape: Optional[tuple] = None) -> None:
        """Extracts privacy-filtered body landmarks (indices 11..32 only)."""
        with self._lock:
            if not self._logged_in or not self._exercise_active:
                return

        if pose_frame is None:
            with self._lock:
                self._pose_detected = False
            return

        detected = bool(getattr(pose_frame, "detected", getattr(pose_frame, "has_pose", True)))
        xy = getattr(pose_frame, "xy", None)
        vis = getattr(pose_frame, "vis", None)

        if not detected or xy is None:
            with self._lock:
                self._pose_detected = False
                self._landmarks = []
                self._biomechanics["status"] = "NO PERSON IN FRAME"
                self._biomechanics["updated_at"] = datetime.now().strftime("%H:%M:%S")
            return

        pts = np.asarray(xy, dtype=np.float32)
        if pts.ndim != 2 or pts.shape[0] < 33:
            return

        max_val = float(np.max(pts))
        if max_val > 2.0:
            if frame_shape is not None and len(frame_shape) >= 2:
                h_px, w_px = float(frame_shape[0]), float(frame_shape[1])
            else:
                w_px = max(640.0, float(np.max(pts[:, 0])) + 1.0)
                h_px = max(480.0, float(np.max(pts[:, 1])) + 1.0)
            pts = pts.copy()
            pts[:, 0] = np.clip(pts[:, 0] / max(1.0, w_px), 0.0, 1.0)
            pts[:, 1] = np.clip(pts[:, 1] / max(1.0, h_px), 0.0, 1.0)

        vis_arr = np.asarray(vis, dtype=np.float32) if vis is not None else np.ones(33, dtype=np.float32)

        sanitized: List[Dict[str, float]] = []
        for idx in range(33):
            if idx < 11:
                sanitized.append({"x": 0.0, "y": 0.0, "v": 0.0})
            else:
                v_score = float(vis_arr[idx]) if idx < len(vis_arr) else 1.0
                sanitized.append(
                    {
                        "x": round(float(pts[idx, 0]), 4),
                        "y": round(float(pts[idx, 1]), 4),
                        "v": round(v_score, 3),
                    }
                )

        sh_mid = 0.5 * (pts[11] + pts[12])
        hip_mid = 0.5 * (pts[23] + pts[24])
        trunk_deg = _trunk_tilt_deg(sh_mid, hip_mid)

        left_knee_deg = _angle_3pts(pts[23], pts[25], pts[27])
        right_knee_deg = _angle_3pts(pts[24], pts[26], pts[28])
        active_knee = round(min(left_knee_deg, right_knee_deg), 1)

        status_label = "GOOD POSTURE" if trunk_deg <= 12.0 else "TILT / FORM ALERT"

        with self._lock:
            self._pose_detected = True
            self._landmarks = sanitized
            self._last_frame_ts = time.time()
            self._last_seen = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._biomechanics = {
                "status": status_label,
                "trunk_angle_deg": trunk_deg,
                "knee_angle_deg": active_knee,
                "updated_at": datetime.now().strftime("%H:%M:%S"),
            }

    def get_live_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            stale = (time.time() - self._last_frame_ts) > 2.5 if self._last_frame_ts > 0 else True
            if not self._logged_in:
                presence = "OFFLINE"
            elif self._exercise_active:
                presence = "EXERCISING"
            else:
                presence = "ONLINE_STANDBY"

            return {
                "logged_in": self._logged_in,
                "presence": presence,
                "last_seen": self._last_seen,
                "exercise_active": self._logged_in and self._exercise_active,
                "exercise_name": self._exercise_name,
                "session_started_at": self._session_started_at,
                "pose_detected": self._logged_in and self._exercise_active and self._pose_detected and not stale,
                "landmarks": list(self._landmarks) if (self._logged_in and self._exercise_active and not stale) else [],
                "biomechanics": dict(self._biomechanics),
            }


TELEMETRY_BRIDGE = LiveTelemetryBridge()
_HOOK_INSTALLED = False


def install_pose_detector_hook() -> None:
    global _HOOK_INSTALLED
    if _HOOK_INSTALLED:
        return
    try:
        import single_leg_stance_coach as sls_mod

        pose_cls = getattr(sls_mod, "PoseDetector", None)
        if pose_cls is None or not hasattr(pose_cls, "detect"):
            return

        orig_detect = pose_cls.detect

        def _wrapped_detect(self, frame_bgr, *args, **kwargs):
            result = orig_detect(self, frame_bgr, *args, **kwargs)
            try:
                shape = frame_bgr.shape if hasattr(frame_bgr, "shape") else None
                TELEMETRY_BRIDGE.push_pose_frame(result, frame_shape=shape)
            except Exception:
                pass
            return result

        pose_cls.detect = _wrapped_detect
        _HOOK_INSTALLED = True
    except Exception:
        pass
