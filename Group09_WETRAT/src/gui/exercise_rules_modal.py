"""The rules window (press i on a training screen): how to do each exercise, what passes and what triggers an alert."""
import tkinter as tk
from typing import Dict, List, Tuple

from core.settings import setting

# Same settings the coaches use, so the rules shown match what is checked.
_STANCE_TILT = setting("exercises.single_leg_stance.max_spine_tilt_deg", 10.0)
_STANCE_HOLD = setting("exercises.single_leg_stance.min_hold_sec", 1.5)
_STANCE_IDEAL = setting("exercises.single_leg_stance.ideal_spine_tilt_deg", 5.0)
_STANCE_LIFT = setting("exercises.single_leg_stance.min_ankle_lift", 0.11)
_STANCE_KNEE = setting("exercises.single_leg_stance.max_standing_knee_deg", 26.0)
_SQUAT_STAND = setting("exercises.squat.standing_max_flex_deg", 25.0)
_WALK_IDEAL = setting("exercises.walking.ideal_spine_tilt_deg", 5.0)
_WALK_STEPS = setting("exercises.walking.min_pass_steps", 4)
_SQUAT_DEPTH = setting("exercises.squat.target_depth_deg", 80.0)
_SQUAT_LEAN = setting("exercises.squat.max_torso_lean_deg", 48.0)
_PLANK_MIN = setting("exercises.plank.min_body_angle_deg", 166.0)
_PLANK_MAX = setting("exercises.plank.max_body_angle_deg", 194.0)
_WALK_TILT = setting("exercises.walking.max_spine_tilt_deg", 10.0)


