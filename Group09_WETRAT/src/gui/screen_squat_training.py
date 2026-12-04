# -*- coding: utf-8 -*-
"""Squat training screen: camera view, skeleton, ghost guide, rep counter and tips."""
import time
import tkinter as tk
import cv2
from PIL import Image, ImageTk

import single_leg_stance_coach as base
import squat_coach as sq
from core.squat_ghost_engine import SquatGhostCoach
from gui.exercise_rules_modal import ExerciseRulesModal


class SquatTrainingScreen(tk.Frame):
    """Live Side-View Bodyweight Squat screen with Simulation, Tip & Rules tabs."""

    def __init__(self, parent, controller=None, user_data: dict = None):
        super().__init__(parent, bg="#0B1120")
        self.controller = controller
        self.user_data = user_data or {}
        self._running = False
        self._after_id = None
        self._last_t = time.perf_counter()
        self._cam_photo = None
        self._sim_photo = None
        self._was_detected = False
        self.rules_modal = None
        self.active_tab = "SIM"

        self.cam = base.CameraManager()
        self.detector = base.PoseDetector()
        self.speech = base.SpeechFeedback(enabled=True)
        self.recorder = sq.SquatCsvRecorder()
        self.session = sq.SquatSession(self.speech, self.recorder)
        self.ghost = SquatGhostCoach()

        self._build_ui()
        self._bind_shortcuts()
        self._start_loop()

    def _bind_shortcuts(self):
        top_win = self.winfo_toplevel()
        top_win.bind("<KeyPress-i>", lambda _e: self._toggle_rules_modal())
        top_win.bind("<KeyPress-I>", lambda _e: self._toggle_rules_modal())
        top_win.bind("<KeyPress-s>", lambda _e: self._select_tab("SIM" if self.active_tab == "TIP" else "TIP"))
        top_win.bind("<KeyPress-S>", lambda _e: self._select_tab("SIM" if self.active_tab == "TIP" else "TIP"))
        top_win.bind("<KeyPress-g>", lambda _e: self._toggle_ghost())
        top_win.bind("<KeyPress-G>", lambda _e: self._toggle_ghost())
        top_win.bind("<KeyPress-d>", lambda _e: self._toggle_facing())
        top_win.bind("<KeyPress-D>", lambda _e: self._toggle_facing())
        top_win.bind("<KeyPress-r>", lambda _e: self.session.reset())
        top_win.bind("<KeyPress-R>", lambda _e: self.session.reset())
        top_win.bind("<Escape>", lambda _e: self._close_rules_modal())

    def _unbind_shortcuts(self):
        try:
            top_win = self.winfo_toplevel()
            for seq in (
                "<KeyPress-i>", "<KeyPress-I>",
                "<KeyPress-s>", "<KeyPress-S>",
                "<KeyPress-g>", "<KeyPress-G>",
                "<KeyPress-d>", "<KeyPress-D>",
                "<KeyPress-r>", "<KeyPress-R>",
                "<Escape>",
            ):
                top_win.unbind(seq)
        except Exception:
            pass

    def _toggle_rules_modal(self):
        if self.rules_modal is not None and self.rules_modal.winfo_exists():
            self._close_rules_modal()
            return
        self.rules_modal = ExerciseRulesModal(
            self,
            guide_key="squat",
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
            self.btn_tab_sim.config(bg="#0284C7", fg="#FFFFFF")
            self.btn_tab_tip.config(bg="#334155", fg="#E2E8F0")
            self.lbl_tip.pack_forget()
            self.lbl_sim.pack(fill="both", expand=True)
        else:
            self.btn_tab_tip.config(bg="#D97706", fg="#FFFFFF")
            self.btn_tab_sim.config(bg="#334155", fg="#E2E8F0")
            self.lbl_sim.pack_forget()
            self.lbl_tip.pack(fill="both", expand=True)

    def _build_ui(self):
        top = tk.Frame(self, bg="#111827", padx=12, pady=8)
        top.pack(side="top", fill="x")

        tk.Label(
            top,
            text="BODYWEIGHT SQUAT (SIDE VIEW)",
            font=("Segoe UI", 12, "bold"),
            fg="#38BDF8",
            bg="#111827",
        ).pack(side="left", padx=(4, 14))

        pill_style = {
            "font": ("Segoe UI", 8, "bold"),
            "bd": 0,
            "padx": 10,
            "pady": 4,
            "cursor": "hand2",
            "relief": "flat",
        }

        self.btn_facing = tk.Button(
            top,
            text="Facing: RIGHT",
            bg="#38BDF8",
            fg="#0F172A",
            command=self._toggle_facing,
            **pill_style,
        )
        self.btn_facing.pack(side="left", padx=4)

        self.btn_auto_dir = tk.Button(
            top,
            text="Auto-Dir: ON",
            bg="#2563EB",
            fg="#FFFFFF",
            command=self._toggle_auto_dir,
            **pill_style,
        )
        self.btn_auto_dir.pack(side="left", padx=4)

        self.btn_ghost = tk.Button(
            top,
            text="Ghost: WAITING",
            bg="#334155",
            fg="#E2E8F0",
            command=self._toggle_ghost,
            **pill_style,
        )
        self.btn_ghost.pack(side="left", padx=4)

        tk.Button(
            top,
            text="■ Finish",
            font=("Segoe UI", 9, "bold"),
            bg="#EA580C",
            fg="#FFFFFF",
            activebackground="#DC2626",
            bd=0,
            padx=14,
            pady=4,
            cursor="hand2",
            command=self.finish_session,
        ).pack(side="right", padx=4)

        main = tk.Frame(self, bg="#0B1120")
        main.pack(fill="both", expand=True, padx=10, pady=8)

        sidebar = tk.Frame(main, bg="#111827", width=335)
        sidebar.pack(side="right", fill="y", padx=(8, 0))
        sidebar.pack_propagate(False)

        grid = tk.Frame(sidebar, bg="#111827")
        grid.pack(fill="x", padx=6, pady=(6, 6))
        grid.columnconfigure(0, weight=1, uniform="sq_col")
        grid.columnconfigure(1, weight=1, uniform="sq_col")

        self.var_phase = tk.StringVar(value="NONE")
        self.var_reps = tk.StringVar(value="0")
        self.var_knee = tk.StringVar(value="--")
        self.var_lean = tk.StringVar(value="--")

        self._make_card(grid, 0, 0, "SQUAT PHASE", self.var_phase, "#FACC15")
        self._make_card(grid, 0, 1, "REPS", self.var_reps, "#38BDF8")
        self._make_card(grid, 1, 0, "KNEE FLEXION", self.var_knee, "#4ADE80")
        self._make_card(grid, 1, 1, "TORSO LEAN", self.var_lean, "#E2E8F0")

        self.var_banner = tk.StringVar(value="NO PERSON DETECTED - STAND SIDEWAYS")
        self.lbl_banner = tk.Label(
            sidebar,
            textvariable=self.var_banner,
            font=("Segoe UI", 8, "bold"),
            fg="#0F172A",
            bg="#22D3EE",
            pady=7,
            wraplength=315,
        )
        self.lbl_banner.pack(fill="x", padx=6, pady=(2, 8))

        amber_frame = tk.Frame(
            sidebar,
            bg="#1E293B",
            highlightbackground="#F59E0B",
            highlightcolor="#F59E0B",
            highlightthickness=2,
        )
        amber_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        amber_frame.pack_propagate(False)

        tab_row = tk.Frame(amber_frame, bg="#1E293B")
        tab_row.pack(fill="x", padx=6, pady=(6, 4))

        tab_cfg = {"font": ("Segoe UI", 8, "bold"), "bd": 0, "padx": 8, "pady": 3, "cursor": "hand2"}

        self.btn_tab_sim = tk.Button(
            tab_row,
            text="SIM [S]",
            bg="#0284C7",
            fg="#FFFFFF",
            command=lambda: self._select_tab("SIM"),
            **tab_cfg,
        )
        self.btn_tab_sim.pack(side="left", padx=(0, 4))

        self.btn_tab_tip = tk.Button(
            tab_row,
            text="TIP",
            bg="#334155",
            fg="#E2E8F0",
            command=lambda: self._select_tab("TIP"),
            **tab_cfg,
        )
        self.btn_tab_tip.pack(side="left", padx=4)

        self.btn_tab_rules = tk.Button(
            tab_row,
            text="RULES [I]",
            bg="#D97706",
            fg="#FFFFFF",
            command=self._toggle_rules_modal,
            **tab_cfg,
        )
        self.btn_tab_rules.pack(side="right")

        self.content_box = tk.Frame(amber_frame, bg="#261916")
        self.content_box.pack(fill="both", expand=True, padx=6, pady=(2, 6))
        self.content_box.pack_propagate(False)

        self.lbl_sim = tk.Label(self.content_box, bg="#261916")
        self.lbl_tip = tk.Label(
            self.content_box,
            text=self.session.tip_text,
            font=("Segoe UI", 10),
            fg="#F1F5F9",
            bg="#1E293B",
            justify="left",
            anchor="nw",
            wraplength=295,
            padx=10,
            pady=10,
        )
        self._select_tab("SIM")

        self.video_box = tk.Frame(main, bg="#080D19", highlightbackground="#1E293B", highlightthickness=1)
        self.video_box.pack(side="left", fill="both", expand=True)
        self.video_box.pack_propagate(False)

        self.lbl_video = tk.Label(self.video_box, bg="#080D19")
        self.lbl_video.pack(fill="both", expand=True)

    def _make_card(self, parent, row: int, col: int, title: str, var: tk.StringVar, color: str):
        card = tk.Frame(
            parent,
            bg="#1E293B",
            highlightbackground="#334155",
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        card.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        tk.Label(
            card,
            text=title,
            font=("Segoe UI", 7, "bold"),
            fg="#94A3B8",
            bg="#1E293B",
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card,
            textvariable=var,
            font=("Segoe UI", 14, "bold"),
            fg=color,
            bg="#1E293B",
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

    def _toggle_facing(self):
        self.session.toggle_facing()
        self._sync_buttons()

    def _toggle_auto_dir(self):
        self.session.toggle_auto_dir()
        self._sync_buttons()

    def _toggle_ghost(self):
        self.ghost.toggle_enabled()
        self._sync_buttons()

    def _sync_buttons(self):
        face = self.session.facing_dir
        self.btn_facing.config(
            text=f"Facing: {face}",
            bg="#38BDF8" if face == "RIGHT" else "#F59E0B",
            fg="#0F172A",
        )
        self.btn_auto_dir.config(
            text=f"Auto-Dir: {'ON' if self.session.auto_dir else 'OFF'}",
            bg="#2563EB" if self.session.auto_dir else "#334155",
        )
        if not self.session.person_detected:
            self.btn_ghost.config(text="Ghost: WAITING", bg="#334155", fg="#E2E8F0")
        else:
            self.btn_ghost.config(
                text=f"Ghost: {'ON' if self.ghost.enabled else 'OFF'}",
                bg="#0284C7" if self.ghost.enabled else "#334155",
                fg="#FFFFFF",
            )

    def _start_loop(self):
        self._running = True
        self._last_t = time.perf_counter()
        self._update_loop()

    def _update_loop(self):
        if not self._running:
            return

        now = time.perf_counter()
        dt = now - self._last_t
        self._last_t = now

        frame = self.cam.read(now)
        if frame is not None:
            frame = cv2.flip(frame, 1)
            pf = self.detector.detect(frame, now)
            m = self.session.update(pf, dt)

            # Auto-activate Ghost Mode as soon as body is detected
            if self.session.person_detected and not self._was_detected:
                self.ghost.enabled = True
            self._was_detected = self.session.person_detected

            self.session.draw_skeleton(frame, pf)
            self.ghost.draw_overlay(frame, pf, self.session)

            self.var_phase.set("NONE" if self.session.state == "NO PERSON" else self.session.state)
            self.var_reps.set(str(self.session.rep_count))
            self.var_knee.set("--" if m.knee_flexion_deg is None else f"{m.knee_flexion_deg:.0f}°")
            self.var_lean.set("--" if m.torso_lean_deg is None else f"{m.torso_lean_deg:.0f}°")
            self.var_banner.set(self.session.banner_text)
            self.lbl_tip.config(text=self.session.tip_text)

            banner_colors = {
                "info": "#22D3EE",
                "good": "#4ADE80",
                "warn": "#FACC15",
                "alert": "#F87171",
            }
            self.lbl_banner.config(bg=banner_colors.get(self.session.banner_level, "#22D3EE"))
            self._sync_buttons()

            cw = self.video_box.winfo_width()
            ch = self.video_box.winfo_height()
            if cw > 40 and ch > 40:
                fh, fw = frame.shape[:2]
                scale = min(cw / fw, ch / fh)
                nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))
                frame = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self._cam_photo = ImageTk.PhotoImage(image=Image.fromarray(rgb))
            self.lbl_video.config(image=self._cam_photo)

        # Render live helping simulation inside the amber sidebar panel
        if self.active_tab == "SIM":
            sw = max(280, self.content_box.winfo_width())
            sh = max(250, self.content_box.winfo_height())
            sim_bgr = self.ghost.render_simulation_card(
                width=sw,
                height=sh,
                facing_dir=self.session.facing_dir,
                stage_hint=self.session.state,
            )
            sim_rgb = cv2.cvtColor(sim_bgr, cv2.COLOR_BGR2RGB)
            self._sim_photo = ImageTk.PhotoImage(image=Image.fromarray(sim_rgb))
            self.lbl_sim.config(image=self._sim_photo)

        if self._running:
            self._after_id = self.after(15, self._update_loop)

    def _cleanup(self):
        self._running = False
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        self._unbind_shortcuts()
        self._close_rules_modal()
        try:
            self.cam.release()
        except Exception:
            pass
        try:
            self.detector.close()
        except Exception:
            pass
        try:
            self.speech.close()
        except Exception:
            pass

    def on_hide(self):
        self._cleanup()

    def finish_session(self):
        self._cleanup()
        if self.controller is not None and hasattr(self.controller, "show_dashboard"):
            self.controller.show_dashboard(self.user_data)
        else:
            self.winfo_toplevel().destroy()

    def destroy(self):
        self._cleanup()
        super().destroy()
