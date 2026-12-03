# -*- coding: utf-8 -*-
"""
WETRAT POSTURE COACH - MAIN DESKTOP APPLICATION ROUTER
======================================================
- Enables `faulthandler` and installs an Ubuntu X11 `libXft` non-BMP glyph
  sanitizer on Tkinter widgets so supplemental emojis never trigger a C-level
  segmentation fault.
- Coordinates Patient & Doctor authentication, exercise screens, voice tips,
  CSV patient tagging, and the live remote dashboard server.
"""
from __future__ import annotations
import core.runtime_config  # loads config.yaml & --synthetic mode

import faulthandler
import os
import sys
import tkinter as tk
from typing import Any, Dict, Optional

faulthandler.enable()

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)
os.chdir(APP_DIR)


# ---------------------------------------------------------------------------
# Ubuntu 22.04 X11 / libXft Segfault Guard (strips U+10000+ color emojis)
# ---------------------------------------------------------------------------
def _strip_non_bmp(val: Any) -> Any:
    if isinstance(val, str):
        return "".join(ch for ch in val if ord(ch) <= 0xFFFF)
    return val


_ORIG_WIDGET_INIT = tk.Widget.__init__
_ORIG_MISC_CONFIGURE = tk.Misc.configure


def _safe_widget_init(self, master, widgetName, cnf=None, kw=None, extra=()):
    if isinstance(cnf, dict) and "text" in cnf:
        cnf = dict(cnf)
        cnf["text"] = _strip_non_bmp(cnf["text"])
    if isinstance(kw, dict) and "text" in kw:
        kw = dict(kw)
        kw["text"] = _strip_non_bmp(kw["text"])
    return _ORIG_WIDGET_INIT(self, master, widgetName, cnf=cnf, kw=kw, extra=extra)


def _safe_misc_configure(self, cnf=None, **kw):
    if isinstance(cnf, dict) and "text" in cnf:
        cnf = dict(cnf)
        cnf["text"] = _strip_non_bmp(cnf["text"])
    if "text" in kw:
        kw["text"] = _strip_non_bmp(kw["text"])
    return _ORIG_MISC_CONFIGURE(self, cnf=cnf, **kw)


tk.Widget.__init__ = _safe_widget_init
tk.Misc.configure = _safe_misc_configure
tk.Misc.config = _safe_misc_configure


from core.live_telemetry_bridge import TELEMETRY_BRIDGE, install_pose_detector_hook
from core.remote_server import REMOTE_SHARE_MANAGER
from gui.doctor_storage import set_active_patient, stamp_untagged_csv_rows
from gui.screen_role import RoleSelectionScreen
from gui.screen_auth import PatientAuthScreen
from gui.screen_dashboard import PatientDashboardScreen
from gui.screen_training import TrainingScreen
from gui.screen_squat_training import SquatTrainingScreen
from gui.screen_plank_training import PlankTrainingScreen
from gui.screen_walking_training import WalkingTrainingScreen
from gui.screen_doctor_auth import DoctorAuthScreen
from gui.screen_doctor_dashboard import DoctorDashboardScreen


class _NullNarrator:
    def say(self, *_args, **_kwargs):
        pass

    def speak(self, *_args, **_kwargs):
        pass

    def close(self):
        pass


def _init_narrator():
    for mod_path in ("gui.voice_narrator", "core.voice_narrator", "voice_narrator"):
        try:
            mod = __import__(mod_path, fromlist=["VoiceNarrator"])
            cls = getattr(mod, "VoiceNarrator", None)
            if cls is not None:
                return cls()
        except Exception:
            continue
    return _NullNarrator()


