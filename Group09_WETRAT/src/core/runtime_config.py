"""Reads the command line (--synthetic, --config) and installs the synthetic camera.

The app imports this module first, before the coaches, so that --config is applied
before they read their settings from core.settings."""
from __future__ import annotations

import math
import os
import sys
import time
from typing import Any, Optional

from core import settings

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# Ensure relative JSON/CSV paths always resolve inside src/ regardless of launch directory
os.chdir(SRC_DIR)


def _parse_cli_flags() -> tuple[Optional[str], bool]:
    """Reads and removes --synthetic and --config <file> from the command line."""
    cfg_path: Optional[str] = None
    synthetic = False
    cleaned_argv = [sys.argv[0]]
    i = 1
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == "--synthetic":
            synthetic = True
            i += 1
        elif arg == "--config" and i + 1 < len(sys.argv):
            raw_p = sys.argv[i + 1]
            cfg_path = raw_p if os.path.isabs(raw_p) else os.path.abspath(os.path.join(PROJECT_ROOT, raw_p))
            if not os.path.isfile(cfg_path) and os.path.isfile(os.path.join(SRC_DIR, raw_p)):
                cfg_path = os.path.join(SRC_DIR, raw_p)
            i += 2
        else:
            cleaned_argv.append(arg)
            i += 1
    sys.argv = cleaned_argv
    return cfg_path, synthetic


_CLI_CONFIG, CLI_SYNTHETIC = _parse_cli_flags()
if _CLI_CONFIG:
    settings.use_config(_CLI_CONFIG)
SYNTHETIC_MODE: bool = CLI_SYNTHETIC or settings.setting("camera.synthetic_mode", False)


def _limb(frame: Any, a: Any, b: Any, w_a: float, w_b: float, color: tuple) -> None:
    """Filled, tapered body part from point a (width w_a) to point b (width w_b), rounded ends."""
    import cv2
    import numpy as np

    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    d = b - a
    n = np.array([-d[1], d[0]]) / (float(np.linalg.norm(d)) + 1e-6)
    poly = np.array([a + n * w_a / 2, b + n * w_b / 2, b - n * w_b / 2, a - n * w_a / 2], np.int32)
    cv2.fillConvexPoly(frame, poly, color, cv2.LINE_AA)
    cv2.circle(frame, (int(a[0]), int(a[1])), int(w_a / 2), color, -1, cv2.LINE_AA)
    cv2.circle(frame, (int(b[0]), int(b[1])), int(w_b / 2), color, -1, cv2.LINE_AA)


