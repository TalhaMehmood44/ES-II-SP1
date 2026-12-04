# -*- coding: utf-8 -*-
"""
BODYWEIGHT SQUAT COACH (SIDE-VIEW LEFT & RIGHT PROFILE)
=======================================================
Workflow:
1. NO PERSON   : Waits for full side-view body detection (ghost hidden).
2. RAISE HANDS : Body detected -> auto-activates Ghost Mode and prompts user
                 to raise hands straight forward to shoulder height.
3. READY       : Hands raised forward -> begins rep tracking.
4. DESCENDING -> PARALLEL DEPTH (>= 80 deg) -> ASCENDING -> +1 Rep logged.
"""
from __future__ import annotations

import csv
import math
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

import cv2
import numpy as np

import single_leg_stance_coach as base
from core.settings import setting
from core.squat_ghost_engine import SquatGhostCoach

SQUAT_CSV_PATH = "squat_trials.csv"

SQUAT_TRACKED = [0, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32]
SQUAT_SKELETON = [
    (11, 12), (11, 23), (12, 24), (23, 24),
    (11, 13), (13, 15), (12, 14), (14, 16),
    (23, 25), (25, 27), (27, 29), (29, 31), (27, 31),
    (24, 26), (26, 28), (28, 30), (30, 32), (28, 32),
]

SQUAT_STAND_MAX_FLEX_DEG = setting("exercises.squat.standing_max_flex_deg", 25.0)  # <= 25.0° knee flexion = upright start/lockout
SQUAT_DESCEND_START_DEG = setting("exercises.squat.descent_start_deg", 32.0)  # > 32.0° knee flexion = active squat descent
SQUAT_TARGET_DEPTH_DEG = setting("exercises.squat.target_depth_deg", 80.0)  # >= 80.0° knee flexion = parallel target depth
SQUAT_MAX_TORSO_LEAN_DEG = setting("exercises.squat.max_torso_lean_deg", 48.0)  # > 48.0° forward torso inclination = form alert
ARM_RAISE_MIN_DEG = setting("exercises.squat.arms_forward_min_deg", 55.0)  # >= 55.0° from vertical downward = arms raised forward
HANDS_HOLD_START_SEC = setting("exercises.squat.start_hold_sec", 0.35)  # Hold hands forward for 0.35s to unlock exercise
MIN_SQUAT_REP_SEC = setting("exercises.squat.min_rep_sec", 0.8)  # Minimum valid rep duration


def is_valid_standing_squat_person(pf: Optional[base.PoseFrame]) -> bool:
    if pf is None:
        return False
    core = [base.L_SH, base.R_SH, base.L_HIP, base.R_HIP, base.L_KNEE, base.R_KNEE, base.L_ANK, base.R_ANK]
    if float(np.mean(pf.vis[core])) < base.MIN_VISIBILITY:
        return False
    sh_y = 0.5 * float(pf.xy[base.L_SH, 1] + pf.xy[base.R_SH, 1])
    ank_y = 0.5 * float(pf.xy[base.L_ANK, 1] + pf.xy[base.R_ANK, 1])
    span = ank_y - sh_y
    # Body shape check (not a coaching threshold): shoulders to ankles must fill at least
    # 24% of the frame height, so a far-away or partial person is ignored.
    return span >= 0.24


@dataclass
class SquatMetrics:
    knee_flexion_deg: Optional[float] = None
    hip_angle_deg: Optional[float] = None
    torso_lean_deg: Optional[float] = None
    arm_raise_deg: Optional[float] = None
    facing_dir: str = "RIGHT"
    hands_raised: bool = False
    depth_reached: bool = False
    posture_ok: bool = True


@dataclass
class SquatRepRecord:
    rep_number: int
    timestamp: str
    facing_dir: str
    peak_knee_flexion_deg: float
    max_torso_lean_deg: float
    duration_sec: float
    status: str


