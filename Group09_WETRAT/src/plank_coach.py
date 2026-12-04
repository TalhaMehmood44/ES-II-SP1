# -*- coding: utf-8 -*-
"""
PLANK HOLD COACH (SIDE-VIEW LEFT & RIGHT PROFILE)
=================================================
- Evaluates horizontal plank alignment (Shoulder-Hip-Ankle in Toes mode,
  or Shoulder-Hip-Knee in Knees mode) from LEFT or RIGHT side view.
- Detects hip sag (< 166°), hip pike (> 194°), and head/neck drop.
"""
from __future__ import annotations

import csv
import math
import os
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

import cv2
import numpy as np

import single_leg_stance_coach as base
from core.settings import setting

PLANK_CSV_PATH = "plank_trials.csv"

PLANK_TRACKED = [0, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 31, 32]
PLANK_SKELETON = [
    (11, 12), (11, 23), (12, 24), (23, 24),
    (11, 13), (13, 15), (12, 14), (14, 16),
    (23, 25), (25, 27), (27, 31),
    (24, 26), (26, 28), (28, 32),
]

PLANK_IDEAL_MIN_DEG = setting("exercises.plank.min_body_angle_deg", 166.0)  # Below 166° = hip sag (lower back drop)
PLANK_IDEAL_MAX_DEG = setting("exercises.plank.max_body_angle_deg", 194.0)  # Above 194° = hip pike (hips too high)
MIN_PLANK_SET_SEC = setting("exercises.plank.min_set_sec", 2.0)
PLANK_IDEAL_TOLERANCE_DEG = setting("exercises.plank.ideal_tolerance_deg", 8.0)  # set average within 180 +/- this = IDEAL_STRAIGHT
NECK_TOLERANCE_DEG = setting("exercises.plank.neck_tolerance_deg", 24.0)         # ear-shoulder-hip within 180 +/- this = neutral neck


def is_valid_horizontal_plank(pf: Optional[base.PoseFrame]) -> bool:
    if pf is None:
        return False
    core = [base.L_SH, base.R_SH, base.L_HIP, base.R_HIP, base.L_KNEE, base.R_KNEE]
    if float(np.mean(pf.vis[core])) < 0.48:
        return False
    sh_x = 0.5 * float(pf.xy[base.L_SH, 0] + pf.xy[base.R_SH, 0])
    sh_y = 0.5 * float(pf.xy[base.L_SH, 1] + pf.xy[base.R_SH, 1])
    kn_x = 0.5 * float(pf.xy[base.L_KNEE, 0] + pf.xy[base.R_KNEE, 0])
    kn_y = 0.5 * float(pf.xy[base.L_KNEE, 1] + pf.xy[base.R_KNEE, 1])
    dx = abs(sh_x - kn_x)
    dy = abs(sh_y - kn_y)
    # Body shape check (not a coaching threshold): shoulders to feet must span at least 24% of
    # the frame width and lie more horizontal than vertical, i.e. a person lying in a plank.
    return dx >= 0.24 and dx > 1.15 * dy


@dataclass
class PlankMetrics:
    body_angle_deg: Optional[float] = None   # 180° = straight line; <166° sag; >194° pike
    hip_deviation_deg: float = 0.0
    facing_dir: str = "LEFT"                 # "LEFT" (head on left) or "RIGHT" (head on right)
    neck_aligned: bool = True


@dataclass
class PlankSetRecord:
    set_number: int
    timestamp: str
    plank_mode: str
    facing_dir: str
    total_duration_sec: float
    valid_hold_sec: float
    avg_body_angle_deg: float
    status: str


class PlankCsvRecorder:
    FIELDS = [
        "Date and time",
        "Set number",
        "Plank mode",
        "Facing direction",
        "Total duration (s)",
        "Valid hold (s)",
        "Average alignment (deg)",
        "Status",
    ]

    def __init__(self, path: str = PLANK_CSV_PATH) -> None:
        self.path = path

    def write(self, rec: PlankSetRecord) -> bool:
        try:
            exists = os.path.isfile(self.path)
            with open(self.path, "a", newline="", encoding="utf-8") as f:
                wr = csv.DictWriter(f, fieldnames=self.FIELDS)
                if not exists:
                    wr.writeheader()
                wr.writerow({
                    "Date and time": rec.timestamp,
                    "Set number": rec.set_number,
                    "Plank mode": rec.plank_mode,
                    "Facing direction": rec.facing_dir,
                    "Total duration (s)": f"{rec.total_duration_sec:.2f}",
                    "Valid hold (s)": f"{rec.valid_hold_sec:.2f}",
                    "Average alignment (deg)": f"{rec.avg_body_angle_deg:.1f}",
                    "Status": rec.status,
                })
            return True
        except OSError as exc:
            print(f"[plank_csv] write error: {exc}")
            return False


