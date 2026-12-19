"""Stability tests (threads, hooks, shutdown, logging) and platform-compatibility tests
(HackerRank, CodeTantra, Mercer Mettl, Safe Exam Browser)."""

from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform != "win32":
    sys.modules.setdefault("winreg", types.ModuleType("winreg"))

import keyboard
from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication

import assessment_guard as ag
import hotkey as hotkey_mod

_APP = QApplication.instance() or QApplication([])
_TEST_LOG = Path(tempfile.gettempdir()) / "assessment_guard_test.log"


def pump(predicate, timeout=5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _APP.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class SlowWorker(QObject):
    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, seconds: float, tag: str = "") -> None:
        super().__init__()
        self.seconds, self.tag = seconds, tag

    @pyqtSlot()
    def run(self) -> None:
        time.sleep(self.seconds)
        self.finished.emit({"tag": self.tag})


def make_controller(test: unittest.TestCase):
    import main
    from settings import SettingsManager
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    for target, kwargs in (("settings.is_start_with_windows_enabled", {"return_value": False}),
                           ("hotkey.keyboard.parse_hotkey", {"return_value": ()})):
        p = patch(target, **kwargs)
        p.start()
        test.addCleanup(p.stop)
    controller = main.AnswerOverlayController(_APP, SettingsManager(Path(tmp.name) / "s.json"))
    test.addCleanup(controller._overlay.close)
    return main, controller


class FakeKeyboard:
    """Records add/remove so we can verify hooks are installed, refreshed and removed."""

    def __init__(self) -> None:
        self.live: dict[int, str] = {}
        self.added = 0
        self.removed = 0
        self._next = 1

    def add_hotkey(self, combo, callback, *a, **k):
        self.added += 1
        hid = self._next
        self._next += 1
        self.live[hid] = combo
        return hid

    def remove_hotkey(self, hid):
        self.removed += 1
        if hid not in self.live:
            raise KeyError(hid)
        del self.live[hid]


class JobLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.main, self.c = make_controller(self)

    def test_job_refs_released_after_finish(self) -> None:
        got = []
        self.c._run_worker(SlowWorker(0.05, "a"), lambda r: got.append(r["tag"]))
        self.assertEqual(len(self.c._jobs), 1)
        self.assertTrue(pump(lambda: not self.c._jobs))
        self.assertEqual(got, ["a"])

    def test_overlapping_jobs_each_keep_their_own_refs(self) -> None:
        got = []
        self.c._run_worker(SlowWorker(0.3, "first"), lambda r: got.append(r["tag"]))
        self.c._run_worker(SlowWorker(0.3, "second"), lambda r: got.append(r["tag"]))
        self.assertEqual(len(self.c._jobs), 2)  # old design kept only the newest one
        self.assertTrue(pump(lambda: not self.c._jobs))
        self.assertCountEqual(got, ["first", "second"])

    def test_wait_for_jobs_times_out_then_completes(self) -> None:
        self.c._run_worker(SlowWorker(0.6), lambda r: None)
        self.assertFalse(self.c._wait_for_jobs(50))
        self.assertTrue(self.c.has_running_jobs())
        self.assertTrue(self.c._wait_for_jobs(5000))
        self.assertTrue(pump(lambda: not self.c._jobs))

    def test_shutdown_waits_for_all_running_requests(self) -> None:
        fk = FakeKeyboard()
        with patch.object(keyboard, "add_hotkey", fk.add_hotkey), patch.object(keyboard, "remove_hotkey", fk.remove_hotkey):
            self.c.start()
            self.c._run_worker(SlowWorker(0.3, "x"), lambda r: None)
            self.c._run_worker(SlowWorker(0.3, "y"), lambda r: None)
            self.c.shutdown()
        self.assertFalse(self.c.has_running_jobs())
        self.assertEqual(fk.live, {})  # every hook removed

    def test_has_running_jobs_survives_deleted_thread(self) -> None:
        dead = MagicMock(spec=QThread)
        dead.isRunning.side_effect = RuntimeError("wrapped C/C++ object has been deleted")
        self.c._jobs[dead] = QObject()
        self.assertFalse(self.c.has_running_jobs())
        self.assertNotIn(dead, self.c._jobs)


