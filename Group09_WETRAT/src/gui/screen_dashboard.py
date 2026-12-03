# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - PATIENT DASHBOARD SCREEN
===============================================
- Restores the dark-slate clinical dashboard layout (`TRAINING WORKSPACE` on
  the left with cyan top accent; `RECORDS & LIVE REMOTE SHARING` on the right
  with purple top accent).
- Integrates `DOCTOR ASSIGNED EXERCISES` at the bottom-left of the Training
  Workspace so patients can view prescribed protocols and launch any assigned
  exercise with one click.
- Parses accurate hold durations for Single-Leg Stance and Plank Hold from CSV
  logs (`Correct-posture duration (s)` / `Total airborne duration (s)` /
  `Total hold duration (s)`).
- 100% Ubuntu 22.04 X11 / libXft safe BMP typography.
"""
from __future__ import annotations

import csv
import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, Optional

from core.remote_server import REMOTE_SHARE_MANAGER
from gui.doctor_storage import (
    TRIAL_CSV_SOURCES,
    _safe_float,
    build_patient_clinical_summary,
    export_patient_clinical_pdf,
    get_doctor_recommendations,
    get_patient_assigned_exercises,
    stamp_untagged_csv_rows,
)

# Color Palette matching the dark-slate clinical dashboard
BG_ROOT = "#080C14"
PANEL_BG = "#0F172A"
INNER_BG = "#0B1222"
CARD_BG = "#131C31"
BORDER_SUBTLE = "#1E293B"

CYAN_ACCENT = "#22D3EE"
CYAN_BAR = "#18B6D8"
PURPLE_ACCENT = "#8B5CF6"
PURPLE_BTN = "#7C3AED"
PURPLE_HOVER = "#6D28D9"
GREEN_BTN = "#22C55E"
GREEN_HOVER = "#16A34A"
AMBER_TEXT = "#F59E0B"
EMERALD_TEXT = "#10B981"
ROSE_TEXT = "#F43F5E"

TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"


def _draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float = 14,
    **kwargs: Any,
) -> int:
    r = max(2.0, min(float(radius), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class RoundedPanel(tk.Canvas):
    """Rounded container panel with subtle border and glowing top accent line."""

    def __init__(
        self,
        parent: tk.Widget,
        bg_color: str = PANEL_BG,
        border_color: str = BORDER_SUBTLE,
        accent_color: Optional[str] = None,
        radius: int = 14,
        padx: int = 18,
        pady: int = 14,
        **kwargs: Any,
    ) -> None:
        parent_bg = BG_ROOT
        try:
            parent_bg = str(parent.cget("bg"))
        except Exception:
            pass
        super().__init__(
            parent,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self.bg_color = bg_color
        self.border_color = border_color
        self.accent_color = accent_color
        self.radius = radius
        self._padx = padx
        self._pady = pady

        self.inner = tk.Frame(self, bg=bg_color)
        self._win_id = self.create_window((padx, pady), window=self.inner, anchor="nw")
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event: tk.Event) -> None:
        w = max(40, int(event.width))
        h = max(40, int(event.height))
        self.delete("panel_bg")
        _draw_rounded_rect(
            self,
            1,
            1,
            w - 2,
            h - 2,
            radius=self.radius,
            fill=self.bg_color,
            outline=self.border_color,
            width=1.4,
            tags="panel_bg",
        )
        if self.accent_color:
            inset = max(12, self.radius)
            self.create_line(
                inset,
                2,
                max(inset + 10, w - inset),
                2,
                fill=self.accent_color,
                width=2.5,
                tags="panel_bg",
            )
        self.tag_lower("panel_bg")
        self.itemconfigure(
            self._win_id,
            width=max(20, w - 2 * self._padx),
            height=max(20, h - 2 * self._pady),
        )


class RoundedButton(tk.Canvas):
    """Smooth rounded button rendered on Canvas (X11/libXft safe)."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        bg_color: str = "#1E293B",
        hover_color: str = "#334155",
        fg_color: str = TEXT_PRIMARY,
        border_color: Optional[str] = None,
        radius: int = 8,
        height: int = 34,
        width: int = 110,
        font: tuple = ("Helvetica", 9, "bold"),
    ) -> None:
        parent_bg = PANEL_BG
        try:
            parent_bg = str(parent.cget("bg"))
        except Exception:
            pass
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.text = text
        self.command = command
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.fg_color = fg_color
        self.border_color = border_color or bg_color
        self.radius = radius
        self.font = font
        self._hovered = False

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._redraw()

    def _redraw(self) -> None:
        w = max(24, int(self.winfo_width() or self.cget("width")))
        h = max(20, int(self.winfo_height() or self.cget("height")))
        self.delete("all")
        fill_c = self.hover_color if self._hovered else self.bg_color
        _draw_rounded_rect(
            self,
            1,
            1,
            w - 2,
            h - 2,
            radius=self.radius,
            fill=fill_c,
            outline=self.border_color,
            width=1.0,
        )
        self.create_text(
            w // 2,
            h // 2,
            text=self.text,
            fill=self.fg_color,
            font=self.font,
        )

    def _on_enter(self, _e=None) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e=None) -> None:
        self._hovered = False
        self._redraw()

    def _on_click(self, _e=None) -> None:
        if callable(self.command):
            self.command()


