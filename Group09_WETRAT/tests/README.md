# tests/

These tests run with **no camera**. `conftest.py` builds fake 33-point skeletons, for example a squat at 90° of knee flexion or a plank with sagging hips. It passes them to the coach logic in `src/` and checks the results. Only the synthetic-demo test runs the real MediaPipe model (about 7 s).

    python3 -m pytest -q tests/        # expect: 23 passed

| File | What it checks |
|---|---|
| `test_geometry.py` | Joint-angle maths; the "is a person really in view?" checks for each exercise |
| `test_squat.py` | Raise-hands start gesture, ≥ 80° depth rule, minimum rep time, torso-lean alert, CSV row |
| `test_plank.py` | 180° straight line, sag (< 166°) and pike (> 194°) alerts, ≥ 2 s hold before a set is saved, a too-short hold is not added to the next set |
| `test_single_leg_stance.py` | Which leg is lifted, facing direction, spine-lean pause, ≥ 1.5 s hold before a trial is saved |
| `test_walking.py` | Spine zones (≤ 5° ideal, ≤ 10° mild, > 10° alert), step counting and debounce, cadence, pass status |
| `test_accounts.py` | Patient and doctor sign-up and login, passwords hashed (not stored as plain text), doctor-assigned exercise plans |
| `test_reports.py` | Saved sets reach the clinical summary (dashboards and PDF) and the remote dashboard with the right values; posture warnings are marked REVIEW |
| `test_config_and_synthetic.py` | `config.yaml` loading (with and without PyYAML), every key is used by the code, no secrets; the synthetic demo figure is tracked by MediaPipe and 3 squats give 3 reps |

Every test runs in a temporary folder, so running the tests never changes the app's real data files in `src/`.

`test_output.txt` holds the saved output of the last run.