class HookTests(unittest.TestCase):
    def setUp(self) -> None:
        self.main, self.c = make_controller(self)
        self.fk = FakeKeyboard()
        for name, fn in (("add_hotkey", self.fk.add_hotkey), ("remove_hotkey", self.fk.remove_hotkey)):
            p = patch.object(keyboard, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def test_start_installs_every_documented_hotkey(self) -> None:
        self.c.start()
        self.addCleanup(self.c.shutdown)
        combos = set(self.fk.live.values())
        for expected in ("alt+1", "alt+2", "alt+s", "alt+c", "alt+e", "alt+p", "alt+l", "alt+h", "alt+b", "alt+7", "esc"):
            self.assertIn(expected, combos)

    def test_refresh_reinstalls_all_hooks_without_duplicates(self) -> None:
        self.c.start()
        self.addCleanup(self.c.shutdown)
        before = sorted(self.fk.live.values())
        for _ in range(3):
            self.c._refresh_hooks()
        self.assertEqual(sorted(self.fk.live.values()), before)  # same set, no leaks

    def test_paused_manager_stays_unhooked_after_refresh(self) -> None:
        self.c.start()
        self.addCleanup(self.c.shutdown)
        self.c.toggle_pause()
        self.c._refresh_hooks()
        self.assertNotIn("alt+1", self.fk.live.values())  # main hotkey stays off while paused

    def test_heartbeat_refreshes_after_sleep_or_age(self) -> None:
        self.c._refresh_hooks = MagicMock()
        self.c._heartbeat()
        self.c._refresh_hooks.assert_not_called()          # normal tick
        self.c._last_heartbeat -= 120                       # PC slept / locked for 2 minutes
        self.c._heartbeat()
        self.assertEqual(self.c._refresh_hooks.call_count, 1)
        self.c._last_hook_refresh -= 400                    # 5-minute safety refresh
        self.c._heartbeat()
        self.assertEqual(self.c._refresh_hooks.call_count, 2)

    def test_altgr_does_not_fire_hotkeys(self) -> None:
        with patch.object(keyboard, "is_pressed", return_value=True):
            self.assertTrue(self.main.AnswerOverlayController._altgr_conflict("alt+7"))
            self.assertFalse(self.main.AnswerOverlayController._altgr_conflict("ctrl+alt+v"))
            sig = MagicMock()
            self.c._make_hook(sig, "alt+7", False)()
            sig.emit.assert_not_called()
        with patch.object(keyboard, "is_pressed", return_value=False):
            sig = MagicMock()
            self.c._make_hook(sig, "alt+7", False)()
            sig.emit.assert_called_once()

    def test_hook_callback_never_raises_into_keyboard_thread(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(self.main, "error_log_path", return_value=Path(tmp) / "error.log"), \
             patch.object(keyboard, "is_pressed", return_value=False):
            sig = MagicMock()
            sig.emit.side_effect = RuntimeError("boom")
            self.c._make_hook(sig, "alt+1", False)()          # must not raise
            self.c._make_hook(sig, "alt+1", True)()           # paused-aware path too
            self.assertIn("boom", (Path(tmp) / "error.log").read_text(encoding="utf-8"))


class ManagerRefreshTests(unittest.TestCase):
    def test_refresh_reregisters_and_respects_state(self) -> None:
        fk = FakeKeyboard()
        with patch.object(keyboard, "add_hotkey", fk.add_hotkey), patch.object(keyboard, "remove_hotkey", fk.remove_hotkey), \
             patch.object(hotkey_mod.keyboard, "parse_hotkey", return_value=()):
            m = hotkey_mod.GlobalHotkeyManager(lambda: None, "alt+1")
            m.refresh()
            self.assertEqual(fk.live, {})                    # not started -> nothing registered
            m.start()
            m.refresh(); m.refresh()
            self.assertEqual(list(fk.live.values()), ["alt+1"])
            m.pause(); m.refresh()
            self.assertEqual(fk.live, {})
            m.resume()
            self.assertEqual(list(fk.live.values()), ["alt+1"])

    def test_refresh_survives_registration_failure(self) -> None:
        with patch.object(hotkey_mod.keyboard, "parse_hotkey", return_value=()), \
             patch.object(hotkey_mod.keyboard, "add_hotkey", side_effect=[1, OSError("hook failed")]), \
             patch.object(hotkey_mod.keyboard, "remove_hotkey"):
            m = hotkey_mod.GlobalHotkeyManager(lambda: None, "alt+1")
            m.start()
            m.refresh()  # must not raise


class CrashLoggingTests(unittest.TestCase):
    def test_logging_works_without_stderr_and_installs_hooks(self) -> None:
        import main
        saved = (sys.excepthook, threading.excepthook, sys.unraisablehook, sys.stderr)
        self.addCleanup(lambda: (setattr(sys, "excepthook", saved[0]), setattr(threading, "excepthook", saved[1]),
                                 setattr(sys, "unraisablehook", saved[2]), setattr(sys, "stderr", saved[3]),
                                 faulthandler.disable()))
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "error.log"
            with patch.object(main, "error_log_path", return_value=log):
                sys.stderr = None  # exactly what a windowed (console=False) exe has
                main.install_crash_guard()
                try:
                    raise ValueError("kaboom")
                except ValueError:
                    main.log_unexpected(*sys.exc_info())
                self.assertIn("kaboom", log.read_text(encoding="utf-8"))
                self.assertTrue((Path(tmp) / "fatal.log").exists())
                self.assertIs(sys.excepthook, main.log_unexpected)
                sys.__stderr__ and None
            self.addCleanup(lambda: main._FAULT_LOG_HANDLE and main._FAULT_LOG_HANDLE.close())


class AuditRegressionTests(unittest.TestCase):
    """One test per bug found in the final audit. Each fails on the previous code."""

    def test_compression_failure_becomes_screen_capture_error(self) -> None:
        import capture
        fake = MagicMock()
        fake.monitors = [{"left": 0, "top": 0, "width": 10, "height": 10}] * 2
        fake.grab.return_value = types.SimpleNamespace(size=(10, 10), rgb=b"\x00" * 300)
        ctx = MagicMock(); ctx.__enter__.return_value = fake
        with patch.object(capture.mss, "MSS", return_value=ctx), \
             patch.object(capture, "compress_image_to_jpeg", side_effect=MemoryError("no memory")):
            with self.assertRaises(capture.ScreenCaptureError):
                capture.capture_screen_bytes(monitor="primary")

    def test_any_capture_failure_releases_the_busy_flag_at_every_call_site(self) -> None:
        main, c = make_controller(self)
        sites = ("_capture_and_start_worker", "_capture_page", "_capture_and_solve_code", "_capture_and_fix_error")
        with patch.object(main, "capture_screen_data_url", side_effect=ValueError("PIL exploded")):
            for name in sites:
                with self.subTest(site=name):
                    c._guard = guard([])           # no exam software
                    c._in_flight = True
                    getattr(c, name)()
                    self.assertFalse(c._in_flight, f"{name} left the app stuck busy")

    def test_watchdog_releases_a_stuck_busy_flag(self) -> None:
        main, c = make_controller(self)
        with tempfile.TemporaryDirectory() as tmp, patch.object(main, "error_log_path", return_value=Path(tmp) / "e.log"):
            c._in_flight = True
            c._heartbeat()                                   # just started: leave it alone
            self.assertTrue(c._in_flight)
            c._in_flight_since -= 30                         # stuck for 30 s, nothing running
            c._heartbeat()
            self.assertFalse(c._in_flight)
            self.assertIn("The last request did not finish", c._overlay._answer_label.text())
            self.assertIn("watchdog", (Path(tmp) / "e.log").read_text(encoding="utf-8"))

    def test_watchdog_does_not_interrupt_a_real_running_request(self) -> None:
        main, c = make_controller(self)
        c._in_flight = True
        c._run_worker(SlowWorker(0.4), lambda r: None)
        c._in_flight_since -= 30
        c._heartbeat()
        self.assertTrue(c._in_flight)                        # a request thread is alive: not stuck
        self.assertTrue(pump(lambda: not c._jobs))

    def test_settings_refresh_models_failure_shows_warning_instead_of_crashing(self) -> None:
        import settings
        from ai_client import AIClientError
        from settings import AppSettings, SettingsDialog, SettingsManager
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        p = patch("settings.is_start_with_windows_enabled", return_value=False); p.start(); self.addCleanup(p.stop)
        p = patch("hotkey.keyboard.parse_hotkey", return_value=()); p.start(); self.addCleanup(p.stop)
        dlg = SettingsDialog(SettingsManager(Path(tmp.name) / "s.json"), AppSettings(provider="gemini"))
        self.addCleanup(dlg.close)
        dlg._api_key_input.setText("AIzaFakeKeyForTest1234567890")
        with patch.object(settings, "list_provider_models", side_effect=AIClientError("Invalid API key")), \
             patch.object(settings.QMessageBox, "warning") as warn:
            dlg._on_refresh_models()
        warn.assert_called_once()
        self.assertIn("Invalid API key", warn.call_args.args[2])
        self.assertTrue(dlg._refresh_models_btn.isEnabled())   # button is usable again

    def test_credential_store_errors_do_not_break_requests(self) -> None:
        import settings
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        p = patch("settings.is_start_with_windows_enabled", return_value=False); p.start(); self.addCleanup(p.stop)
        m = settings.SettingsManager(Path(tmp.name) / "s.json")
        with patch.object(settings.keyring, "get_password", side_effect=OSError("credential store unavailable")):
            self.assertIsInstance(m.get_api_key("gemini"), str)      # no exception

    def test_hotkey_callback_error_cannot_reach_the_keyboard_thread(self) -> None:
        with patch.object(hotkey_mod.keyboard, "parse_hotkey", return_value=()):
            m = hotkey_mod.GlobalHotkeyManager(lambda: (_ for _ in ()).throw(RuntimeError("boom")), "alt+1")
            m._handle_trigger()                                       # must not raise


def guard(processes=(), windows=(), windowed=()):
    return ag.AssessmentGuard(lambda: list(processes), lambda: list(windows), extra_keywords=(),
                              cache_seconds=0, windowed_process_provider=lambda: list(windowed), log_file=_TEST_LOG)


class PlatformCompatibilityTests(unittest.TestCase):
    def test_safe_exam_browser_versions(self) -> None:
        for name in ("SafeExamBrowser.exe", "SafeExamBrowser.Client.exe", "SafeExamBrowser.Runtime.exe",
                     "SebWindowsClient.exe", "seb.exe"):
            with self.subTest(name=name):
                self.assertTrue(guard([name]).check().blocked)
        self.assertFalse(guard(["SafeExamBrowser.Service.exe"]).check().blocked)

    def test_mercer_mettl(self) -> None:
        self.assertTrue(guard(["MettlSecureBrowser.exe"]).check().blocked)
        for title in ("Mercer | Mettl - Assessment", "Mettl Assessments - Google Chrome"):
            self.assertTrue(guard([], [title]).check().blocked, title)

    def test_codetantra(self) -> None:
        self.assertTrue(guard([], ["CodeTantra - Exam - Google Chrome"]).check().blocked)
        self.assertFalse(guard([], ["CodeTantra Practice Labs - Google Chrome"]).check().blocked)
        self.assertTrue(guard(["codetantra sea.exe"]).check().blocked)         # secure exam app
        self.assertFalse(guard(["codetantra.exe"], windowed=["codetantra.exe"]).check().blocked)  # other CodeTantra program

    def test_hackerrank_practice_vs_test(self) -> None:
        self.assertFalse(guard([], ["Practice - HackerRank"]).check().blocked)
        self.assertFalse(guard([], ["Interview Preparation Kit | HackerRank"]).check().blocked)
        self.assertTrue(guard([], ["Acme Python Test | HackerRank"]).check().blocked)

    def test_unrelated_tools_with_similar_names_are_not_blocked(self) -> None:
        # meazure.exe is a screen-ruler utility; only "Meazure Learning" pages are proctoring.
        self.assertFalse(guard(["meazure.exe"], windowed=["meazure.exe"]).check().blocked)
        self.assertFalse(guard([], ["Meazure - On-screen ruler"]).check().blocked)
        self.assertTrue(guard([], ["Meazure Learning - Exam"]).check().blocked)
        for title in ("LeetCode", "W3Schools SQL Tutorial", "GeeksforGeeks", "Kaggle", "Notepad", "main.py - VS Code"):
            self.assertFalse(guard(["chrome.exe", "code.exe"], [title]).check().blocked, title)


if __name__ == "__main__":
    unittest.main(verbosity=2)