EXERCISE_GUIDES: Dict[str, dict] = {
    "single_leg_stance": {
        "title": "Single-Leg Stance (Side-View LEFT / RIGHT Profile)",
        "description": (
            "Stand sideways (LEFT or RIGHT profile) 2 to 3 meters from the camera with your full body visible. "
            "Keep your standing leg straight, lift one foot cleanly off the floor, and hold steady upright spine alignment."
        ),
        "pass_rules": [
            ("1. SIDE-PROFILE FULL VIEW:", "Stand sideways 2-3 m back so head, shoulders, hips, knees, and ankles are visible."),
            ("2. CLEAN FOOT LIFT:", f"Lift one ankle off the floor (>= {_STANCE_LIFT * 100:.0f}% torso height) while keeping the standing leg straight."),
            ("3. UPRIGHT SAGITTAL SPINE:", f"Keep spine vertical within <= {_STANCE_IDEAL:.1f} deg ideal (<= {_STANCE_TILT:.1f} deg max forward/back lean)."),
            ("4. MINIMUM HOLD DURATION:", f"Hold valid balance for >= {_STANCE_HOLD:.1f}s before placing the foot down to log a trial."),
        ],
        "fail_rules": [
            ("FORWARD / BACKWARD LEAN:", f"Torso leans > {_STANCE_TILT:.1f} deg forward or backward (pauses valid hold timer)."),
            ("STANDING KNEE COLLAPSE:", f"Standing knee bends > {_STANCE_KNEE:.1f} deg instead of staying tall and stable."),
            ("EARLY FOOT TOUCHDOWN:", f"Lifted foot touches the floor before {_STANCE_HOLD:.1f}s (trial is not saved)."),
        ],
        "tips": [
            "Use the Facing: LEFT / RIGHT button (or Auto-Dir) to match which side you face.",
            "Open the SIM [S] tab in the amber panel to watch the side-view balance animation.",
            "Fix your gaze straight ahead at eye level rather than looking down at your feet.",
        ],
        "shortcuts": [
            ("[S]", "Switch Amber Panel Between Live Tip & Simulation"),
            ("[I]", "Toggle this Instructions & Rules Window"),
            ("[ESC]", "Close this Window & Resume Exercise"),
        ],
    },
    "squat": {
        "title": "Bodyweight Squat (Side-View LEFT / RIGHT Profile)",
        "description": (
            "Stand sideways (LEFT or RIGHT profile) 2 to 3 meters from the camera. "
            f"Hinge hips back and bend both knees smoothly to >= {_SQUAT_DEPTH:.0f} deg flexion, pause briefly, and stand up tall."
        ),
        "pass_rules": [
            ("1. UPRIGHT START POSE:", f"Begin standing tall with knee flexion <= {_SQUAT_STAND:.1f} deg."),
            ("2. TARGET SQUAT DEPTH:", f"Descend smoothly until knee flexion reaches >= {_SQUAT_DEPTH:.1f} deg (parallel depth)."),
            ("3. CONTROLLED TORSO LEAN:", f"Keep chest lifted so forward torso inclination stays <= {_SQUAT_LEAN:.1f} deg."),
            ("4. FULL STANDING LOCKOUT:", f"Return smoothly to standing (<= {_SQUAT_STAND:.1f} deg knee flexion) to count 1 valid rep."),
        ],
        "fail_rules": [
            ("SHALLOW DEPTH:", f"Standing back up before reaching {_SQUAT_DEPTH:.1f} deg knee flexion (rep not counted)."),
            ("EXCESSIVE FORWARD LEAN:", f"Chest collapses forward > {_SQUAT_LEAN:.1f} deg during descent or ascent."),
        ],
        "tips": [
            "Keep your body strictly sideways (LEFT or RIGHT profile) so knee and hip angles are exact.",
            "Push hips backward first and keep heels planted flat on the floor.",
            "Check the SIM [S] tab to preview the exact side-view squat depth and torso angle.",
        ],
        "shortcuts": [
            ("[S]", "Switch Amber Panel Between Live Tip & Simulation"),
            ("[I]", "Toggle this Instructions & Rules Window"),
            ("[ESC]", "Close this Window & Resume Exercise"),
        ],
    },
    "plank": {
        "title": "Forearm / High Plank Hold (Side-View LEFT / RIGHT Profile)",
        "description": (
            "Place your mat sideways (LEFT or RIGHT profile) 2 to 3 meters from the camera. "
            "Support yourself on forearms/hands and toes (or knees), holding a straight 180 deg body line."
        ),
        "pass_rules": [
            ("1. SIDE-PROFILE FULL VIEW:", "Align body horizontally across frame in Toes or Knees mode."),
            ("2. STRAIGHT 180 DEG BODY LINE:", f"Keep shoulder-hip-ankle (or knee) angle within {_PLANK_MIN:.1f} - {_PLANK_MAX:.1f} deg."),
            ("3. NEUTRAL HEAD & NECK:", "Look down at the mat so your neck stays inline with your spine."),
            ("4. CONTINUOUS HOLD:", "Hold >= 2.0s; click Finish to save set records to plank_trials.csv."),
        ],
        "fail_rules": [
            (f"HIP SAG (< {_PLANK_MIN:.1f} deg):", "Hips drop toward the floor, overloading the lower back."),
            (f"HIP PIKE (> {_PLANK_MAX:.1f} deg):", "Hips lift high into an inverted-V, reducing core engagement."),
        ],
        "tips": [
            "Brace abs and squeeze glutes to lock hips onto the 180 deg dark-blue ghost line.",
            "Toggle Mode: Toes / Knees or Facing: LEFT / RIGHT from the top toolbar.",
            "Use the SIM [S] tab to see the side-view plank alignment demonstration.",
        ],
        "shortcuts": [
            ("[S]", "Switch Amber Panel Between Live Tip & Simulation"),
            ("[I]", "Toggle this Instructions & Rules Window"),
            ("[ESC]", "Close this Window & Resume Exercise"),
        ],
    },
    "walking": {
        "title": "Guided Walking Posture (Side-View Face & Spine + Steps)",
        "description": (
            "Stand sideways (LEFT or RIGHT profile) 2 to 3 meters from the camera and walk naturally. "
            f"Keep your spine inside the +/-{_WALK_IDEAL:.1f} deg vertical green cone and your head level with the face ghost."
        ),
        "pass_rules": [
            (f"1. IDEAL SPINE (<= {_WALK_IDEAL:.1f} deg):", f"Maintain vertical spine alignment within +/-{_WALK_IDEAL:.1f} deg for IDEAL_UPRIGHT status."),
            ("2. LEVEL FACE & GAZE:", "Keep ears over shoulders and eyes looking straight ahead."),
            ("3. RHYTHMIC STEPPING:", f"Walk naturally (in-place or across frame) to count steps (>= {_WALK_STEPS} steps/pass)."),
            ("4. AUTO-SAVE ON PAUSE:", "Stand still for 4.0s (or click Save & Reset Session) to log pass to CSV."),
        ],
        "fail_rules": [
            (f"SPINE ALERT (> {_WALK_TILT:.1f} deg):", f"Slouching forward or leaning backward past {_WALK_TILT:.1f} deg triggers red alert."),
            (f"MILD LEAN ({_WALK_IDEAL:.1f} - {_WALK_TILT:.1f} deg):", "Triggers amber warning to stand taller inside the +/-5 deg zone."),
            ("LOOKING DOWN AT FEET:", "Chin drops downward, triggering a face-alignment cue."),
        ],
        "tips": [
            "Align your nose, chin, and vertical spine directly inside the dark-blue Face & Spine ghost.",
            "Open the SIM [S] tab in the amber panel to view the side-view walking gait simulation.",
        ],
        "shortcuts": [
            ("[S]", "Switch Amber Panel Between Live Tip & Simulation"),
            ("[I]", "Toggle this Instructions & Rules Window"),
            ("[ESC]", "Close this Window & Resume Exercise"),
        ],
    },
}