def draw_synthetic_person(frame: Any, phase: float) -> None:
    """Draws a side-view person doing a squat on `frame`. phase 0.0 = standing, 1.0 = deepest squat.

    The figure has filled limbs, a face and both arms held forward, because MediaPipe does not
    detect a thin stick figure. Knee flexion runs from about 3 deg (standing) to about 93 deg
    (bottom), arms stay at about 84 deg and torso lean stays below 30 deg, so each cycle is one
    valid squat rep for squat_coach (checked in tests/test_config_and_synthetic.py)."""
    import cv2
    import numpy as np

    h, w = frame.shape[:2]
    floor_y = int(h * 0.9)
    cv2.line(frame, (30, floor_y), (w - 30, floor_y), (150, 160, 170), 3)

    s = h / 480.0                                   # size relative to a 480-pixel-high frame
    shin, thigh, torso, neck = 100 * s, 105 * s, 120 * s, 22 * s
    shin_tilt = math.radians(4 + 42 * phase)        # shin leans forward
    thigh_tilt = math.radians(2 + 62 * phase)       # thigh leans back (hips sit back)
    lean = math.radians(6 + 32 * phase)             # torso leans forward
    ankle = np.array([w * 0.5, floor_y - 10 * s])
    knee = ankle + shin * np.array([math.sin(shin_tilt), -math.cos(shin_tilt)])
    hip = knee + thigh * np.array([-math.sin(thigh_tilt), -math.cos(thigh_tilt)])
    shoulder = hip + torso * np.array([math.sin(lean), -math.cos(lean)])
    head = shoulder + (neck + 26 * s) * np.array([math.sin(lean / 2), -math.cos(lean / 2)])

    skin, skin_far = (150, 180, 220), (125, 152, 190)       # BGR colours
    shirt = (160, 90, 40)
    pants, pants_far = (70, 55, 45), (45, 35, 30)
    shoe = (40, 40, 40)

    # Far-side leg and arm, drawn first and slightly behind
    off = np.array([-8 * s, -3 * s])
    _limb(frame, hip + off, knee + off, 44 * s, 34 * s, pants_far)
    _limb(frame, knee + off, ankle + off, 32 * s, 22 * s, pants_far)
    foot_far = ankle + off + [14 * s, 6 * s]
    cv2.ellipse(frame, (int(foot_far[0]), int(foot_far[1])), (int(24 * s), int(9 * s)), 0, 0, 360, shoe, -1, cv2.LINE_AA)
    _limb(frame, shoulder + off, shoulder + off + [118 * s, 6 * s], 22 * s, 16 * s, skin_far)

    # Torso and near leg
    _limb(frame, hip, shoulder, 62 * s, 58 * s, shirt)
    _limb(frame, hip, knee, 46 * s, 36 * s, pants)
    _limb(frame, knee, ankle, 34 * s, 24 * s, pants)
    foot = ankle + [14 * s, 6 * s]
    cv2.ellipse(frame, (int(foot[0]), int(foot[1])), (int(26 * s), int(10 * s)), 0, 0, 360, shoe, -1, cv2.LINE_AA)

    # Neck and head with hair, eye, nose, mouth and ear
    _limb(frame, shoulder, head, 22 * s, 20 * s, skin)
    r = int(27 * s)
    hx, hy = int(head[0]), int(head[1])
    cv2.circle(frame, (hx, hy), r, skin, -1, cv2.LINE_AA)
    cv2.ellipse(frame, (hx, hy), (r + 1, r + 1), 0, 150, 330, (40, 45, 60), -1, cv2.LINE_AA)
    cv2.circle(frame, (hx + int(14 * s), hy - int(5 * s)), max(2, int(3 * s)), (30, 30, 30), -1, cv2.LINE_AA)
    nose = np.array([[hx + r - 2, hy - int(3 * s)], [hx + r + int(7 * s), hy + int(5 * s)], [hx + r - 2, hy + int(8 * s)]], np.int32)
    cv2.fillConvexPoly(frame, nose, skin, cv2.LINE_AA)
    cv2.line(frame, (hx + int(10 * s), hy + int(13 * s)), (hx + int(20 * s), hy + int(12 * s)), (60, 60, 140), 2, cv2.LINE_AA)
    cv2.ellipse(frame, (hx - int(3 * s), hy + int(2 * s)), (int(5 * s), int(8 * s)), 0, 0, 360, skin_far, -1, cv2.LINE_AA)

    # Near arm held straight forward at shoulder height (the squat "start" gesture)
    elbow = shoulder + [60 * s, 4 * s]
    hand = shoulder + [118 * s, 8 * s]
    _limb(frame, shoulder, elbow, 26 * s, 20 * s, shirt)
    _limb(frame, elbow, hand, 18 * s, 15 * s, skin)
    cv2.circle(frame, (int(hand[0]), int(hand[1])), int(10 * s), skin, -1, cv2.LINE_AA)


def _install_synthetic_camera() -> None:
    import cv2
    import numpy as np

    class SyntheticVideoCapture:
        """Stands in for cv2.VideoCapture: a 640x480 animated person doing one squat every 3.2 s."""

        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            self._opened = True
            self._t0 = time.time()
            self._w = 640
            self._h = 480

        def isOpened(self) -> bool:
            return self._opened

        def set(self, prop_id: int, val: float) -> bool:
            if prop_id == cv2.CAP_PROP_FRAME_WIDTH:
                self._w = int(val)
            elif prop_id == cv2.CAP_PROP_FRAME_HEIGHT:
                self._h = int(val)
            return True

        def get(self, prop_id: int) -> float:
            if prop_id == cv2.CAP_PROP_FRAME_WIDTH:
                return float(self._w)
            if prop_id == cv2.CAP_PROP_FRAME_HEIGHT:
                return float(self._h)
            if prop_id == cv2.CAP_PROP_FPS:
                return 30.0
            return 0.0

        def read(self):
            if not self._opened:
                return False, None
            frame = np.full((self._h, self._w, 3), (242, 238, 235), dtype=np.uint8)
            # Smooth squat oscillation (0.0 = standing, 1.0 = deep squat)
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (time.time() - self._t0) / 3.2))
            draw_synthetic_person(frame, phase)
            cv2.putText(
                frame,
                "SYNTHETIC DEMO MODE (NO CAMERA)",
                (16, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (30, 64, 175),
                2,
            )
            time.sleep(1.0 / 30.0)
            return True, frame

        def release(self) -> None:
            self._opened = False

    cv2.VideoCapture = SyntheticVideoCapture  # type: ignore[misc]


if SYNTHETIC_MODE:
    _install_synthetic_camera()
