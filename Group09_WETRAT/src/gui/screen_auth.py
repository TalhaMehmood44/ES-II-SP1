"""Patient sign-in and registration screen."""
import tkinter as tk
from tkinter import messagebox, ttk
from gui.storage import authenticate_patient, register_patient


class PatientAuthScreen(tk.Frame):
    """Patient Sign-In and New Patient Registration screen."""

    def __init__(self, parent, controller):
        super().__init__(parent, bg="#0F172A")
        self.controller = controller
        self._build_ui()

    def _build_ui(self):
        top = tk.Frame(self, bg="#0F172A", padx=20, pady=15)
        top.pack(fill="x")

        tk.Button(
            top,
            text="← Back",
            font=("Ubuntu", 10, "bold"),
            bg="#334155",
            fg="#F8FAFC",
            relief="flat",
            cursor="hand2",
            padx=12,
            pady=6,
            command=self.controller.show_role_screen,
        ).pack(side="left")

        wrapper = tk.Frame(self, bg="#0F172A")
        wrapper.place(relx=0.5, rely=0.52, anchor="center")

        # Left Card: Existing Patient Login
        login_card = tk.Frame(wrapper, bg="#1E293B", padx=28, pady=24)
        login_card.pack(side="left", fill="y", padx=16)

        tk.Label(login_card, text="PATIENT SIGN IN", font=("Ubuntu", 15, "bold"), fg="#38BDF8", bg="#1E293B").pack(anchor="w", pady=(0, 16))

        tk.Label(login_card, text="Username", font=("Ubuntu", 10), fg="#CBD5E1", bg="#1E293B").pack(anchor="w")
        self.ent_login_user = tk.Entry(login_card, font=("Ubuntu", 11), width=26)
        self.ent_login_user.pack(pady=(4, 12), ipady=4)

        tk.Label(login_card, text="Password", font=("Ubuntu", 10), fg="#CBD5E1", bg="#1E293B").pack(anchor="w")
        self.ent_login_pass = tk.Entry(login_card, font=("Ubuntu", 11), width=26, show="*")
        self.ent_login_pass.pack(pady=(4, 20), ipady=4)

        tk.Button(
            login_card,
            text="Sign In",
            font=("Ubuntu", 11, "bold"),
            bg="#0284C7",
            fg="white",
            relief="flat",
            cursor="hand2",
            pady=9,
            command=self._handle_login,
        ).pack(fill="x")

        # Right Card: New Patient Registration
        reg_card = tk.Frame(wrapper, bg="#1E293B", padx=28, pady=24)
        reg_card.pack(side="left", fill="y", padx=16)

        tk.Label(reg_card, text="NEW PATIENT REGISTRATION", font=("Ubuntu", 15, "bold"), fg="#2DD4BF", bg="#1E293B").pack(anchor="w", pady=(0, 12))

        self.reg_vars = {}
        fields = [
            ("Full Name", "full_name"),
            ("Username", "username"),
            ("Password", "password"),
            ("Date of Birth (YYYY-MM-DD)", "dob"),
            ("Height (cm)", "height_cm"),
            ("Weight (kg)", "weight_kg"),
        ]
        for label_txt, key in fields:
            row = tk.Frame(reg_card, bg="#1E293B")
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label_txt, font=("Ubuntu", 9), fg="#CBD5E1", bg="#1E293B", width=24, anchor="w").pack(side="left")
            ent = tk.Entry(row, font=("Ubuntu", 10), width=20, show="*" if key == "password" else "")
            ent.pack(side="right", ipady=2)
            self.reg_vars[key] = ent

        g_row = tk.Frame(reg_card, bg="#1E293B")
        g_row.pack(fill="x", pady=4)
        tk.Label(g_row, text="Gender", font=("Ubuntu", 9), fg="#CBD5E1", bg="#1E293B", width=24, anchor="w").pack(side="left")
        self.gender_var = tk.StringVar(value="Male")
        ttk.Combobox(g_row, textvariable=self.gender_var, values=["Male", "Female", "Other"], state="readonly", width=18).pack(side="right")

        tk.Button(
            reg_card,
            text="Create Account & Enter",
            font=("Ubuntu", 11, "bold"),
            bg="#16A34A",
            fg="white",
            relief="flat",
            cursor="hand2",
            pady=9,
            command=self._handle_register,
        ).pack(fill="x", pady=(14, 0))

    def _handle_login(self):
        ok, msg, user_data = authenticate_patient(self.ent_login_user.get(), self.ent_login_pass.get())
        if ok and user_data:
            self.controller.show_dashboard(user_data)
        else:
            messagebox.showerror("Sign In Failed", msg)

    def _handle_register(self):
        ok, msg, user_data = register_patient(
            username=self.reg_vars["username"].get(),
            password=self.reg_vars["password"].get(),
            full_name=self.reg_vars["full_name"].get(),
            gender=self.gender_var.get(),
            dob=self.reg_vars["dob"].get(),
            height_cm=self.reg_vars["height_cm"].get(),
            weight_kg=self.reg_vars["weight_kg"].get(),
        )
        if ok and user_data:
            self.controller.show_dashboard(user_data)
        else:
            messagebox.showerror("Registration Error", msg)
