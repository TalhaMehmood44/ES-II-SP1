# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - DOCTOR PORTAL SIGN IN & SIGN UP SCREEN
=============================================================
- Clean dark-slate clinical authentication screen for doctors & physiotherapists.
- Supports both existing `doctors_db.json` accounts (Sign In) and new clinician
  registration (Sign Up) with clear labels and password visibility toggle.
"""
from __future__ import annotations

import tkinter as tk
from typing import Any, Callable, Optional

from gui.doctor_storage import authenticate_doctor, register_doctor

BG_ROOT = "#080C14"
PANEL_BG = "#0F172A"
INPUT_BG = "#162033"
BORDER_COL = "#1E293B"
CYAN_ACCENT = "#22D3EE"
PURPLE_BTN = "#7C3AED"
PURPLE_HOVER = "#6D28D9"
GREEN_BTN = "#16A34A"
GREEN_HOVER = "#15803D"
ROSE_TEXT = "#F43F5E"
EMERALD_TEXT = "#10B981"
TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"


class _ActionButton(tk.Label):
    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        bg: str = PURPLE_BTN,
        hover_bg: str = PURPLE_HOVER,
        fg: str = "#FFFFFF",
        font: tuple = ("Helvetica", 10, "bold"),
        padx: int = 16,
        pady: int = 9,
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


class DoctorAuthScreen(tk.Frame):
    """Clinician Sign In / Sign Up screen for WETRAT Posture Coach."""

    def __init__(self, parent: tk.Widget, controller: Any) -> None:
        super().__init__(parent, bg=BG_ROOT)
        self.controller = controller
        self.mode: str = "LOGIN"  # "LOGIN" or "SIGNUP"
        self.show_pw_var = tk.BooleanVar(value=False)

        self.login_user_var = tk.StringVar()
        self.login_pass_var = tk.StringVar()

        self.reg_name_var = tk.StringVar()
        self.reg_user_var = tk.StringVar()
        self.reg_license_var = tk.StringVar()
        self.reg_spec_var = tk.StringVar(value="Physiotherapy & Rehabilitation")
        self.reg_clinic_var = tk.StringVar(value="WETRAT Clinical Center")
        self.reg_pass_var = tk.StringVar()
        self.reg_confirm_var = tk.StringVar()

        self.status_var = tk.StringVar(value="")
        self._pw_entries: list[tk.Entry] = []

        self._build_ui()
        self._switch_mode("LOGIN")

    def _build_ui(self) -> None:
        top_bar = tk.Frame(self, bg=PANEL_BG, height=62, highlightthickness=1, highlightbackground=BORDER_COL)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        tk.Label(
            top_bar,
            text="WETRAT CLINICAL PORTAL  |  DOCTOR ACCESS",
            bg=PANEL_BG,
            fg=CYAN_ACCENT,
            font=("Helvetica", 12, "bold"),
        ).pack(side="left", padx=20)

        _ActionButton(
            top_bar,
            text="<  Back to Role Selection",
            command=self.controller.show_role_screen,
            bg="#1E293B",
            hover_bg="#334155",
            font=("Helvetica", 9, "bold"),
            padx=12,
            pady=6,
        ).pack(side="right", padx=20)

        center_wrap = tk.Frame(self, bg=BG_ROOT)
        center_wrap.pack(fill="both", expand=True)

        card = tk.Frame(
            center_wrap,
            bg=PANEL_BG,
            highlightthickness=1.5,
            highlightbackground="#2563EB",
            padx=28,
            pady=22,
            width=480,
        )
        card.place(relx=0.5, rely=0.5, anchor="center")

        # Mode Tabs: DOCTOR SIGN IN | DOCTOR SIGN UP
        tab_row = tk.Frame(card, bg=PANEL_BG)
        tab_row.pack(fill="x", pady=(0, 14))
        tab_row.columnconfigure(0, weight=1)
        tab_row.columnconfigure(1, weight=1)

        self.tab_login = tk.Label(
            tab_row,
            text="DOCTOR SIGN IN",
            bg=CYAN_ACCENT,
            fg="#090D16",
            font=("Helvetica", 10, "bold"),
            pady=8,
            cursor="hand2",
        )
        self.tab_login.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.tab_login.bind("<Button-1>", lambda _e: self._switch_mode("LOGIN"))

        self.tab_signup = tk.Label(
            tab_row,
            text="DOCTOR SIGN UP",
            bg="#1E293B",
            fg=TEXT_SECONDARY,
            font=("Helvetica", 10, "bold"),
            pady=8,
            cursor="hand2",
        )
        self.tab_signup.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self.tab_signup.bind("<Button-1>", lambda _e: self._switch_mode("SIGNUP"))

        self.form_holder = tk.Frame(card, bg=PANEL_BG)
        self.form_holder.pack(fill="both", expand=True)

        self.status_lbl = tk.Label(
            card,
            textvariable=self.status_var,
            bg=PANEL_BG,
            fg=ROSE_TEXT,
            font=("Helvetica", 9, "bold"),
            wraplength=420,
            justify="center",
        )
        self.status_lbl.pack(fill="x", pady=(10, 0))

    def _make_field(
        self,
        parent: tk.Widget,
        label: str,
        var: tk.StringVar,
        is_password: bool = False,
        on_enter: Optional[Callable[[], None]] = None,
    ) -> tk.Entry:
        tk.Label(
            parent,
            text=label,
            bg=PANEL_BG,
            fg=TEXT_SECONDARY,
            font=("Helvetica", 8, "bold"),
        ).pack(anchor="w", pady=(6, 2))

        entry = tk.Entry(
            parent,
            textvariable=var,
            bg=INPUT_BG,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            highlightthickness=1,
            highlightbackground="#28354D",
            font=("Helvetica", 10),
            width=42,
            show="*" if (is_password and not self.show_pw_var.get()) else "",
        )
        entry.pack(fill="x", ipady=6)
        if is_password:
            self._pw_entries.append(entry)
        if callable(on_enter):
            entry.bind("<Return>", lambda _e: on_enter())
        return entry

    def _toggle_passwords(self) -> None:
        ch = "" if self.show_pw_var.get() else "*"
        for ent in self._pw_entries:
            try:
                ent.configure(show=ch)
            except Exception:
                pass

    def _switch_mode(self, mode: str) -> None:
        self.mode = mode
        self.status_var.set("")
        self._pw_entries.clear()

        for child in self.form_holder.winfo_children():
            child.destroy()

        if mode == "LOGIN":
            self.tab_login.configure(bg=CYAN_ACCENT, fg="#090D16")
            self.tab_signup.configure(bg="#1E293B", fg=TEXT_SECONDARY)

            tk.Label(
                self.form_holder,
                text="Sign in with your clinician username and password",
                bg=PANEL_BG,
                fg=TEXT_PRIMARY,
                font=("Helvetica", 10, "bold"),
            ).pack(anchor="w", pady=(2, 6))

            u_ent = self._make_field(
                self.form_holder,
                "DOCTOR USERNAME",
                self.login_user_var,
                on_enter=self._handle_login,
            )
            self._make_field(
                self.form_holder,
                "PASSWORD",
                self.login_pass_var,
                is_password=True,
                on_enter=self._handle_login,
            )

            chk = tk.Checkbutton(
                self.form_holder,
                text="Show password",
                variable=self.show_pw_var,
                command=self._toggle_passwords,
                bg=PANEL_BG,
                fg=TEXT_SECONDARY,
                selectcolor=INPUT_BG,
                activebackground=PANEL_BG,
                activeforeground=TEXT_PRIMARY,
                font=("Helvetica", 9),
            )
            chk.pack(anchor="w", pady=(8, 12))

            btn = _ActionButton(
                self.form_holder,
                text="SIGN IN TO DOCTOR PORTAL",
                command=self._handle_login,
                bg=GREEN_BTN,
                hover_bg=GREEN_HOVER,
                font=("Helvetica", 10, "bold"),
            )
            btn.pack(fill="x")
            u_ent.focus_set()

        else:
            self.tab_login.configure(bg="#1E293B", fg=TEXT_SECONDARY)
            self.tab_signup.configure(bg=CYAN_ACCENT, fg="#090D16")

            tk.Label(
                self.form_holder,
                text="Create a new clinician account",
                bg=PANEL_BG,
                fg=TEXT_PRIMARY,
                font=("Helvetica", 10, "bold"),
            ).pack(anchor="w", pady=(2, 4))

            n_ent = self._make_field(
                self.form_holder,
                "FULL NAME (E.G. DR. AYESHA KHAN)",
                self.reg_name_var,
            )
            self._make_field(
                self.form_holder,
                "DOCTOR USERNAME",
                self.reg_user_var,
            )
            self._make_field(
                self.form_holder,
                "MEDICAL LICENSE / ID",
                self.reg_license_var,
            )
            self._make_field(
                self.form_holder,
                "CLINICAL SPECIALIZATION",
                self.reg_spec_var,
            )
            self._make_field(
                self.form_holder,
                "PASSWORD",
                self.reg_pass_var,
                is_password=True,
            )
            self._make_field(
                self.form_holder,
                "CONFIRM PASSWORD",
                self.reg_confirm_var,
                is_password=True,
                on_enter=self._handle_signup,
            )

            chk = tk.Checkbutton(
                self.form_holder,
                text="Show passwords",
                variable=self.show_pw_var,
                command=self._toggle_passwords,
                bg=PANEL_BG,
                fg=TEXT_SECONDARY,
                selectcolor=INPUT_BG,
                activebackground=PANEL_BG,
                activeforeground=TEXT_PRIMARY,
                font=("Helvetica", 9),
            )
            chk.pack(anchor="w", pady=(6, 10))

            btn = _ActionButton(
                self.form_holder,
                text="CREATE DOCTOR ACCOUNT",
                command=self._handle_signup,
                bg=PURPLE_BTN,
                hover_bg=PURPLE_HOVER,
                font=("Helvetica", 10, "bold"),
            )
            btn.pack(fill="x")
            n_ent.focus_set()

    def _open_portal(self, doc: dict) -> None:
        if hasattr(self.controller, "show_doctor_dashboard"):
            self.controller.show_doctor_dashboard(doc)
        elif hasattr(self.controller, "show_doctor_portal"):
            self.controller.show_doctor_portal(doc)

    def _handle_login(self) -> None:
        ok, msg, doc = authenticate_doctor(
            self.login_user_var.get(),
            self.login_pass_var.get(),
        )
        if not ok or doc is None:
            self.status_lbl.configure(fg=ROSE_TEXT)
            self.status_var.set(msg)
            return
        self.status_lbl.configure(fg=EMERALD_TEXT)
        self.status_var.set(msg)
        self._open_portal(doc)

    def _handle_signup(self) -> None:
        pwd = self.reg_pass_var.get().strip()
        confirm = self.reg_confirm_var.get().strip()
        if pwd != confirm:
            self.status_lbl.configure(fg=ROSE_TEXT)
            self.status_var.set("Passwords do not match.")
            return

        ok, msg, doc = register_doctor(
            username=self.reg_user_var.get(),
            password=pwd,
            full_name=self.reg_name_var.get(),
            license_id=self.reg_license_var.get(),
            specialty=self.reg_spec_var.get(),
            clinic=self.reg_clinic_var.get(),
        )
        if not ok or doc is None:
            self.status_lbl.configure(fg=ROSE_TEXT)
            self.status_var.set(msg)
            return

        self.status_lbl.configure(fg=EMERALD_TEXT)
        self.status_var.set(msg)
        self._open_portal(doc)
