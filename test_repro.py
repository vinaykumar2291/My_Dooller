"""Reproductions of the defects found while reading the code. Run against orig/ and the fixed tree."""
import sys, time, types
from unittest import mock
import pytest


# ---- A: capture must work with the oldest mss that requirements.txt allows -------------------
def test_capture_works_with_mss_without_MSS_class(monkeypatch):
    import mss, capture
    from PIL import Image

    class FakeShot:
        size = (2, 2); rgb = bytes(12)
    class FakeSct:
        monitors = [{"left": 0, "top": 0, "width": 2, "height": 2}, {"left": 0, "top": 0, "width": 2, "height": 2}]
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def grab(self, mon): return FakeShot()
    fake = types.SimpleNamespace(mss=lambda: FakeSct())   # what mss 9.x exposes (no .MSS)
    monkeypatch.setattr(capture, "mss", fake)
    data = capture.capture_screen_bytes(monitor="primary")
    assert data[:2] == b"\xff\xd8"


# ---- B: one bad hotkey registration must not abort startup -----------------------------------
def _controller(qapp, tmp_path, monkeypatch):
    import main
    from settings import SettingsManager
    monkeypatch.setenv("APPDATA", str(tmp_path)); monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    mgr = SettingsManager.__new__(SettingsManager)
    return main, mgr

def test_install_hooks_survives_registration_error(qapp, tmp_path, monkeypatch):
    import main
    monkeypatch.setenv("APPDATA", str(tmp_path)); monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    calls = []
    def add_hotkey(combo, cb, *a, **k):
        calls.append(combo)
        if combo == "alt+s":
            raise ValueError("cannot map alt+s")
        return object()
    monkeypatch.setattr(main.keyboard, "add_hotkey", add_hotkey)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    ctl = main.AnswerOverlayController.__new__(main.AnswerOverlayController)
    ctl._esc_hook = ctl._exit_hook = None; ctl._extra_hooks = []
    from settings import AppSettings
    ctl._settings = AppSettings()
    ctl._make_hook = lambda *a, **k: (lambda: None)
    ctl._code_triggered = ctl._page_triggered = ctl._clear_pages_triggered = object()
    ctl._paste_triggered = ctl._fix_triggered = ctl._hide_triggered = ctl._dim_triggered = object()
    ctl._escape_triggered = ctl._exit_triggered = object()
    ctl._install_hooks()                      # must not raise
    assert "alt+e" in calls and "alt+p" in calls   # hooks AFTER the failing one still registered


# ---- C: a request whose thread never returns must release the busy flag ----------------------
def test_hung_request_releases_busy_flag(qapp, tmp_path, monkeypatch):
    import main
    from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
    monkeypatch.setenv("APPDATA", str(tmp_path)); monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from settings import SettingsManager
    class Mgr(SettingsManager):
        def __init__(self): pass
        def load(self):
            from settings import AppSettings; return AppSettings()
        def get_api_key(self, p): return "k"
        def save(self, s): pass
    ctl = main.AnswerOverlayController(qapp, Mgr())
    release = {"go": False}
    class Hung(QObject):
        finished = pyqtSignal(dict); failed = pyqtSignal(str)
        @pyqtSlot()
        def run(self):
            while not release["go"]: time.sleep(0.05)
    ctl._in_flight = True
    ctl._run_worker(Hung(), ctl._on_analysis_finished)
    try:
        # pretend 300 s passed (longer than any configured request timeout)
        now = time.monotonic() + 300
        ctl._recover_stuck_request(now)
        assert ctl._in_flight is False, "busy flag stays set while a hung thread is running"
    finally:
        release["go"] = True; ctl._wait_for_jobs(2000)


# ---- D: custom shortcuts saved in Settings must actually be used -----------------------------
def test_settings_hotkeys_are_registered(qapp, tmp_path, monkeypatch):
    import main
    from settings import AppSettings
    monkeypatch.setenv("APPDATA", str(tmp_path)); monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    registered = []
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: registered.append(c) or object())
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    s = AppSettings(); s.hotkeys = dict(s.hotkeys); s.hotkeys["code"] = "alt+9"
    ctl = main.AnswerOverlayController.__new__(main.AnswerOverlayController)
    ctl._esc_hook = ctl._exit_hook = None; ctl._extra_hooks = []; ctl._settings = s
    ctl._make_hook = lambda *a, **k: (lambda: None)
    for n in ("_code_triggered","_page_triggered","_clear_pages_triggered","_paste_triggered","_fix_triggered",
              "_hide_triggered","_dim_triggered","_escape_triggered","_exit_triggered"):
        setattr(ctl, n, object())
    ctl._install_hooks()
    assert "alt+9" in registered, f"custom code hotkey ignored; registered={registered}"
