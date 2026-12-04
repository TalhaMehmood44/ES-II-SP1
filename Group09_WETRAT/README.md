# WETRAT — Walking & Exercise Posture Coach

A camera-based rehab coach that watches a patient do four exercises and tells them, live, whether their posture is right. It runs on the edge device.

> **Teaching prototype, not a medical device.** Do not use it to diagnose or treat anyone.

## What it does

A webcam films the patient from the side. MediaPipe Pose finds 33 body landmarks in every frame, and simple angle rules check four exercises: **bodyweight squat**, **single-leg stance**, **plank hold** and **walking posture**. The patient sees the skeleton, a "ghost" guide figure, a rep or hold counter and spoken tips. Each set is saved to a CSV file. A doctor can log in separately, assign exercises, review a patient's history and export a PDF/CSV report. From the patient dashboard, the patient can share a live remote dashboard (Flask) to a phone, for example so a physiotherapist or family member can watch. It shows the skeleton and the numbers, never the video. The phone can be on the same network, or anywhere through a Cloudflare tunnel if `cloudflared` is installed. Access is protected by an API key in the link.

## Hardware needed

- A computer running Ubuntu 22.04 (NVIDIA Jetson or dual-boot PC), with a display.
- A USB webcam placed side-on to the patient, about 2–3 m away, with the full body in frame.
- Speakers or headphones for the spoken tips (optional).
- A phone or second computer on the same network to view the remote dashboard (optional).
- **No hardware is needed in synthetic mode.** A generated animated figure replaces the camera.

## Software / setup

Tested with Ubuntu 22.04 (x86_64), Python 3.10.12. <!-- TODO: if you ran it on a Jetson, add the JetPack version and check that `pip install -r requirements.txt` works there (mediapipe wheels for ARM can differ) -->

```bash
# System packages: Tkinter for the GUI, espeak-ng for spoken tips, venv for a clean environment
sudo apt install python3-tk python3-pip python3-venv espeak-ng

# Recommended: a virtual environment, so the pinned versions do not clash with system packages
python3 -m venv .venv
source .venv/bin/activate          # run this again in every new terminal

# Python packages (about 300 MB to download)
python3 -m pip install -r requirements.txt
```

> **Slow or unreliable internet?** If pip stops with `ReadTimeoutError`, run it again with a longer timeout: `python3 -m pip install --default-timeout=100 -r requirements.txt`. Packages that finished downloading are reused.

Optional, only for the phone link that works outside your network: install `cloudflared`.

```bash
# x86_64 PC
wget -O /tmp/cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
# NVIDIA Jetson (ARM64): use cloudflared-linux-arm64.deb in the line above instead
sudo dpkg -i /tmp/cloudflared.deb
```

## How to run

```bash
# 1. Get the project and enter it
unzip Group09_WETRAT.zip && cd Group09_WETRAT

# 2. Install (see "Software / setup" above)
python3 -m pip install -r requirements.txt

# 3. Run the tests (no hardware needed)
python3 -m pytest -q tests/

# 4. Start the app with a real webcam
python3 src/app_gui.py
```

You can start the app from any folder. It always reads and writes its files inside `src/`.

On first launch there are no accounts. Choose **Doctor** or **Patient** and register a new account, then sign in.

**To open the remote dashboard on a phone** (its server starts when the patient dashboard opens):

1. Sign in as the patient. On the patient dashboard, find the panel **LIVE REMOTE VIEWER LINKS (SKELETON-ONLY PRIVACY)**.
2. **Same network:** under *1. SAME NETWORK*, click **Copy** and open that link on a phone connected to the same Wi-Fi or hotspot. It looks like `http://192.168.x.x:5000/?key=…`.
3. **Any network:** under *2. DIFFERENT NETWORK*, click **► Start Tunnel**. After a few seconds an `https://….trycloudflare.com` link appears; copy it to the phone. This needs `cloudflared` (see *Software / setup*).
4. Open an exercise on the computer. The phone page draws the live stick-figure skeleton (body points only, no face, no video) and shows the saved sessions, totals and assigned exercises.
5. Click **New Key** to make a new link; old links then stop working.

If the phone cannot connect on the same network, check that the firewall allows port 5000 (`sudo ufw allow 5000/tcp`) and that `server.remote_dashboard_host` in `config.yaml` is `0.0.0.0`.

## How to run the demo

```bash
python3 src/app_gui.py --synthetic
```

This replaces the webcam with an animated person, seen from the side, who does one squat every 3.2 seconds with arms held forward. The frame is labelled "SYNTHETIC DEMO MODE (NO CAMERA)". The real MediaPipe model and squat rules process it, exactly as they would a webcam.

1. Register a Doctor account and a Patient account.
2. As the doctor, assign exercises to the patient (**Save & Assign Protocol to Patient**).
3. Sign in as the patient and open **Bodyweight Squat**. The skeleton locks onto the figure. The squat stages (RAISE HANDS → READY → DESCENDING → PARALLEL DEPTH → ASCENDING) appear, and the rep counter goes up by 1 about every 3 s. Each rep is saved.
4. Go back to the dashboard: the reps appear in the history. Export the PDF report.

The synthetic figure only squats. Single-leg stance, plank and walking need a real webcam or the recorded video.

Recorded demo: `demo/` — <!-- TODO: add the demo video file or a shared-drive link here -->

## How to run the tests

```bash
python3 -m pytest -q tests/
```

Expected last line: `23 passed in …s` (about 10 s). The tests need no camera. Most feed made-up skeletons to the exercise logic. One runs the synthetic demo figure through the real MediaPipe model and checks that 3 squats give 3 counted reps. A saved copy of the output is in `tests/test_output.txt`, and `tests/README.md` lists what each file checks.

## Configuration

