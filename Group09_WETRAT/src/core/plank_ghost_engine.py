"""Draws the plank "ghost": a straight 180-degree guide line from shoulders to feet over the camera image."""
import math
from typing import Optional, Tuple
import cv2
import numpy as np
import single_leg_stance_coach as base
import plank_coach as pk
from core.settings import setting

GHOST_DARK_BLUE = (175, 35, 10)
GHOST_SPOT_OUTLINE = (245, 248, 255)
GHOST_OVERLAY_ALPHA = setting("display.ghost_opacity", 0.68)  # 0 = invisible guide figure, 1 = solid


class PlankGhostCoach:
    """Side-View (LEFT & RIGHT profile) Straight-Line Plank Ghost Overlay."""

    def __init__(self) -> None:
        self.enabled = True

    def draw_ghost_overlay(
        self,
        canvas: np.ndarray,
        pf: Optional[base.PoseFrame],
        session: pk.PlankSession,
        mirror: bool = True,
    ) -> None:
        if not self.enabled or not session.person_valid or pf is None:
            return

        h, w = canvas.shape[:2]

        def px(idx: int) -> Tuple[float, float]:
            x = (1.0 - float(pf.xy[idx, 0])) if mirror else float(pf.xy[idx, 0])
            return (x * w, float(pf.xy[idx, 1]) * h)

        p_sh = (0.5 * (px(base.L_SH)[0] + px(base.R_SH)[0]), 0.5 * (px(base.L_SH)[1] + px(base.R_SH)[1]))
        p_distal = (
            (0.5 * (px(base.L_KNEE)[0] + px(base.R_KNEE)[0]), 0.5 * (px(base.L_KNEE)[1] + px(base.R_KNEE)[1]))
            if session.plank_mode == "Knees"
            else (0.5 * (px(base.L_ANK)[0] + px(base.R_ANK)[0]), 0.5 * (px(base.L_ANK)[1] + px(base.R_ANK)[1]))
        )

        # Ideal 180° straight line connecting shoulder to ankle (or knee)
        t_sh = (int(round(p_sh[0])), int(round(p_sh[1])))
        t_end = (int(round(p_distal[0])), int(round(p_distal[1])))
        t_hip = (int(round(0.5 * (t_sh[0] + t_end[0]))), int(round(0.5 * (t_sh[1] + t_end[1]))))

        overlay = canvas.copy()
        self._draw_spots(overlay, t_sh, t_end, radius=6, spacing=18)

        ring_col = (50, 230, 80) if session.form_status == "GOOD" else (45, 70, 250)
        for pt in (t_sh, t_hip, t_end):
            cv2.circle(overlay, pt, 10, ring_col, -1, cv2.LINE_AA)
            cv2.circle(overlay, pt, 6, GHOST_DARK_BLUE, -1, cv2.LINE_AA)

        cv2.addWeighted(overlay, GHOST_OVERLAY_ALPHA, canvas, 1.0 - GHOST_OVERLAY_ALPHA, 0, canvas)
        badge = f"PLANK LINE GHOST ({session.plank_mode.upper()}) | {session.facing_dir} SIDE | 180 DEG"
        cv2.putText(canvas, badge, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (255, 255, 255), 3, cv2.LINE_AA)
        cv2.putText(canvas, badge, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, GHOST_DARK_BLUE, 2, cv2.LINE_AA)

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


GhostCoach = PlankGhostCoach
