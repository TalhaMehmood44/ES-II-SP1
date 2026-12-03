# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - PHYSIOLOGICALLY REALISTIC SQUAT GHOST ENGINE
===================================================================
- Renders a high-contrast dotted-blue floor-anchored side-view squat ghost
  skeleton (`draw_overlay`, `draw_ghost_overlay`, `render_sidebar_simulation`,
  `render_simulation_card`).
- Ghost Mode Workflow:
  1. Detects full human body first (does NOT auto-start squatting).
  2. Holds upright READY stance and draws a shoulder-level `HAND TARGET` box
     asking the patient to raise their hands.
  3. Starts the squat guide ONLY after wrists enter the shoulder-level target
     zone and hold steady for 0.45s.
- Slow, controlled rehabilitation pace: 8.5 seconds per repetition.
- Anatomically realistic joint limits: minimum knee flexion 98 deg (safe parallel
  depth), shin forward tilt <= 22 deg, and forward torso lean <= 26 deg.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np


@dataclass
class SquatGhostEvaluation:
    """Alignment evaluation returned by `SquatGhostCoach`."""

    aligned_joints: Dict[int, str] = field(default_factory=dict)
    overall_match_pct: float = 0.0
    aligned: bool = False
    message: str = "WAITING FOR BODY"
    target_knee_deg: float = 176.0
    target_trunk_deg: float = 3.0
    phase_label: str = "WAITING FOR BODY"


