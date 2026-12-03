import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from core.report_exporter import export_history_report, load_unified_trials


class HistoryScreen(tk.Frame):
    """Full-screen History view supporting Single-Leg Stance, Squat, Plank & Walking records."""

    def __init__(self, parent, controller, user_data: dict):
        super().__init__(parent, bg="#0F172A")
        self.controller = controller
        self.user_data = user_data
        self.filter_var = tk.StringVar(value="ALL")
        self._build_ui()
        self._load_rows()

    def _build_ui(self):
        top_bar = tk.Frame(self, bg="#1E293B", padx=20, pady=14)
        top_bar.pack(fill="x")

        tk.Button(
            top_bar,
            text="← Back to Dashboard",
            font=("Ubuntu", 10, "bold"),
            bg="#334155",
            fg="#F8FAFC",
            relief="flat",
            cursor="hand2",
            padx=12,
            pady=6,
            command=lambda: self.controller.show_dashboard(self.user_data),
        ).pack(side="left")

        patient_name = self.user_data.get("profile", {}).get("full_name") or self.user_data.get("username", "Patient")
        tk.Label(
            top_bar,
            text=f"EXERCISE HISTORY — {patient_name}",
            font=("Ubuntu", 14, "bold"),
            fg="#38BDF8",
            bg="#1E293B",
        ).pack(side="left", padx=20)

        right_controls = tk.Frame(top_bar, bg="#1E293B")
        right_controls.pack(side="right")

        combo = ttk.Combobox(
            right_controls,
            textvariable=self.filter_var,
            values=["ALL", "Single-Leg Stance", "Squat", "Plank Hold", "Walking Posture"],
            state="readonly",
            font=("Ubuntu", 10, "bold"),
            width=18,
        )
        combo.pack(side="left", padx=6)
        combo.bind("<<ComboboxSelected>>", lambda _e: self._load_rows())

        tk.Button(
            right_controls,
            text="📤 Export PDF / CSV",
            font=("Ubuntu", 10, "bold"),
            bg="#7C3AED",
            fg="white",
            relief="flat",
            cursor="hand2",
            padx=12,
            pady=6,
            command=self._export,
        ).pack(side="left", padx=4)

        table_wrap = tk.Frame(self, bg="#0F172A", padx=24, pady=20)
        table_wrap.pack(fill="both", expand=True)

        cols = (
            "Exercise",
            "Date and time",
            "Trial / Rep #",
            "Side / Direction",
            "Total duration (s)",
            "Correct / Hold (s)",
            "Key Angle (deg)",
            "Status",
        )
        self.tree = ttk.Treeview(table_wrap, columns=cols, show="headings")
        for col in cols:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=135, anchor="center")

        scrollbar = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _load_rows(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        rows = load_unified_trials(self.filter_var.get())
        cols = (
            "Exercise",
            "Date and time",
            "Trial / Rep #",
            "Side / Direction",
            "Total duration (s)",
            "Correct / Hold (s)",
            "Key Angle (deg)",
            "Status",
        )
        for row in reversed(rows):
            self.tree.insert("", "end", values=[row.get(c, "") for c in cols])

    def _export(self):
        flt = self.filter_var.get()
        save_path = filedialog.asksaveasfilename(
            title="Export Report",
            defaultextension=".pdf",
            initialfile=f"WETRAT_{flt.replace(' ', '_')}_report",
            filetypes=[("PDF Report", "*.pdf"), ("CSV Report", "*.csv")],
        )
        if not save_path:
            return
        ok, msg = export_history_report(self.user_data, save_path, exercise_filter=flt)
        if ok:
            messagebox.showinfo("Exported", msg)
        else:
            messagebox.showerror("Export Error", msg)
