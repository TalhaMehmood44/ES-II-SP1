"""Finds and opens the webcam (skipping infrared cameras), reads frames and reconnects if the camera drops out."""
import glob
import os
import time
from typing import List, Optional, Tuple
import cv2
import numpy as np

from core.settings import setting

_ACTIVE_MANAGER: Optional["SmartCameraManager"] = None
_LAST_RELEASE_T: float = 0.0


class SmartCameraManager:
    """
    Smart Ubuntu/Windows Camera Manager:
    1. Rejects Infrared (IR / Night-Vision) cameras via V4L2 device metadata.
    2. Prioritizes the External USB Webcam (PC-W3 Camera) whenever connected.
    3. Safely hands off the camera across exercise screens without V4L2 EBUSY locks.
    4. Automatically falls back to the Built-in Laptop Color Camera if unplugged.
    """

    def __init__(self, width: Optional[int] = None, height: Optional[int] = None, fps: int = 30, **_kwargs) -> None:
        self.width = width or setting("camera.width", 640)
        self.height = height or setting("camera.height", 480)
        self.fps = fps

        self.cap: Optional[cv2.VideoCapture] = None
        self.index: Optional[int] = None
        self.camera_label: str = "No Camera"
        self.frames_received: int = 0
        self.fail_streak: int = 0
        self.ever_ok: bool = False
        self.last_error: str = ""
        self.fps_measured: float = 0.0
        self._last_t: Optional[float] = None
        self._last_attempt: float = -1e9

    @property
    def is_open(self) -> bool:
        return self.cap is not None and self.cap.isOpened()

    @staticmethod
    def _get_v4l2_info(idx: int) -> Tuple[str, bool, bool]:
        name_path = f"/sys/class/video4linux/video{idx}/name"
        dev_name = f"Camera {idx}"
        if os.path.isfile(name_path):
            try:
                with open(name_path, "r", encoding="utf-8", errors="ignore") as f:
                    dev_name = f.read().strip()
            except OSError:
                pass

        low = dev_name.lower()
        is_ir = any(k in low for k in ("ir ", " ir", "infrared", "depth", "metadata", "dummy"))

        sys_dev = f"/sys/class/video4linux/video{idx}/device"
        product_str = low
        if os.path.exists(sys_dev):
            real_dev = os.path.realpath(sys_dev)
            for parent in (real_dev, os.path.dirname(real_dev), os.path.dirname(os.path.dirname(real_dev))):
                prod_file = os.path.join(parent, "product")
                if os.path.isfile(prod_file):
                    try:
                        with open(prod_file, "r", encoding="utf-8", errors="ignore") as f:
                            product_str += " " + f.read().strip().lower()
                    except OSError:
                        pass

        builtin_markers = ("hp hd camera", "hp wide vision", "integrated", "chicony", "sunplusit", "quanta", "azurewave")
        is_builtin = any(m in product_str for m in builtin_markers)
        return dev_name, is_ir, is_builtin

    def _discover_candidates(self) -> List[Tuple[int, int, str, bool]]:
        indices: List[int] = []
        if os.name != "nt":
            for path in sorted(glob.glob("/dev/video*")):
                tail = os.path.basename(path).replace("video", "")
                if tail.isdigit():
                    indices.append(int(tail))
        if not indices:
            indices = [0, 1, 2, 3, 4, 5]

        candidates: List[Tuple[int, int, str, bool]] = []
        for idx in sorted(set(indices)):
            if os.name != "nt":
                dev_name, is_ir, is_builtin = self._get_v4l2_info(idx)
                if is_ir:
                    continue
                priority = 1 if is_builtin else 0
                role = "Laptop Color Camera" if is_builtin else "External Webcam"
                label = f"{role} (/dev/video{idx}: {dev_name})"
                candidates.append((priority, idx, label, is_builtin))
            else:
                priority = 0 if idx > 0 else 1
                label = f"External Webcam (Index {idx})" if idx > 0 else "Laptop Camera (Index 0)"
                candidates.append((priority, idx, label, idx == 0))

        candidates.sort(key=lambda item: (item[0], item[1]))
        return candidates

    def _try_open_candidate(self, idx: int, is_builtin: bool) -> Optional[cv2.VideoCapture]:
        backends = [cv2.CAP_DSHOW, None] if os.name == "nt" else [cv2.CAP_V4L2, None]
        for be in backends:
            cap = cv2.VideoCapture(idx, be) if be is not None else cv2.VideoCapture(idx)
            if not cap.isOpened():
                cap.release()
                continue

            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            for attempt in range(15):
                ok, frame = cap.read()
                if ok and frame is not None and frame.size > 0:
                    if not is_builtin:
                        return cap
                    if float(np.mean(frame)) > 2.0:
                        return cap
                else:
                    if attempt >= 3:
                        break
                    time.sleep(0.02)

            cap.release()
        return None

    def ensure_open(self, now: float = 0.0) -> bool:
        global _ACTIVE_MANAGER, _LAST_RELEASE_T

        if self.is_open:
            return True
        if now == 0.0:
            now = time.perf_counter()
        if (now - self._last_attempt) < 0.8:
            return False
        self._last_attempt = now

        # Force-release any previous exercise screen's camera handle first
        if _ACTIVE_MANAGER is not None and _ACTIVE_MANAGER is not self:
            _ACTIVE_MANAGER.release()

        # Wait for Linux uvcvideo kernel driver to finish releasing /dev/videoX
        since_release = time.perf_counter() - _LAST_RELEASE_T
        if 0.0 <= since_release < 0.35:
            time.sleep(0.35 - since_release)

        candidates = self._discover_candidates()
        for priority, idx, label, is_builtin in candidates:
            cap = self._try_open_candidate(idx, is_builtin=is_builtin)
            if cap is not None:
                self.cap = cap
                self.index = idx
                self.camera_label = label
                self.fail_streak = 0
                self.ever_ok = True
                self.last_error = ""
                _ACTIVE_MANAGER = self
                print(f"[SmartCamera] ACTIVE -> {label}")
                return True

        self.last_error = "No active camera found. Check USB webcam cable or laptop shutter."
        return False

    def read(self, now: float = 0.0) -> Optional[np.ndarray]:
        if not self.ensure_open(now) or self.cap is None:
            return None
        ok, frame = self.cap.read()
        if not ok or frame is None or frame.size == 0:
            self.fail_streak += 1
            if self.fail_streak >= 15:
                print(f"[SmartCamera] Lost signal from {self.camera_label}, rescanning...")
                self.release()
            return None

        self.fail_streak = 0
        self.frames_received += 1
        if now == 0.0:
            now = time.perf_counter()
        if self._last_t is not None and now > self._last_t:
            inst_fps = 1.0 / (now - self._last_t)
            self.fps_measured = 0.85 * self.fps_measured + 0.15 * inst_fps if self.fps_measured > 0 else inst_fps
        self._last_t = now
        return frame

    def release(self) -> None:
        global _ACTIVE_MANAGER, _LAST_RELEASE_T
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None
            _LAST_RELEASE_T = time.perf_counter()
        if _ACTIVE_MANAGER is self:
            _ACTIVE_MANAGER = None
        self.index = None