class SquatGhostCoach:
    """Floor-anchored side-view dotted-blue biomechanical squat ghost coach."""

    CYCLE_DURATION_S: float = 8.5          # Slow, controlled 8.5s rehab tempo
    HAND_HOLD_REQUIRED_S: float = 0.45     # Hold hands at shoulder target 0.45s to start
    MIN_KNEE_FLEXION_DEG: float = 98.0     # Safe parallel squat (never hyper-deep)
    MAX_TRUNK_LEAN_DEG: float = 26.0       # Controlled upright torso inclination

    def __init__(
        self,
        tolerance_deg: float = 18.0,
        cycle_seconds: float = 8.5,
        **_kwargs,
    ) -> None:
        self.tolerance_deg: float = float(tolerance_deg)
        self.cycle_seconds: float = max(7.5, float(cycle_seconds))
        self.enabled: bool = True
        self.facing: str = "RIGHT"
        self._manual_facing: bool = False

        self.started: bool = False
        self.hands_raised: bool = False
        self.person_detected: bool = False
        self._hand_raise_since: Optional[float] = None
        self._last_seen_body_ts: float = 0.0
        self._cycle_start_ts: Optional[float] = None

        self.phase_label: str = "WAITING FOR BODY"
        self.target_knee_deg: float = 176.0
        self.target_trunk_deg: float = 3.0
        self.rep_count: int = 0

    # -----------------------------------------------------------------------
    # Controls expected by `squat_coach.py` and `screen_squat_training.py`
    # -----------------------------------------------------------------------
    def set_facing(self, direction: str) -> str:
        d = str(direction or "RIGHT").strip().upper()
        self.facing = "LEFT" if d.startswith("L") else "RIGHT"
        self._manual_facing = True
        return self.facing

    def toggle_facing(self) -> str:
        self.facing = "LEFT" if self.facing == "RIGHT" else "RIGHT"
        self._manual_facing = True
        return self.facing

    def toggle_enabled(self) -> bool:
        self.enabled = not self.enabled
        if not self.enabled:
            self.reset()
        return self.enabled

    def reset_clock(self) -> None:
        """Reinitializes the squat cycle clock cleanly."""
        self._cycle_start_ts = time.time() if self.started else None
        self._hand_raise_since = None
        self.rep_count = 0

    def reset(self) -> None:
        self.started = False
        self.hands_raised = False
        self.person_detected = False
        self._hand_raise_since = None
        self._cycle_start_ts = None
        self.phase_label = "WAITING FOR BODY"
        self.target_knee_deg = 176.0
        self.target_trunk_deg = 3.0
        self.rep_count = 0

    # -----------------------------------------------------------------------
    # Pose extraction, Facing Detection & Shoulder Hand-Raise Trigger Gate
    # -----------------------------------------------------------------------
    @staticmethod
    def _extract_xy_vis(pf: Any, w: int, h: int) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        if pf is None:
            return None, None
        detected = bool(getattr(pf, "detected", getattr(pf, "has_pose", True)))
        xy = getattr(pf, "xy", None)
        vis = getattr(pf, "vis", None)
        if not detected or xy is None:
            return None, None

        pts = np.asarray(xy, dtype=np.float32)
        if pts.ndim != 2 or pts.shape[0] < 29:
            return None, None

        pts_px = pts.copy()
        if float(np.max(pts_px)) <= 2.0:
            pts_px[:, 0] *= float(w)
            pts_px[:, 1] *= float(h)

        vis_arr = np.asarray(vis, dtype=np.float32) if vis is not None else np.ones(pts.shape[0], dtype=np.float32)
        return pts_px, vis_arr

    def _infer_facing_from_pose(self, pts: np.ndarray, vis: np.ndarray) -> str:
        if self._manual_facing:
            return self.facing

        if pts.shape[0] >= 33 and vis[31] >= 0.35 and vis[29] >= 0.35:
            return "RIGHT" if pts[31, 0] >= pts[29, 0] else "LEFT"
        if pts.shape[0] >= 33 and vis[32] >= 0.35 and vis[30] >= 0.35:
            return "RIGHT" if pts[32, 0] >= pts[30, 0] else "LEFT"
        if vis[0] >= 0.35 and vis[11] >= 0.35 and vis[12] >= 0.35:
            sh_x = 0.5 * (pts[11, 0] + pts[12, 0])
            return "RIGHT" if pts[0, 0] >= sh_x else "LEFT"
        return self.facing

    def check_hands_raised(self, pf: Any, w: int = 640, h: int = 480) -> bool:
        """
        1. Verifies full human body presence first.
        2. Checks if visible wrist(s) are raised to shoulder level
           (`wrist_y <= shoulder_y + 0.22 * torso_h`).
        """
        pts, vis = self._extract_xy_vis(pf, w, h)
        if pts is None or vis is None:
            self.person_detected = False
            self.hands_raised = False
            return False

        core_ids = [11, 12, 23, 24, 25, 26, 27, 28]
        visible_core = sum(1 for i in core_ids if i < len(vis) and vis[i] >= 0.35)
        if visible_core < 5:
            self.person_detected = False
            self.hands_raised = False
            return False

        self.person_detected = True
        self._last_seen_body_ts = time.time()
        self.facing = self._infer_facing_from_pose(pts, vis)

        sh_y = float(min(pts[11, 1], pts[12, 1]))
        hip_y = float(max(pts[23, 1], pts[24, 1]))
        torso_h = max(30.0, abs(hip_y - sh_y))
        trigger_y_limit = sh_y + 0.22 * torso_h

        visible_wrists = []
        if 15 < len(vis) and vis[15] >= 0.35:
            visible_wrists.append(pts[15, 1] <= trigger_y_limit)
        if 16 < len(vis) and vis[16] >= 0.35:
            visible_wrists.append(pts[16, 1] <= trigger_y_limit)

        if visible_wrists:
            raised_now = all(visible_wrists)
        else:
            left_ok = 15 < len(vis) and vis[15] >= 0.25 and pts[15, 1] <= trigger_y_limit
            right_ok = 16 < len(vis) and vis[16] >= 0.25 and pts[16, 1] <= trigger_y_limit
            raised_now = bool(left_ok or right_ok)

        self.hands_raised = raised_now
        return raised_now

    def _cycle_phase(self) -> float:
        """Returns normalized squat depth `alpha` in [0.0, 1.0] using slow 8.5s rehab cycle."""
        if not self.started or self._cycle_start_ts is None:
            self.target_knee_deg = 176.0
            self.target_trunk_deg = 3.0
            return 0.0

        elapsed = max(0.0, time.time() - self._cycle_start_ts)
        self.rep_count = int(elapsed // self.cycle_seconds)
        t_in_cycle = elapsed % self.cycle_seconds

        # Slow, controlled 8.5s rehabilitation tempo:
        #   0.0s .. 1.6s : Upright Setup / Top Pause (alpha = 0.0)
        #   1.6s .. 4.4s : Slow Eccentric Descent (2.8s smooth cosine ease)
        #   4.4s .. 5.8s : Isometric Parallel Hold (1.4s hold at 98 deg)
        #   5.8s .. 8.5s : Controlled Concentric Ascent (2.7s smooth cosine ease)
        t_stand_end = 1.6
        t_desc_end = 4.4
        t_hold_end = 5.8

        if t_in_cycle < t_stand_end:
            alpha = 0.0
            self.phase_label = "TOP READY (BREATHE IN)"
        elif t_in_cycle < t_desc_end:
            u = (t_in_cycle - t_stand_end) / (t_desc_end - t_stand_end)
            alpha = 0.5 * (1.0 - math.cos(math.pi * u))
            self.phase_label = "SLOW DESCENT (CONTROL KNEES)"
        elif t_in_cycle < t_hold_end:
            alpha = 1.0
            self.phase_label = "HOLD PARALLEL (98 DEG KNEE)"
        else:
            u = (t_in_cycle - t_hold_end) / (self.cycle_seconds - t_hold_end)
            alpha = 1.0 - 0.5 * (1.0 - math.cos(math.pi * u))
            self.phase_label = "SLOW ASCENT (DRIVE HEELS)"

        self.target_knee_deg = round(176.0 - alpha * (176.0 - self.MIN_KNEE_FLEXION_DEG), 1)
        self.target_trunk_deg = round(3.0 + alpha * (self.MAX_TRUNK_LEAN_DEG - 3.0), 1)
        return float(alpha)

    def update(self, pf: Any = None, w: int = 640, h: int = 480) -> float:
        """Advances state machine: waits for body + raised hands before starting cycle."""
        now = time.time()
        raised = self.check_hands_raised(pf, w=w, h=h)

        if not self.person_detected:
            self._hand_raise_since = None
            if self.started and (now - self._last_seen_body_ts) > 2.5:
                self.started = False
                self._cycle_start_ts = None
            if not self.started:
                self.phase_label = "STEP INTO FRAME (FULL BODY)"
                self.target_knee_deg = 176.0
                self.target_trunk_deg = 3.0
                return 0.0

        if not self.started:
            if raised:
                if self._hand_raise_since is None:
                    self._hand_raise_since = now
                held = now - self._hand_raise_since
                if held >= self.HAND_HOLD_REQUIRED_S:
                    self.started = True
                    self._cycle_start_ts = now
                    self.phase_label = "STARTED - FOLLOW SLOW GHOST"
                else:
                    pct = int(min(100, (held / self.HAND_HOLD_REQUIRED_S) * 100))
                    self.phase_label = f"HOLD HANDS AT TARGET... {pct}%"
            else:
                self._hand_raise_since = None
                self.phase_label = "BODY DETECTED - RAISE HANDS TO TARGET"
            self.target_knee_deg = 176.0
            self.target_trunk_deg = 3.0
            return 0.0

        return self._cycle_phase()

    # -----------------------------------------------------------------------
    # Rigid-Link Biomechanical Kinematics (Anatomically Realistic Angles)
    # -----------------------------------------------------------------------
    def _compute_pose(
        self,
        phase: float,
        ankle_xy: Tuple[float, float],
        height_px: float,
        facing_dir: str = "RIGHT",
        arms_raised_cue: bool = False,
    ) -> Dict[str, Tuple[int, int]]:
        sign = 1.0 if str(facing_dir).upper().startswith("R") else -1.0
        H = max(160.0, float(height_px))

        shin_len = 0.255 * H
        thigh_len = 0.265 * H
        torso_len = 0.305 * H
        upper_arm_len = 0.175 * H
        forearm_len = 0.160 * H
        head_offset = 0.115 * H

        ax, ay = float(ankle_xy[0]), float(ankle_xy[1])
        toe = (ax + sign * 0.085 * H, ay)
        heel = (ax - sign * 0.035 * H, ay)

        # Anatomically realistic joint limits:
        # Shin tilts max 22 deg, thigh rotates back max 58 deg -> knee angle >= 98 deg
        shin_fwd_rad = math.radians(4.0 + phase * 18.0)
        thigh_back_rad = math.radians(4.0 + phase * 54.0)
        trunk_fwd_rad = math.radians(3.0 + phase * (self.MAX_TRUNK_LEAN_DEG - 3.0))

        kx = ax + sign * shin_len * math.sin(shin_fwd_rad)
        ky = ay - shin_len * math.cos(shin_fwd_rad)

        hx = kx - sign * thigh_len * math.sin(thigh_back_rad)
        hy = ky - thigh_len * math.cos(thigh_back_rad)

        sx = hx + sign * torso_len * math.sin(trunk_fwd_rad)
        sy = hy - torso_len * math.cos(trunk_fwd_rad)

        head_x = sx + sign * 0.02 * H
        head_y = sy - head_offset

        if arms_raised_cue:
            el_x = sx + sign * upper_arm_len * 0.92
            el_y = sy - upper_arm_len * 0.15
            wr_x = el_x + sign * forearm_len * 0.95
            wr_y = el_y - forearm_len * 0.10
        else:
            arm_raise = 0.25 + 0.70 * phase
            el_x = sx + sign * upper_arm_len * arm_raise
            el_y = sy + upper_arm_len * (1.0 - 0.85 * arm_raise)
            wr_x = el_x + sign * forearm_len * (0.45 + 0.50 * phase)
            wr_y = el_y + forearm_len * (0.65 - 0.72 * phase)

        return {
            "heel": (int(round(heel[0])), int(round(heel[1]))),
            "toe": (int(round(toe[0])), int(round(toe[1]))),
            "ankle": (int(round(ax)), int(round(ay))),
            "knee": (int(round(kx)), int(round(ky))),
            "hip": (int(round(hx)), int(round(hy))),
            "shoulder": (int(round(sx)), int(round(sy))),
            "head": (int(round(head_x)), int(round(head_y))),
            "elbow": (int(round(el_x)), int(round(el_y))),
            "wrist": (int(round(wr_x)), int(round(wr_y))),
        }

    @staticmethod
    def _draw_dotted_line(
        canvas: np.ndarray,
        p1: Tuple[int, int],
        p2: Tuple[int, int],
        color: Tuple[int, int, int],
        radius: int = 3,
        step: int = 11,
    ) -> None:
        """Draws a crisp dotted-blue limb segment clearly distinct from live solid bones."""
        x1, y1 = float(p1[0]), float(p1[1])
        x2, y2 = float(p2[0]), float(p2[1])
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist < 1.0:
            cv2.circle(canvas, p1, radius, color, -1, lineType=cv2.LINE_AA)
            return
        steps = max(2, int(dist // step))
        for i in range(steps + 1):
            t = i / float(steps)
            cx = int(round(x1 + (x2 - x1) * t))
            cy = int(round(y1 + (y2 - y1) * t))
            cv2.circle(canvas, (cx, cy), radius, color, -1, lineType=cv2.LINE_AA)

    def _draw_ghost_rig(self, canvas: np.ndarray, joints: Dict[str, Tuple[int, int]], is_waiting: bool) -> None:
        dot_col = (255, 200, 65) if is_waiting else (255, 165, 25)   # High-contrast BGR electric blue
        halo_col = (255, 242, 210)
        core_col = (210, 95, 15)

        segments = [
            ("heel", "toe"),
            ("ankle", "knee"),
            ("knee", "hip"),
            ("hip", "shoulder"),
            ("shoulder", "head"),
            ("shoulder", "elbow"),
            ("elbow", "wrist"),
        ]
        for a_key, b_key in segments:
            self._draw_dotted_line(canvas, joints[a_key], joints[b_key], dot_col, radius=3, step=10)

        # Dotted head ring
        hx, hy = joints["head"]
        for deg in range(0, 360, 24):
            rad = math.radians(deg)
            px = int(round(hx + 14 * math.cos(rad)))
            py = int(round(hy + 14 * math.sin(rad)))
            cv2.circle(canvas, (px, py), 2, dot_col, -1, lineType=cv2.LINE_AA)

        for k in ("ankle", "knee", "hip", "shoulder", "elbow", "wrist"):
            pt = joints[k]
            cv2.circle(canvas, pt, 7, halo_col, -1, lineType=cv2.LINE_AA)
            cv2.circle(canvas, pt, 4, core_col, -1, lineType=cv2.LINE_AA)

    # -----------------------------------------------------------------------
    # Alignment Evaluation & Frame Overlays
    # -----------------------------------------------------------------------
    def evaluate_alignment(self, session: Any = None, pf: Any = None) -> SquatGhostEvaluation:
        if not self.enabled:
            return SquatGhostEvaluation(
                aligned_joints={},
                overall_match_pct=0.0,
                aligned=False,
                message="Ghost Mode Off",
                target_knee_deg=self.target_knee_deg,
                target_trunk_deg=self.target_trunk_deg,
                phase_label="OFF",
            )

        if not self.started:
            return SquatGhostEvaluation(
                aligned_joints={},
                overall_match_pct=100.0 if self.hands_raised else 0.0,
                aligned=self.hands_raised,
                message=self.phase_label,
                target_knee_deg=176.0,
                target_trunk_deg=3.0,
                phase_label=self.phase_label,
            )

        user_knee = float(getattr(session, "knee_angle", self.target_knee_deg)) if session is not None else self.target_knee_deg
        user_trunk = float(getattr(session, "trunk_angle", self.target_trunk_deg)) if session is not None else self.target_trunk_deg

        knee_err = abs(user_knee - self.target_knee_deg)
        trunk_err = abs(user_trunk - self.target_trunk_deg)

        knee_ok = knee_err <= self.tolerance_deg
        trunk_ok = trunk_err <= self.tolerance_deg

        knee_score = max(0.0, min(100.0, 100.0 - (knee_err / max(1.0, self.tolerance_deg)) * 35.0))
        trunk_score = max(0.0, min(100.0, 100.0 - (trunk_err / max(1.0, self.tolerance_deg)) * 35.0))
        match_pct = round(0.6 * knee_score + 0.4 * trunk_score, 1)

        aligned_joints = {
            11: "IDEAL" if trunk_ok else "BAD",
            12: "IDEAL" if trunk_ok else "BAD",
            23: "IDEAL" if (knee_ok and trunk_ok) else "BAD",
            24: "IDEAL" if (knee_ok and trunk_ok) else "BAD",
            25: "IDEAL" if knee_ok else "BAD",
            26: "IDEAL" if knee_ok else "BAD",
            27: "IDEAL",
            28: "IDEAL",
        }

        return SquatGhostEvaluation(
            aligned_joints=aligned_joints,
            overall_match_pct=match_pct,
            aligned=bool(knee_ok and trunk_ok),
            message=self.phase_label,
            target_knee_deg=self.target_knee_deg,
            target_trunk_deg=self.target_trunk_deg,
            phase_label=self.phase_label,
        )

    def draw_ghost_overlay(
        self,
        canvas: np.ndarray,
        pf: Any = None,
        session: Any = None,
        mirror: bool = False,
    ) -> SquatGhostEvaluation:
        if canvas is None or not self.enabled:
            return self.evaluate_alignment(session=session, pf=pf)

        h, w = canvas.shape[:2]
        alpha = self.update(pf=pf, w=w, h=h)
        pts, vis = self._extract_xy_vis(pf, w, h)

        sess_facing = getattr(session, "facing", getattr(session, "facing_dir", None)) if session is not None else None
        effective_facing = self.facing
        if not self._manual_facing and isinstance(sess_facing, str) and sess_facing.upper() in ("LEFT", "RIGHT"):
            effective_facing = sess_facing.upper()

        if pts is not None and vis is not None:
            left_ank = pts[27] if (27 < len(vis) and vis[27] >= 0.3) else None
            right_ank = pts[28] if (28 < len(vis) and vis[28] >= 0.3) else None
            if left_ank is not None and right_ank is not None:
                ank_x = 0.5 * (left_ank[0] + right_ank[0])
                ank_y = max(left_ank[1], right_ank[1])
            elif right_ank is not None:
                ank_x, ank_y = float(right_ank[0]), float(right_ank[1])
            elif left_ank is not None:
                ank_x, ank_y = float(left_ank[0]), float(left_ank[1])
            else:
                ank_x, ank_y = w * 0.5, h * 0.88

            if mirror:
                ank_x = float(w) - ank_x

            sh_y = float(min(pts[11, 1], pts[12, 1]))
            body_h = max(180.0, (ank_y - sh_y) / 0.82)
        else:
            ank_x, ank_y = w * 0.5, h * 0.88
            body_h = h * 0.68

        display_facing = effective_facing
        if mirror:
            display_facing = "LEFT" if effective_facing == "RIGHT" else "RIGHT"

        joints = self._compute_pose(
            phase=alpha,
            ankle_xy=(ank_x, ank_y),
            height_px=body_h,
            facing_dir=display_facing,
            arms_raised_cue=(not self.started),
        )

        # Floor anchor line
        floor_y = joints["ankle"][1]
        cv2.line(
            canvas,
            (max(20, joints["ankle"][0] - 90), floor_y),
            (min(w - 20, joints["ankle"][0] + 90), floor_y),
            (100, 220, 140),
            2,
            lineType=cv2.LINE_AA,
        )

        self._draw_ghost_rig(canvas, joints, is_waiting=(not self.started))

        # Before start: highlight shoulder-level hand-raise target box
        if not self.started and self.person_detected:
            wr_x, wr_y = joints["wrist"]
            box_col = (80, 230, 120) if self.hands_raised else (40, 195, 255)
            cv2.rectangle(
                canvas,
                (max(10, wr_x - 38), max(10, wr_y - 38)),
                (min(w - 10, wr_x + 38), min(h - 10, wr_y + 38)),
                box_col,
                2,
                lineType=cv2.LINE_AA,
            )
            cv2.putText(
                canvas,
                "HAND TARGET",
                (max(10, wr_x - 48), max(22, wr_y - 46)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                box_col,
                2,
                lineType=cv2.LINE_AA,
            )

        banner_txt = (
            f"GHOST: {self.phase_label}"
            if not self.started
            else f"GHOST: {self.phase_label} | Target Knee: {self.target_knee_deg:.0f} deg (Slow 8.5s)"
        )
        cv2.rectangle(canvas, (14, 12), (min(w - 14, 625), 44), (15, 23, 42), -1)
        cv2.putText(
            canvas,
            banner_txt,
            (22, 33),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (120, 240, 180) if self.started else (80, 215, 255),
            2,
            lineType=cv2.LINE_AA,
        )

        return self.evaluate_alignment(session=session, pf=pf)

    def draw_overlay(
        self,
        frame: np.ndarray,
        pf: Any = None,
        session: Any = None,
        mirror: bool = False,
        **_kwargs,
    ) -> SquatGhostEvaluation:
        return self.draw_ghost_overlay(canvas=frame, pf=pf, session=session, mirror=mirror)

    def draw_anchored_ghost(
        self,
        frame_bgr: np.ndarray,
        pose_frame: Any = None,
        facing: str = "RIGHT",
        active: Optional[bool] = None,
        mirror: bool = False,
        **_kwargs,
    ) -> np.ndarray:
        if active is not None:
            self.enabled = bool(active)
        if facing:
            self.set_facing(facing)
        self.draw_ghost_overlay(frame_bgr, pf=pose_frame, session=None, mirror=mirror)
        return frame_bgr

    def render_sidebar_simulation(
        self,
        width: int = 320,
        height: int = 220,
        facing_dir: Optional[str] = None,
        stage_hint: Optional[str] = None,
        facing: Optional[str] = None,
        active: Optional[bool] = None,
        **_kwargs,
    ) -> np.ndarray:
        panel = np.zeros((height, width, 3), dtype=np.uint8)
        panel[:] = (22, 17, 11)

        if active is False or not self.enabled:
            cv2.putText(
                panel,
                "Ghost Guide Paused",
                (max(12, width // 2 - 75), height // 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (160, 175, 195),
                1,
                lineType=cv2.LINE_AA,
            )
            return panel

        use_facing = facing_dir or facing or self.facing
        alpha = self._cycle_phase() if self.started else 0.0

        joints = self._compute_pose(
            phase=alpha,
            ankle_xy=(width * 0.48, height * 0.86),
            height_px=height * 0.72,
            facing_dir=use_facing,
            arms_raised_cue=(not self.started),
        )
        cv2.line(panel, (24, int(height * 0.86)), (width - 24, int(height * 0.86)), (90, 190, 130), 2)
        self._draw_ghost_rig(panel, joints, is_waiting=(not self.started))

        status_line = (
            "Raise Hands to Start"
            if not self.started
            else f"Slow Squat | Knee {self.target_knee_deg:.0f} deg"
        )
        cv2.putText(
            panel,
            status_line,
            (12, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (120, 240, 180) if self.started else (80, 215, 255),
            1,
            lineType=cv2.LINE_AA,
        )
        return panel

    def render_simulation_card(
        self,
        width: int = 320,
        height: int = 220,
        facing_dir: Optional[str] = None,
        stage_hint: Optional[str] = None,
        **_kwargs,
    ) -> np.ndarray:
        return self.render_sidebar_simulation(
            width=width,
            height=height,
            facing_dir=facing_dir,
            stage_hint=stage_hint,
            **_kwargs,
        )

    def render_simulation(
        self,
        width: int = 320,
        height: int = 220,
        facing_dir: Optional[str] = None,
        stage_hint: Optional[str] = None,
        **_kwargs,
    ) -> np.ndarray:
        return self.render_sidebar_simulation(
            width=width,
            height=height,
            facing_dir=facing_dir,
            stage_hint=stage_hint,
            **_kwargs,
        )


SquatGhostEngine = SquatGhostCoach
