"""Tests config.yaml loading and the synthetic camera that lets the demo run with no webcam."""
import glob
import math
import os
import sys

import cv2
import numpy as np
import pytest

from conftest import SRC_DIR, FakeSpeech
from core import settings

EXAMPLE = os.path.join(SRC_DIR, "config.example.yaml")


@pytest.fixture(scope="module")
def rc():
    # Importing runtime_config changes the working folder to src/ (that is how the app
    # finds its files); put it back so the other tests keep writing to their temp folder.
    cwd = os.getcwd()
    import core.runtime_config as module
    os.chdir(cwd)
    return module


def leaf_keys(cfg, prefix=""):
    for key, val in cfg.items():
        if isinstance(val, dict):
            yield from leaf_keys(val, prefix + key + ".")
        else:
            yield prefix + key


def test_config_loading(monkeypatch):
    cfg = settings.load_config(EXAMPLE)
    assert cfg["camera"]["synthetic_mode"] is False
    assert cfg["exercises"]["squat"]["target_depth_deg"] == 80.0
    assert settings.load_config("does_not_exist.yaml") == {}

    text = open(EXAMPLE).read().lower()   # the shipped example must hold no secrets
    assert not any(word in text for word in ("api_key", "password", "token", "secret"))

    # Every key in the example config is read somewhere in src/ (no settings that do nothing).
    code = "".join(open(p).read() for p in glob.glob(os.path.join(SRC_DIR, "**", "*.py"), recursive=True))
    unused = [k for k in leaf_keys(cfg) if f'setting("{k}"' not in code]
    assert unused == []

    monkeypatch.setattr(settings, "CONFIG", cfg)
    assert settings.setting("exercises.plank.min_set_sec", 9.9) == 2.0
    assert settings.setting("exercises.plank.no_such_key", 9.9) == 9.9   # missing key -> default

    monkeypatch.setitem(sys.modules, "yaml", None)   # without PyYAML the fallback parser is used
    assert settings.load_config(EXAMPLE) == cfg


def test_synthetic_demo_counts_squat_reps(rc, monkeypatch):
    # The fake webcam opens and gives 640x480 frames.
    monkeypatch.setattr(cv2, "VideoCapture", cv2.VideoCapture)   # restored after the test
    rc._install_synthetic_camera()
    cap = cv2.VideoCapture(0)
    ok, frame = cap.read()
    assert cap.isOpened() and ok and frame.shape == (480, 640, 3)
    cap.release()

    # The real MediaPipe detector and squat coach count one rep per animation cycle, as in the
    # app's demo (fixed frames at 30 fps instead of the clock, so the result is repeatable).
    import single_leg_stance_coach as base
    import squat_coach as sq

    detector = base.PoseDetector()
    session = sq.SquatSession(FakeSpeech(), sq.SquatCsvRecorder("squat_trials.csv"))
    frames_per_rep = 96                                   # 3.2 s at 30 fps, as in the app
    found = 0
    for i in range(3 * frames_per_rep + 10):
        phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * i / frames_per_rep))
        frame = np.full((480, 640, 3), (242, 238, 235), dtype=np.uint8)
        rc.draw_synthetic_person(frame, phase)
        pf = detector.detect(cv2.flip(frame, 1), i / 30.0)   # the app mirrors the frame too
        found += pf is not None
        session.update(pf, 1 / 30.0)
    assert found == 3 * frames_per_rep + 10                # the person is never lost
    assert session.rep_count == 3