class SquatCsvRecorder:
    FIELDS = [
        "Date and time",
        "Rep number",
        "Facing direction",
        "Peak knee flexion (deg)",
        "Max torso lean (deg)",
        "Duration (s)",
        "Status",
    ]

    def __init__(self, path: str = SQUAT_CSV_PATH) -> None:
        self.path = path
        self.records: List[SquatRepRecord] = []

    def add(self, rec: SquatRepRecord) -> None:
        self.records.append(rec)
        file_exists = os.path.exists(self.path)
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self.FIELDS)
            if not file_exists:
                writer.writeheader()
            writer.writerow(
                {
                    "Date and time": rec.timestamp,
                    "Rep number": rec.rep_number,
                    "Facing direction": rec.facing_dir,
                    "Peak knee flexion (deg)": f"{rec.peak_knee_flexion_deg:.1f}",
                    "Max torso lean (deg)": f"{rec.max_torso_lean_deg:.1f}",
                    "Duration (s)": f"{rec.duration_sec:.2f}",
                    "Status": rec.status,
                }
            )


class SquatSession:
    """State machine & biomechanical evaluator for Side-View Bodyweight Squats."""

    def __init__(self, speech: base.SpeechFeedback, recorder: SquatCsvRecorder) -> None:
        self.speech = speech
        self.recorder = recorder

        self.state: str = "NO PERSON"
        self.person_detected: bool = False
        self.rep_count: int = 0
        self.facing_dir: str = "RIGHT"
        self.auto_dir: bool = True

        self.metrics = SquatMetrics()
        self.banner_text: str = "NO PERSON DETECTED - STAND SIDEWAYS"
        self.banner_level: str = "info"
        self.tip_text: str = (
            "1. Step into view sideways (LEFT or RIGHT profile) 2-3 m back.\n"
            "2. Ghost Mode will activate automatically once your body is detected.\n"
            "3. Raise both hands straight forward to shoulder height to start."
        )

        self._hands_hold_sec: float = 0.0
        self._rep_elapsed: float = 0.0
        self._peak_flex_in_rep: float = 0.0
        self._max_lean_in_rep: float = 0.0
        self._depth_reached_in_rep: bool = False

    def _speak(self, msg: str) -> None:
        if self.speech is None:
            return
        for method in ("say", "speak"):
            fn = getattr(self.speech, method, None)
            if callable(fn):
                try:
                    fn(msg)
                except Exception:
                    pass
                return

    def set_facing(self, facing: str) -> None:
        if facing and facing.upper() in ("LEFT", "RIGHT"):
            self.facing_dir = facing.upper()
            self.metrics.facing_dir = self.facing_dir

    def toggle_facing(self) -> str:
        self.auto_dir = False
        self.facing_dir = "LEFT" if self.facing_dir == "RIGHT" else "RIGHT"
        self.metrics.facing_dir = self.facing_dir
        return self.facing_dir

    def toggle_auto_dir(self) -> bool:
        self.auto_dir = not self.auto_dir
        return self.auto_dir

    def reset(self) -> None:
        self.state = "RAISE HANDS" if self.person_detected else "NO PERSON"
        self.rep_count = 0
        self._hands_hold_sec = 0.0
        self._rep_elapsed = 0.0
        self._peak_flex_in_rep = 0.0
        self._max_lean_in_rep = 0.0
        self._depth_reached_in_rep = False
        self.banner_text = "COUNTER RESET - RAISE HANDS FORWARD TO START"
        self.banner_level = "info"

    def _compute_metrics(self, pf: base.PoseFrame) -> SquatMetrics:
        left_ids = [base.L_SH, base.L_HIP, base.L_KNEE, base.L_ANK, base.L_TOE, base.L_HEEL]
        right_ids = [base.R_SH, base.R_HIP, base.R_KNEE, base.R_ANK, base.R_TOE, base.R_HEEL]
        use_left = float(np.mean(pf.vis[left_ids[:4]])) >= float(np.mean(pf.vis[right_ids[:4]]))

        sh = pf.xy[base.L_SH if use_left else base.R_SH]
        elb = pf.xy[base.L_ELB if use_left else base.R_ELB]
        wri = pf.xy[base.L_WRI if use_left else base.R_WRI]
        hip = pf.xy[base.L_HIP if use_left else base.R_HIP]
        knee = pf.xy[base.L_KNEE if use_left else base.R_KNEE]
        ank = pf.xy[base.L_ANK if use_left else base.R_ANK]
        toe = pf.xy[base.L_TOE if use_left else base.R_TOE]
        heel = pf.xy[base.L_HEEL if use_left else base.R_HEEL]

        if self.auto_dir:
            if float(pf.vis[base.L_TOE if use_left else base.R_TOE]) > 0.45:
                self.facing_dir = "RIGHT" if float(toe[0]) >= float(heel[0]) else "LEFT"
            else:
                self.facing_dir = "RIGHT" if float(pf.xy[base.NOSE, 0]) >= float(sh[0]) else "LEFT"

        interior_knee = base.angle_3pts(hip, knee, ank)
        knee_flexion = base.clip(180.0 - interior_knee, 0.0, 175.0)
        hip_angle = base.angle_3pts(sh, hip, knee)

        dx = abs(float(sh[0] - hip[0]))
        dy = max(1e-6, float(hip[1] - sh[1]))
        torso_lean = math.degrees(math.atan2(dx, dy))

        # Measure arm raise angle from downward vertical (0 deg = arms down, 90 deg = horizontal forward)
        arm_target = wri if float(pf.vis[base.L_WRI if use_left else base.R_WRI]) >= 0.40 else elb
        arm_dx = abs(float(arm_target[0] - sh[0]))
        arm_dy = float(arm_target[1] - sh[1])  # >0 below shoulder, <=0 at/above shoulder
        arm_raise_deg = math.degrees(math.atan2(arm_dx, arm_dy))
        hands_raised = arm_raise_deg >= ARM_RAISE_MIN_DEG

        posture_ok = torso_lean <= SQUAT_MAX_TORSO_LEAN_DEG
        depth_reached = knee_flexion >= SQUAT_TARGET_DEPTH_DEG

        return SquatMetrics(
            knee_flexion_deg=knee_flexion,
            hip_angle_deg=hip_angle,
            torso_lean_deg=torso_lean,
            arm_raise_deg=arm_raise_deg,
            facing_dir=self.facing_dir,
            hands_raised=hands_raised,
            depth_reached=depth_reached,
            posture_ok=posture_ok,
        )

    def update(self, pf: Optional[base.PoseFrame], dt: float) -> SquatMetrics:
        if not is_valid_standing_squat_person(pf):
            self.person_detected = False
            self.state = "NO PERSON"
            self._hands_hold_sec = 0.0
            self.metrics = SquatMetrics(facing_dir=self.facing_dir)
            self.banner_text = "NO PERSON DETECTED - STAND SIDEWAYS"
            self.banner_level = "info"
            self.tip_text = (
                "1. Stand sideways (LEFT or RIGHT profile) 2 to 3 meters from the camera.\n"
                "2. Keep head, shoulders, hips, knees, and feet fully visible.\n"
                "3. Ghost Mode will activate automatically once your body is detected."
            )
            return self.metrics

        self.person_detected = True
        m = self._compute_metrics(pf)
        self.metrics = m
        k_flex = m.knee_flexion_deg or 0.0
        lean = m.torso_lean_deg or 0.0
        arm_deg = m.arm_raise_deg or 0.0

        # Step 2: Body detected -> Ghost Mode active -> Ask to raise hands forward first
        if self.state in ("NO PERSON", "RAISE HANDS"):
            self.state = "RAISE HANDS"
            if m.hands_raised:
                self._hands_hold_sec += max(0.0, dt)
                self.banner_text = "HOLD HANDS FORWARD - STARTING..."
                self.banner_level = "good"
                self.tip_text = f"Arms raised ({arm_deg:.0f} deg). Hold steady to start exercise..."
                if self._hands_hold_sec >= HANDS_HOLD_START_SEC:
                    self.state = "READY"
                    self.banner_text = "HANDS READY - DESCEND INTO SQUAT"
                    self.banner_level = "good"
                    self.tip_text = f"Exercise started! Push hips back and squat down to parallel (>= {SQUAT_TARGET_DEPTH_DEG:.0f} deg)."
                    self._speak("Ready, begin squats")
            else:
                self._hands_hold_sec = 0.0
                self.banner_text = "BODY DETECTED - RAISE HANDS FORWARD TO START"
                self.banner_level = "warn"
                self.tip_text = (
                    f"Body detected & Ghost Mode active!\n"
                    f"Raise both hands straight forward to shoulder height (current: {arm_deg:.0f} / {ARM_RAISE_MIN_DEG:.0f} deg) "
                    f"to start the squat exercise."
                )
                self._speak("Body detected. Raise your hands forward to start")
            return self.metrics

        # Step 3 & 4: Exercise active (READY -> DESCENDING -> PARALLEL DEPTH -> ASCENDING)
        if self.state == "READY":
            if k_flex > SQUAT_DESCEND_START_DEG:
                self.state = "DESCENDING"
                self._rep_elapsed = max(0.0, dt)
                self._peak_flex_in_rep = k_flex
                self._max_lean_in_rep = lean
                self._depth_reached_in_rep = k_flex >= SQUAT_TARGET_DEPTH_DEG
                self.banner_text = "DESCENDING - SIT HIPS BACK"
                self.banner_level = "info"
            else:
                self.banner_text = "READY - DESCEND INTO SQUAT"
                self.banner_level = "info"
                self.tip_text = (
                    "Keep hands extended forward, push hips backward first, and bend knees "
                    f"until knee flexion reaches >= {SQUAT_TARGET_DEPTH_DEG:.0f} deg."
                )

        elif self.state == "DESCENDING":
            self._rep_elapsed += max(0.0, dt)
            self._peak_flex_in_rep = max(self._peak_flex_in_rep, k_flex)
            self._max_lean_in_rep = max(self._max_lean_in_rep, lean)

            if not m.posture_ok:
                self.banner_text = f"EXCESSIVE TORSO LEAN ({lean:.0f} deg > {SQUAT_MAX_TORSO_LEAN_DEG:.0f} deg)"
                self.banner_level = "alert"
                self.tip_text = f"Keep your chest proud and maintain neutral torso alignment (<= {SQUAT_MAX_TORSO_LEAN_DEG:.0f} deg)."
                self._speak("Keep your chest up")
            elif k_flex >= SQUAT_TARGET_DEPTH_DEG:
                self.state = "PARALLEL DEPTH"
                self._depth_reached_in_rep = True
                self.banner_text = "GOOD SQUAT DEPTH - DRIVE UP"
                self.banner_level = "good"
                self.tip_text = f"Parallel depth reached (>= {SQUAT_TARGET_DEPTH_DEG:.0f} deg)! Drive through your heels to stand tall."
                self._speak("Good depth, drive up")
            elif k_flex <= SQUAT_STAND_MAX_FLEX_DEG:
                self.state = "READY"
                self.banner_text = f"SHALLOW REP - SQUAT LOWER (>= {SQUAT_TARGET_DEPTH_DEG:.0f} DEG)"
                self.banner_level = "warn"
                self.tip_text = f"Descend until knee flexion reaches at least {SQUAT_TARGET_DEPTH_DEG:.0f} degrees before standing up."
                self._speak("Squat lower to parallel")
            else:
                self.banner_text = f"DESCENDING - KNEE FLEXION {k_flex:.0f} / {SQUAT_TARGET_DEPTH_DEG:.0f} DEG"
                self.banner_level = "info"
                self.tip_text = "Align your body with the dotted blue ghost and lower hips to parallel."

        elif self.state == "PARALLEL DEPTH":
            self._rep_elapsed += max(0.0, dt)
            self._peak_flex_in_rep = max(self._peak_flex_in_rep, k_flex)
            self._max_lean_in_rep = max(self._max_lean_in_rep, lean)
            self._depth_reached_in_rep = True

            if k_flex < SQUAT_TARGET_DEPTH_DEG - 10.0:
                self.state = "ASCENDING"
                self.banner_text = "ASCENDING - STAND UP TALL"
                self.banner_level = "good"
            else:
                self.banner_text = "GOOD SQUAT DEPTH - DRIVE UP"
                self.banner_level = "good"

        elif self.state == "ASCENDING":
            self._rep_elapsed += max(0.0, dt)
            self._peak_flex_in_rep = max(self._peak_flex_in_rep, k_flex)
            self._max_lean_in_rep = max(self._max_lean_in_rep, lean)

            if k_flex <= SQUAT_STAND_MAX_FLEX_DEG:
                if self._depth_reached_in_rep and self._rep_elapsed >= MIN_SQUAT_REP_SEC:
                    self.rep_count += 1
                    status = "PASS" if self._max_lean_in_rep <= SQUAT_MAX_TORSO_LEAN_DEG else "LEAN_WARN"
                    rec = SquatRepRecord(
                        rep_number=self.rep_count,
                        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        facing_dir=self.facing_dir,
                        peak_knee_flexion_deg=self._peak_flex_in_rep,
                        max_torso_lean_deg=self._max_lean_in_rep,
                        duration_sec=self._rep_elapsed,
                        status=status,
                    )
                    self.recorder.add(rec)
                    self.banner_text = f"REP {self.rep_count} COMPLETE ({self._peak_flex_in_rep:.0f} DEG)"
                    self.banner_level = "good"
                    self.tip_text = f"Valid rep {self.rep_count} logged! Stand tall and start next rep."
                    self._speak(f"Rep {self.rep_count}")
                self.state = "READY"
                self._rep_elapsed = 0.0
                self._peak_flex_in_rep = 0.0
                self._max_lean_in_rep = 0.0
                self._depth_reached_in_rep = False

        return self.metrics

    def draw_skeleton(self, frame: np.ndarray, pf: Optional[base.PoseFrame]) -> np.ndarray:
        if pf is None or not self.person_detected:
            return frame
        h, w = frame.shape[:2]
        bone_color = (74, 222, 128) if self.metrics.posture_ok else (80, 110, 250)

        for i, j in SQUAT_SKELETON:
            if float(pf.vis[i]) >= 0.45 and float(pf.vis[j]) >= 0.45:
                p1 = (int(pf.xy[i, 0] * w), int(pf.xy[i, 1] * h))
                p2 = (int(pf.xy[j, 0] * w), int(pf.xy[j, 1] * h))
                cv2.line(frame, p1, p2, bone_color, 3, cv2.LINE_AA)

        for idx in SQUAT_TRACKED:
            if float(pf.vis[idx]) >= 0.45:
                pt = (int(pf.xy[idx, 0] * w), int(pf.xy[idx, 1] * h))
                cv2.circle(frame, pt, 5, (255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(frame, pt, 3, (14, 165, 233), -1, cv2.LINE_AA)

        return frame


def main() -> None:
    cam = base.CameraManager()
    detector = base.PoseDetector()
    speech = base.SpeechFeedback(enabled=True)
    recorder = SquatCsvRecorder()
    session = SquatSession(speech, recorder)
    ghost = SquatGhostCoach()

    win = "WETRAT Bodyweight Squat Coach (Side View)"
    last_t = time.perf_counter()
    was_detected = False
    try:
        while True:
            now = time.perf_counter()
            dt = now - last_t
            last_t = now

            frame = cam.read(now)
            if frame is None:
                continue

            frame = cv2.flip(frame, 1)
            pf = detector.detect(frame, now)
            session.update(pf, dt)

            if session.person_detected and not was_detected:
                ghost.enabled = True
            was_detected = session.person_detected

            session.draw_skeleton(frame, pf)
            ghost.draw_overlay(frame, pf, session)

            cv2.imshow(win, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
            elif key in (ord("g"), ord("G")):
                ghost.toggle_enabled()
            elif key in (ord("d"), ord("D")):
                session.toggle_facing()
            elif key in (ord("r"), ord("R")):
                session.reset()
    finally:
        cam.release()
        detector.close()
        speech.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
