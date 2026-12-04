"""Walking training screen: camera view, skeleton, spine guide, step counter, cadence and tips."""
import time
import tkinter as tk
import cv2
from PIL import Image, ImageTk

import single_leg_stance_coach as base
import walking_coach as wk
from core.walking_ghost_engine import WalkingGhostCoach
from core.exercise_simulator import ExerciseSimulationWidget
from gui.exercise_rules_modal import ExerciseRulesModal


class WalkingTrainingScreen(tk.Frame):
    """Live Side-View Walking Posture screen with Tip, Simulation & Rules tabs."""

    def __init__(self, parent, controller, user_data: dict):
        super().__init__(parent, bg="#0B1120")
        self.controller = controller
        self.user_data = user_data
        self._running = False
        self._last_t = time.perf_counter()
        self.rules_modal = None
        self.active_tab = "TIP"

        self.cam = base.CameraManager()
        self.detector = base.PoseDetector()
        self.speech = base.SpeechFeedback(enabled=True)
        self.recorder = wk.WalkingCsvRecorder()
        self.session = wk.WalkingSession(self.speech, self.recorder)
        self.ghost = WalkingGhostCoach()

        self._build_ui()
        self._bind_shortcuts()
        self._start_loop()

    def _bind_shortcuts(self):
        top_win = self.winfo_toplevel()
        top_win.bind("<KeyPress-i>", lambda _e: self._toggle_rules_modal())
        top_win.bind("<KeyPress-I>", lambda _e: self._toggle_rules_modal())
        top_win.bind("<KeyPress-s>", lambda _e: self._select_tab("SIM" if self.active_tab == "TIP" else "TIP"))
        top_win.bind("<KeyPress-S>", lambda _e: self._select_tab("SIM" if self.active_tab == "TIP" else "TIP"))
        top_win.bind("<Escape>", lambda _e: self._close_rules_modal())

    def _unbind_shortcuts(self):
        try:
            top_win = self.winfo_toplevel()
            for seq in ("<KeyPress-i>", "<KeyPress-I>", "<KeyPress-s>", "<KeyPress-S>", "<Escape>"):
                top_win.unbind(seq)
        except Exception:
            pass

    def _toggle_rules_modal(self):
        if self.rules_modal is not None and self.rules_modal.winfo_exists():
            self._close_rules_modal()
            return
        self.rules_modal = ExerciseRulesModal(
            self,
            guide_key="walking",
            on_close=lambda: setattr(self, "rules_modal", None),
        )
        self.rules_modal.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.78, relheight=0.80)
        self.rules_modal.lift()

    def _close_rules_modal(self):
        if self.rules_modal is not None and self.rules_modal.winfo_exists():
            self.rules_modal.close()
        self.rules_modal = None

    def _select_tab(self, tab: str):
        self.active_tab = tab
        if tab == "SIM":
            self.btn_tab_tip.config(bg="#78350F", fg="#FDE68A")
            self.btn_tab_sim.config(bg="#1E293B", fg="#38BDF8")
            self.lbl_tip.pack_forget()
            self.sim_widget.pack(fill="both", expand=True)
        else:
            self.btn_tab_tip.config(bg="#1E293B", fg="#FACC15")
            self.btn_tab_sim.config(bg="#78350F", fg="#FDE68A")
            self.sim_widget.pack_forget()
            self.lbl_tip.pack(fill="both", expand=True)

    def _build_ui(self):
        top = tk.Frame(self, bg="#111827", padx=12, pady=8)
        top.pack(side="top", fill="x")

        tk.Label(
            top,
            text="WALKING POSTURE (SIDE VIEW)",
            font=("Ubuntu", 12, "bold"),
            fg="#38BDF8",
            bg="#111827",
        ).pack(side="left", padx=(4, 12))

        self.btn_dir = tk.Button(
            top,
            text="Facing: RIGHT",
            font=("Ubuntu", 9, "bold"),
            bg="#1D4ED8",
            fg="white",
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=5,
            command=self._toggle_direction,
        )
        self.btn_dir.pack(side="left", padx=4)

        self.btn_auto_dir = tk.Button(
            top,
            text="Auto-Dir: ON",
            font=("Ubuntu", 9, "bold"),
            bg="#0D9488",
            fg="white",
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=5,
            command=self._toggle_auto_dir,
        )
        self.btn_auto_dir.pack(side="left", padx=4)

        tk.Button(
            top,
            text="Save & Reset",
            font=("Ubuntu", 9, "bold"),
            bg="#7C3AED",
            fg="white",
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=5,
            command=self._save_and_reset_session,
        ).pack(side="left", padx=4)

        self.btn_voice = tk.Button(
            top,
            text="Voice: ON",
            font=("Ubuntu", 9, "bold"),
            bg="#0284C7",
            fg="white",
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=5,
            command=self._toggle_voice,
        )
        self.btn_voice.pack(side="left", padx=4)

        tk.Button(
            top,
            text="■ Finish",
            font=("Ubuntu", 9, "bold"),
            bg="#DC2626",
            fg="white",
            relief="flat",
            cursor="hand2",
            padx=14,
            pady=5,
            command=self._finish_session,
        ).pack(side="right", padx=4)

        body = tk.Frame(self, bg="#0B1120")
        body.pack(side="top", fill="both", expand=True, padx=10, pady=10)

        right_panel = tk.Frame(body, bg="#0B1120", width=360)
        right_panel.pack(side="right", fill="y", padx=(12, 0))
        right_panel.pack_propagate(False)

        self.video_frame = tk.Frame(body, bg="#000000", bd=0, highlightthickness=0)
        self.video_frame.pack(side="left", fill="both", expand=True)
        self.video_frame.pack_propagate(False)

        self.video_label = tk.Label(self.video_frame, bg="#000000", bd=0, highlightthickness=0)
        self.video_label.pack(fill="both", expand=True)

        grid = tk.Frame(right_panel, bg="#0B1120")
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="cards")
        grid.columnconfigure(1, weight=1, uniform="cards")

        self.lbl_zone = self._make_card(grid, 0, 0, "SPINE ZONE", "READY", "#FACC15")
        self.lbl_steps = self._make_card(grid, 0, 1, "SETS / STEPS", "0 / 0", "#38BDF8")
        self.lbl_upright = self._make_card(grid, 1, 0, "UPRIGHT TIME (s)", "0.00", "#22C55E")
        self.lbl_back = self._make_card(grid, 1, 1, "SPINE / PACE", "--°", "#C084FC")

        self.status_box = tk.Frame(right_panel, bg="#0D9488", pady=12, padx=12)
        self.status_box.pack(fill="x", pady=(10, 10))
        self.lbl_status = tk.Label(
            self.status_box,
            text="READY TO WALK - ALIGN FACE & SPINE",
            font=("Ubuntu", 11, "bold"),
            fg="white",
            bg="#0D9488",
            wraplength=324,
            justify="left",
        )
        self.lbl_status.pack(anchor="w")

        # Orange / Amber Panel with 3 Tabs: TIP | SIM [S] | RULES [I]
        tip_box = tk.Frame(right_panel, bg="#B45309", padx=10, pady=10)
        tip_box.pack(fill="both", expand=True)

        tab_bar = tk.Frame(tip_box, bg="#92400E", padx=6, pady=5)
        tab_bar.pack(fill="x", pady=(0, 8))

        self.btn_tab_tip = tk.Button(
            tab_bar,
            text="💡 TIP",
            font=("Ubuntu", 8, "bold"),
            bg="#1E293B",
            fg="#FACC15",
            relief="flat",
            cursor="hand2",
            padx=9,
            pady=3,
            command=lambda: self._select_tab("TIP"),
        )
        self.btn_tab_tip.pack(side="left", padx=(0, 4))

        self.btn_tab_sim = tk.Button(
            tab_bar,
            text="🎬 SIM [S]",
            font=("Ubuntu", 8, "bold"),
            bg="#78350F",
            fg="#FDE68A",
            relief="flat",
            cursor="hand2",
            padx=9,
            pady=3,
            command=lambda: self._select_tab("SIM"),
        )
        self.btn_tab_sim.pack(side="left", padx=4)

        tk.Button(
            tab_bar,
            text="📋 RULES [I]",
            font=("Ubuntu", 8, "bold"),
            bg="#78350F",
            fg="#FDE68A",
            relief="flat",
            cursor="hand2",
            padx=9,
            pady=3,
            command=self._toggle_rules_modal,
        ).pack(side="right")

        self.lbl_tip = tk.Label(
            tip_box,
            text="Tip: Walk naturally while keeping your spine within ±5° and your face aligned with the ghost.",
            font=("Ubuntu", 11, "bold"),
            fg="#FEF3C7",
            bg="#B45309",
            wraplength=328,
            justify="left",
            anchor="nw",
        )
        self.lbl_tip.pack(fill="both", expand=True)

        self.sim_widget = ExerciseSimulationWidget(
            tip_box,
            exercise_key="walking",
            get_facing_fn=lambda: self.session.facing_dir,
        )

    @staticmethod
    def _make_card(parent, r: int, c: int, title: str, initial: str, color: str) -> tk.Label:
        card = tk.Frame(parent, bg="#1E293B", padx=12, pady=10)
        card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
        tk.Label(card, text=title, font=("Ubuntu", 8, "bold"), fg="#94A3B8", bg="#1E293B").pack(anchor="w")
        val_lbl = tk.Label(card, text=initial, font=("Ubuntu", 16, "bold"), fg=color, bg="#1E293B")
        val_lbl.pack(anchor="w", pady=(4, 0))
        return val_lbl

    def _toggle_direction(self):
        self.session.auto_direction = False
        self.btn_auto_dir.config(text="Auto-Dir: OFF", bg="#475569")
        new_dir = "LEFT" if self.session.facing_dir == "RIGHT" else "RIGHT"
        self.session.facing_dir = new_dir
        self.btn_dir.config(text=f"Facing: {new_dir}")

    def _toggle_auto_dir(self):
        self.session.auto_direction = not self.session.auto_direction
        state = "ON" if self.session.auto_direction else "OFF"
        self.btn_auto_dir.config(text=f"Auto-Dir: {state}", bg="#0D9488" if self.session.auto_direction else "#475569")

    def _save_and_reset_session(self):
        self.session.reset_session(save_current=True)

    def _toggle_voice(self):
        on = self.speech.toggle()
        self.btn_voice.config(text=f"Voice: {'ON' if on else 'OFF'}", bg="#0284C7" if on else "#475569")

    def _start_loop(self):
        self._running = True
        self._last_t = time.perf_counter()
        self._tick()

    def _tick(self):
        if not self._running:
            return

        now = time.perf_counter()
        dt = base.clip(now - self._last_t, 0.0, 0.25)
        self._last_t = now

        if not self.cam.is_open:
            self.cam.ensure_open(now)
        frame = self.cam.read(now) if self.cam.is_open else None

        if frame is not None:
            h, w = frame.shape[:2]
            pf = self.detector.detect(frame, now)
            self.session.update(pf, now, dt, w, h, mirror=True)

            canvas = cv2.flip(frame, 1)
            wk.draw_walking_skeleton(
                canvas, pf, self.session.form_status, person_valid=self.session.person_valid, mirror=True
            )
            self.ghost.draw_ghost_overlay(canvas, pf, self.session, mirror=True)

            zone_labels = {
                "IDEAL": "IDEAL <=5°",
                "MILD": "MILD 5-10°",
                "BAD": "ALERT >10°",
                "UNVERIFIED": "READY",
            }
            self.btn_dir.config(text=f"Facing: {self.session.facing_dir}")
            self.lbl_zone.config(text=zone_labels.get(self.session.metrics.back_zone, "READY"))
            self.lbl_steps.config(text=f"{self.session.pass_count} / {self.session.step_count}")
            self.lbl_upright.config(text=f"{self.session.upright_duration_sec:.2f}")

            ang = self.session.metrics.back_angle_deg
            cad = self.session.metrics.cadence_spm
            self.lbl_back.config(text=f"{ang:.1f}° ({cad:.0f})" if ang is not None else "--°")

            banner_bg = (
                "#16A34A" if self.session.form_status == "GOOD"
                else ("#D97706" if self.session.form_status == "WARNING"
                      else ("#DC2626" if self.session.form_status == "BAD" else "#0D9488"))
            )
            self.status_box.config(bg=banner_bg)
            self.lbl_status.config(text=self.session.status_banner, bg=banner_bg)
            self.lbl_tip.config(text=f"Tip: {self.session.tip_text}")

            box_w = self.video_frame.winfo_width()
            box_h = self.video_frame.winfo_height()
            if box_w > 50 and box_h > 50:
                rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
                img_pil = Image.fromarray(rgb).resize((box_w, box_h), Image.Resampling.BILINEAR)
                img_tk = ImageTk.PhotoImage(image=img_pil)
                self.video_label.img_tk = img_tk
                self.video_label.config(image=img_tk)

        if self.active_tab == "SIM":
            self.sim_widget.render_tick()

        self.after(15, self._tick)

    def _finish_session(self):
        self._running = False
        self._close_rules_modal()
        self._unbind_shortcuts()
        self.session.finalize()
        self.speech.shutdown()
        self.cam.release()
        self.detector.close()
        self.controller.show_dashboard(self.user_data)
