"""Draws the animated example figure for each exercise (the "how to do it" tab on the training screens)."""
import math
import time
import tkinter as tk
from typing import Dict, List, Tuple
import cv2
import numpy as np
from PIL import Image, ImageTk


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _rot_pt(origin: Tuple[float, float], length: float, angle_from_down_deg: float, sign: float) -> Tuple[float, float]:
    """angle_from_down_deg: 0 = straight down (+Y), + = forward in facing direction, - = backward."""
    rad = math.radians(angle_from_down_deg)
    return (
        origin[0] + sign * length * math.sin(rad),
        origin[1] + length * math.cos(rad),
    )


def _rot_up(origin: Tuple[float, float], length: float, angle_from_up_deg: float, sign: float) -> Tuple[float, float]:
    """angle_from_up_deg: 0 = straight up (-Y), + = leaning forward in facing direction."""
    rad = math.radians(angle_from_up_deg)
    return (
        origin[0] + sign * length * math.sin(rad),
        origin[1] - length * math.cos(rad),
    )


def render_simulation_frame(
    exercise_key: str,
    width: int,
    height: int,
    t_sec: float,
    facing_dir: str = "RIGHT",
    plank_mode: str = "Toes",
) -> np.ndarray:
    """
    Renders a clean side-view biomechanical stick-figure simulation frame
    matching the clinical vision-timer aesthetic (dark canvas, gold bones,
    bright green joint markers, live kinematic state & angle telemetry).
    """
    w = max(280, int(width))
    h = max(210, int(height))
    img = np.full((h, w, 3), (38, 25, 22), dtype=np.uint8)  # Deep dark slate-navy BGR

    sign = 1.0 if facing_dir.upper() == "RIGHT" else -1.0
    cx = w * 0.50
    floor_y = h * 0.87

    # Subtle floor / mat line & vertical plumb reference
    cv2.line(img, (int(w * 0.12), int(floor_y)), (int(w * 0.88), int(floor_y)), (95, 85, 78), 2, cv2.LINE_AA)
    if exercise_key != "plank":
        cv2.line(img, (int(cx), int(h * 0.28)), (int(cx), int(floor_y)), (65, 58, 54), 1, cv2.LINE_AA)

    scale = min(w / 420.0, h / 320.0)
    torso_l = 66.0 * scale
    thigh_l = 52.0 * scale
    shin_l = 50.0 * scale
    upper_arm_l = 36.0 * scale
    forearm_l = 34.0 * scale
    foot_l = 22.0 * scale
    head_r = max(9, int(13 * scale))

    bones: List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[int, int, int]]] = []
    joints: List[Tuple[float, float]] = []
    head_center = (cx, h * 0.36)
    nose_tip = (cx + sign * head_r * 1.35, h * 0.36)

    gold_bone = (165, 226, 246)     # Warm cream-gold limb
    back_bone = (120, 175, 200)     # Secondary far-side limb for depth
    green_joint = (65, 232, 80)     # Bright green joint dot

    state_txt = "STATE: ACTIVE"
    count_txt = "REPS: 0 | TIME: 0.00s"
    telem_txt = f"Side: {facing_dir} [SIMULATION]"

    if exercise_key == "single_leg_stance":
        cycle = 5.6
        tau = t_sec % cycle
        completed = int(t_sec // cycle)
        if tau < 0.9:
            lift_f = 0.0
            hold_t = 0.0
            state_txt = "STATE: READY (STANDING)"
        elif tau < 1.6:
            lift_f = _ease_in_out((tau - 0.9) / 0.7)
            hold_t = 0.0
            state_txt = "STATE: LIFTING FOOT"
        elif tau < 4.7:
            lift_f = 1.0
            hold_t = tau - 1.6
            state_txt = "STATE: VALID BALANCE HOLD"
        else:
            lift_f = 1.0 - _ease_in_out((tau - 4.7) / 0.9)
            hold_t = 3.1
            state_txt = "STATE: TOUCHDOWN (TRIAL PASS)"

        sway = 1.4 * math.sin(t_sec * 2.2) * lift_f
        spine_deg = 1.5 + abs(sway) * 0.5
        lifted_knee_deg = 84.0 * lift_f

        # Support leg planted straight
        sup_ank = (cx, floor_y)
        sup_knee = (cx, floor_y - shin_l)
        hip = (cx, floor_y - shin_l - thigh_l)
        sh = _rot_up(hip, torso_l, sway, sign)
        head_center = (sh[0] + sign * 2.0 * scale, sh[1] - head_r * 1.45)
        nose_tip = (head_center[0] + sign * head_r * 1.35, head_center[1] + 1.0)

        # Lifted leg bends knee backward/upward
        l_thigh_ang = -8.0 * lift_f
        l_knee = _rot_pt(hip, thigh_l, l_thigh_ang, sign)
        l_ank = _rot_pt(l_knee, shin_l, l_thigh_ang - lifted_knee_deg, sign)
        l_toe = (l_ank[0] + sign * foot_l * math.cos(math.radians(lifted_knee_deg * 0.5)), l_ank[1] + foot_l * 0.35 * lift_f)
        sup_toe = (sup_ank[0] + sign * foot_l, sup_ank[1])

        # Arms slightly out for natural balance
        elb = _rot_pt(sh, upper_arm_l, 12.0 * lift_f, sign)
        wri = _rot_pt(elb, forearm_l, 22.0 * lift_f, sign)

        bones = [
            (hip, l_knee, back_bone), (l_knee, l_ank, back_bone), (l_ank, l_toe, back_bone),
            (sup_ank, sup_toe, gold_bone), (sup_ank, sup_knee, gold_bone), (sup_knee, hip, gold_bone),
            (hip, sh, gold_bone), (sh, elb, gold_bone), (elb, wri, gold_bone),
        ]
        joints = [sup_ank, sup_knee, hip, sh, elb, wri, l_knee, l_ank]
        count_txt = f"TRIALS: {completed}  HOLD: {hold_t:.2f}s"
        telem_txt = f"Spine: {spine_deg:.1f} deg | KneeLift: {lifted_knee_deg:.0f} deg | {facing_dir} [SIM]"

    elif exercise_key == "squat":
        cycle = 4.4
        tau = t_sec % cycle
        reps = int(t_sec // cycle)
        if tau < 0.7:
            depth = 0.0
            hold_t = 0.0
            state_txt = "STATE: STANDING (READY)"
        elif tau < 2.0:
            depth = _ease_in_out((tau - 0.7) / 1.3)
            hold_t = 0.0
            state_txt = "STATE: DESCENDING"
        elif tau < 2.9:
            depth = 1.0
            hold_t = tau - 2.0
            state_txt = "STATE: BOTTOM HOLD (PASS DEPTH)"
        elif tau < 4.0:
            depth = 1.0 - _ease_in_out((tau - 2.9) / 1.1)
            hold_t = 0.9
            state_txt = "STATE: ASCENDING"
        else:
            depth = 0.0
            hold_t = 0.0
            state_txt = "STATE: REP COMPLETED (STANDING)"

        knee_flex = 6.0 + 88.0 * depth          # 6° standing -> 94° parallel squat
        shin_fwd = 3.0 + 17.0 * depth           # 3° -> 20° forward ankle dorsiflexion
        torso_lean = 3.0 + 25.0 * depth         # 3° -> 28° neutral forward lean
        arm_raise = 8.0 + 76.0 * depth          # Arms counterbalance forward

        ank = (cx + sign * 12.0 * scale, floor_y)
        toe = (ank[0] + sign * foot_l, floor_y)
        knee = _rot_up(ank, shin_l, shin_fwd, sign)
        thigh_from_horiz = 88.0 - 82.0 * depth
        hip = _rot_up(knee, thigh_l, -thigh_from_horiz, sign)
        sh = _rot_up(hip, torso_l, torso_lean, sign)
        head_center = (sh[0] + sign * 4.0 * scale, sh[1] - head_r * 1.42)
        nose_tip = (head_center[0] + sign * head_r * 1.35, head_center[1] + 2.0)

        elb = _rot_pt(sh, upper_arm_l, arm_raise, sign)
        wri = _rot_pt(elb, forearm_l, arm_raise + 8.0, sign)

        bones = [
            (ank, toe, gold_bone), (ank, knee, gold_bone), (knee, hip, gold_bone),
            (hip, sh, gold_bone), (sh, elb, gold_bone), (elb, wri, gold_bone),
        ]
        joints = [ank, knee, hip, sh, elb, wri]
        count_txt = f"REPS: {reps}  BOTTOM HOLD: {hold_t:.2f}s"
        telem_txt = f"KneeFlex: {knee_flex:.0f} deg | TorsoLean: {torso_lean:.0f} deg | {facing_dir} [SIM]"

    elif exercise_key == "plank":
        # Horizontal side-view plank (head on LEFT if facing_dir=="LEFT", head on RIGHT if facing_dir=="RIGHT")
        hold_t = t_sec % 60.0
        breath = 1.2 * math.sin(t_sec * 2.6)
        align_deg = 179.0 + 0.8 * math.sin(t_sec * 1.8)
        state_txt = f"STATE: HOLDING PLANK ({plank_mode.upper()})"

        # Direction vector from feet/knees toward shoulders
        dir_x = -1.0 if facing_dir.upper() == "LEFT" else 1.0
        span = (torso_l + thigh_l + (0.0 if plank_mode == "Knees" else shin_l)) * 0.92
        sh_x = cx + dir_x * (span * 0.48)
        end_x = cx - dir_x * (span * 0.48)
        sh_y = floor_y - 36.0 * scale + breath
        end_y = floor_y - (10.0 * scale if plank_mode == "Knees" else 8.0 * scale)

        sh = (sh_x, sh_y)
        end_pt = (end_x, end_y)
        hip = (0.5 * (sh_x + end_x), 0.5 * (sh_y + end_y) - 2.0 * scale)

        # Forearm stacked vertically beneath shoulder onto floor
        elb = (sh_x, floor_y - 4.0 * scale)
        wri = (sh_x + dir_x * 26.0 * scale, floor_y - 4.0 * scale)
        head_center = (sh_x + dir_x * (head_r * 1.55), sh_y - 4.0 * scale)
        nose_tip = (head_center[0] + dir_x * 3.0, head_center[1] + head_r * 1.25)

        if plank_mode == "Knees":
            ank = (end_x - dir_x * shin_l * 0.72, end_y - shin_l * 0.35)
            bones = [
                (wri, elb, gold_bone), (elb, sh, gold_bone),
                (sh, hip, gold_bone), (hip, end_pt, gold_bone), (end_pt, ank, back_bone),
            ]
            joints = [wri, elb, sh, hip, end_pt]
        else:
            knee = (0.5 * (hip[0] + end_pt[0]), 0.5 * (hip[1] + end_pt[1]))
            toe = (end_pt[0], floor_y)
            bones = [
                (wri, elb, gold_bone), (elb, sh, gold_bone),
                (sh, hip, gold_bone), (hip, knee, gold_bone), (knee, end_pt, gold_bone), (end_pt, toe, gold_bone),
            ]
            joints = [wri, elb, sh, hip, knee, end_pt]

        count_txt = f"MODE: {plank_mode.upper()}  HOLD: {hold_t:.2f}s"
        telem_txt = f"BodyAlign: {align_deg:.1f} deg | Head: {facing_dir} [SIM]"

    else:  # walking
        step_freq = 1.65  # ~99 steps/min natural pace
        phase = t_sec * step_freq * math.pi
        steps = int(t_sec * step_freq)
        bob = abs(math.cos(phase)) * 4.5 * scale
        spine_deg = 2.0 + 0.6 * math.sin(phase * 2.0)
        state_txt = "STATE: IDEAL UPRIGHT WALKING"

        hip = (cx, floor_y - shin_l - thigh_l + bob)
        sh = _rot_up(hip, torso_l, spine_deg, sign)
        head_center = (sh[0] + sign * 3.0 * scale, sh[1] - head_r * 1.45)
        nose_tip = (head_center[0] + sign * head_r * 1.35, head_center[1] + 1.0)

        # Gait cycle: Near leg (gold) and Far leg (muted gold) 180° out of phase
        def leg_pose(ph: float):
            thigh_ang = 24.0 * math.sin(ph)
            swing = max(0.0, math.cos(ph))
            knee_bend = 46.0 * swing
            k = _rot_pt(hip, thigh_l, thigh_ang, sign)
            a = _rot_pt(k, shin_l, thigh_ang - knee_bend, sign)
            a = (a[0], min(floor_y, a[1]))
            t_pt = (a[0] + sign * foot_l, min(floor_y, a[1] + 2.0))
            return k, a, t_pt

        k1, a1, t1 = leg_pose(phase)
        k2, a2, t2 = leg_pose(phase + math.pi)

        # Counter-swinging arms
        arm_ang = -22.0 * math.sin(phase)
        elb = _rot_pt(sh, upper_arm_l, arm_ang, sign)
        wri = _rot_pt(elb, forearm_l, arm_ang + 18.0, sign)

        bones = [
            (hip, k2, back_bone), (k2, a2, back_bone), (a2, t2, back_bone),
            (hip, k1, gold_bone), (k1, a1, gold_bone), (a1, t1, gold_bone),
            (hip, sh, gold_bone), (sh, elb, gold_bone), (elb, wri, gold_bone),
        ]
        joints = [hip, sh, elb, wri, k1, a1, k2, a2]
        count_txt = f"STEPS: {steps}  CADENCE: {int(step_freq * 60)} spm"
        telem_txt = f"Spine: {spine_deg:.1f} deg (<=5) | Facing: {facing_dir} [SIM]"

    # Draw bones
    for p1, p2, col in bones:
        cv2.line(img, (int(round(p1[0])), int(round(p1[1]))), (int(round(p2[0])), int(round(p2[1]))), col, 4, cv2.LINE_AA)

    # Draw head & nose direction indicator
    hc = (int(round(head_center[0])), int(round(head_center[1])))
    nt = (int(round(nose_tip[0])), int(round(nose_tip[1])))
    cv2.line(img, hc, nt, gold_bone, 3, cv2.LINE_AA)
    cv2.circle(img, hc, head_r, gold_bone, 2, cv2.LINE_AA)
    cv2.circle(img, nt, 3, green_joint, -1, cv2.LINE_AA)

    # Draw green joint markers
    for jx, jy in joints:
        pt_i = (int(round(jx)), int(round(jy)))
        cv2.circle(img, pt_i, 5, green_joint, -1, cv2.LINE_AA)
        cv2.circle(img, pt_i, 6, (15, 20, 15), 1, cv2.LINE_AA)

    # Draw top-left clinical HUD text (matching reference screenshot)
    cv2.putText(img, state_txt, (12, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (60, 225, 252), 2, cv2.LINE_AA)
    cv2.putText(img, count_txt, (12, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (245, 248, 255), 1, cv2.LINE_AA)
    cv2.putText(img, telem_txt, (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (195, 195, 175), 1, cv2.LINE_AA)

    return img


class ExerciseSimulationWidget(tk.Frame):
    """
    Embeddable Side-View Exercise Simulation Widget for the orange/yellow tab area,
    with optional large popout modal view.
    """

    def __init__(self, parent: tk.Widget, exercise_key: str, get_facing_fn=None, get_mode_fn=None) -> None:
        super().__init__(parent, bg="#141824")
        self.exercise_key = exercise_key
        self.get_facing_fn = get_facing_fn or (lambda: "RIGHT")
        self.get_mode_fn = get_mode_fn or (lambda: "Toes")
        self._start_t = time.perf_counter()

        self.img_label = tk.Label(self, bg="#141824", bd=0, highlightthickness=0)
        self.img_label.pack(fill="both", expand=True)

    def render_tick(self) -> None:
        if not self.winfo_ismapped():
            return
        w = self.img_label.winfo_width()
        h = self.img_label.winfo_height()
        if w < 60 or h < 60:
            w, h = 330, 220

        t_sec = time.perf_counter() - self._start_t
        facing = self.get_facing_fn()
        mode = self.get_mode_fn()

        bgr = render_simulation_frame(
            exercise_key=self.exercise_key,
            width=w,
            height=h,
            t_sec=t_sec,
            facing_dir=facing,
            plank_mode=mode,
        )
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)
        tk_img = ImageTk.PhotoImage(image=pil_img)
        self.img_label.tk_img = tk_img
        self.img_label.config(image=tk_img)