The app reads `src/config.yaml`. If that file is missing it reads `src/config.example.yaml`. To use another file, pass `--config path/to/file.yaml`. Every key is read by the code; a deleted key falls back to the default shown below. Restart the app after a change.

| Key | Default | What it does |
|---|---|---|
| `camera.width`, `camera.height` | 640, 480 | Webcam resolution requested. The webcam itself is found automatically. |
| `camera.synthetic_mode` | false | `true` = always use the synthetic camera (same as `--synthetic`). |
| `pose.min_detection_confidence`, `pose.min_tracking_confidence` | 0.5, 0.5 | How sure MediaPipe must be before it reports, and keeps tracking, a person. |
| `exercises.squat.standing_max_flex_deg`, `descent_start_deg` | 25.0, 32.0 | Knee flexion that counts as standing (start and end of a rep), and that starts a rep. |
| `exercises.squat.target_depth_deg` | 80.0 | Knee flexion a squat must reach to count. |
| `exercises.squat.max_torso_lean_deg` | 48.0 | More forward lean than this gives a form alert. |
| `exercises.squat.min_rep_sec` | 0.8 | Faster reps are not counted. |
| `exercises.squat.arms_forward_min_deg`, `start_hold_sec` | 55.0, 0.35 | Start gesture: arms raised this far forward, held this long. |
| `exercises.single_leg_stance.ideal_spine_tilt_deg` | 5.0 | Average lean at or below this = IDEAL_BALANCE. |
| `exercises.single_leg_stance.max_spine_tilt_deg` | 10.0 | More lean than this pauses the hold timer. |
| `exercises.single_leg_stance.min_ankle_lift`, `min_lifted_knee_deg` | 0.11, 32.0 | How high the lifted ankle must rise (fraction of torso length), or how far the knee must bend if the foot is tucked back. |
| `exercises.single_leg_stance.max_standing_knee_deg` | 26.0 | Standing knee bent more than this gives an alert. |
| `exercises.single_leg_stance.min_hold_sec` | 1.5 | Shorter holds are not saved. |
| `exercises.plank.min_body_angle_deg`, `max_body_angle_deg` | 166.0, 194.0 | Below = hips sagging, above = hips piked. |
| `exercises.plank.min_set_sec` | 2.0 | Shorter holds are not saved. |
| `exercises.plank.ideal_tolerance_deg`, `neck_tolerance_deg` | 8.0, 24.0 | Set average within 180° ± this = IDEAL_STRAIGHT; neck within 180° ± this = neutral. |
| `exercises.walking.ideal_spine_tilt_deg` | 5.0 | Lean at or below this is ideal (green). |
| `exercises.walking.max_spine_tilt_deg` | 10.0 | More lean than this gives a posture alert. |
| `exercises.walking.max_neck_forward_deg` | 26.0 | Head pushed further forward than this gives a "head up" tip. |
| `exercises.walking.min_step_gap_sec` | 0.32 | Steps closer together than this count as one (camera jitter). |
| `exercises.walking.min_pass_steps`, `min_pass_sec`, `pause_save_sec` | 4, 3.0, 4.0 | A walking pass is saved with at least 4 steps or 3 s of walking; standing still 4 s ends and saves it. |
| `display.ghost_opacity` | 0.68 | Guide ("ghost") figure: 0 = invisible, 1 = solid. |
| `server.remote_dashboard_host` | 0.0.0.0 | `0.0.0.0` = phone on the same network can connect; `127.0.0.1` = this computer only. |
| `server.remote_dashboard_port` | 5000 | Port of the remote patient dashboard. |

The on-screen tips, the exercise rules window and the default exercise plan use the same values. The config holds no passwords or keys. The remote-dashboard API key is created at first use and stored in `src/remote_share_config.json`, which is not part of the submission.

## Limitations & safety

This is a teaching prototype, not a medical device. Accuracy depends on lighting, clothing and a clean side view. It has not been validated on patients. Video is processed on the device and never stored or sent: the remote dashboard receives only numbers. Only the numbers for each set are saved.

**Privacy:** while you use the app it creates `patients_db.json`, `doctors_db.json`, `prescriptions_db.json`, `active_patient.json`, `active_session.json`, `remote_share_config.json` and `*_trials.csv` in `src/`. They hold account names, password hashes, the remote-dashboard API key and session results. They are git-ignored and **must not be included in the submission zip**. The app recreates them empty when they are missing.

## Credits

Group 09 — WETRAT case study, NVIDIA Edge Computing Bootcamp (Intelligent Healthcare).
Case study: WETRAT. Case study no.: <!-- TODO: case-study number from the bootcamp list, if the course uses numbers -->
Group members: <!-- TODO: names and who built which part -->
Pose estimation: [Google MediaPipe Pose](https://developers.google.com/mediapipe).

## Project layout

```
Group09_WETRAT/
├── README.md            ← this file
├── requirements.txt     ← pinned Python packages
├── report/              ← written report + figures/
├── src/
│   ├── app_gui.py       ← entry point (Tkinter app: role → login → dashboards)
│   ├── squat_coach.py, single_leg_stance_coach.py, plank_coach.py, walking_coach.py
│   │                    ← per-exercise angle rules and rep/hold logic
│   ├── core/            ← camera, synthetic camera, settings (config.yaml), ghost guides, remote server
│   ├── gui/             ← screens, accounts and saved results (doctor_storage.py: dashboards + PDF), voice
│   ├── templates/       ← HTML page for the remote patient dashboard
│   ├── config.yaml / config.example.yaml
├── tests/               ← hardware-free tests + test_output.txt
├── data/                ← example saved results (from the synthetic demo); see data/README.md
├── demo/                ← screenshots + demo video
└── presentation/        ← slides.pdf + editable source
```
