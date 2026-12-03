# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - ROLE SELECTION SCREEN
=============================================
- Routes 'Continue as Patient ->' to PatientAuthScreen.
- Routes 'Open Clinician View ->' to DoctorAuthScreen (Log In / Sign Up)
  and then into DoctorDashboardScreen.
"""
from __future__ import annotations

import tkinter as tk


class RoleSelectionScreen(tk.Frame):
    """Initial portal selector for Patient and Clinician / Doctor workflows."""

    def __init__(self, parent, controller=None):
        super().__init__(parent, bg="#0B1120")
        self.controller = controller
        self._build_ui()

    def _build_ui(self):
        center = tk.Frame(self, bg="#0B1120")
        center.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(
            center,
            text="WETRAT POSTURE COACH",
            font=("Segoe UI", 24, "bold"),
            fg="#38BDF8",
            bg="#0B1120",
        ).pack(pady=(0, 6))

        tk.Label(
            center,
            text="AI-Assisted Rehabilitation & Real-Time Ghost Posture System",
            font=("Segoe UI", 11),
            fg="#94A3B8",
            bg="#0B1120",
        ).pack(pady=(0, 34))

        cards_row = tk.Frame(center, bg="#0B1120")
        cards_row.pack()

        # Left Card: Patient Portal
        patient_card = tk.Frame(
            cards_row,
            bg="#1E293B",
            highlightbackground="#0284C7",
            highlightthickness=1,
            width=330,
            height=215,
            padx=24,
            pady=24,
        )
        patient_card.pack(side="left", padx=14)
        patient_card.pack_propagate(False)

        tk.Label(
            patient_card,
            text="PATIENT PORTAL",
            font=("Segoe UI", 13, "bold"),
            fg="#F8FAFC",
            bg="#1E293B",
        ).pack(pady=(6, 10))

        tk.Label(
            patient_card,
            text="Start live Single-Leg Stance, Squat, Plank, or Walking training with Ghost guidance and progress tracking.",
            font=("Segoe UI", 9),
            fg="#CBD5E1",
            bg="#1E293B",
            wraplength=275,
            justify="center",
        ).pack(pady=(0, 20))

        tk.Button(
            patient_card,
            text="Continue as Patient  →",
            font=("Segoe UI", 10, "bold"),
            bg="#0284C7",
            fg="#FFFFFF",
            activebackground="#0369A1",
            activeforeground="#FFFFFF",
            bd=0,
            padx=20,
            pady=10,
            cursor="hand2",
            command=self._select_patient,
        ).pack(side="bottom")

        # Right Card: Clinician / Doctor Portal
        doctor_card = tk.Frame(
            cards_row,
            bg="#1E293B",
            highlightbackground="#7C3AED",
            highlightthickness=1,
            width=330,
            height=215,
            padx=24,
            pady=24,
        )
        doctor_card.pack(side="left", padx=14)
        doctor_card.pack_propagate(False)

        tk.Label(
            doctor_card,
            text="CLINICIAN / DOCTOR",
            font=("Segoe UI", 13, "bold"),
            fg="#F8FAFC",
            bg="#1E293B",
        ).pack(pady=(6, 10))

        tk.Label(
            doctor_card,
            text="Review patient trial history, joint angles, prescribed protocols, and export clinical PDF reports.",
            font=("Segoe UI", 9),
            fg="#CBD5E1",
            bg="#1E293B",
            wraplength=275,
            justify="center",
        ).pack(pady=(0, 20))

        tk.Button(
            doctor_card,
            text="Open Clinician View  →",
            font=("Segoe UI", 10, "bold"),
            bg="#7C3AED",
            fg="#FFFFFF",
            activebackground="#6D28D9",
            activeforeground="#FFFFFF",
            bd=0,
            padx=20,
            pady=10,
            cursor="hand2",
            command=self._select_doctor,
        ).pack(side="bottom")

    def _select_patient(self):
        if self.controller is not None and hasattr(self.controller, "show_auth_screen"):
            self.controller.show_auth_screen()

    def _select_doctor(self):
        if self.controller is not None and hasattr(self.controller, "show_doctor_auth"):
            self.controller.show_doctor_auth()