class ExerciseRulesModal(tk.Frame):
    """Clinical 'EXERCISE INSTRUCTIONS & CLINICAL RULES' overlay window."""

    def __init__(self, parent: tk.Widget, guide_key: str, on_close=None) -> None:
        super().__init__(
            parent,
            bg="#151916",
            highlightbackground="#EAB308",
            highlightthickness=2,
            bd=0,
        )
        self.guide = EXERCISE_GUIDES.get(guide_key, EXERCISE_GUIDES["walking"])
        self.on_close = on_close
        self._build_ui()

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg="#1D221E", padx=18, pady=12)
        header.pack(fill="x")

        tk.Label(
            header,
            text="EXERCISE INSTRUCTIONS & CLINICAL RULES",
            font=("Ubuntu", 13, "bold"),
            fg="#FACC15",
            bg="#1D221E",
        ).pack(side="left")

        right_hdr = tk.Frame(header, bg="#1D221E")
        right_hdr.pack(side="right")

        tk.Label(
            right_hdr,
            text="Press [I] to Close   ",
            font=("Ubuntu", 10, "bold"),
            fg="#CBD5E1",
            bg="#1D221E",
        ).pack(side="left")

        tk.Button(
            right_hdr,
            text="✕ Close",
            font=("Ubuntu", 9, "bold"),
            bg="#DC2626",
            fg="white",
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=3,
            command=self.close,
        ).pack(side="left")

        tk.Frame(self, bg="#A16207", height=2).pack(fill="x")

        body_wrap = tk.Frame(self, bg="#151916")
        body_wrap.pack(fill="both", expand=True, padx=6, pady=6)

        canvas = tk.Canvas(body_wrap, bg="#151916", highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(body_wrap, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#151916", padx=16, pady=10)

        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        canvas.bind_all("<Button-4>", lambda _e: canvas.yview_scroll(-1, "units"))
        canvas.bind_all("<Button-5>", lambda _e: canvas.yview_scroll(1, "units"))

        tk.Label(
            inner,
            text=f"EXERCISE: {self.guide['title']}",
            font=("Ubuntu", 12, "bold"),
            fg="#F8FAFC",
            bg="#151916",
            anchor="w",
        ).pack(fill="x", pady=(2, 4))

        tk.Label(
            inner,
            text=self.guide["description"],
            font=("Ubuntu", 10),
            fg="#CBD5E1",
            bg="#151916",
            wraplength=760,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 12))

        tk.Label(
            inner,
            text="CONDITIONS TO COUNT 1 VALID TRIAL / REP / PASS (PASS):",
            font=("Ubuntu", 10, "bold"),
            fg="#FACC15",
            bg="#151916",
            anchor="w",
        ).pack(fill="x", pady=(2, 6))

        for label, desc in self.guide["pass_rules"]:
            row = tk.Frame(inner, bg="#151916")
            row.pack(fill="x", pady=2)
            tk.Label(row, text="[PASS]", font=("Ubuntu", 9, "bold"), fg="#4ADE80", bg="#151916", width=7, anchor="w").pack(side="left")
            tk.Label(row, text=label, font=("Ubuntu", 9, "bold"), fg="#86EFAC", bg="#151916", width=27, anchor="w").pack(side="left")
            tk.Label(row, text=desc, font=("Ubuntu", 9), fg="#E2E8F0", bg="#151916", wraplength=510, justify="left", anchor="w").pack(side="left", fill="x", expand=True)

        tk.Label(
            inner,
            text="CONDITIONS THAT CAUSE A REP / TRIAL TO FAIL OR ALERT (FLAGGED):",
            font=("Ubuntu", 10, "bold"),
            fg="#FACC15",
            bg="#151916",
            anchor="w",
        ).pack(fill="x", pady=(12, 6))

        for label, desc in self.guide["fail_rules"]:
            row = tk.Frame(inner, bg="#151916")
            row.pack(fill="x", pady=2)
            tk.Label(row, text="[FAIL]", font=("Ubuntu", 9, "bold"), fg="#F87171", bg="#151916", width=7, anchor="w").pack(side="left")
            tk.Label(row, text=label, font=("Ubuntu", 9, "bold"), fg="#FCA5A5", bg="#151916", width=27, anchor="w").pack(side="left")
            tk.Label(row, text=desc, font=("Ubuntu", 9), fg="#E2E8F0", bg="#151916", wraplength=510, justify="left", anchor="w").pack(side="left", fill="x", expand=True)

        tk.Label(
            inner,
            text="TIPS & TRICKS FOR SIDE-VIEW ACCURACY:",
            font=("Ubuntu", 10, "bold"),
            fg="#FACC15",
            bg="#151916",
            anchor="w",
        ).pack(fill="x", pady=(12, 6))

        for tip in self.guide["tips"]:
            row = tk.Frame(inner, bg="#151916")
            row.pack(fill="x", pady=2)
            tk.Label(row, text="[TIP]", font=("Ubuntu", 9, "bold"), fg="#38BDF8", bg="#151916", width=7, anchor="w").pack(side="left")
            tk.Label(row, text=tip, font=("Ubuntu", 9), fg="#E2E8F0", bg="#151916", wraplength=690, justify="left", anchor="w").pack(side="left", fill="x", expand=True)

        tk.Label(
            inner,
            text="KEYBOARD SHORTCUTS:",
            font=("Ubuntu", 10, "bold"),
            fg="#FACC15",
            bg="#151916",
            anchor="w",
        ).pack(fill="x", pady=(12, 6))

        sc_grid = tk.Frame(inner, bg="#151916")
        sc_grid.pack(fill="x", pady=(0, 6))
        sc_grid.columnconfigure(0, weight=1)
        sc_grid.columnconfigure(1, weight=1)

        shortcuts: List[Tuple[str, str]] = self.guide["shortcuts"]
        for idx, (key_txt, key_desc) in enumerate(shortcuts):
            cell = tk.Frame(sc_grid, bg="#151916")
            cell.grid(row=idx // 2, column=idx % 2, sticky="w", padx=(0, 12), pady=2)
            tk.Label(cell, text=key_txt, font=("Ubuntu", 9, "bold"), fg="#FACC15", bg="#151916", width=6, anchor="w").pack(side="left")
            tk.Label(cell, text=key_desc, font=("Ubuntu", 9), fg="#CBD5E1", bg="#151916", anchor="w").pack(side="left")

        tk.Frame(self, bg="#A16207", height=1).pack(fill="x")
        footer = tk.Frame(self, bg="#1D221E", pady=9)
        footer.pack(fill="x")
        btn_dismiss = tk.Label(
            footer,
            text="PRESS [I] OR CLICK HERE TO DISMISS THIS SCREEN AND RESUME EXERCISE",
            font=("Ubuntu", 10, "bold"),
            fg="#FACC15",
            bg="#1D221E",
            cursor="hand2",
        )
        btn_dismiss.pack()
        btn_dismiss.bind("<Button-1>", lambda _e: self.close())

    def close(self) -> None:
        try:
            self.unbind_all("<Button-4>")
            self.unbind_all("<Button-5>")
        except Exception:
            pass
        self.destroy()
        if callable(self.on_close):
            self.on_close()
