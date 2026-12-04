# -*- coding: utf-8 -*-
"""
WALKING POSTURE COACH (SIDE-VIEW LEFT & RIGHT PROFILE)
======================================================
- Evaluates spine angle (±5° IDEAL_UPRIGHT, 5°–10° Mild, >10° Alert) and
  face/head alignment while counting steps naturally in LEFT or RIGHT profile.
"""
from __future__ import annotations

import csv
import math
import os
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Deque, List, Optional

import cv2
import numpy as np

import single_leg_stance_coach as base
from core.settings import setting

WALKING_CSV_PATH = "walking_trials.csv"

NOSE = 0
L_EAR, R_EAR = 7, 8

WALK_TRACKED = [0, 7, 8, 11, 12, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32]
WALK_SKELETON = [
    (11, 12), (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
]

MIN_WALK_VISIBILITY = 0.55
MIN_STANDING_HEIGHT = 0.34

BACK_IDEAL_MAX_DEG = setting("exercises.walking.ideal_spine_tilt_deg", 5.0)
BACK_WARN_MAX_DEG = setting("exercises.walking.max_spine_tilt_deg", 10.0)

NECK_FORWARD_MAX_DEG = setting("exercises.walking.max_neck_forward_deg", 26.0)
GAZE_DOWN_RATIO_MAX = 0.42

STEP_MOTION_MIN_NORM = 0.12
MIN_STEP_INTERVAL_SEC = setting("exercises.walking.min_step_gap_sec", 0.32)
MIN_PASS_STEPS = setting("exercises.walking.min_pass_steps", 4)
MIN_PASS_SEC = setting("exercises.walking.min_pass_sec", 3.0)  # a pass is saved with MIN_PASS_STEPS steps or this long
PAUSE_SAVE_TIMEOUT_SEC = setting("exercises.walking.pause_save_sec", 4.0)  # standing still this long ends and saves a pass


def is_valid_walking_person(pf: Optional[base.PoseFrame]) -> bool:
    if pf is None:
        return False
    core_ids = [base.L_SH, base.R_SH, base.L_HIP, base.R_HIP, base.L_KNEE, base.R_KNEE, base.L_ANK, base.R_ANK]
    if float(np.mean(pf.vis[core_ids])) < MIN_WALK_VISIBILITY:
        return False
    sh_x = 0.5 * float(pf.xy[base.L_SH, 0] + pf.xy[base.R_SH, 0])
    sh_y = 0.5 * float(pf.xy[base.L_SH, 1] + pf.xy[base.R_SH, 1])
    ank_x = 0.5 * float(pf.xy[base.L_ANK, 0] + pf.xy[base.R_ANK, 0])
    ank_y = 0.5 * float(pf.xy[base.L_ANK, 1] + pf.xy[base.R_ANK, 1])
    dy = ank_y - sh_y
    dx = abs(ank_x - sh_x)
    # Body shape check (not a coaching threshold): the person must be tall enough in the frame
    # and more vertical than horizontal, i.e. standing.
    return dy >= MIN_STANDING_HEIGHT and dy > 1.25 * dx


@dataclass
class WalkingMetrics:
    back_angle_deg: Optional[float] = None
    signed_lean_deg: float = 0.0
    back_zone: str = "UNVERIFIED"
    head_up_ok: bool = True
    neck_angle_deg: Optional[float] = None
    facing_dir: str = "RIGHT"
    left_step_score: float = 0.0
    right_step_score: float = 0.0
    cadence_spm: float = 0.0


@dataclass
class WalkingPassRecord:
    pass_number: int
    timestamp: str
    walking_dir: str
    walking_duration_sec: float
    upright_duration_sec: float
    step_count: int
    cadence_spm: float
    avg_back_angle_deg: float
    status: str


class WalkingCsvRecorder:
    FIELDS = [
        "Date and time",
        "Pass number",
        "Walking direction",
        "Walking duration (s)",
        "Upright posture duration (s)",
        "Step count",
        "Cadence (steps/min)",
        "Average back angle (deg)",
        "Status",
    ]

    def __init__(self, path: str = WALKING_CSV_PATH) -> None:
        self.path = path

    def write(self, rec: WalkingPassRecord) -> bool:
        try:
            exists = os.path.isfile(self.path)
            with open(self.path, "a", newline="", encoding="utf-8") as f:
                wr = csv.DictWriter(f, fieldnames=self.FIELDS)
                if not exists:
                    wr.writeheader()
                wr.writerow({
                    "Date and time": rec.timestamp,
                    "Pass number": rec.pass_number,
                    "Walking direction": rec.walking_dir,
                    "Walking duration (s)": f"{rec.walking_duration_sec:.2f}",
                    "Upright posture duration (s)": f"{rec.upright_duration_sec:.2f}",
                    "Step count": rec.step_count,
                    "Cadence (steps/min)": f"{rec.cadence_spm:.1f}",
                    "Average back angle (deg)": f"{rec.avg_back_angle_deg:.1f}",
                    "Status": rec.status,
                })
            return True
        except OSError as exc:
            print(f"[walking_csv] write error: {exc}")
            return False


CsvRecorder = WalkingCsvRecorder


class WalkingSession:
    """Side-View (LEFT & RIGHT profile) Walking Spine & Face Alignment Coach."""

    def __init__(self, speech: base.SpeechFeedback, recorder: WalkingCsvRecorder) -> None:
        self.speech = speech
        self.recorder = recorder
        self.passes: List[WalkingPassRecord] = []
        self.pass_count = 0

        self.facing_dir = "RIGHT"
        self.auto_direction = True

        self.walk_duration_sec = 0.0
        self.upright_duration_sec = 0.0
        self.step_count = 0

        self.form_status = "UNVERIFIED"
        self.status_banner = "NO PERSON DETECTED"
        self.tip_text = "Stand sideways (LEFT or RIGHT profile) 2 to 3 meters back so your full body is visible."
        self.person_valid = False
        self.metrics = WalkingMetrics()

        self._smooth_back_angle: Optional[float] = None
        self._smooth_signed_lean: float = 0.0
        self._back_samples: List[float] = []
        self._had_alert = False

        self._lead_leg: Optional[str] = None
        self._last_step_t: float = -1e9
        self._step_times: Deque[float] = deque(maxlen=12)

        self._last_voice_t: float = -1e9
        self._last_voice_key: str = ""
        self._intro_spoken: bool = False

    def _say(self, key: str, text: str, now: float, priority: int = 1, cooldown: float = 4.2) -> None:
        if key == self._last_voice_key and (now - self._last_voice_t) < cooldown:
            return
        if self.speech.speak_feedback(text, priority, now):
            self._last_voice_key = key
            self._last_voice_t = now

    def reset_session(self, save_current: bool = False) -> None:
        if save_current:
            self._finalize_pass()
        self.walk_duration_sec = 0.0
        self.upright_duration_sec = 0.0
        self.step_count = 0
        self._back_samples.clear()
        self._had_alert = False
        self._lead_leg = None
        self._step_times.clear()
        self.status_banner = "READY TO WALK - ALIGN FACE & SPINE"
        self.tip_text = "Walk naturally and keep your spine and face aligned with the ghost."

    def compute_metrics(self, pf: base.PoseFrame, w: int, h: int, mirror: bool = True) -> WalkingMetrics:
        m = WalkingMetrics(facing_dir=self.facing_dir)

        def pt(idx: int) -> np.ndarray:
            x = (1.0 - float(pf.xy[idx, 0])) if mirror else float(pf.xy[idx, 0])
            y = float(pf.xy[idx, 1])
            return np.array([x * w, y * h], dtype=np.float64)

        vis_l = float(np.mean([pf.vis[base.L_SH], pf.vis[base.L_HIP], pf.vis[base.L_KNEE], pf.vis[base.L_ANK]]))
        vis_r = float(np.mean([pf.vis[base.R_SH], pf.vis[base.R_HIP], pf.vis[base.R_KNEE], pf.vis[base.R_ANK]]))
        side = "LEFT" if vis_l >= vis_r else "RIGHT"

        sh_id = base.L_SH if side == "LEFT" else base.R_SH
        ear_id = L_EAR if side == "LEFT" else R_EAR
        heel_id = base.L_HEEL if side == "LEFT" else base.R_HEEL
        toe_id = base.L_TOE if side == "LEFT" else base.R_TOE

        p_sh = 0.5 * (pt(base.L_SH) + pt(base.R_SH))
        p_hip = 0.5 * (pt(base.L_HIP) + pt(base.R_HIP))
        torso_px = max(35.0, float(np.linalg.norm(p_sh - p_hip)))

        if self.auto_direction:
            dir_score = 0.0
            if pf.vis[NOSE] >= 0.45 and pf.vis[ear_id] >= 0.40:
                dir_score += float(pt(NOSE)[0] - pt(ear_id)[0])
            elif pf.vis[NOSE] >= 0.45:
                dir_score += float(pt(NOSE)[0] - p_sh[0])
            if pf.vis[toe_id] >= 0.40 and pf.vis[heel_id] >= 0.40:
                dir_score += float(pt(toe_id)[0] - pt(heel_id)[0])
            if abs(dir_score) > 10.0:
                self.facing_dir = "RIGHT" if dir_score > 0 else "LEFT"
        m.facing_dir = self.facing_dir
        dir_sign = 1.0 if self.facing_dir == "RIGHT" else -1.0

        dx_back = float(p_sh[0] - p_hip[0])
        dy_back = max(1.0, float(p_hip[1] - p_sh[1]))
        raw_abs_deg = math.degrees(math.atan2(abs(dx_back), dy_back))
        raw_signed_deg = math.degrees(math.atan2(dx_back * dir_sign, dy_back))

        if self._smooth_back_angle is None:
            self._smooth_back_angle = raw_abs_deg
            self._smooth_signed_lean = raw_signed_deg
        else:
            self._smooth_back_angle = 0.45 * raw_abs_deg + 0.55 * self._smooth_back_angle
            self._smooth_signed_lean = 0.45 * raw_signed_deg + 0.55 * self._smooth_signed_lean

        m.back_angle_deg = self._smooth_back_angle
        m.signed_lean_deg = self._smooth_signed_lean

        if m.back_angle_deg <= BACK_IDEAL_MAX_DEG:
            m.back_zone = "IDEAL"
        elif m.back_angle_deg <= BACK_WARN_MAX_DEG:
            m.back_zone = "MILD"
        else:
            m.back_zone = "BAD"

        if pf.vis[ear_id] >= 0.40 and pf.vis[sh_id] >= 0.45:
            p_ear = pt(ear_id)
            p_sh_side = pt(sh_id)
            neck_dx = (p_ear[0] - p_sh_side[0]) * dir_sign
            neck_dy = max(1.0, p_sh_side[1] - p_ear[1])
            m.neck_angle_deg = math.degrees(math.atan2(neck_dx, neck_dy))
            head_up = m.neck_angle_deg <= NECK_FORWARD_MAX_DEG
            if pf.vis[NOSE] >= 0.45:
                p_nose = pt(NOSE)
                head_len = max(15.0, float(np.linalg.norm(p_nose - p_ear)))
                gaze_drop = (p_nose[1] - p_ear[1]) / head_len
                if gaze_drop > GAZE_DOWN_RATIO_MAX:
                    head_up = False
            m.head_up_ok = head_up

        p_l_knee, p_r_knee = pt(base.L_KNEE), pt(base.R_KNEE)
        p_l_ank, p_r_ank = pt(base.L_ANK), pt(base.R_ANK)

        ank_lift_l = (p_r_ank[1] - p_l_ank[1]) / torso_px
        knee_lift_l = (p_r_knee[1] - p_l_knee[1]) / torso_px
        stride_fwd_l = ((p_l_ank[0] - p_r_ank[0]) * dir_sign) / torso_px

        m.left_step_score = max(ank_lift_l, 0.85 * knee_lift_l, 0.75 * stride_fwd_l)
        m.right_step_score = max(-ank_lift_l, -0.85 * knee_lift_l, -0.75 * stride_fwd_l)
        return m

    def _update_steps(self, m: WalkingMetrics, now: float) -> None:
        if m.left_step_score >= STEP_MOTION_MIN_NORM and m.left_step_score > m.right_step_score:
            curr_lead = "LEFT"
        elif m.right_step_score >= STEP_MOTION_MIN_NORM and m.right_step_score > m.left_step_score:
            curr_lead = "RIGHT"
        else:
            curr_lead = None

        if curr_lead is not None and curr_lead != self._lead_leg and (now - self._last_step_t) >= MIN_STEP_INTERVAL_SEC:
            self._lead_leg = curr_lead
            self.step_count += 1
            self._last_step_t = now
            self._step_times.append(now)

        # Cadence is measured over the last 8 s of steps, so it follows changes in pace.
        while self._step_times and (now - self._step_times[0]) > 8.0:
            self._step_times.popleft()

        if len(self._step_times) >= 2:
            span = max(0.6, self._step_times[-1] - self._step_times[0])
            m.cadence_spm = ((len(self._step_times) - 1) / span) * 60.0
        elif self.walk_duration_sec >= 2.0 and self.step_count > 0:
            m.cadence_spm = (self.step_count / self.walk_duration_sec) * 60.0
        else:
            m.cadence_spm = 0.0

    def _finalize_pass(self) -> None:
        if self.step_count >= MIN_PASS_STEPS or self.walk_duration_sec >= MIN_PASS_SEC:
            self.pass_count += 1
            avg_back = float(np.mean(self._back_samples)) if self._back_samples else 0.0
            cad = (self.step_count / max(1.0, self.walk_duration_sec)) * 60.0 if self.step_count > 0 else 0.0
            if not self._had_alert and avg_back <= BACK_IDEAL_MAX_DEG:
                status = "IDEAL_UPRIGHT"
            elif not self._had_alert and avg_back <= BACK_WARN_MAX_DEG:
                status = "COMPLETED_MILD_LEAN"
            else:
                status = "COMPLETED_WITH_ALERT"

            rec = WalkingPassRecord(
                pass_number=self.pass_count,
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                walking_dir=f"Walk ({self.facing_dir})",
                walking_duration_sec=self.walk_duration_sec,
                upright_duration_sec=self.upright_duration_sec,
                step_count=self.step_count,
                cadence_spm=cad,
                avg_back_angle_deg=avg_back,
                status=status,
            )
            self.passes.append(rec)
            self.recorder.write(rec)

    def finalize(self) -> None:
        self._finalize_pass()

    def update(self, pf: Optional[base.PoseFrame], now: float, dt: float, w: int, h: int, mirror: bool = True) -> None:
        self.person_valid = is_valid_walking_person(pf)
        if not self.person_valid or pf is None:
            if self.step_count >= MIN_PASS_STEPS:
                self._finalize_pass()
                self.reset_session(save_current=False)
            self.form_status = "UNVERIFIED"
            self.status_banner = "NO PERSON DETECTED - STAND SIDEWAYS"
            self.tip_text = "Stand sideways (LEFT or RIGHT profile) 2 to 3 meters back so your full body is visible."
            self.metrics = WalkingMetrics(facing_dir=self.facing_dir)
            self._smooth_back_angle = None
            return

        if not self._intro_spoken:
            self._intro_spoken = True
            self._say("INTRO", "Stand sideways and walk naturally. Keep your face and spine aligned with the ghost.", now, priority=2)

        m = self.compute_metrics(pf, w, h, mirror=mirror)
        self.metrics = m
        ang = m.back_angle_deg if m.back_angle_deg is not None else 0.0

        self._update_steps(m, now)

        is_actively_walking = self.step_count > 0 or m.left_step_score >= STEP_MOTION_MIN_NORM or m.right_step_score >= STEP_MOTION_MIN_NORM
        if is_actively_walking:
            self.walk_duration_sec += dt
            self._back_samples.append(ang)

        if self.step_count >= MIN_PASS_STEPS and (now - self._last_step_t) >= PAUSE_SAVE_TIMEOUT_SEC:
            self._finalize_pass()
            self.reset_session(save_current=False)
            self._say("PASS_DONE", "Walking session saved. Start walking whenever ready for the next set.", now, priority=2, cooldown=1.5)
            return

        if m.back_zone == "BAD":
            self.form_status = "BAD"
            if is_actively_walking:
                self._had_alert = True
            if m.signed_lean_deg > 0:
                self.status_banner = f"ALERT: SLOUCHING ({ang:.1f}°) - STRAIGHTEN SPINE!"
                self.tip_text = "Your spine leaned forward past 10°. Align your torso with the vertical ghost."
                self._say("W_SLOUCH", "Straighten your spine. Do not slouch forward.", now, priority=2)
            else:
                self.status_banner = f"ALERT: LEANING BACK ({ang:.1f}°) - STRAIGHTEN SPINE!"
                self.tip_text = "Your spine leaned backward past 10°. Center your shoulders over your hips."
                self._say("W_LEANBACK", "Straighten your spine. Do not lean backward.", now, priority=2)
        elif not m.head_up_ok:
            if is_actively_walking:
                self.upright_duration_sec += dt
            self.form_status = "WARNING"
            self.status_banner = "ALIGN FACE - KEEP HEAD UP & LOOK FORWARD"
            self.tip_text = "Match the face ghost: lift your chin and look straight ahead, not at your feet."
            self._say("W_HEAD", "Keep your head up and align your face with the ghost.", now, priority=2)
        elif m.back_zone == "MILD":
            if is_actively_walking:
                self.upright_duration_sec += dt
            self.form_status = "WARNING"
            self.status_banner = f"MILD LEAN ({ang:.1f}°) - KEEP SPINE WITHIN 5° | STEPS: {self.step_count}"
            self.tip_text = "Slight spine lean (5°–10°). Stand slightly taller inside the green ±5° zone."
            self._say("W_MILD", "Mild spine lean. Stand slightly taller within five degrees.", now, priority=1)
        else:
            if is_actively_walking:
                self.upright_duration_sec += dt
            self.form_status = "GOOD"
            if self.step_count == 0:
                self.status_banner = f"IDEAL SPINE ({ang:.1f}°) - START WALKING!"
                self.tip_text = "Spine and face aligned! Start walking naturally; steps will count automatically."
            else:
                self.status_banner = f"IDEAL SPINE ({ang:.1f}°) | STEPS: {self.step_count}"
                self.tip_text = (
                    f"Great face and spine alignment ({ang:.1f}°)! "
                    f"Upright time: {self.upright_duration_sec:.1f}s | Pace: {m.cadence_spm:.0f} spm."
                )
                if self.step_count % 10 == 0:
                    self._say(f"GOOD_{self.step_count}", "Great upright spine and head alignment. Keep walking.", now, priority=1, cooldown=3.5)


def draw_walking_skeleton(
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

    for a, b in WALK_SKELETON:
        if pf.vis[a] >= 0.45 and pf.vis[b] >= 0.45:
            cv2.line(img, P(a), P(b), col, 3, cv2.LINE_AA)
    for i in WALK_TRACKED:
        if pf.vis[i] >= 0.45:
            cv2.circle(img, P(i), 5, col, -1, cv2.LINE_AA)
            cv2.circle(img, P(i), 6, (0, 0, 0), 1, cv2.LINE_AA)


draw_skeleton = draw_walking_skeleton
