"""Speaks coaching tips aloud offline (pyttsx3 / espeak-ng) on a background thread so the video never stalls."""
import os
import queue
import threading
import time
from typing import Dict, Optional


class VoiceNarrator:
    """Thread-safe offline TTS narrator compatible with Ubuntu 22.04 (espeak-ng) & Windows."""

    def __init__(self, rate: int = 170, volume: float = 1.0) -> None:
        self.rate = rate
        self.volume = volume
        self.muted = False
        self._q: "queue.Queue[Optional[str]]" = queue.Queue()
        self._stop = threading.Event()
        self._last_spoken: Dict[str, float] = {}
        self._thread = threading.Thread(target=self._worker, name="gui-voice-narrator", daemon=True)
        self._thread.start()

    def _worker(self) -> None:
        engine = None
        try:
            if os.name == "nt":
                try:
                    import pythoncom
                    pythoncom.CoInitialize()
                except Exception:
                    pass
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            engine.setProperty("volume", self.volume)
        except Exception as exc:
            print(f"[VoiceNarrator] Offline speech unavailable: {exc}")
            return

        while not self._stop.is_set():
            try:
                text = self._q.get(timeout=0.15)
            except queue.Empty:
                continue
            if text is None:
                break
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception as exc:
                print(f"[VoiceNarrator] Playback error: {exc}")

        try:
            if engine is not None:
                engine.stop()
        except Exception:
            pass

    def speak(self, text: str, force: bool = False, repeat_cooldown: float = 8.0) -> None:
        if self.muted or not text:
            return
        now = time.perf_counter()
        if not force and (now - self._last_spoken.get(text, -1e9)) < repeat_cooldown:
            return
        self._last_spoken[text] = now
        if force:
            try:
                while True:
                    self._q.get_nowait()
            except queue.Empty:
                pass
        self._q.put(text)

    def shutdown(self) -> None:
        self._stop.set()
        self._q.put(None)
        self._thread.join(timeout=1.5)
