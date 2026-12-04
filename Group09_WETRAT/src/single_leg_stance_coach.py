# -*- coding: utf-8 -*-
"""
SINGLE-LEG STANCE COACH (SIDE-VIEW LEFT & RIGHT PROFILE) + SHARED ENGINE
========================================================================
- Evaluates single-leg balance from a sideways profile (LEFT or RIGHT facing).
- Tracks sagittal spine alignment (<= 5° ideal, <= 10° valid), lifted foot
  clearance, support-knee stability, and head-up gaze alignment.
- Provides shared CameraManager, PoseDetector, SpeechFeedback, and PoseFrame
  for all exercise modules.
"""
from __future__ import annotations

import csv
import glob
import math
import os
import queue
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

import cv2
import mediapipe as mp
import numpy as np

from core.settings import setting

# ---- Shared MediaPipe Pose Landmark Indices ----------------------------------
NOSE = 0
L_EAR, R_EAR = 7, 8
L_SH, R_SH = 11, 12
L_ELB, R_ELB = 13, 14
L_WRI, R_WRI = 15, 16
L_HIP, R_HIP = 23, 24
L_KNEE, R_KNEE = 25, 26
L_ANK, R_ANK = 27, 28
L_HEEL, R_HEEL = 29, 30
L_TOE, R_TOE = 31, 32

STANCE_TRACKED = [0, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32]
STANCE_SKELETON = [
    (11, 12), (11, 23), (12, 24), (23, 24),
    (11, 13), (13, 15), (12, 14), (14, 16),
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
]

# ---- Side-View Biomechanical Thresholds --------------------------------------
STANCE_CSV_PATH = "single_leg_stance_trials.csv"
MIN_VISIBILITY = 0.50
MIN_STANDING_SPAN = 0.34

SPINE_IDEAL_DEG = setting("exercises.single_leg_stance.ideal_spine_tilt_deg", 5.0)  # <= 5° from vertical = ideal upright
SPINE_MAX_DEG = setting("exercises.single_leg_stance.max_spine_tilt_deg", 10.0)  # > 10° forward/backward lean = posture alert
ANKLE_LIFT_MIN_NORM = setting("exercises.single_leg_stance.min_ankle_lift", 0.11)  # Minimum vertical ankle separation / torso length
KNEE_LIFT_MIN_DEG = setting("exercises.single_leg_stance.min_lifted_knee_deg", 32.0)  # Minimum lifted knee flexion if foot tucked back
SUPPORT_KNEE_MAX_DEG = setting("exercises.single_leg_stance.max_standing_knee_deg", 26.0)  # Standing leg must remain extended/stable
POSE_MIN_DETECTION = setting("pose.min_detection_confidence", 0.5)
POSE_MIN_TRACKING = setting("pose.min_tracking_confidence", 0.5)
MIN_VALID_TRIAL_SEC = setting("exercises.single_leg_stance.min_hold_sec", 1.5)  # Minimum valid airborne hold to log a trial


