"""Draws the walking "ghost": an upright spine cone and head guide over the camera image."""
import math
from dataclasses import dataclass
from typing import Optional, Tuple
import cv2
import numpy as np
import single_leg_stance_coach as base
import walking_coach as wk
from core.settings import setting

GHOST_DARK_BLUE = (175, 35, 10)
GHOST_SPOT_OUTLINE = (245, 248, 255)
GHOST_OVERLAY_ALPHA = setting("display.ghost_opacity", 0.68)  # 0 = invisible guide figure, 1 = solid


@dataclass
class WalkingGhostEvaluation:
    spine_state: str = "IDEAL"
    face_state: str = "IDEAL"
    overall_match_pct: float = 0.0


class WalkingGhostCoach:
    """Side-View (LEFT & RIGHT profile) Face & Spine Ghost Overlay."""

    def __init__(self) -> None:
        self.enabled = True

    def evaluate_alignment(self, session: wk.WalkingSession) -> WalkingGhostEvaluation:
        ev = WalkingGhostEvaluation()
        m = session.metrics
        if not session.person_valid or m.back_angle_deg is None:
            return ev
        ev.spine_state = m.back_zone if m.back_zone in ("IDEAL", "MILD", "BAD") else "BAD"
        ev.face_state = "IDEAL" if m.head_up_ok else "BAD"
        score = 100.0 if ev.spine_state == "IDEAL" else (65.0 if ev.spine_state == "MILD" else 20.0)
        if ev.face_state != "IDEAL":
            score = max(15.0, score - 25.0)
        ev.overall_match_pct = score
        return ev

    def draw_ghost_overlay(
        self,
        canvas: np.ndarray,
        pf: Optional[base.PoseFrame],
        session: wk.WalkingSession,
        mirror: bool = True,
    ) -> WalkingGhostEvaluation:
        if not self.enabled or not session.person_valid or pf is None:
            return WalkingGhostEvaluation()

        ev = self.evaluate_alignment(session)
        h, w = canvas.shape[:2]

        def px(idx: int) -> Tuple[float, float]:
            x = (1.0 - float(pf.xy[idx, 0])) if mirror else float(pf.xy[idx, 0])
            return (x * w, float(pf.xy[idx, 1]) * h)

        sh_l, sh_r = px(base.L_SH), px(base.R_SH)
        hip_l, hip_r = px(base.L_HIP), px(base.R_HIP)
        sh_x, sh_y = 0.5 * (sh_l[0] + sh_r[0]), 0.5 * (sh_l[1] + sh_r[1])
        hip_x, hip_y = 0.5 * (hip_l[0] + hip_r[0]), 0.5 * (hip_l[1] + hip_r[1])
        torso_px = max(55.0, math.hypot(sh_x - hip_x, sh_y - hip_y))

        sign = 1.0 if session.facing_dir == "RIGHT" else -1.0
        overlay = canvas.copy()

        # 1. Ideal vertical spine cone (± exercises.walking.ideal_spine_tilt_deg)
        cone_h = torso_px * 1.45
        dx_5deg = math.tan(math.radians(wk.BACK_IDEAL_MAX_DEG)) * cone_h
        hip_pt = (int(round(hip_x)), int(round(hip_y)))
        cv2.line(overlay, hip_pt, (int(round(hip_x)), int(round(hip_y - cone_h))), (50, 230, 90), 2, cv2.LINE_AA)
        cv2.line(overlay, hip_pt, (int(round(hip_x - dx_5deg)), int(round(hip_y - cone_h))), (140, 240, 170), 1, cv2.LINE_AA)
        cv2.line(overlay, hip_pt, (int(round(hip_x + dx_5deg)), int(round(hip_y - cone_h))), (140, 240, 170), 1, cv2.LINE_AA)

        # 2. Vertical Spine Column
        neck_pt = (int(round(hip_x)), int(round(hip_y - torso_px * 1.14)))
        self._draw_spots(overlay, hip_pt, neck_pt, radius=6, spacing=18)

        spine_ring_col = (
            (50, 230, 80) if ev.spine_state == "IDEAL"
            else ((0, 195, 255) if ev.spine_state == "MILD" else (45, 70, 250))
        )
        for frac in (0.0, 0.35, 0.70, 1.0):
            vy = int(round(hip_y - frac * torso_px))
            vx = int(round(hip_x))
            cv2.circle(overlay, (vx, vy), 10, spine_ring_col, -1, cv2.LINE_AA)
            cv2.circle(overlay, (vx, vy), 6, GHOST_DARK_BLUE, -1, cv2.LINE_AA)

        # 3. Side-profile Face & Gaze Guide
        head_r = max(16, int(0.22 * torso_px))
        head_cx = int(round(hip_x + sign * 0.03 * torso_px))
        head_cy = int(round(hip_y - torso_px - head_r * 1.55))

        for deg in range(0, 360, 24):
            rad = math.radians(deg)
            hx = int(round(head_cx + head_r * math.cos(rad)))
            hy = int(round(head_cy + head_r * math.sin(rad)))
            cv2.circle(overlay, (hx, hy), 5, GHOST_SPOT_OUTLINE, -1, cv2.LINE_AA)
            cv2.circle(overlay, (hx, hy), 4, GHOST_DARK_BLUE, -1, cv2.LINE_AA)

        forehead_pt = (int(round(head_cx + sign * head_r * 0.85)), int(round(head_cy - head_r * 0.35)))
        nose_tip_pt = (int(round(head_cx + sign * head_r * 1.25)), int(round(head_cy + head_r * 0.05)))
        chin_pt = (int(round(head_cx + sign * head_r * 0.78)), int(round(head_cy + head_r * 0.85)))
        self._draw_spots(overlay, forehead_pt, nose_tip_pt, radius=5, spacing=12)
        self._draw_spots(overlay, nose_tip_pt, chin_pt, radius=5, spacing=12)

        eye_y = int(round(head_cy - head_r * 0.12))
        face_ring_col = (50, 230, 80) if ev.face_state == "IDEAL" else (45, 70, 250)
        cv2.line(
            overlay,
            (int(round(head_cx + sign * head_r * 0.35)), eye_y),
            (int(round(head_cx + sign * head_r * 2.15)), eye_y),
            face_ring_col,
            2,
            cv2.LINE_AA,
        )

        ear_target = (int(round(head_cx - sign * head_r * 0.15)), int(round(head_cy + head_r * 0.10)))
        for f_pt in (ear_target, nose_tip_pt):
            cv2.circle(overlay, f_pt, 9, face_ring_col, -1, cv2.LINE_AA)
            cv2.circle(overlay, f_pt, 5, GHOST_DARK_BLUE, -1, cv2.LINE_AA)

        cv2.addWeighted(overlay, GHOST_OVERLAY_ALPHA, canvas, 1.0 - GHOST_OVERLAY_ALPHA, 0, canvas)
        badge = f"FACE & SPINE GHOST | FACING {session.facing_dir} | SPINE <= 5 DEG"
        cv2.putText(canvas, badge, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (255, 255, 255), 3, cv2.LINE_AA)
        cv2.putText(canvas, badge, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, GHOST_DARK_BLUE, 2, cv2.LINE_AA)
        return ev

    @staticmethod
    def _draw_spots(img, p1, p2, radius=6, spacing=18):
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if dist < 2:
            return
        steps = max(1, int(dist // spacing))
        for s in range(steps + 1):
            t = s / steps
            cx = int(round(p1[0] + (p2[0] - p1[0]) * t))
            cy = int(round(p1[1] + (p2[1] - p1[1]) * t))
            cv2.circle(img, (cx, cy), radius + 2, GHOST_SPOT_OUTLINE, -1, cv2.LINE_AA)
            cv2.circle(img, (cx, cy), radius, GHOST_DARK_BLUE, -1, cv2.LINE_AA)


GhostCoach = WalkingGhostCoach
