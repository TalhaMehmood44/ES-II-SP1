import csv
import os
from datetime import datetime
from typing import Dict, List, Tuple
from fpdf import FPDF

SLS_CSV_PATH = "single_leg_stance_trials.csv"
SQUAT_CSV_PATH = "squat_trials.csv"
PLANK_CSV_PATH = "plank_trials.csv"
WALKING_CSV_PATH = "walking_trials.csv"


def load_unified_trials(exercise_filter: str = "ALL") -> List[Dict[str, str]]:
    """Loads and normalizes records from Single-Leg Stance, Squat, Plank, and Walking CSV logs."""
    records: List[Dict[str, str]] = []

    if exercise_filter in ("ALL", "Single-Leg Stance") and os.path.isfile(SLS_CSV_PATH):
        with open(SLS_CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
            for raw in csv.DictReader(f):
                r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
                records.append({
                    "Exercise": "Single-Leg Stance",
                    "Date and time": r.get("date and time", "-"),
                    "Trial / Rep #": r.get("trial number", "-"),
                    "Side / Direction": r.get("lifted leg", "UNCERTAIN"),
                    "Total duration (s)": r.get("total airborne duration (s)", "0.00"),
                    "Correct / Hold (s)": r.get("correct-posture duration (s)", "0.00"),
                    "Key Angle (deg)": r.get("average lifted-leg knee flexion", "--"),
                    "Status": r.get("status", "COMPLETED"),
                })

    if exercise_filter in ("ALL", "Squat") and os.path.isfile(SQUAT_CSV_PATH):
        with open(SQUAT_CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
            for raw in csv.DictReader(f):
                r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
                records.append({
                    "Exercise": "Squat",
                    "Date and time": r.get("date and time", "-"),
                    "Trial / Rep #": r.get("rep number", "-"),
                    "Side / Direction": f"Facing {r.get('facing direction', 'RIGHT')}",
                    "Total duration (s)": r.get("total rep duration (s)", "0.00"),
                    "Correct / Hold (s)": r.get("bottom hold duration (s)", "0.00"),
                    "Key Angle (deg)": r.get("max knee flexion (deg)", "--"),
                    "Status": r.get("status", "COMPLETED"),
                })

    if exercise_filter in ("ALL", "Plank Hold") and os.path.isfile(PLANK_CSV_PATH):
        with open(PLANK_CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
            for raw in csv.DictReader(f):
                r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
                records.append({
                    "Exercise": "Plank Hold",
                    "Date and time": r.get("date and time", "-"),
                    "Trial / Rep #": f"Set {r.get('set number', '-')}",
                    "Side / Direction": f"{r.get('plank mode', 'Toes')} ({r.get('facing direction', 'LEFT')})",
                    "Total duration (s)": r.get("total hold duration (s)", "0.00"),
                    "Correct / Hold (s)": r.get("correct-posture duration (s)", "0.00"),
                    "Key Angle (deg)": r.get("average body alignment (deg)", "--"),
                    "Status": r.get("status", "COMPLETED"),
                })

    if exercise_filter in ("ALL", "Walking Posture") and os.path.isfile(WALKING_CSV_PATH):
        with open(WALKING_CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
            for raw in csv.DictReader(f):
                r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
                steps = r.get("step count", "0")
                wdir = r.get("walking direction", "RIGHT")
                records.append({
                    "Exercise": "Walking Posture",
                    "Date and time": r.get("date and time", "-"),
                    "Trial / Rep #": f"Pass {r.get('pass number', '-')}",
                    "Side / Direction": f"Walk {wdir} ({steps} steps)",
                    "Total duration (s)": r.get("walking duration (s)", "0.00"),
                    "Correct / Hold (s)": r.get("upright posture duration (s)", "0.00"),
                    "Key Angle (deg)": r.get("average back angle (deg)", "--"),
                    "Status": r.get("status", "IDEAL_UPRIGHT"),
                })

    records.sort(key=lambda x: x["Date and time"])
    return records


def generate_pdf_report(save_path: str, user_data: dict, exercise_filter: str = "ALL") -> None:
    patient_name = user_data.get("profile", {}).get("full_name") or user_data.get("username") or "Patient"
    records = list(reversed(load_unified_trials(exercise_filter)))

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_fill_color(15, 23, 42)
    pdf.rect(10, 10, 277, 24, "F")
    pdf.set_xy(15, 14)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(56, 189, 248)
    pdf.cell(0, 8, "WETRAT POSTURE COACH - CLINICAL EXERCISE REPORT", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(15)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(226, 232, 240)
    generated_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf.cell(
        0, 6,
        f"Patient: {patient_name}    |    Filter: {exercise_filter}    |    Generated: {generated_str}",
        new_x="LMARGIN", new_y="NEXT",
    )

    pdf.set_xy(10, 38)
    pdf.set_fill_color(241, 245, 249)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(277, 10, f"Total Recorded Trials / Sets / Passes: {len(records)}", border=1, new_x="LMARGIN", new_y="NEXT", align="C", fill=True)
    pdf.ln(4)

    col_widths = [36, 38, 22, 44, 29, 31, 27, 50]
    headers = [
        "Exercise",
        "Date and Time",
        "Trial/Pass",
        "Side / Mode",
        "Duration (s)",
        "Upright (s)",
        "Angle (deg)",
        "Status",
    ]

    pdf.set_fill_color(30, 41, 59)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    for w, title in zip(col_widths, headers):
        pdf.cell(w, 9, title, border=1, align="C", fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(15, 23, 42)
    for idx, rec in enumerate(records):
        fill = idx % 2 == 1
        pdf.set_fill_color(248, 250, 252) if fill else pdf.set_fill_color(255, 255, 255)
        vals = [
            rec["Exercise"],
            rec["Date and time"],
            rec["Trial / Rep #"],
            rec["Side / Direction"],
            rec["Total duration (s)"],
            rec["Correct / Hold (s)"],
            rec["Key Angle (deg)"],
            rec["Status"],
        ]
        for w, val in zip(col_widths, vals):
            pdf.cell(w, 8, str(val), border=1, align="C", fill=fill)
        pdf.ln()

    pdf.output(save_path)


def export_history_report(
    user_data: dict,
    save_path: str,
    exercise_filter: str = "ALL",
) -> Tuple[bool, str]:
    records = load_unified_trials(exercise_filter)
    if not records:
        return False, "No exercise records found yet for the selected filter."

    try:
        if save_path.lower().endswith(".pdf"):
            generate_pdf_report(save_path, user_data, exercise_filter)
            return True, f"PDF clinical report saved to:\n{save_path}"
        else:
            if not save_path.lower().endswith(".csv"):
                save_path += ".csv"
            fields = [
                "Exercise",
                "Date and time",
                "Trial / Rep #",
                "Side / Direction",
                "Total duration (s)",
                "Correct / Hold (s)",
                "Key Angle (deg)",
                "Status",
            ]
            with open(save_path, "w", newline="", encoding="utf-8") as f:
                wr = csv.DictWriter(f, fieldnames=fields)
                wr.writeheader()
                wr.writerows(records)
            return True, f"CSV report saved to:\n{save_path}"
    except Exception as exc:
        return False, f"Could not export report:\n{exc}"