class WetratGuiApp(tk.Tk):
    """Primary Tkinter window controller for WETRAT Posture Coach."""

    def __init__(self) -> None:
        super().__init__()
        self.title("WETRAT Posture Coach")
        self.geometry("1360x820")
        self.minsize(1120, 700)
        self.configure(bg="#0B1120")

        install_pose_detector_hook()

        self.narrator = _init_narrator()
        self.current_screen: Optional[tk.Frame] = None
        self.active_patient: Optional[Dict[str, Any]] = None

        self.container = tk.Frame(self, bg="#0B1120")
        self.container.pack(fill="both", expand=True)

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_role_screen()

    def speak_tip(self, text: str) -> None:
        msg = (text or "").strip()
        if not msg:
            return
        try:
            if hasattr(self.narrator, "say"):
                self.narrator.say(msg)
            elif hasattr(self.narrator, "speak"):
                self.narrator.speak(msg)
        except Exception:
            pass

    def _switch_screen(self, new_screen: tk.Frame) -> None:
        if self.current_screen is not None:
            try:
                if hasattr(self.current_screen, "on_hide"):
                    self.current_screen.on_hide()
                self.current_screen.destroy()
            except Exception:
                pass
        self.current_screen = new_screen
        self.current_screen.pack(fill="both", expand=True)

    def _track_patient(self, user_data: Optional[Dict[str, Any]]) -> None:
        if isinstance(user_data, dict) and user_data.get("username"):
            self.active_patient = user_data
            set_active_patient(user_data)
            TELEMETRY_BRIDGE.set_patient(user_data)
            TELEMETRY_BRIDGE.set_logged_in(True)
            stamp_untagged_csv_rows(str(user_data["username"]))

    def show_role_screen(self) -> None:
        TELEMETRY_BRIDGE.set_logged_in(False)
        stamp_untagged_csv_rows()
        self._switch_screen(RoleSelectionScreen(self.container, self))

    def show_auth_screen(self) -> None:
        TELEMETRY_BRIDGE.set_logged_in(False)
        self._switch_screen(PatientAuthScreen(self.container, self))

    def show_doctor_auth(self) -> None:
        stamp_untagged_csv_rows()
        self._switch_screen(DoctorAuthScreen(self.container, self))

    def show_doctor_dashboard(self, doctor_data: Optional[Dict[str, Any]] = None) -> None:
        stamp_untagged_csv_rows()
        self._switch_screen(DoctorDashboardScreen(self.container, self, doctor_data))

    def show_dashboard(self, user_data: Optional[Dict[str, Any]] = None) -> None:
        self._track_patient(user_data or self.active_patient)
        TELEMETRY_BRIDGE.set_exercise_mode(active=False, exercise_name="Dashboard Standby")
        self._switch_screen(PatientDashboardScreen(self.container, self, user_data or self.active_patient))

    def show_training(self, user_data: Optional[Dict[str, Any]] = None) -> None:
        self._track_patient(user_data or self.active_patient)
        TELEMETRY_BRIDGE.set_exercise_mode(active=True, exercise_name="Single-Leg Stance")
        self._switch_screen(TrainingScreen(self.container, self, user_data or self.active_patient))

    def show_squat_training(self, user_data: Optional[Dict[str, Any]] = None) -> None:
        self._track_patient(user_data or self.active_patient)
        TELEMETRY_BRIDGE.set_exercise_mode(active=True, exercise_name="Bodyweight Squat")
        self._switch_screen(SquatTrainingScreen(self.container, self, user_data or self.active_patient))

    def show_plank_training(self, user_data: Optional[Dict[str, Any]] = None) -> None:
        self._track_patient(user_data or self.active_patient)
        TELEMETRY_BRIDGE.set_exercise_mode(active=True, exercise_name="Plank Hold")
        self._switch_screen(PlankTrainingScreen(self.container, self, user_data or self.active_patient))

    def show_walking_training(self, user_data: Optional[Dict[str, Any]] = None) -> None:
        self._track_patient(user_data or self.active_patient)
        TELEMETRY_BRIDGE.set_exercise_mode(active=True, exercise_name="Walking Posture")
        self._switch_screen(WalkingTrainingScreen(self.container, self, user_data or self.active_patient))

    def _on_close(self) -> None:
        TELEMETRY_BRIDGE.set_logged_in(False)
        REMOTE_SHARE_MANAGER.stop_cloudflare_tunnel()
        REMOTE_SHARE_MANAGER.stop_server()
        stamp_untagged_csv_rows()
        if self.current_screen is not None:
            try:
                if hasattr(self.current_screen, "on_hide"):
                    self.current_screen.on_hide()
                self.current_screen.destroy()
            except Exception:
                pass
        try:
            self.narrator.close()
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    app = WetratGuiApp()
    app.mainloop()