CsvRecorder = PlankCsvRecorder


class PlankSession:
    """Side-View (LEFT & RIGHT profile) Plank Hold Coach."""

    def __init__(self, speech: base.SpeechFeedback, recorder: PlankCsvRecorder) -> None:
        self.speech = speech
        self.recorder = recorder
        self.sets: List[PlankSetRecord] = []
        self.set_count = 0

        self.plank_mode = "Toes"          # "Toes" or "Knees"
        self.facing_dir = "LEFT"          # "LEFT" or "RIGHT"
        self.auto_direction = True

        self.total_duration_sec = 0.0
        self.correct_duration_sec = 0.0
        self.form_status = "UNVERIFIED"
        self.status_banner = "ALIGN BODY SIDEWAYS ON MAT"
        self.tip_text = "Position your mat sideways (LEFT or RIGHT profile) and align shoulders, hips, and ankles."
        self.person_valid = False
        self.metrics = PlankMetrics()

        self._smooth_angle: Optional[float] = None
        self._angle_samples: List[float] = []
        self._last_voice_t = -1e9
        self._last_voice_key = ""

    def _say(self, key: str, text: str, now: float, priority: int = 1, cooldown: float = 4.0) -> None:
        if key == self._last_voice_key and (now - self._last_voice_t) < cooldown:
            return
        if self.speech.speak_feedback(text, priority, now):
            self._last_voice_key = key
            self._last_voice_t = now

    def _finalize_set(self) -> None:
        if self.correct_duration_sec >= MIN_PLANK_SET_SEC:
            self.set_count += 1
            avg_ang = float(np.mean(self._angle_samples)) if self._angle_samples else 180.0
            status = "IDEAL_STRAIGHT" if abs(180.0 - avg_ang) <= PLANK_IDEAL_TOLERANCE_DEG else "COMPLETED_VALID"
            rec = PlankSetRecord(
                set_number=self.set_count,
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                plank_mode=self.plank_mode,
                facing_dir=self.facing_dir,
                total_duration_sec=self.total_duration_sec,
                valid_hold_sec=self.correct_duration_sec,
                avg_body_angle_deg=avg_ang,
                status=status,
            )
            self.sets.append(rec)
            self.recorder.write(rec)

    def finalize(self) -> None:
        self._finalize_set()
        self.total_duration_sec = 0.0
        self.correct_duration_sec = 0.0
        self._angle_samples.clear()

    def compute_metrics(self, pf: base.PoseFrame, w: int, h: int, mirror: bool = True) -> PlankMetrics:
        m = PlankMetrics(facing_dir=self.facing_dir)

        def pt(idx: int) -> np.ndarray:
            x = (1.0 - float(pf.xy[idx, 0])) if mirror else float(pf.xy[idx, 0])
            return np.array([x * w, float(pf.xy[idx, 1]) * h], dtype=np.float64)

        p_sh = 0.5 * (pt(base.L_SH) + pt(base.R_SH))
        p_hip = 0.5 * (pt(base.L_HIP) + pt(base.R_HIP))
        p_distal = (
            0.5 * (pt(base.L_KNEE) + pt(base.R_KNEE))
            if self.plank_mode == "Knees"
            else 0.5 * (pt(base.L_ANK) + pt(base.R_ANK))
        )

        # Auto-detect head orientation on screen (head on LEFT vs head on RIGHT)
        if self.auto_direction and abs(p_sh[0] - p_distal[0]) > 25.0:
            self.facing_dir = "LEFT" if p_sh[0] < p_distal[0] else "RIGHT"
        m.facing_dir = self.facing_dir

        # Compute signed 180° alignment (<180° = hips sagging down; >180° = hips piked up)
        interior = base.angle_3pts(p_sh, p_hip, p_distal)
        line_y_at_hip = p_sh[1] + (p_distal[1] - p_sh[1]) * (
            (p_hip[0] - p_sh[0]) / max(1.0, abs(p_distal[0] - p_sh[0])) * (1.0 if p_distal[0] >= p_sh[0] else -1.0)
        )
        # In screen coords (+Y is downward): p_hip[1] > line_y_at_hip means hips sagging downward
        if p_hip[1] > line_y_at_hip:
            signed_align = interior          # < 180° (Sag)
        else:
            signed_align = 360.0 - interior  # > 180° (Pike)

        if self._smooth_angle is None:
            self._smooth_angle = signed_align
        else:
            self._smooth_angle = 0.45 * signed_align + 0.55 * self._smooth_angle

        m.body_angle_deg = self._smooth_angle
        m.hip_deviation_deg = abs(180.0 - self._smooth_angle)

        # Neck alignment relative to torso line
        if pf.vis[base.L_EAR] >= 0.40 or pf.vis[base.R_EAR] >= 0.40:
            p_ear = pt(base.L_EAR) if pf.vis[base.L_EAR] >= pf.vis[base.R_EAR] else pt(base.R_EAR)
            neck_ang = base.angle_3pts(p_ear, p_sh, p_hip)
            m.neck_aligned = abs(180.0 - neck_ang) <= NECK_TOLERANCE_DEG

        return m

    def update(self, pf: Optional[base.PoseFrame], now: float, dt: float, w: int, h: int, mirror: bool = True) -> None:
        self.person_valid = is_valid_horizontal_plank(pf)
        if not self.person_valid or pf is None:
            # Saves the set if it was long enough, and always clears the timers so a
            # too-short attempt is not added to the next set.
            self.finalize()
            self.form_status = "UNVERIFIED"
            self.status_banner = "GET INTO SIDE-VIEW PLANK ON MAT"
            self.tip_text = f"Lie sideways ({self.facing_dir} profile) on forearms/hands and {self.plank_mode.lower()}."
            self._smooth_angle = None
            return

        m = self.compute_metrics(pf, w, h, mirror=mirror)
        self.metrics = m
        ang = m.body_angle_deg or 180.0

        self.total_duration_sec += dt
        self._angle_samples.append(ang)

        if ang < PLANK_IDEAL_MIN_DEG:
            self.form_status = "BAD"
            self.status_banner = f"ALERT: HIPS SAGGING ({ang:.1f}°) - LIFT CORE!"
            self.tip_text = "Brace your abs and glutes to lift your hips back onto the 180° ghost line."
            self._say("PK_SAG", "Hips sagging. Lift your core into a straight line.", now, priority=2)
        elif ang > PLANK_IDEAL_MAX_DEG:
            self.form_status = "BAD"
            self.status_banner = f"ALERT: HIPS TOO HIGH ({ang:.1f}°) - LOWER HIPS!"
            self.tip_text = "Lower your hips slightly until shoulders, hips, and ankles form a flat line."
            self._say("PK_PIKE", "Hips too high. Lower your hips into a straight line.", now, priority=2)
        elif not m.neck_aligned:
            self.correct_duration_sec += dt
            self.form_status = "WARNING"
            self.status_banner = f"NEUTRAL NECK - LOOK AT MAT | {self.correct_duration_sec:.1f}s"
            self.tip_text = "Keep your gaze down at the mat so your neck stays aligned with your spine."
        else:
            self.correct_duration_sec += dt
            self.form_status = "GOOD"
            self.status_banner = f"IDEAL PLANK ({ang:.1f}°) | HOLD: {self.correct_duration_sec:.1f}s"
            self.tip_text = f"Solid straight-line {self.plank_mode.lower()} plank ({self.facing_dir} view)! Keep breathing steadily."
            if int(self.correct_duration_sec) in (5, 10, 20, 30) and abs(self.correct_duration_sec - round(self.correct_duration_sec)) < 0.08:
                self._say(f"PK_OK_{int(self.correct_duration_sec)}", "Great straight plank alignment. Keep holding.", now, priority=1)


PlankCoachSession = PlankSession


def draw_plank_skeleton(
    img: np.ndarray,
    pf: Optional[base.PoseFrame],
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

    for a, b in PLANK_SKELETON:
        if pf.vis[a] >= 0.45 and pf.vis[b] >= 0.45:
            cv2.line(img, P(a), P(b), col, 3, cv2.LINE_AA)
    for i in PLANK_TRACKED:
        if pf.vis[i] >= 0.45:
            cv2.circle(img, P(i), 5, col, -1, cv2.LINE_AA)
            cv2.circle(img, P(i), 6, (0, 0, 0), 1, cv2.LINE_AA)


draw_skeleton = draw_plank_skeleton
