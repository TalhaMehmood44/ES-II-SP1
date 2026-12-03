# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - DOCTOR CLINICAL DASHBOARD
================================================
- Dark-slate clinical workspace for physicians and physiotherapists.
- Patient Roster sidebar with live search & selection.
- 4 Clinical KPI cards + 2 biomechanical Canvas trend charts (Accuracy & Angle).
- Interactive Doctor -> Patient Exercise Assignment editor (`Save & Assign
  Protocol`) that syncs directly to the Patient Portal's `DOCTOR ASSIGNED
  EXERCISES` panel.
- Doctor Clinical Recommendations & Notes composer + Clinical PDF export.
"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, Optional

from gui.doctor_storage import (
    DEFAULT_PROTOCOL,
    build_patient_clinical_summary,
    export_patient_clinical_pdf,
    load_all_patients,
    save_doctor_recommendation,
    save_patient_protocol,
    stamp_untagged_csv_rows,
)

BG_ROOT = "#080C14"
PANEL_BG = "#0F172A"
INNER_BG = "#0B1222"
CARD_BG = "#131C31"
INPUT_BG = "#162033"
BORDER_SUBTLE = "#1E293B"

CYAN_ACCENT = "#22D3EE"
PURPLE_BTN = "#7C3AED"
PURPLE_HOVER = "#6D28D9"
GREEN_BTN = "#16A34A"
GREEN_HOVER = "#15803D"
BLUE_BTN = "#0284C7"
BLUE_HOVER = "#0369A1"
EMERALD_TEXT = "#10B981"
AMBER_TEXT = "#F59E0B"
ROSE_TEXT = "#F43F5E"

TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"


class _Btn(tk.Label):
    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        bg: str = BLUE_BTN,
        hover_bg: str = BLUE_HOVER,
        fg: str = "#FFFFFF",
        font: tuple = ("Helvetica", 9, "bold"),
        padx: int = 12,
        pady: int = 6,
    ) -> None:
        super().__init__(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=font,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )
        self.command = command
        self._bg = bg
        self._hover_bg = hover_bg
        self.bind("<Button-1>", lambda _e: self.command() if callable(self.command) else None)
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover_bg))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._bg))


class DoctorDashboardScreen(tk.Frame):
    """Clinician Portal for monitoring patients and assigning exercise protocols."""

    def __init__(
        self,
        parent: tk.Widget,
        controller: Any,
        doctor_data: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(parent, bg=BG_ROOT)
        self.controller = controller
        self.doctor_data: Dict[str, Any] = dict(doctor_data) if isinstance(doctor_data, dict) else {}
        self.doctor_name: str = str(
            self.doctor_data.get("full_name") or self.doctor_data.get("username") or "Attending Clinician"
        ).strip()
        self.doctor_spec: str = str(self.doctor_data.get("specialty") or "Physiotherapy & Rehabilitation").strip()
        self.doctor_clinic: str = str(self.doctor_data.get("clinic") or "WETRAT Clinical Center").strip()

        self.patients: List[Dict[str, Any]] = []
        self.selected_patient: Optional[Dict[str, Any]] = None
        self.current_summary: Dict[str, Any] = {}

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_a: self._render_patient_list())

        self.kpi_sessions_var = tk.StringVar(value="0")
        self.kpi_acc_var = tk.StringVar(value="0%")
        self.kpi_proto_var = tk.StringVar(value="0")
        self.kpi_alerts_var = tk.StringVar(value="0")

        self.patient_title_var = tk.StringVar(value="No Patient Selected")
        self.patient_vitals_var = tk.StringVar(value="Select a patient from the roster on the left.")
        self.note_focus_var = tk.StringVar(value="General Rehabilitation")
        self.save_feedback_var = tk.StringVar(value="")

        self._proto_rows_ui: List[Dict[str, Any]] = []

        self._build_ui()
        self._reload_patients(initial=True)

    def on_hide(self) -> None:
        pass

    # -----------------------------------------------------------------------
    # UI Construction
    # -----------------------------------------------------------------------
    def _build_ui(self) -> None:
        # Top Header Bar
        top_bar = tk.Frame(
            self,
            bg=PANEL_BG,
            height=68,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
        )
        top_bar.pack(fill="x", padx=14, pady=(12, 10))
        top_bar.pack_propagate(False)

        left_hdr = tk.Frame(top_bar, bg=PANEL_BG)
        left_hdr.pack(side="left", padx=18, pady=10)
        tk.Label(
            left_hdr,
            text=f"CLINICIAN PORTAL  |  {self.doctor_name}",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left_hdr,
            text=f"{self.doctor_spec}  •  {self.doctor_clinic}",
            bg=PANEL_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 9),
        ).pack(anchor="w")

        right_hdr = tk.Frame(top_bar, bg=PANEL_BG)
        right_hdr.pack(side="right", padx=18)

        _Btn(
            right_hdr,
            text="Refresh Data",
            command=lambda: self._reload_patients(initial=False),
            bg="#1E293B",
            hover_bg="#334155",
        ).pack(side="left", padx=6)

        _Btn(
            right_hdr,
            text="Logout",
            command=self.controller.show_role_screen,
            bg="#7F1D1D",
            hover_bg="#991B1B",
        ).pack(side="left", padx=(6, 0))

        # Main Two-Column Body
        body = tk.Frame(self, bg=BG_ROOT)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        body.columnconfigure(0, weight=0)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # Left Roster Sidebar
        roster_panel = tk.Frame(
            body,
            bg=PANEL_BG,
            width=270,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
        )
        roster_panel.grid(row=0, column=0, sticky="ns", padx=(0, 10))
        roster_panel.pack_propagate(False)

        tk.Label(
            roster_panel,
            text="PATIENT ROSTER",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 10, "bold"),
        ).pack(anchor="w", padx=14, pady=(14, 6))

        search_ent = tk.Entry(
            roster_panel,
            textvariable=self.search_var,
            bg=INPUT_BG,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            highlightthickness=1,
            highlightbackground="#28354D",
            font=("Helvetica", 9),
        )
        search_ent.pack(fill="x", padx=14, pady=(0, 10), ipady=5)

        roster_wrap = tk.Frame(roster_panel, bg=PANEL_BG)
        roster_wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.roster_canvas = tk.Canvas(roster_wrap, bg=PANEL_BG, highlightthickness=0)
        roster_sb = tk.Scrollbar(roster_wrap, orient="vertical", command=self.roster_canvas.yview)
        self.roster_inner = tk.Frame(self.roster_canvas, bg=PANEL_BG)
        self.roster_inner.bind(
            "<Configure>",
            lambda _e: self.roster_canvas.configure(scrollregion=self.roster_canvas.bbox("all")),
        )
        r_win = self.roster_canvas.create_window((0, 0), window=self.roster_inner, anchor="nw")
        self.roster_canvas.bind(
            "<Configure>",
            lambda e: self.roster_canvas.itemconfigure(r_win, width=e.width),
        )
        self.roster_canvas.configure(yscrollcommand=roster_sb.set)
        self.roster_canvas.pack(side="left", fill="both", expand=True)
        roster_sb.pack(side="right", fill="y")

        # Right Scrollable Clinical Workspace
        right_wrap = tk.Frame(body, bg=BG_ROOT)
        right_wrap.grid(row=0, column=1, sticky="nsew")

        self.main_canvas = tk.Canvas(right_wrap, bg=BG_ROOT, highlightthickness=0)
        main_sb = tk.Scrollbar(right_wrap, orient="vertical", command=self.main_canvas.yview)
        self.main_inner = tk.Frame(self.main_canvas, bg=BG_ROOT)

        self.main_inner.bind(
            "<Configure>",
            lambda _e: self.main_canvas.configure(scrollregion=self.main_canvas.bbox("all")),
        )
        m_win = self.main_canvas.create_window((0, 0), window=self.main_inner, anchor="nw")
        self.main_canvas.bind(
            "<Configure>",
            lambda e: self.main_canvas.itemconfigure(m_win, width=e.width),
        )
        self.main_canvas.configure(yscrollcommand=main_sb.set)
        self.main_canvas.pack(side="left", fill="both", expand=True)
        main_sb.pack(side="right", fill="y")

        # Mousewheel scrolling on Linux X11
        self.main_canvas.bind_all(
            "<Button-4>",
            lambda _e: self.main_canvas.yview_scroll(-2, "units") if self.winfo_exists() else None,
        )
        self.main_canvas.bind_all(
            "<Button-5>",
            lambda _e: self.main_canvas.yview_scroll(2, "units") if self.winfo_exists() else None,
        )

        # Patient Banner Card
        p_banner = tk.Frame(
            self.main_inner,
            bg=PANEL_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=16,
            pady=12,
        )
        p_banner.pack(fill="x", pady=(0, 10))

        p_left = tk.Frame(p_banner, bg=PANEL_BG)
        p_left.pack(side="left")
        tk.Label(
            p_left,
            textvariable=self.patient_title_var,
            bg=PANEL_BG,
            fg=TEXT_PRIMARY,
            font=("Helvetica", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            p_left,
            textvariable=self.patient_vitals_var,
            bg=PANEL_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 9),
        ).pack(anchor="w", pady=(2, 0))

        _Btn(
            p_banner,
            text="Export Clinical PDF",
            command=self._export_pdf,
            bg=PURPLE_BTN,
            hover_bg=PURPLE_HOVER,
            padx=14,
            pady=8,
        ).pack(side="right")

        # 4 KPI Cards Row
        kpi_row = tk.Frame(self.main_inner, bg=BG_ROOT)
        kpi_row.pack(fill="x", pady=(0, 10))
        for i in range(4):
            kpi_row.columnconfigure(i, weight=1)

        self._make_kpi(kpi_row, 0, "TOTAL SESSIONS", self.kpi_sessions_var, CYAN_ACCENT)
        self._make_kpi(kpi_row, 1, "FORM ACCURACY", self.kpi_acc_var, EMERALD_TEXT)
        self._make_kpi(kpi_row, 2, "ACTIVE PROTOCOL", self.kpi_proto_var, "#A78BFA")
        self._make_kpi(kpi_row, 3, "POSTURE ALERTS", self.kpi_alerts_var, AMBER_TEXT)

        # Charts Row (2 Side-by-Side Trend Canvases)
        charts_row = tk.Frame(self.main_inner, bg=BG_ROOT)
        charts_row.pack(fill="x", pady=(0, 10))
        charts_row.columnconfigure(0, weight=1)
        charts_row.columnconfigure(1, weight=1)

        c1_box = tk.Frame(
            charts_row,
            bg=PANEL_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=12,
            pady=10,
        )
        c1_box.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        tk.Label(
            c1_box,
            text="POSTURE ACCURACY TREND (%)",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 9, "bold"),
        ).pack(anchor="w", pady=(0, 4))
        self.acc_chart = tk.Canvas(c1_box, bg=INNER_BG, height=130, highlightthickness=0)
        self.acc_chart.pack(fill="x")

        c2_box = tk.Frame(
            charts_row,
            bg=PANEL_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=12,
            pady=10,
        )
        c2_box.grid(row=0, column=1, sticky="ew", padx=(5, 0))
        tk.Label(
            c2_box,
            text="JOINT / SPINE ANGLE TREND (DEG)",
            bg=PANEL_BG,
            fg="#A78BFA",
            font=("Helvetica", 9, "bold"),
        ).pack(anchor="w", pady=(0, 4))
        self.angle_chart = tk.Canvas(c2_box, bg=INNER_BG, height=130, highlightthickness=0)
        self.angle_chart.pack(fill="x")

        # Doctor-Assigned Exercise Protocol Editor (Doctor -> Patient Assignment)
        proto_box = tk.Frame(
            self.main_inner,
            bg=PANEL_BG,
            highlightthickness=1,
            highlightbackground="#2563EB",
            padx=16,
            pady=12,
        )
        proto_box.pack(fill="x", pady=(0, 10))

        p_hdr = tk.Frame(proto_box, bg=PANEL_BG)
        p_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            p_hdr,
            text="ASSIGN EXERCISE PROTOCOL TO PATIENT",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 10, "bold"),
        ).pack(side="left")

        tk.Label(
            p_hdr,
            textvariable=self.save_feedback_var,
            bg=PANEL_BG,
            fg=EMERALD_TEXT,
            font=("Helvetica", 9, "bold"),
        ).pack(side="right")

        self.proto_list_frame = tk.Frame(proto_box, bg=PANEL_BG)
        self.proto_list_frame.pack(fill="x")

        p_actions = tk.Frame(proto_box, bg=PANEL_BG)
        p_actions.pack(fill="x", pady=(10, 0))
        _Btn(
            p_actions,
            text="Save & Assign Protocol to Patient",
            command=self._save_protocol_changes,
            bg=GREEN_BTN,
            hover_bg=GREEN_HOVER,
            font=("Helvetica", 10, "bold"),
            padx=16,
            pady=8,
        ).pack(side="left")

        # Doctor Clinical Notes & Recommendations Composer
        rec_box = tk.Frame(
            self.main_inner,
            bg=PANEL_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=16,
            pady=12,
        )
        rec_box.pack(fill="x", pady=(0, 10))

        tk.Label(
            rec_box,
            text="DOCTOR CLINICAL NOTES & RECOMMENDATIONS",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 10, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        note_top = tk.Frame(rec_box, bg=PANEL_BG)
        note_top.pack(fill="x", pady=(0, 6))
        tk.Label(
            note_top,
            text="Focus Exercise:",
            bg=PANEL_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 9, "bold"),
        ).pack(side="left", padx=(0, 8))

        focus_menu = tk.OptionMenu(
            note_top,
            self.note_focus_var,
            "General Rehabilitation",
            "Single-Leg Stance",
            "Bodyweight Squat",
            "Plank Hold",
            "Walking Posture",
        )
        focus_menu.configure(
            bg=INPUT_BG,
            fg=TEXT_PRIMARY,
            highlightthickness=0,
            bd=0,
            font=("Helvetica", 9),
        )
        focus_menu.pack(side="left")

        note_entry_row = tk.Frame(rec_box, bg=PANEL_BG)
        note_entry_row.pack(fill="x", pady=(0, 8))

        self.note_entry = tk.Entry(
            note_entry_row,
            bg=INPUT_BG,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            highlightthickness=1,
            highlightbackground="#28354D",
            font=("Helvetica", 10),
        )
        self.note_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

        _Btn(
            note_entry_row,
            text="Send Note to Patient",
            command=self._send_doctor_note,
            bg=BLUE_BTN,
            hover_bg=BLUE_HOVER,
            padx=14,
            pady=7,
        ).pack(side="right")

        self.notes_list_frame = tk.Frame(rec_box, bg=PANEL_BG)
        self.notes_list_frame.pack(fill="x")

        # Recent Patient Session History Table
        hist_box = tk.Frame(
            self.main_inner,
            bg=PANEL_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=16,
            pady=12,
        )
        hist_box.pack(fill="x", pady=(0, 12))

        tk.Label(
            hist_box,
            text="RECENT PATIENT SESSION HISTORY",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 10, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        self.trials_table_frame = tk.Frame(hist_box, bg=PANEL_BG)
        self.trials_table_frame.pack(fill="x")

    def _make_kpi(
        self,
        parent: tk.Widget,
        col: int,
        title: str,
        var: tk.StringVar,
        accent: str,
    ) -> None:
        card = tk.Frame(
            parent,
            bg=PANEL_BG,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=12,
            pady=10,
        )
        card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 5, 0 if col == 3 else 5))
        tk.Label(card, text=title, bg=PANEL_BG, fg=TEXT_SECONDARY, font=("Helvetica", 8, "bold")).pack(anchor="w")
        tk.Label(card, textvariable=var, bg=PANEL_BG, fg=accent, font=("Helvetica", 18, "bold")).pack(anchor="w", pady=(2, 0))

    # -----------------------------------------------------------------------
    # Patient Loading & Rendering
    # -----------------------------------------------------------------------
    def _reload_patients(self, initial: bool = False) -> None:
        stamp_untagged_csv_rows()
        self.patients = load_all_patients()
        if not self.patients:
            self.patients = [
                {
                    "username": "Talha",
                    "full_name": "Talha",
                    "gender": "--",
                    "dob": "--",
                    "height_cm": "--",
                    "weight_kg": "--",
                }
            ]

        prev_uname = (self.selected_patient or {}).get("username", "").lower()
        chosen = self.patients[0]
        if not initial and prev_uname:
            for p in self.patients:
                if p["username"].lower() == prev_uname:
                    chosen = p
                    break

        self.selected_patient = chosen
        self._render_patient_list()
        self._render_selected_patient()

    def _render_patient_list(self) -> None:
        for child in self.roster_inner.winfo_children():
            child.destroy()

        q = self.search_var.get().strip().lower()
        sel_uname = (self.selected_patient or {}).get("username", "").lower()

        for p in self.patients:
            uname = p.get("username", "")
            fname = p.get("full_name", uname)
            if q and q not in uname.lower() and q not in fname.lower():
                continue

            is_active = uname.lower() == sel_uname
            bg = "#172554" if is_active else INNER_BG
            border = CYAN_ACCENT if is_active else BORDER_SUBTLE

            item = tk.Frame(
                self.roster_inner,
                bg=bg,
                highlightthickness=1,
                highlightbackground=border,
                padx=10,
                pady=8,
                cursor="hand2",
            )
            item.pack(fill="x", pady=3)

            l1 = tk.Label(
                item,
                text=fname,
                bg=bg,
                fg=TEXT_PRIMARY,
                font=("Helvetica", 10, "bold"),
                cursor="hand2",
            )
            l1.pack(anchor="w")

            l2 = tk.Label(
                item,
                text=f"@{uname}  |  H: {p.get('height_cm', '--')} cm",
                bg=bg,
                fg=CYAN_ACCENT if is_active else TEXT_SECONDARY,
                font=("Helvetica", 8),
                cursor="hand2",
            )
            l2.pack(anchor="w")

            for w in (item, l1, l2):
                w.bind("<Button-1>", lambda _e, pat=p: self._select_patient(pat))

    def _select_patient(self, patient: Dict[str, Any]) -> None:
        self.selected_patient = patient
        self.save_feedback_var.set("")
        self._render_patient_list()
        self._render_selected_patient()

    def _render_selected_patient(self) -> None:
        if not self.selected_patient:
            return

        is_primary = bool(
            self.patients and self.selected_patient.get("username") == self.patients[0].get("username")
        )
        summary = build_patient_clinical_summary(self.selected_patient, is_primary=is_primary)
        self.current_summary = summary

        p = summary.get("patient", self.selected_patient)
        self.patient_title_var.set(f"{p.get('full_name', p.get('username'))}  (@{p.get('username')})")
        self.patient_vitals_var.set(
            f"Gender: {p.get('gender', '--')}  |  DOB: {p.get('dob', '--')}  |  "
            f"Height: {p.get('height_cm', '--')} cm  |  Weight: {p.get('weight_kg', '--')} kg"
        )

        self.kpi_sessions_var.set(str(summary.get("total_sessions", 0)))
        self.kpi_acc_var.set(f"{summary.get('accuracy_pct', 0)}%")
        self.kpi_proto_var.set(str(summary.get("active_protocol_count", 0)))
        self.kpi_alerts_var.set(str(summary.get("posture_alerts", 0)))

        self._draw_trend_chart(self.acc_chart, summary.get("acc_series", []), CYAN_ACCENT, max_val=100.0)
        self._draw_trend_chart(self.angle_chart, summary.get("angle_series", []), "#A78BFA", max_val=180.0)

        # Render Editable Protocol Rows
        for child in self.proto_list_frame.winfo_children():
            child.destroy()
        self._proto_rows_ui.clear()

        protocol = summary.get("protocol") or DEFAULT_PROTOCOL
        for item in protocol:
            ex_title = str(item.get("name") or item.get("exercise") or "Single-Leg Stance")
            rule_txt = str(item.get("rule") or item.get("rules") or "Maintain proper posture alignment")
            target_txt = str(item.get("target") or "20s hold")
            sets_val = str(item.get("sets", 3))
            enabled_val = bool(item.get("enabled", True))

            row = tk.Frame(self.proto_list_frame, bg=INNER_BG, padx=10, pady=7)
            row.pack(fill="x", pady=3)

            en_var = tk.BooleanVar(value=enabled_val)
            sets_var = tk.StringVar(value=sets_val)
            target_var = tk.StringVar(value=target_txt)
            rule_var = tk.StringVar(value=rule_txt)

            chk = tk.Checkbutton(
                row,
                text=ex_title,
                variable=en_var,
                bg=INNER_BG,
                fg=TEXT_PRIMARY,
                selectcolor=INPUT_BG,
                activebackground=INNER_BG,
                activeforeground=TEXT_PRIMARY,
                font=("Helvetica", 9, "bold"),
                width=20,
                anchor="w",
            )
            chk.pack(side="left")

            tk.Label(row, text="Sets:", bg=INNER_BG, fg=TEXT_SECONDARY, font=("Helvetica", 8)).pack(side="left", padx=(6, 2))
            e_sets = tk.Entry(row, textvariable=sets_var, width=4, bg=INPUT_BG, fg=TEXT_PRIMARY, relief="flat", justify="center")
            e_sets.pack(side="left", ipady=3)

            tk.Label(row, text="Target:", bg=INNER_BG, fg=TEXT_SECONDARY, font=("Helvetica", 8)).pack(side="left", padx=(8, 2))
            e_tgt = tk.Entry(row, textvariable=target_var, width=12, bg=INPUT_BG, fg=CYAN_ACCENT, relief="flat")
            e_tgt.pack(side="left", ipady=3)

            tk.Label(row, text="Rule:", bg=INNER_BG, fg=TEXT_SECONDARY, font=("Helvetica", 8)).pack(side="left", padx=(8, 2))
            e_rule = tk.Entry(row, textvariable=rule_var, bg=INPUT_BG, fg=TEXT_PRIMARY, relief="flat")
            e_rule.pack(side="left", fill="x", expand=True, ipady=3)

            self._proto_rows_ui.append(
                {
                    "name": ex_title,
                    "exercise": ex_title,
                    "en_var": en_var,
                    "sets_var": sets_var,
                    "target_var": target_var,
                    "rule_var": rule_var,
                }
            )

        # Render Doctor Notes
        for child in self.notes_list_frame.winfo_children():
            child.destroy()

        recs = summary.get("recommendations", [])
        if not recs:
            tk.Label(
                self.notes_list_frame,
                text="No clinical notes sent to this patient yet.",
                bg=PANEL_BG,
                fg=TEXT_MUTED,
                font=("Helvetica", 8),
            ).pack(anchor="w")
        else:
            for r in recs[:5]:
                nf = tk.Frame(self.notes_list_frame, bg=INNER_BG, padx=10, pady=6)
                nf.pack(fill="x", pady=2)
                tk.Label(
                    nf,
                    text=f"[{r.get('timestamp', '')}] {r.get('doctor', 'Clinician')} ({r.get('focus', '')}): {r.get('note', '')}",
                    bg=INNER_BG,
                    fg=TEXT_PRIMARY,
                    font=("Helvetica", 8),
                    wraplength=760,
                    justify="left",
                ).pack(anchor="w")

        # Render Session History Table
        for child in self.trials_table_frame.winfo_children():
            child.destroy()

        trials = summary.get("trials", [])
        if not trials:
            tk.Label(
                self.trials_table_frame,
                text="No exercise trials recorded for this patient yet.",
                bg=PANEL_BG,
                fg=TEXT_SECONDARY,
                font=("Helvetica", 9),
            ).pack(anchor="w")
        else:
            for t in trials[:25]:
                tr = tk.Frame(self.trials_table_frame, bg=INNER_BG, padx=10, pady=6)
                tr.pack(fill="x", pady=2)
                st_col = EMERALD_TEXT if t.get("status") == "PASS" else ROSE_TEXT
                tk.Label(
                    tr,
                    text=f"{t.get('raw_dt', '')}  |  {t.get('exercise', '')}  |  {t.get('reps_hold', '')}  |  Angle: {t.get('peak_angle', '')}  |  Side: {t.get('side', '')}",
                    bg=INNER_BG,
                    fg=TEXT_PRIMARY,
                    font=("Helvetica", 8),
                ).pack(side="left")
                tk.Label(
                    tr,
                    text=str(t.get("status", "PASS")),
                    bg=INNER_BG,
                    fg=st_col,
                    font=("Helvetica", 8, "bold"),
                ).pack(side="right")

    def _draw_trend_chart(
        self,
        canvas: tk.Canvas,
        values: List[float],
        line_color: str,
        max_val: float = 100.0,
    ) -> None:
        canvas.update_idletasks()
        w = max(240, int(canvas.winfo_width() or 320))
        h = max(110, int(canvas.winfo_height() or 130))
        canvas.delete("all")

        for frac in (0.25, 0.5, 0.75):
            y = int(h * frac)
            canvas.create_line(12, y, w - 12, y, fill="#1E293B", dash=(3, 3))

        if not values:
            canvas.create_text(
                w // 2,
                h // 2,
                text="Awaiting session data",
                fill=TEXT_MUTED,
                font=("Helvetica", 9),
            )
            return

        pts: List[float] = []
        n = len(values)
        top_max = max(max_val, max(values) * 1.1, 1.0)
        for idx, val in enumerate(values):
            x = 20 + (idx * (w - 40) / max(1, n - 1)) if n > 1 else w // 2
            ratio = max(0.0, min(1.0, float(val) / top_max))
            y = (h - 18) - ratio * (h - 34)
            pts.extend([x, y])

        if len(pts) >= 4:
            canvas.create_line(*pts, fill=line_color, width=2.2, smooth=True)
        for i in range(0, len(pts), 2):
            cx, cy = pts[i], pts[i + 1]
            canvas.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=line_color, outline="#FFFFFF")

    # -----------------------------------------------------------------------
    # Save Protocol, Notes & Export PDF
    # -----------------------------------------------------------------------
    def _save_protocol_changes(self) -> None:
        if not self.selected_patient:
            return
        uname = str(self.selected_patient.get("username") or "").strip()
        updated_proto: List[Dict[str, Any]] = []
        for row_ui in self._proto_rows_ui:
            try:
                sets_n = max(1, int(float(row_ui["sets_var"].get().strip() or "3")))
            except Exception:
                sets_n = 3
            rule_txt = row_ui["rule_var"].get().strip() or "Maintain proper posture alignment"
            ex_name = row_ui["name"]
            updated_proto.append(
                {
                    "name": ex_name,
                    "exercise": ex_name,
                    "enabled": bool(row_ui["en_var"].get()),
                    "sets": sets_n,
                    "target": row_ui["target_var"].get().strip() or "20s hold",
                    "rule": rule_txt,
                    "rules": rule_txt,
                }
            )

        save_patient_protocol(uname, updated_proto, assigned_by=self.doctor_name)
        self.save_feedback_var.set(f"Assigned to @{uname} at {datetime.now().strftime('%H:%M:%S')}")
        self._render_selected_patient()

    def _send_doctor_note(self) -> None:
        if not self.selected_patient:
            return
        txt = self.note_entry.get().strip()
        if not txt:
            return
        uname = str(self.selected_patient.get("username") or "").strip()
        save_doctor_recommendation(
            uname,
            txt,
            doctor_name=self.doctor_name,
            focus_exercise=self.note_focus_var.get(),
        )
        self.note_entry.delete(0, tk.END)
        self._render_selected_patient()

    def _export_pdf(self) -> None:
        if not self.selected_patient or not self.current_summary:
            return
        uname = str(self.selected_patient.get("username") or "patient")
        default_name = f"WETRAT_Clinical_{uname}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        out_path = filedialog.asksaveasfilename(
            title="Export Clinical Report PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("PDF Document", "*.pdf")],
        )
        if not out_path:
            return
        ok, msg = export_patient_clinical_pdf(out_path, self.doctor_data, self.current_summary)
        if ok:
            messagebox.showinfo("Clinical PDF Exported", msg)
        else:
            messagebox.showerror("PDF Export Error", msg)