class PatientDashboardScreen(tk.Frame):
    """Patient Dashboard matching the exact dark-slate clinical design."""

    EXERCISES: List[Dict[str, str]] = [
        {
            "key": "sls",
            "label": "Single-Leg Stance (Balance)",
            "name": "Single-Leg Stance",
            "tip": "Tip: Stand 2 to 3 meters back from your webcam so your full body is visible.",
        },
        {
            "key": "squat",
            "label": "Bodyweight Squat (Repetition)",
            "name": "Bodyweight Squat",
            "tip": "Tip: Stand sideways to the camera and raise your hands to shoulder height to start the slow ghost guide.",
        },
        {
            "key": "plank",
            "label": "Plank Hold (Endurance)",
            "name": "Plank Hold",
            "tip": "Tip: Position your mat sideways so your shoulders, hips, and ankles remain visible in a straight line.",
        },
        {
            "key": "walking",
            "label": "Walking Posture (Gait & Spine)",
            "name": "Walking Posture",
            "tip": "Tip: Walk smoothly across the camera view while keeping your head up and torso upright.",
        },
    ]

    FILTER_OPTIONS: List[str] = [
        "ALL",
        "Single-Leg Stance",
        "Bodyweight Squat",
        "Plank Hold",
        "Walking Posture",
    ]

    def __init__(
        self,
        parent: tk.Widget,
        controller: Any,
        user_data: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(parent, bg=BG_ROOT)
        self.controller = controller
        self.user_data: Dict[str, Any] = dict(user_data) if isinstance(user_data, dict) else {}
        self.username: str = str(self.user_data.get("username") or "patient").strip()
        self.full_name: str = str(self.user_data.get("full_name") or self.username).strip()

        self.selected_exercise: str = "sls"
        self.history_filter: str = "ALL"
        self._poll_job: Optional[str] = None

        self.dropdown_var = tk.StringVar(value="►  Single-Leg Stance (Balance)")
        self.tip_var = tk.StringVar(value=self.EXERCISES[0]["tip"])
        self.filter_var = tk.StringVar(value="ALL")

        self.sessions_var = tk.StringVar(value="0")
        self.reps_var = tk.StringVar(value="0")
        self.holds_var = tk.StringVar(value="0")

        self.lan_url_var = tk.StringVar(value="")
        self.cf_url_var = tk.StringVar(value="Click 'Start Tunnel' to generate public link...")
        self.cf_status_var = tk.StringVar(value="Stopped")

        self.summary_title_var = tk.StringVar(value="Recorded Sessions (ALL): 0 total")
        self.summary_breakdown_var = tk.StringVar(value="• SLS: 0  |  Squat: 0  |  Plank: 0  |  Walking: 0")
        self.summary_last_var = tk.StringVar(value="Last Activity: No trials recorded yet")

        self.trials_cache: List[Dict[str, Any]] = []
        self.assigned_cache: List[Dict[str, Any]] = []
        self.recommendations_cache: List[Dict[str, Any]] = []
        self._exercise_rows: Dict[str, Dict[str, tk.Widget]] = {}

        self._build_ui()
        self._select_exercise("sls")
        self._refresh_summary()
        self._refresh_remote_links()
        self._schedule_status_poll()

    def on_hide(self) -> None:
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None

    # -----------------------------------------------------------------------
    # Build UI
    # -----------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = tk.Frame(self, bg=BG_ROOT)
        outer.pack(fill="both", expand=True, padx=16, pady=12)
        outer.columnconfigure(0, weight=1)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(1, weight=1)

        # -------------------------------------------------------------------
        # Top Header Bar
        # -------------------------------------------------------------------
        hdr_panel = RoundedPanel(
            outer,
            bg_color=PANEL_BG,
            border_color=BORDER_SUBTLE,
            accent_color=CYAN_ACCENT,
            radius=12,
            padx=20,
            pady=12,
            height=74,
        )
        hdr_panel.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))

        hdr_left = tk.Frame(hdr_panel.inner, bg=PANEL_BG)
        hdr_left.pack(side="left", fill="y")

        tk.Label(
            hdr_left,
            text=f"USERNAME: {self.username}  ({self.full_name})",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 13, "bold"),
        ).pack(anchor="w")

        gender = self.user_data.get("gender") or "--"
        dob = self.user_data.get("dob") or "--"
        h_cm = self.user_data.get("height_cm") or self.user_data.get("height") or "--"
        w_kg = self.user_data.get("weight_kg") or self.user_data.get("weight") or "--"
        tk.Label(
            hdr_left,
            text=f"Gender: {gender}  |  DOB: {dob}  |  Height: {h_cm} cm  |  Weight: {w_kg} kg",
            bg=PANEL_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 9),
        ).pack(anchor="w", pady=(3, 0))

        hdr_right = tk.Frame(hdr_panel.inner, bg=PANEL_BG)
        hdr_right.pack(side="right", pady=6)

        RoundedButton(
            hdr_right,
            text="Logout",
            command=self.controller.show_role_screen,
            bg_color="#1E293B",
            hover_color="#334155",
            border_color="#334155",
            width=82,
            height=34,
            radius=8,
            font=("Helvetica", 9, "bold"),
        ).pack(side="right")

        # -------------------------------------------------------------------
        # Left Column: TRAINING WORKSPACE + DOCTOR ASSIGNED EXERCISES
        # -------------------------------------------------------------------
        left_panel = RoundedPanel(
            outer,
            bg_color=PANEL_BG,
            border_color=BORDER_SUBTLE,
            accent_color=CYAN_ACCENT,
            radius=14,
            padx=20,
            pady=16,
        )
        left_panel.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(
            left_panel.inner,
            text="TRAINING WORKSPACE",
            bg=PANEL_BG,
            fg=TEXT_PRIMARY,
            font=("Helvetica", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        tk.Label(
            left_panel.inner,
            text="SELECT EXERCISE",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        # Dropdown Bar
        dd_bar = tk.Frame(
            left_panel.inner,
            bg="#162033",
            highlightthickness=1,
            highlightbackground="#28354D",
            cursor="hand2",
            padx=12,
            pady=8,
        )
        dd_bar.pack(fill="x", pady=(0, 10))
        dd_lbl = tk.Label(
            dd_bar,
            textvariable=self.dropdown_var,
            bg="#162033",
            fg=TEXT_PRIMARY,
            font=("Helvetica", 10, "bold"),
            cursor="hand2",
        )
        dd_lbl.pack(side="left")
        dd_arrow = tk.Label(
            dd_bar,
            text="▼",
            bg="#162033",
            fg=CYAN_ACCENT,
            font=("Helvetica", 9, "bold"),
            cursor="hand2",
        )
        dd_arrow.pack(side="right")
        for w_dd in (dd_bar, dd_lbl, dd_arrow):
            w_dd.bind("<Button-1>", lambda _e: self._cycle_exercise())

        # Exercise Listbox Frame
        list_box = tk.Frame(
            left_panel.inner,
            bg=INNER_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=8,
            pady=8,
        )
        list_box.pack(fill="x", pady=(0, 14))

        for ex in self.EXERCISES:
            key = ex["key"]
            row = tk.Frame(list_box, bg=INNER_BG, padx=12, pady=8, cursor="hand2")
            row.pack(fill="x", pady=2)
            lbl = tk.Label(
                row,
                text=f"❖   {ex['label']}",
                bg=INNER_BG,
                fg="#CBD5E1",
                font=("Helvetica", 10),
                anchor="w",
                cursor="hand2",
            )
            lbl.pack(fill="x")
            self._exercise_rows[key] = {"row": row, "lbl": lbl}
            for w_item in (row, lbl):
                w_item.bind("<Button-1>", lambda _e, k=key: self._select_exercise(k))
                w_item.bind("<Double-Button-1>", lambda _e, k=key: self._start_training(k))

        # Full-width Green START TRAINING Button
        start_btn = RoundedButton(
            left_panel.inner,
            text="►   START TRAINING",
            command=lambda: self._start_training(self.selected_exercise),
            bg_color=GREEN_BTN,
            hover_color=GREEN_HOVER,
            fg_color="#FFFFFF",
            border_color=GREEN_BTN,
            height=42,
            radius=8,
            font=("Helvetica", 11, "bold"),
        )
        start_btn.pack(fill="x", pady=(0, 10))

        # Amber Setup Tip
        tk.Label(
            left_panel.inner,
            textvariable=self.tip_var,
            bg=PANEL_BG,
            fg=AMBER_TEXT,
            font=("Helvetica", 9),
            wraplength=540,
            justify="left",
        ).pack(anchor="w", pady=(0, 12))

        # -------------------------------------------------------------------
        # Bottom-Left: DOCTOR ASSIGNED EXERCISES (Prescribed by Clinician)
        # -------------------------------------------------------------------
        tk.Frame(left_panel.inner, bg=BORDER_SUBTLE, height=1).pack(fill="x", pady=(2, 10))

        doc_hdr = tk.Frame(left_panel.inner, bg=PANEL_BG)
        doc_hdr.pack(fill="x", pady=(0, 6))
        tk.Label(
            doc_hdr,
            text="DOCTOR ASSIGNED EXERCISES",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 9, "bold"),
        ).pack(side="left")
        tk.Label(
            doc_hdr,
            text="Click an assigned exercise to launch",
            bg=PANEL_BG,
            fg=TEXT_MUTED,
            font=("Helvetica", 8),
        ).pack(side="right")

        self.assigned_container = tk.Frame(left_panel.inner, bg=PANEL_BG)
        self.assigned_container.pack(fill="both", expand=True)

        # -------------------------------------------------------------------
        # Right Column: RECORDS & LIVE REMOTE SHARING
        # -------------------------------------------------------------------
        right_panel = RoundedPanel(
            outer,
            bg_color=PANEL_BG,
            border_color=BORDER_SUBTLE,
            accent_color=PURPLE_ACCENT,
            radius=14,
            padx=20,
            pady=16,
        )
        right_panel.grid(row=1, column=1, sticky="nsew", padx=(8, 0))

        tk.Label(
            right_panel.inner,
            text="RECORDS & LIVE REMOTE SHARING",
            bg=PANEL_BG,
            fg=TEXT_PRIMARY,
            font=("Helvetica", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        # History Filter Row
        flt_row = tk.Frame(right_panel.inner, bg=PANEL_BG)
        flt_row.pack(fill="x", pady=(0, 12))
        tk.Label(
            flt_row,
            text="HISTORY FILTER:",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 9, "bold"),
        ).pack(side="left", padx=(0, 10))

        flt_menu = tk.OptionMenu(
            flt_row,
            self.filter_var,
            *self.FILTER_OPTIONS,
            command=self._on_filter_changed,
        )
        flt_menu.configure(
            bg="#F8FAFC",
            fg="#0F172A",
            activebackground="#E2E8F0",
            activeforeground="#0F172A",
            highlightthickness=0,
            bd=0,
            font=("Helvetica", 9, "bold"),
            padx=12,
            pady=4,
            cursor="hand2",
        )
        flt_menu["menu"].configure(
            bg="#F8FAFC",
            fg="#0F172A",
            font=("Helvetica", 9, "bold"),
        )
        flt_menu.pack(side="left")

        # 3 KPI Cards Row (SESSIONS, REPS, BALANCE & HOLDS)
        kpi_row = tk.Frame(right_panel.inner, bg=PANEL_BG)
        kpi_row.pack(fill="x", pady=(0, 12))
        for col_i in range(3):
            kpi_row.columnconfigure(col_i, weight=1)

        self._make_kpi_tile(kpi_row, 0, self.sessions_var, "SESSIONS", CYAN_ACCENT)
        self._make_kpi_tile(kpi_row, 1, self.reps_var, "REPS", "#A78BFA")
        self._make_kpi_tile(kpi_row, 2, self.holds_var, "BALANCE & HOLDS", EMERALD_TEXT)

        # 2 Action Buttons Row: HISTORY & EXPORT PDF / CSV
        act_row = tk.Frame(right_panel.inner, bg=PANEL_BG)
        act_row.pack(fill="x", pady=(0, 12))
        act_row.columnconfigure(0, weight=1)
        act_row.columnconfigure(1, weight=1)

        btn_hist = RoundedButton(
            act_row,
            text="HISTORY",
            command=self._open_history_window,
            bg_color="#0EA5E9",
            hover_color="#0284C7",
            fg_color="#FFFFFF",
            border_color="#38BDF8",
            height=36,
            radius=8,
            font=("Helvetica", 10, "bold"),
        )
        btn_hist.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        btn_exp = RoundedButton(
            act_row,
            text="EXPORT PDF / CSV",
            command=self._open_export_dialog,
            bg_color=PURPLE_BTN,
            hover_color=PURPLE_HOVER,
            fg_color="#FFFFFF",
            border_color="#A78BFA",
            height=36,
            radius=8,
            font=("Helvetica", 10, "bold"),
        )
        btn_exp.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        # Blue-Bordered Live Remote Viewer Links Box
        remote_box = tk.Frame(
            right_panel.inner,
            bg="#0B1426",
            highlightthickness=1.5,
            highlightbackground="#2563EB",
            padx=14,
            pady=12,
        )
        remote_box.pack(fill="x", pady=(0, 12))

        rem_hdr = tk.Frame(remote_box, bg="#0B1426")
        rem_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            rem_hdr,
            text="LIVE REMOTE VIEWER LINKS (SKELETON-ONLY PRIVACY)",
            bg="#0B1426",
            fg=CYAN_ACCENT,
            font=("Helvetica", 9, "bold"),
        ).pack(side="left")

        RoundedButton(
            rem_hdr,
            text="New Key",
            command=self._rotate_key,
            bg_color="#1E293B",
            hover_color="#334155",
            border_color="#475569",
            width=68,
            height=24,
            radius=6,
            font=("Helvetica", 8, "bold"),
        ).pack(side="right")

        # 1. SAME NETWORK
        tk.Label(
            remote_box,
            text="1. SAME NETWORK (Wi-Fi / Hotspot Link):",
            bg="#0B1426",
            fg=TEXT_PRIMARY,
            font=("Helvetica", 8, "bold"),
        ).pack(anchor="w", pady=(0, 4))

        lan_row = tk.Frame(remote_box, bg="#0B1426")
        lan_row.pack(fill="x", pady=(0, 8))

        lan_entry = tk.Entry(
            lan_row,
            textvariable=self.lan_url_var,
            bg="#060B14",
            fg="#4ADE80",
            readonlybackground="#060B14",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#1E293B",
            font=("Courier", 9),
            state="readonly",
        )
        lan_entry.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 6))

        RoundedButton(
            lan_row,
            text="Copy",
            command=lambda: self._copy_text(self.lan_url_var.get()),
            bg_color="#0284C7",
            hover_color="#0369A1",
            border_color="#38BDF8",
            width=62,
            height=28,
            radius=6,
            font=("Helvetica", 8, "bold"),
        ).pack(side="right")

        # 2. DIFFERENT NETWORK
        cf_lbl_row = tk.Frame(remote_box, bg="#0B1426")
        cf_lbl_row.pack(fill="x", pady=(0, 4))
        tk.Label(
            cf_lbl_row,
            text="2. DIFFERENT NETWORK (Cloudflare Tunnel HTTPS):",
            bg="#0B1426",
            fg=TEXT_PRIMARY,
            font=("Helvetica", 8, "bold"),
        ).pack(side="left")
        tk.Label(
            cf_lbl_row,
            textvariable=self.cf_status_var,
            bg="#0B1426",
            fg=AMBER_TEXT,
            font=("Helvetica", 8, "bold"),
        ).pack(side="right")

        cf_row = tk.Frame(remote_box, bg="#0B1426")
        cf_row.pack(fill="x", pady=(0, 8))

        cf_entry = tk.Entry(
            cf_row,
            textvariable=self.cf_url_var,
            bg="#060B14",
            fg=TEXT_SECONDARY,
            readonlybackground="#060B14",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#1E293B",
            font=("Courier", 9),
            state="readonly",
        )
        cf_entry.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 6))

        RoundedButton(
            cf_row,
            text="► Start Tunnel",
            command=self._start_tunnel,
            bg_color="#16A34A",
            hover_color="#15803D",
            border_color="#22C55E",
            width=96,
            height=28,
            radius=6,
            font=("Helvetica", 8, "bold"),
        ).pack(side="left", padx=(0, 5))

        RoundedButton(
            cf_row,
            text="Copy",
            command=lambda: self._copy_text(self.cf_url_var.get()),
            bg_color=PURPLE_BTN,
            hover_color=PURPLE_HOVER,
            border_color="#A78BFA",
            width=58,
            height=28,
            radius=6,
            font=("Helvetica", 8, "bold"),
        ).pack(side="left")

        tk.Label(
            remote_box,
            text="Viewers see your Dashboard + Skeleton Landmarks ONLY during active exercise.",
            bg="#0B1426",
            fg="#2DD4BF",
            font=("Helvetica", 8),
        ).pack(anchor="w")

        # Bottom Recorded Sessions Summary Box
        sum_box = tk.Frame(
            right_panel.inner,
            bg=INNER_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=14,
            pady=12,
        )
        sum_box.pack(fill="both", expand=True)

        tk.Label(
            sum_box,
            textvariable=self.summary_title_var,
            bg=INNER_BG,
            fg=TEXT_PRIMARY,
            font=("Helvetica", 9, "bold"),
        ).pack(anchor="w", pady=(0, 3))

        tk.Label(
            sum_box,
            textvariable=self.summary_breakdown_var,
            bg=INNER_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 9),
        ).pack(anchor="w", pady=(0, 3))

        tk.Label(
            sum_box,
            textvariable=self.summary_last_var,
            bg=INNER_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 9),
        ).pack(anchor="w")

    def _make_kpi_tile(
        self,
        parent: tk.Widget,
        col: int,
        var: tk.StringVar,
        label: str,
        accent: str,
    ) -> None:
        tile = tk.Frame(
            parent,
            bg=CARD_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=12,
            pady=12,
        )
        tile.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 6, 0 if col == 2 else 6))
        tk.Label(
            tile,
            textvariable=var,
            bg=CARD_BG,
            fg=accent,
            font=("Helvetica", 20, "bold"),
        ).pack(anchor="center")
        tk.Label(
            tile,
            text=label,
            bg=CARD_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 8, "bold"),
        ).pack(anchor="center", pady=(2, 0))

    # -----------------------------------------------------------------------
    # Exercise Selection & Launching
    # -----------------------------------------------------------------------
    def _select_exercise(self, key: str) -> None:
        self.selected_exercise = key
        for ex in self.EXERCISES:
            k = ex["key"]
            widgets = self._exercise_rows.get(k)
            if not widgets:
                continue
            if k == key:
                widgets["row"].configure(bg=CYAN_BAR)
                widgets["lbl"].configure(bg=CYAN_BAR, fg="#FFFFFF", font=("Helvetica", 10, "bold"))
                self.dropdown_var.set(f"►  {ex['label']}")
                self.tip_var.set(ex["tip"])
            else:
                widgets["row"].configure(bg=INNER_BG)
                widgets["lbl"].configure(bg=INNER_BG, fg="#CBD5E1", font=("Helvetica", 10))

    def _cycle_exercise(self) -> None:
        keys = [e["key"] for e in self.EXERCISES]
        idx = (keys.index(self.selected_exercise) + 1) % len(keys) if self.selected_exercise in keys else 0
        self._select_exercise(keys[idx])

    def _start_training(self, key: str) -> None:
        m = (key or self.selected_exercise or "sls").strip().lower()
        if m == "squat":
            self.controller.show_squat_training(self.user_data)
        elif m == "plank":
            self.controller.show_plank_training(self.user_data)
        elif m == "walking":
            self.controller.show_walking_training(self.user_data)
        else:
            self.controller.show_training(self.user_data)

    # -----------------------------------------------------------------------
    # Data Loading, Doctor Assigned Exercises & Summary Metrics
    # -----------------------------------------------------------------------
    def _load_all_trials(self) -> List[Dict[str, Any]]:
        target = self.username.lower()
        rows_out: List[Dict[str, Any]] = []

        for ex_name, csv_path in TRIAL_CSV_SOURCES:
            if not os.path.isfile(csv_path):
                continue
            try:
                with open(csv_path, "r", encoding="utf-8", errors="ignore") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        if not isinstance(row, dict):
                            continue
                        row_user = str(row.get("Patient") or row.get("Username") or "").strip().lower()
                        if row_user and target and row_user != target:
                            continue

                        raw_dt = str(
                            row.get("Date and time") or row.get("Timestamp") or row.get("Date") or "--"
                        ).strip()
                        side = str(row.get("Facing direction") or row.get("Foot / Side") or "RIGHT").strip()

                        if ex_name == "Single-Leg Stance":
                            valid_dur = _safe_float(
                                row.get("Correct-posture duration (s)")
                                or row.get("Hold duration (s)")
                                or row.get("Duration (s)"),
                                0.0,
                            )
                            tot_dur = _safe_float(row.get("Total airborne duration (s)"), valid_dur)
                            disp_dur = valid_dur if valid_dur > 0.0 else tot_dur
                            ang = _safe_float(row.get("Max spine tilt (deg)"), 4.0)
                            detail = f"{disp_dur:.1f}s hold (Spine Tilt: {ang:.1f}°)"
                            reps_add = 0
                            holds_add = 1
                        elif ex_name == "Bodyweight Squat":
                            rep_n = int(_safe_float(row.get("Rep number"), 1.0))
                            ang = _safe_float(row.get("Peak knee flexion (deg)"), 85.0)
                            detail = f"Rep #{rep_n} (Knee Flexion: {ang:.1f}°)"
                            reps_add = 1
                            holds_add = 0
                        elif ex_name == "Plank Hold":
                            valid_dur = _safe_float(
                                row.get("Correct-posture duration (s)")
                                or row.get("Hold duration (s)")
                                or row.get("Duration (s)"),
                                0.0,
                            )
                            tot_dur = _safe_float(row.get("Total hold duration (s)"), valid_dur)
                            disp_dur = valid_dur if valid_dur > 0.0 else tot_dur
                            ang = _safe_float(row.get("Mean body angle (deg)"), 178.0)
                            detail = f"{disp_dur:.1f}s hold (Body Line: {ang:.1f}°)"
                            reps_add = 0
                            holds_add = 1
                        else:
                            steps = int(_safe_float(row.get("Steps") or row.get("Step count"), 0.0))
                            ang = _safe_float(row.get("Mean spine tilt (deg)"), 3.5)
                            detail = f"{steps} steps (Spine Tilt: {ang:.1f}°)"
                            reps_add = max(1, steps)
                            holds_add = 0

                        status_raw = str(row.get("Status") or "PASS").strip()
                        passed = (
                            "PASS" in status_raw.upper()
                            or "VALID" in status_raw.upper()
                            or "GOOD" in status_raw.upper()
                        )
                        rows_out.append(
                            {
                                "raw_dt": raw_dt,
                                "exercise": ex_name,
                                "detail": detail,
                                "side": side,
                                "status": "PASS" if passed else "REVIEW",
                                "reps_add": reps_add,
                                "holds_add": holds_add,
                            }
                        )
            except Exception:
                continue

        rows_out.sort(key=lambda r: r["raw_dt"], reverse=True)
        return rows_out

    def _on_filter_changed(self, value: str) -> None:
        self.history_filter = value
        self._apply_summary_metrics()

    def _refresh_summary(self) -> None:
        stamp_untagged_csv_rows(self.username)
        self.trials_cache = self._load_all_trials()
        self.assigned_cache = get_patient_assigned_exercises(self.username)
        self.recommendations_cache = get_doctor_recommendations(self.username)
        self._apply_summary_metrics()
        self._render_doctor_assigned_exercises()

    def _apply_summary_metrics(self) -> None:
        flt = self.history_filter
        filtered = [t for t in self.trials_cache if flt == "ALL" or t["exercise"] == flt]

        total_sess = len(filtered)
        total_reps = sum(int(t["reps_add"]) for t in filtered)
        total_holds = sum(int(t["holds_add"]) for t in filtered)

        self.sessions_var.set(str(total_sess))
        self.reps_var.set(str(total_reps))
        self.holds_var.set(str(total_holds))

        sls_n = sum(1 for t in self.trials_cache if t["exercise"] == "Single-Leg Stance")
        sq_n = sum(1 for t in self.trials_cache if t["exercise"] == "Bodyweight Squat")
        pl_n = sum(1 for t in self.trials_cache if t["exercise"] == "Plank Hold")
        wk_n = sum(1 for t in self.trials_cache if t["exercise"] == "Walking Posture")

        self.summary_title_var.set(f"Recorded Sessions ({flt}): {total_sess} total")
        self.summary_breakdown_var.set(
            f"• SLS: {sls_n}  |  Squat: {sq_n}  |  Plank: {pl_n}  |  Walking: {wk_n}"
        )
        if filtered:
            last = filtered[0]
            self.summary_last_var.set(
                f"Last Activity: {last['exercise']} ({last['raw_dt']}) — {last['detail']}"
            )
        else:
            self.summary_last_var.set("Last Activity: No trials recorded for this filter")

    def _render_doctor_assigned_exercises(self) -> None:
        for child in self.assigned_container.winfo_children():
            child.destroy()

        if self.recommendations_cache:
            rec = self.recommendations_cache[0]
            note_frame = tk.Frame(
                self.assigned_container,
                bg="#111E36",
                highlightthickness=1,
                highlightbackground="#2563EB",
                padx=10,
                pady=6,
            )
            note_frame.pack(fill="x", pady=(0, 6))
            tk.Label(
                note_frame,
                text=f"DOCTOR NOTE ({rec.get('doctor', 'Clinician')} • {rec.get('timestamp', '')}):",
                bg="#111E36",
                fg=CYAN_ACCENT,
                font=("Helvetica", 8, "bold"),
            ).pack(anchor="w")
            tk.Label(
                note_frame,
                text=str(rec.get("note") or ""),
                bg="#111E36",
                fg=TEXT_PRIMARY,
                font=("Helvetica", 8),
                wraplength=510,
                justify="left",
            ).pack(anchor="w", pady=(1, 0))

        if not self.assigned_cache:
            tk.Label(
                self.assigned_container,
                text="No doctor-assigned exercises yet. Select any protocol above to begin.",
                bg=PANEL_BG,
                fg=TEXT_SECONDARY,
                font=("Helvetica", 9),
            ).pack(anchor="w", pady=6)
            return

        for item in self.assigned_cache[:4]:
            row = tk.Frame(
                self.assigned_container,
                bg=INNER_BG,
                highlightthickness=1,
                highlightbackground=BORDER_SUBTLE,
                padx=10,
                pady=6,
                cursor="hand2",
            )
            row.pack(fill="x", pady=3)

            status = str(item.get("status") or "ASSIGNED")
            st_col = EMERALD_TEXT if status == "COMPLETED" else (AMBER_TEXT if status == "IN PROGRESS" else CYAN_ACCENT)

            top = tk.Frame(row, bg=INNER_BG)
            top.pack(fill="x")
            l_title = tk.Label(
                top,
                text=f"❖  {item['exercise']}  —  {item['sets']} sets x {item['target']}",
                bg=INNER_BG,
                fg=TEXT_PRIMARY,
                font=("Helvetica", 9, "bold"),
                cursor="hand2",
            )
            l_title.pack(side="left")

            l_badge = tk.Label(
                top,
                text=f"{status} ({item['completed_count']}/{item['sets']})",
                bg=INNER_BG,
                fg=st_col,
                font=("Helvetica", 8, "bold"),
                cursor="hand2",
            )
            l_badge.pack(side="right")

            l_sub = tk.Label(
                row,
                text=f"Cue: {item['rules']}  |  By {item['assigned_by']}",
                bg=INNER_BG,
                fg=TEXT_SECONDARY,
                font=("Helvetica", 8),
                cursor="hand2",
            )
            l_sub.pack(anchor="w", pady=(2, 0))

            ex_key = str(item.get("key") or "sls")
            for w_part in (row, top, l_title, l_badge, l_sub):
                w_part.bind("<Button-1>", lambda _e, k=ex_key: self._on_assigned_click(k))

    def _on_assigned_click(self, ex_key: str) -> None:
        self._select_exercise(ex_key)
        self._start_training(ex_key)

    # -----------------------------------------------------------------------
    # Live Remote Links & Cloudflare Tunnel Controls
    # -----------------------------------------------------------------------
    def _refresh_remote_links(self) -> None:
        self.lan_url_var.set(REMOTE_SHARE_MANAGER.get_same_network_url())
        st, cf_url = REMOTE_SHARE_MANAGER.get_different_network_url()
        self.cf_status_var.set(st)
        if cf_url:
            self.cf_url_var.set(cf_url)
        else:
            self.cf_url_var.set("Click 'Start Tunnel' to generate public link...")

    def _schedule_status_poll(self) -> None:
        self._refresh_remote_links()
        self._poll_job = self.after(2000, self._schedule_status_poll)

    def _start_tunnel(self) -> None:
        ok, msg = REMOTE_SHARE_MANAGER.start_cloudflare_tunnel()
        if not ok:
            messagebox.showinfo("Cloudflare Tunnel Setup", msg)
        self._refresh_remote_links()

    def _rotate_key(self) -> None:
        REMOTE_SHARE_MANAGER.regenerate_key()
        self._refresh_remote_links()

    def _copy_text(self, value: str) -> None:
        txt = (value or "").strip()
        if not txt or txt.startswith("Click 'Start"):
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(txt)
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # History Modal & PDF / CSV Export Dialog
    # -----------------------------------------------------------------------
    def _open_history_window(self) -> None:
        self._refresh_summary()
        win = tk.Toplevel(self)
        win.title(f"Session History — {self.full_name}")
        win.geometry("820x540")
        win.configure(bg=BG_ROOT)

        hdr = tk.Frame(win, bg=PANEL_BG, padx=16, pady=12)
        hdr.pack(fill="x")
        tk.Label(
            hdr,
            text=f"SESSION HISTORY ({len(self.trials_cache)} RECORDED TRIALS)",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 11, "bold"),
        ).pack(side="left")

        RoundedButton(
            hdr,
            text="Export PDF",
            command=self._export_pdf_report,
            bg_color=PURPLE_BTN,
            hover_color=PURPLE_HOVER,
            width=96,
            height=28,
        ).pack(side="right", padx=4)

        RoundedButton(
            hdr,
            text="Export CSV",
            command=self._export_csv_report,
            bg_color="#0284C7",
            hover_color="#0369A1",
            width=96,
            height=28,
        ).pack(side="right", padx=4)

        canvas = tk.Canvas(win, bg=BG_ROOT, highlightthickness=0)
        sb = tk.Scrollbar(win, orient="vertical", command=canvas.yview)
        holder = tk.Frame(canvas, bg=BG_ROOT)

        holder.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        win_id = canvas.create_window((0, 0), window=holder, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))
        canvas.configure(yscrollcommand=sb.set)

        canvas.pack(side="left", fill="both", expand=True, padx=14, pady=12)
        sb.pack(side="right", fill="y", pady=12)

        if not self.trials_cache:
            tk.Label(
                holder,
                text="No exercise history recorded yet.",
                bg=BG_ROOT,
                fg=TEXT_SECONDARY,
                font=("Helvetica", 10),
            ).pack(anchor="w", padx=12, pady=12)
            return

        for idx, t in enumerate(self.trials_cache, start=1):
            row = tk.Frame(holder, bg=PANEL_BG, padx=12, pady=8)
            row.pack(fill="x", pady=3)
            st_col = EMERALD_TEXT if t["status"] == "PASS" else ROSE_TEXT
            tk.Label(
                row,
                text=f"#{idx:02d}  {t['raw_dt']}  |  {t['exercise']}  |  {t['detail']}  |  Side: {t['side']}",
                bg=PANEL_BG,
                fg=TEXT_PRIMARY,
                font=("Helvetica", 9),
            ).pack(side="left")
            tk.Label(
                row,
                text=t["status"],
                bg=PANEL_BG,
                fg=st_col,
                font=("Helvetica", 9, "bold"),
            ).pack(side="right")

    def _open_export_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Export Clinical Records")
        dlg.geometry("380x190")
        dlg.configure(bg=PANEL_BG)
        dlg.resizable(False, False)

        tk.Label(
            dlg,
            text="EXPORT CLINICAL RECORDS",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 11, "bold"),
        ).pack(pady=(18, 6))
        tk.Label(
            dlg,
            text="Choose a format to save your session history:",
            bg=PANEL_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 9),
        ).pack(pady=(0, 16))

        btn_box = tk.Frame(dlg, bg=PANEL_BG)
        btn_box.pack()

        RoundedButton(
            btn_box,
            text="Save PDF Report",
            command=lambda: (dlg.destroy(), self._export_pdf_report()),
            bg_color=PURPLE_BTN,
            hover_color=PURPLE_HOVER,
            width=140,
            height=36,
        ).pack(side="left", padx=8)

        RoundedButton(
            btn_box,
            text="Save CSV File",
            command=lambda: (dlg.destroy(), self._export_csv_report()),
            bg_color="#0284C7",
            hover_color="#0369A1",
            width=140,
            height=36,
        ).pack(side="left", padx=8)

    def _export_pdf_report(self) -> None:
        default_name = f"WETRAT_Report_{self.username}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        out_path = filedialog.asksaveasfilename(
            title="Save Clinical PDF Report",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("PDF Document", "*.pdf")],
        )
        if not out_path:
            return
        summary = build_patient_clinical_summary(self.user_data, is_primary=True)
        ok, msg = export_patient_clinical_pdf(
            out_path,
            {"full_name": f"Self / Clinical Summary ({self.full_name})"},
            summary,
        )
        if ok:
            messagebox.showinfo("PDF Exported", msg)
        else:
            messagebox.showerror("Export Error", msg)

    def _export_csv_report(self) -> None:
        default_name = f"WETRAT_History_{self.username}_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        out_path = filedialog.asksaveasfilename(
            title="Save History CSV",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=[("CSV File", "*.csv")],
        )
        if not out_path:
            return
        try:
            with open(out_path, "w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["raw_dt", "exercise", "detail", "side", "status"])
                writer.writeheader()
                writer.writerows(self.trials_cache)
            messagebox.showinfo("CSV Exported", f"History saved to:\n{out_path}")
        except Exception as exc:
            messagebox.showerror("Export Error", f"Failed to write CSV: {exc}")
