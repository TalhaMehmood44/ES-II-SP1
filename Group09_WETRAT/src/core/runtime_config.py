"""Loads config.yaml and provides a synthetic camera fallback when --synthetic is passed."""
from __future__ import annotations

import math
import os
import sys
import time
from typing import Any, Dict

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# Ensure relative JSON/CSV paths always resolve inside src/ regardless of launch directory
os.chdir(SRC_DIR)


def _parse_cli_flags() -> tuple[str, bool]:
    cfg_path = os.path.join(SRC_DIR, "config.yaml")
    if not os.path.isfile(cfg_path):
        cfg_path = os.path.join(SRC_DIR, "config.example.yaml")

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


def load_config(path: str) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    if not os.path.isfile(path):
        return data
    try:
        import yaml  # type: ignore
        with open(path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f)
        if isinstance(loaded, dict):
            return loaded
    except Exception:
        pass

    # Lightweight fallback parser if PyYAML is not installed
    section = ""
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].rstrip()
            if not line.strip():
                continue
            if not line.startswith(" ") and line.endswith(":"):
                section = line[:-1].strip()
                data.setdefault(section, {})
            elif ":" in line and section:
                k, v = line.strip().split(":", 1)
                val = v.strip().strip('"').strip("'")
                if val.lower() == "true":
                    data[section][k.strip()] = True
                elif val.lower() == "false":
                    data[section][k.strip()] = False
                else:
                    try:
                        data[section][k.strip()] = float(val) if "." in val else int(val)
                    except ValueError:
                        data[section][k.strip()] = val
    return data


CONFIG_PATH, CLI_SYNTHETIC = _parse_cli_flags()
APP_CONFIG: Dict[str, Any] = load_config(CONFIG_PATH)
SYNTHETIC_MODE: bool = CLI_SYNTHETIC or bool(APP_CONFIG.get("camera", {}).get("synthetic_mode", False))


def _install_synthetic_camera() -> None:
    import cv2
    import numpy as np

    class SyntheticVideoCapture:
        """Generates 640x480 animated human posture frames so MediaPipe runs without a physical webcam."""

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
            frame = np.full((self._h, self._w, 3), (235, 238, 242), dtype=np.uint8)
            # Floor line
            floor_y = int(self._h * 0.88)
            cv2.line(frame, (40, floor_y), (self._w - 40, floor_y), (160, 170, 180), 3)

            # Smooth squat oscillation (0.0 = standing, 1.0 = deep squat)
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (time.time() - self._t0) / 3.2))
            cx = self._w // 2
            ankle_y = floor_y - 12
            knee_y = ankle_y - 95 + int(22 * phase)
            knee_x = cx + int(45 * phase)
            hip_y = knee_y - 105 + int(75 * phase)
            hip_x = cx - int(32 * phase)
            shoulder_y = hip_y - 115 + int(15 * phase)
            shoulder_x = hip_x + int(28 * phase)
            head_y = shoulder_y - 38

            skin = (172, 195, 224)
            shirt = (45, 85, 155)
            pants = (55, 65, 80)

            # Legs (ankle -> knee -> hip)
            cv2.line(frame, (cx, ankle_y), (knee_x, knee_y), pants, 22)
            cv2.line(frame, (knee_x, knee_y), (hip_x, hip_y), pants, 24)
            # Torso (hip -> shoulder)
            cv2.line(frame, (hip_x, hip_y), (shoulder_x, shoulder_y), shirt, 32)
            # Arm extended forward for balance
            cv2.line(frame, (shoulder_x, shoulder_y + 8), (shoulder_x + 75, shoulder_y + 12), skin, 14)
            # Head
            cv2.circle(frame, (shoulder_x + 6, head_y), 24, skin, -1)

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
