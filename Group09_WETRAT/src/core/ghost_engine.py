"""Draws the single-leg stance "ghost": a guide skeleton over the camera image showing the target posture."""
import math
from typing import Optional, Tuple
import cv2
import numpy as np
import single_leg_stance_coach as coach
from core.settings import setting

GHOST_DARK_BLUE = (175, 35, 10)
GHOST_SPOT_OUTLINE = (245, 248, 255)
GHOST_OVERLAY_ALPHA = setting("display.ghost_opacity", 0.68)  # 0 = invisible guide figure, 1 = solid


class GhostCoach:
    """Side-View (LEFT & RIGHT profile) Single-Leg Stance Ghost Overlay."""

    def __init__(self) -> None:
        self.enabled = True

    def draw_ghost_overlay(
        self,
        canvas: np.ndarray,
        pf: Optional[coach.PoseFrame],
        session: coach.SingleLegStanceSession,
        mirror: bool = True,
    ) -> None:
        if not self.enabled or not session.person_valid or pf is None:
            return

        h, w = canvas.shape[:2]

        def px(idx: int) -> Tuple[float, float]:
            x = (1.0 - float(pf.xy[idx, 0])) if mirror else float(pf.xy[idx, 0])
            return (x * w, float(pf.xy[idx, 1]) * h)

        sh = (0.5 * (px(coach.L_SH)[0] + px(coach.R_SH)[0]), 0.5 * (px(coach.L_SH)[1] + px(coach.R_SH)[1]))
        hip = (0.5 * (px(coach.L_HIP)[0] + px(coach.R_HIP)[0]), 0.5 * (px(coach.L_HIP)[1] + px(coach.R_HIP)[1]))
        ank_l, ank_r = px(coach.L_ANK), px(coach.R_ANK)
        ank_ground_y = max(ank_l[1], ank_r[1])

        torso_px = max(55.0, math.hypot(sh[0] - hip[0], sh[1] - hip[1]))
        leg_px = max(70.0, ank_ground_y - hip[1])
        sign = 1.0 if session.facing_dir == "RIGHT" else -1.0

        overlay = canvas.copy()

        # 1. Upright vertical spine column & head target above hip
        hip_pt = (int(round(hip[0])), int(round(hip[1])))
        sh_target = (int(round(hip[0])), int(round(hip[1] - torso_px)))
        head_pt = (int(round(hip[0] + sign * 0.04 * torso_px)), int(round(hip[1] - torso_px * 1.32)))

        self._draw_spots(overlay, hip_pt, sh_target, radius=6, spacing=18)
        cv2.circle(overlay, head_pt, max(14, int(0.18 * torso_px)), GHOST_DARK_BLUE, 3, cv2.LINE_AA)

        # 2. Straight support leg target to floor
        support_ank = (int(round(hip[0])), int(round(hip[1] + leg_px)))
        self._draw_spots(overlay, hip_pt, support_ank, radius=5, spacing=20)

        # 3. Lifted leg target (knee flexed ~85° behind torso in side view)
        lifted_knee = (int(round(hip[0] + sign * 0.14 * leg_px)), int(round(hip[1] + 0.48 * leg_px)))
        lifted_ank = (int(round(lifted_knee[0] - sign * 0.44 * leg_px)), int(round(lifted_knee[1] + 0.06 * leg_px)))
        self._draw_spots(overlay, hip_pt, lifted_knee, radius=5, spacing=16)
        self._draw_spots(overlay, lifted_knee, lifted_ank, radius=5, spacing=16)

        ring_col = (50, 230, 80) if session.form_status == "GOOD" else (0, 195, 255)
        for pt in (sh_target, hip_pt, support_ank, lifted_knee, lifted_ank):
            cv2.circle(overlay, pt, 9, ring_col, -1, cv2.LINE_AA)
            cv2.circle(overlay, pt, 5, GHOST_DARK_BLUE, -1, cv2.LINE_AA)

        cv2.addWeighted(overlay, GHOST_OVERLAY_ALPHA, canvas, 1.0 - GHOST_OVERLAY_ALPHA, 0, canvas)
        badge = f"SIDE STANCE GHOST | FACING {session.facing_dir} | SPINE <= 5 DEG"
        cv2.putText(canvas, badge, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (255, 255, 255), 3, cv2.LINE_AA)
        cv2.putText(canvas, badge, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.56, GHOST_DARK_BLUE, 2, cv2.LINE_AA)

    @staticmethod
    def _draw_spots(img, p1, p2, radius=5, spacing=18):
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


SingleLegGhostCoach = GhostCoach
