"""Shared test helpers: builds fake MediaPipe skeletons so every test runs with no camera."""
import math
import os
import sys

import numpy as np
import pytest

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import single_leg_stance_coach as base  # noqa: E402  (needs SRC_DIR on sys.path first)

# Tests pass w = h = SCALE so pixel angles equal the angles we build in normalised
# coordinates (a 640x480 frame would stretch x and y differently and skew the angles).
SCALE = 1000


@pytest.fixture(autouse=True)
def run_in_tmp_dir(tmp_path, monkeypatch):
    """The coaches write CSV/JSON files to the current folder: keep them out of src/."""
    monkeypatch.chdir(tmp_path)


class FakeSpeech:
    """Stands in for the text-to-speech engine and remembers what would have been said."""

    def __init__(self):
        self.said = []

    def speak_feedback(self, text, priority=1, now=None):
        self.said.append(text)
        return True


def blank_frame():
    xy = np.zeros((33, 2), dtype=np.float64)
    vis = np.ones(33, dtype=np.float64)
    return xy, vis


def _set_both(xy, left_idx, right_idx, point):
    # In a side view both sides of the body overlap, so we place L and R at the same spot.
    xy[left_idx] = point
    xy[right_idx] = point


def squat_pose(knee_flex_deg=0.0, torso_lean_deg=0.0, arms_forward=False):
    """Side-view person facing RIGHT. knee_flex_deg = 180 - interior knee angle."""
    xy, vis = blank_frame()
    shin = thigh = 0.20
    torso = 0.25
    half = math.radians(knee_flex_deg / 2.0)  # shin tilts forward, thigh back, by half each
    ankle = np.array([0.50, 0.90])
    knee = ankle + shin * np.array([math.sin(half), -math.cos(half)])
    hip = knee + thigh * np.array([-math.sin(half), -math.cos(half)])
    lean = math.radians(torso_lean_deg)
    shoulder = hip + torso * np.array([math.sin(lean), -math.cos(lean)])
    wrist = shoulder + (np.array([0.20, 0.0]) if arms_forward else np.array([0.0, 0.20]))
    elbow = (shoulder + wrist) / 2.0

    _set_both(xy, base.L_ANK, base.R_ANK, ankle)
    _set_both(xy, base.L_HEEL, base.R_HEEL, ankle + [-0.03, 0.01])
    _set_both(xy, base.L_TOE, base.R_TOE, ankle + [0.06, 0.01])
    _set_both(xy, base.L_KNEE, base.R_KNEE, knee)
    _set_both(xy, base.L_HIP, base.R_HIP, hip)
    _set_both(xy, base.L_SH, base.R_SH, shoulder)
    _set_both(xy, base.L_ELB, base.R_ELB, elbow)
    _set_both(xy, base.L_WRI, base.R_WRI, wrist)
    _set_both(xy, 7, 8, shoulder + [0.0, -0.08])   # ears
    xy[base.NOSE] = shoulder + [0.03, -0.08]
    return base.PoseFrame(xy=xy, vis=vis)


def standing_pose(lean_deg=0.0, lift_leg=None, lift=0.06, face_right=True):
    """Upright side-view person (torso 0.25 tall). lean_deg tilts the torso forward;
    lift_leg='LEFT'/'RIGHT' raises that ankle by `lift` (normalised units)."""
    xy, vis = blank_frame()
    d = 1.0 if face_right else -1.0
    hip = np.array([0.50, 0.50])
    lean = math.radians(lean_deg)
    shoulder = hip + 0.25 * np.array([d * math.sin(lean), -math.cos(lean)])
    knee = np.array([0.50, 0.70])
    ankle = np.array([0.50, 0.90])

    _set_both(xy, base.L_HIP, base.R_HIP, hip)
    _set_both(xy, base.L_SH, base.R_SH, shoulder)
    _set_both(xy, base.L_KNEE, base.R_KNEE, knee)
    _set_both(xy, base.L_ANK, base.R_ANK, ankle)
    _set_both(xy, base.L_HEEL, base.R_HEEL, ankle + [-0.03 * d, 0.01])
    _set_both(xy, base.L_TOE, base.R_TOE, ankle + [0.06 * d, 0.01])
    _set_both(xy, 7, 8, shoulder + [0.0, -0.08])                 # ears level with...
    xy[base.NOSE] = shoulder + [0.03 * d, -0.08]                  # ...the nose: looking ahead

    if lift_leg == "LEFT":
        xy[base.L_ANK] = ankle - [0.0, lift]
        xy[base.L_HEEL] -= [0.0, lift]
        xy[base.L_TOE] -= [0.0, lift]
    elif lift_leg == "RIGHT":
        xy[base.R_ANK] = ankle - [0.0, lift]
        xy[base.R_HEEL] -= [0.0, lift]
        xy[base.R_TOE] -= [0.0, lift]
    return base.PoseFrame(xy=xy, vis=vis)


def plank_pose(hip_drop=0.0):
    """Horizontal side-view plank, head on the LEFT. hip_drop > 0 = hips sag, < 0 = pike."""
    xy, vis = blank_frame()
    shoulder = np.array([0.25, 0.60])
    ankle = np.array([0.85, 0.60])
    hip = np.array([0.55, 0.60 + hip_drop])
    knee = np.array([0.70, 0.60 + hip_drop / 2.0])
    _set_both(xy, base.L_SH, base.R_SH, shoulder)
    _set_both(xy, base.L_HIP, base.R_HIP, hip)
    _set_both(xy, base.L_KNEE, base.R_KNEE, knee)
    _set_both(xy, base.L_ANK, base.R_ANK, ankle)
    _set_both(xy, 7, 8, np.array([0.18, 0.60]))   # ears in line with the spine = neutral neck
    xy[base.NOSE] = np.array([0.16, 0.62])
    return base.PoseFrame(xy=xy, vis=vis)