def clip(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def angle_3pts(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    v1 = a - b
    v2 = c - b
    n1 = float(np.linalg.norm(v1))
    n2 = float(np.linalg.norm(v2))
    if n1 < 1e-6 or n2 < 1e-6:
        return 180.0
    cos_t = clip(float(np.dot(v1, v2)) / (n1 * n2), -1.0, 1.0)
    return math.degrees(math.acos(cos_t))


@dataclass
class PoseFrame:
    xy: np.ndarray   # shape (33, 2), normalized [0, 1]
    vis: np.ndarray  # shape (33,), visibility [0, 1]
    ts: float = 0.0


from core.smart_camera import SmartCameraManager


from core.smart_camera import SmartCameraManager as CameraManager




class PoseDetector:
    """Supports both classic mp.solutions.pose and mp.tasks.vision.PoseLandmarker."""

    def __init__(self) -> None:
        self._mode = "none"
        self._pose = None
        self._landmarker = None
        self._start_ts_ms = int(time.perf_counter() * 1000)

        if hasattr(mp, "solutions") and hasattr(mp.solutions, "pose"):
            self._pose = mp.solutions.pose.Pose(
                static_image_mode=False,
                model_complexity=1,
                smooth_landmarks=True,
                enable_segmentation=False,
                min_detection_confidence=POSE_MIN_DETECTION,
                min_tracking_confidence=POSE_MIN_TRACKING,
            )
            self._mode = "solutions"
        else:
            task_path = self._find_task_model()
            if task_path:
                BaseOptions = mp.tasks.BaseOptions
                PoseLandmarker = mp.tasks.vision.PoseLandmarker
                PoseLandmarkerOptions = mp.tasks.vision.PoseLandmarkerOptions
                VisionRunningMode = mp.tasks.vision.RunningMode
                opts = PoseLandmarkerOptions(
                    base_options=BaseOptions(model_asset_path=task_path),
                    running_mode=VisionRunningMode.VIDEO,
                    num_poses=1,
                    min_pose_detection_confidence=POSE_MIN_DETECTION,
                    min_pose_presence_confidence=POSE_MIN_DETECTION,
                    min_tracking_confidence=POSE_MIN_TRACKING,
                )
                self._landmarker = PoseLandmarker.create_from_options(opts)
                self._mode = "tasks"

    @staticmethod
    def _find_task_model() -> Optional[str]:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        candidates = (
            glob.glob(os.path.join(base_dir, "*.task"))
            + glob.glob(os.path.join(base_dir, "**", "*.task"), recursive=True)
            + glob.glob("*.task")
        )
        return candidates[0] if candidates else None

    def detect(self, bgr_frame: np.ndarray, now: float) -> Optional[PoseFrame]:
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        if self._mode == "solutions" and self._pose is not None:
            res = self._pose.process(rgb)
            if not res.pose_landmarks:
                return None
            lms = res.pose_landmarks.landmark
            xy = np.array([[lm.x, lm.y] for lm in lms], dtype=np.float32)
            vis = np.array([getattr(lm, "visibility", 1.0) for lm in lms], dtype=np.float32)
            return PoseFrame(xy=xy, vis=vis, ts=now)

        if self._mode == "tasks" and self._landmarker is not None:
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts_ms = max(self._start_ts_ms + 1, int(now * 1000))
            self._start_ts_ms = ts_ms
            res = self._landmarker.detect_for_video(mp_img, ts_ms)
            if not res.pose_landmarks:
                return None
            lms = res.pose_landmarks[0]
            xy = np.array([[lm.x, lm.y] for lm in lms], dtype=np.float32)
            vis = np.array([getattr(lm, "visibility", 1.0) for lm in lms], dtype=np.float32)
            return PoseFrame(xy=xy, vis=vis, ts=now)

        return None

    def close(self) -> None:
        if self._pose is not None:
            try:
                self._pose.close()
            except Exception:
                pass
            self._pose = None
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:
                pass
            self._landmarker = None


class SpeechFeedback:
    """Non-blocking background TTS speaker for Ubuntu Linux."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._q: queue.Queue[Optional[str]] = queue.Queue(maxsize=2)
        self._stop = False
        self._last_spoken_t = -1e9
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled

    def speak_feedback(self, text: str, priority: int = 1, now: Optional[float] = None) -> bool:
        if not self.enabled or not text:
            return False
        t = time.perf_counter() if now is None else now
        min_gap = 2.2 if priority >= 2 else 3.8
        if (t - self._last_spoken_t) < min_gap:
            return False
        try:
            while not self._q.empty():
                self._q.get_nowait()
            self._q.put_nowait(text)
            self._last_spoken_t = t
            return True
        except queue.Full:
            return False

    def _worker(self) -> None:
        has_spd = shutil.which("spd-say") is not None
        has_espeak = shutil.which("espeak") is not None
        engine = None
        if not has_spd and not has_espeak:
            try:
                import pyttsx3
                engine = pyttsx3.init()
                engine.setProperty("rate", 168)
            except Exception:
                engine = None

        while not self._stop:
            try:
                msg = self._q.get(timeout=0.3)
            except queue.Empty:
                continue
            if msg is None:
                break
            try:
                if has_spd:
                    subprocess.run(["spd-say", "-w", msg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                elif has_espeak:
                    subprocess.run(["espeak", "-s", "165", msg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                elif engine is not None:
                    engine.say(msg)
                    engine.runAndWait()
            except Exception:
                pass

    def shutdown(self) -> None:
        self._stop = True
        try:
            self._q.put_nowait(None)
        except Exception:
            pass


def is_valid_standing_person(pf: Optional[PoseFrame]) -> bool:
    if pf is None:
        return False
    core = [L_SH, R_SH, L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK]
    if float(np.mean(pf.vis[core])) < MIN_VISIBILITY:
        return False
    sh_x = 0.5 * float(pf.xy[L_SH, 0] + pf.xy[R_SH, 0])
    sh_y = 0.5 * float(pf.xy[L_SH, 1] + pf.xy[R_SH, 1])
    ank_x = 0.5 * float(pf.xy[L_ANK, 0] + pf.xy[R_ANK, 0])
    ank_y = 0.5 * float(pf.xy[L_ANK, 1] + pf.xy[R_ANK, 1])
    dy = ank_y - sh_y
    dx = abs(ank_x - sh_x)
    # Body shape check (not a coaching threshold): the person must be tall enough in the frame
    # and more vertical than horizontal, i.e. standing.
    return dy >= MIN_STANDING_SPAN and dy > 1.25 * dx


@dataclass
class StanceMetrics:
    lifted_leg: str = "NONE"             # "LEFT", "RIGHT", or "NONE"
    facing_dir: str = "RIGHT"            # "LEFT" or "RIGHT" in mirrored display
    spine_angle_deg: Optional[float] = None
    signed_lean_deg: float = 0.0
    lifted_knee_deg: Optional[float] = None
    support_knee_deg: Optional[float] = None
    ankle_lift_norm: float = 0.0
    head_up_ok: bool = True


@dataclass
class StanceTrialRecord:
    trial_number: int
    timestamp: str
    lifted_leg: str
    facing_dir: str
    total_airborne_sec: float
    correct_hold_sec: float
    avg_spine_angle_deg: float
    status: str


class TrialCsvRecorder:
    FIELDS = [
        "Date and time",
        "Trial number",
        "Lifted leg",
        "Facing direction",
        "Total airborne (s)",
        "Valid upright hold (s)",
        "Average spine angle (deg)",
        "Status",
    ]

    def __init__(self, path: str = STANCE_CSV_PATH) -> None:
        self.path = path

    def write(self, rec: StanceTrialRecord) -> bool:
        try:
            exists = os.path.isfile(self.path)
            with open(self.path, "a", newline="", encoding="utf-8") as f:
                wr = csv.DictWriter(f, fieldnames=self.FIELDS)
                if not exists:
                    wr.writeheader()
                wr.writerow({
                    "Date and time": rec.timestamp,
                    "Trial number": rec.trial_number,
                    "Lifted leg": rec.lifted_leg,
                    "Facing direction": rec.facing_dir,
                    "Total airborne (s)": f"{rec.total_airborne_sec:.2f}",
                    "Valid upright hold (s)": f"{rec.correct_hold_sec:.2f}",
                    "Average spine angle (deg)": f"{rec.avg_spine_angle_deg:.1f}",
                    "Status": rec.status,
                })
            return True
        except OSError as exc:
            print(f"[stance_csv] write error: {exc}")
            return False


CsvRecorder = TrialCsvRecorder


class SingleLegStanceSession:
    """Side-View (LEFT & RIGHT profile) Single-Leg Stance Balance Coach."""

    def __init__(self, speech: SpeechFeedback, recorder: TrialCsvRecorder) -> None:
        self.speech = speech
        self.recorder = recorder
        self.trials: List[StanceTrialRecord] = []
        self.trial_count = 0

        self.facing_dir = "RIGHT"
        self.auto_direction = True
        self.lifted_leg = "NONE"

        self.airborne_duration_sec = 0.0
        self.correct_duration_sec = 0.0
        self.form_status = "UNVERIFIED"
        self.status_banner = "STAND SIDEWAYS TO CAMERA (2-3m BACK)"
        self.tip_text = "Stand sideways (LEFT or RIGHT profile), lift one foot off the floor, and keep spine upright."
        self.person_valid = False
        self.metrics = StanceMetrics()

        self._smooth_spine: Optional[float] = None
        self._spine_samples: List[float] = []
        self._active_leg: Optional[str] = None
        self._last_voice_t = -1e9
        self._last_voice_key = ""

    def _say(self, key: str, text: str, now: float, priority: int = 1, cooldown: float = 4.0) -> None:
        if key == self._last_voice_key and (now - self._last_voice_t) < cooldown:
            return
        if self.speech.speak_feedback(text, priority, now):
            self._last_voice_key = key
            self._last_voice_t = now

    def reset_trial(self) -> None:
        self.airborne_duration_sec = 0.0
        self.correct_duration_sec = 0.0
        self._spine_samples.clear()
        self._active_leg = None
        self.lifted_leg = "NONE"

    def compute_metrics(self, pf: PoseFrame, w: int, h: int, mirror: bool = True) -> StanceMetrics:
        m = StanceMetrics(facing_dir=self.facing_dir)

        def pt(idx: int) -> np.ndarray:
            x = (1.0 - float(pf.xy[idx, 0])) if mirror else float(pf.xy[idx, 0])
            return np.array([x * w, float(pf.xy[idx, 1]) * h], dtype=np.float64)

        p_sh = 0.5 * (pt(L_SH) + pt(R_SH))
        p_hip = 0.5 * (pt(L_HIP) + pt(R_HIP))
        torso_px = max(35.0, float(np.linalg.norm(p_sh - p_hip)))

        # Auto-detect sideways facing direction (LEFT or RIGHT on screen)
        if self.auto_direction:
            dir_score = 0.0
            if pf.vis[NOSE] >= 0.45:
                ear_x = 0.5 * (pt(L_EAR)[0] + pt(R_EAR)[0])
                dir_score += float(pt(NOSE)[0] - ear_x)
            toe_x = 0.5 * (pt(L_TOE)[0] + pt(R_TOE)[0])
            heel_x = 0.5 * (pt(L_HEEL)[0] + pt(R_HEEL)[0])
            dir_score += float(toe_x - heel_x)
            if abs(dir_score) > 10.0:
                self.facing_dir = "RIGHT" if dir_score > 0 else "LEFT"
        m.facing_dir = self.facing_dir
        sign = 1.0 if self.facing_dir == "RIGHT" else -1.0

        # Sagittal spine angle from vertical
        dx_spine = float(p_sh[0] - p_hip[0])
        dy_spine = max(1.0, float(p_hip[1] - p_sh[1]))
        raw_abs = math.degrees(math.atan2(abs(dx_spine), dy_spine))
        raw_signed = math.degrees(math.atan2(dx_spine * sign, dy_spine))
        if self._smooth_spine is None:
            self._smooth_spine = raw_abs
        else:
            self._smooth_spine = 0.45 * raw_abs + 0.55 * self._smooth_spine
        m.spine_angle_deg = self._smooth_spine
        m.signed_lean_deg = raw_signed

        # Head-up gaze check
        if pf.vis[NOSE] >= 0.45 and (pf.vis[L_EAR] >= 0.40 or pf.vis[R_EAR] >= 0.40):
            p_ear = pt(L_EAR) if pf.vis[L_EAR] >= pf.vis[R_EAR] else pt(R_EAR)
            p_nose = pt(NOSE)
            head_len = max(14.0, float(np.linalg.norm(p_nose - p_ear)))
            m.head_up_ok = ((p_nose[1] - p_ear[1]) / head_len) <= 0.44

        # Side-view foot lift & knee flexion comparison
        l_hip, l_knee, l_ank = pt(L_HIP), pt(L_KNEE), pt(L_ANK)
        r_hip, r_knee, r_ank = pt(R_HIP), pt(R_KNEE), pt(R_ANK)

        l_knee_flex = 180.0 - angle_3pts(l_hip, l_knee, l_ank)
        r_knee_flex = 180.0 - angle_3pts(r_hip, r_knee, r_ank)

        l_lift = (r_ank[1] - l_ank[1]) / torso_px
        r_lift = (l_ank[1] - r_ank[1]) / torso_px

        if (l_lift >= ANKLE_LIFT_MIN_NORM or (l_lift >= 0.06 and l_knee_flex >= KNEE_LIFT_MIN_DEG)) and l_lift >= r_lift:
            m.lifted_leg = "LEFT"
            m.ankle_lift_norm = max(0.0, l_lift)
            m.lifted_knee_deg = l_knee_flex
            m.support_knee_deg = r_knee_flex
        elif (r_lift >= ANKLE_LIFT_MIN_NORM or (r_lift >= 0.06 and r_knee_flex >= KNEE_LIFT_MIN_DEG)) and r_lift > l_lift:
            m.lifted_leg = "RIGHT"
            m.ankle_lift_norm = max(0.0, r_lift)
            m.lifted_knee_deg = r_knee_flex
            m.support_knee_deg = l_knee_flex
        else:
            m.lifted_leg = "NONE"
            m.ankle_lift_norm = 0.0
            m.lifted_knee_deg = max(l_knee_flex, r_knee_flex)
            m.support_knee_deg = min(l_knee_flex, r_knee_flex)

        return m

    def _finalize_current_trial(self) -> None:
        if self.correct_duration_sec >= MIN_VALID_TRIAL_SEC and self._active_leg is not None:
            self.trial_count += 1
            avg_sp = float(np.mean(self._spine_samples)) if self._spine_samples else 0.0
            status = "IDEAL_BALANCE" if avg_sp <= SPINE_IDEAL_DEG else "COMPLETED_UPRIGHT"
            rec = StanceTrialRecord(
                trial_number=self.trial_count,
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                lifted_leg=self._active_leg,
                facing_dir=self.facing_dir,
                total_airborne_sec=self.airborne_duration_sec,
                correct_hold_sec=self.correct_duration_sec,
                avg_spine_angle_deg=avg_sp,
                status=status,
            )
            self.trials.append(rec)
            self.recorder.write(rec)

    def finalize(self) -> None:
        self._finalize_current_trial()
        self.reset_trial()

    def update(self, pf: Optional[PoseFrame], now: float, dt: float, w: int, h: int, mirror: bool = True) -> None:
        self.person_valid = is_valid_standing_person(pf)
        if not self.person_valid or pf is None:
            self._finalize_current_trial()
            self.reset_trial()
            self.form_status = "UNVERIFIED"
            self.status_banner = "NO PERSON DETECTED - STAND SIDEWAYS"
            self.tip_text = "Stand sideways (LEFT or RIGHT profile) 2 to 3 meters back with full body visible."
            self._smooth_spine = None
            return

        m = self.compute_metrics(pf, w, h, mirror=mirror)
        self.metrics = m
        self.lifted_leg = m.lifted_leg
        sp = m.spine_angle_deg or 0.0

        # Both feet on ground -> save valid trial if >= 1.5s, then wait for lift
        if m.lifted_leg == "NONE":
            if self._active_leg is not None:
                if self.correct_duration_sec >= MIN_VALID_TRIAL_SEC:
                    self._finalize_current_trial()
                    self._say("TRIAL_OK", f"Trial {self.trial_count} saved.", now, priority=2)
                self.reset_trial()
            if sp > SPINE_MAX_DEG:
                self.form_status = "BAD"
                self.status_banner = f"STRAIGHTEN SPINE ({sp:.1f}°) BEFORE LIFTING"
                self.tip_text = "Stand tall with spine within ±5° of vertical, then lift one foot."
            else:
                self.form_status = "UNVERIFIED"
                self.status_banner = f"READY ({self.facing_dir} SIDE VIEW) - LIFT ONE FOOT"
                self.tip_text = "Keep standing leg straight, lift one foot cleanly off the floor, and hold steady."
            return

        # Active single-leg airborne hold
        if self._active_leg != m.lifted_leg:
            self._finalize_current_trial()
            self.reset_trial()
            self._active_leg = m.lifted_leg

        self.airborne_duration_sec += dt
        self._spine_samples.append(sp)

        if sp > SPINE_MAX_DEG:
            self.form_status = "BAD"
            lean_dir = "FORWARD" if m.signed_lean_deg > 0 else "BACKWARD"
            self.status_banner = f"ALERT: LEANING {lean_dir} ({sp:.1f}°) - HOLD PAUSED"
            self.tip_text = "Keep your spine vertical within ±10°; avoid leaning forward or arching backward."
            self._say("ST_LEAN", "Keep your torso upright. Do not lean.", now, priority=2)
        elif (m.support_knee_deg or 0.0) > SUPPORT_KNEE_MAX_DEG:
            self.form_status = "WARNING"
            self.status_banner = "STRAIGHTEN STANDING KNEE"
            self.tip_text = "Keep your standing leg tall and stable with only a soft micro-bend."
            self._say("ST_KNEE", "Keep your standing leg straight and stable.", now, priority=1)
        elif not m.head_up_ok:
            self.correct_duration_sec += dt
            self.form_status = "WARNING"
            self.status_banner = f"LOOK STRAIGHT AHEAD | HOLD: {self.correct_duration_sec:.1f}s"
            self.tip_text = "Lift your gaze to eye level to stabilize your balance."
        else:
            self.correct_duration_sec += dt
            self.form_status = "GOOD"
            self.status_banner = f"IDEAL SIDE BALANCE ({m.lifted_leg} UP) | {self.correct_duration_sec:.1f}s"
            self.tip_text = f"Great upright spine ({sp:.1f}°) in {self.facing_dir} profile! Hold >= {MIN_VALID_TRIAL_SEC:.1f}s then touch down to log."
            if int(self.correct_duration_sec) in (2, 5, 10) and abs(self.correct_duration_sec - round(self.correct_duration_sec)) < 0.08:
                self._say(f"HOLD_{int(self.correct_duration_sec)}", "Great upright balance. Keep holding steady.", now, priority=1)


StanceSession = SingleLegStanceSession


def draw_skeleton(
    img: np.ndarray,
    pf: Optional[PoseFrame],
    form_status: str,
    person_valid: bool = True,
    mirror: bool = True,
) -> None:
    if not person_valid or pf is None:
        return
    h, w = img.shape[:2]
    col = (
        (0, 230, 80) if form_status == "GOOD"
        else ((0, 195, 255) if form_status == "WARNING"
              else ((45, 70, 250) if form_status == "BAD" else (225, 225, 225)))
    )

    def P(i: int):
        x = pf.xy[i, 0]
        return (int(((1.0 - x) if mirror else x) * w), int(pf.xy[i, 1] * h))

    for a, b in STANCE_SKELETON:
        if pf.vis[a] >= 0.45 and pf.vis[b] >= 0.45:
            cv2.line(img, P(a), P(b), col, 3, cv2.LINE_AA)
    for i in STANCE_TRACKED:
        if pf.vis[i] >= 0.45:
            cv2.circle(img, P(i), 5, col, -1, cv2.LINE_AA)
            cv2.circle(img, P(i), 6, (0, 0, 0), 1, cv2.LINE_AA)
