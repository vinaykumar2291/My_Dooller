"""Tests for assessment_guard: CodeTantra SEA vs browser practice, URL awareness, restore after
closing exam software, and diagnostics / log accuracy."""

from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform != "win32":
    sys.modules.setdefault("winreg", types.ModuleType("winreg"))

import assessment_guard as ag

_LOG = Path(tempfile.gettempdir()) / "assessment_guard_diag_test.log"


def make(processes=(), titles=(), windowed=(), urls=None, log=None, clock=None, cache=0):
    """titles: list of str or (str, hwnd). urls: {hwnd: url}."""
    infos = []
    for t in titles:
        title, hwnd = (t, 0) if isinstance(t, str) else t
        infos.append(ag.WindowInfo(1, title, 800, 600, hwnd))
    kwargs = {}
    if clock:
        kwargs["clock"] = clock
    return ag.AssessmentGuard(
        process_provider=lambda: list(processes), window_info_provider=lambda: list(infos),
        extra_keywords=(), cache_seconds=cache, windowed_process_provider=lambda: list(windowed),
        log_file=log or _LOG, url_provider=(lambda h: (urls or {}).get(h)), **kwargs)


class CodeTantraTests(unittest.TestCase):
    def test_sea_is_detected_as_a_secure_exam_application(self) -> None:
        for name in ("codetantra sea.exe", "CodeTantra SEA.exe", "CodeTantra_SEA.exe", "CodeTantraSEA.exe",
                     "codetantra-sea.exe"):
            with self.subTest(name=name):
                d = make([name]).check()  # no window needed: the program itself is the exam client
                self.assertTrue(d.blocked)
                self.assertEqual((d.category, d.kind), ("secure-exam-app", "process"))
                self.assertIn("secure exam application is running", d.reason)
                self.assertIn(name.lower(), d.reason.lower())

    def test_other_codetantra_programs_are_not_exam_software(self) -> None:
        for name in ("codetantra.exe", "codetantra-launcher.exe", "codetantra sea updater.exe",
                     "CodeTantraSEA.Service.exe"):
            with self.subTest(name=name):
                self.assertFalse(make([name], windowed=[name]).check().blocked)

    def test_browser_practice_pages_work(self) -> None:
        titles = ["CodeTantra - Practice Lab - Google Chrome", "Dashboard - CodeTantra - Microsoft Edge",
                  "CodeTantra | Lab Problems", "Python Programming - CodeTantra", "CodeTantra Learning Platform"]
        for title in titles:
            with self.subTest(title=title):
                self.assertFalse(make(["chrome.exe"], [title]).check().blocked)

    def test_codetantra_exam_wording_still_blocks(self) -> None:
        for title in ("CodeTantra - Exam Hall", "Secure Exam | CodeTantra", "CodeTantra Assessment - Chrome"):
            with self.subTest(title=title):
                d = make([], [title]).check()
                self.assertTrue(d.blocked)
                self.assertEqual(d.category, "assessment-page")


class UrlAwarenessTests(unittest.TestCase):
    def test_classify_url(self) -> None:
        cases = {
            "https://www.hackerrank.com/test/abc123/questions": "assessment",
            "https://hackerrank.com/tests/xyz": "assessment",
            "https://www.hackerrank.com/challenges/simple-array-sum/problem?isFullScreen=true": "practice",
            "https://www.hackerrank.com/domains/sql": "practice",
            "https://www.hackerrank.com/dashboard": "practice",
            "https://www.hackerrank.com/interview/interview-preparation-kit": "practice",
            "www.hackerrank.com/test/abc": "assessment",
            "https://www.hackerearth.com/practice/algorithms/": "practice",
            "https://www.hackerrank.com/": None,
            "https://example.com/test/1": None,
            "": None, None: None, "http://[bad": None,
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(ag.classify_url(url), expected)

    def test_practice_url_allows_untitled_hackerrank_page(self) -> None:
        g = make([], [("Simple Array Sum | HackerRank", 7)], urls={7: "https://www.hackerrank.com/challenges/simple-array-sum/problem"})
        self.assertFalse(g.check().blocked)
        self.assertIn("practice URL", g.check().ignored[0])

    def test_test_url_blocks_even_with_practice_looking_title(self) -> None:
        url = "https://www.hackerrank.com/test/abc123/questions/1?token=SECRET#frag"
        d = make([], [("Practice Round | HackerRank", 9)], urls={9: url}).check()
        self.assertTrue(d.blocked)
        self.assertEqual(d.category, "assessment-page-url")
        self.assertIn("hackerrank.com/test/abc123/questions/1", d.reason)
        self.assertNotIn("SECRET", d.reason)  # query strings can hold tokens; never shown or logged

    def test_unreadable_url_falls_back_to_title_rules(self) -> None:
        self.assertTrue(make([], [("Acme Python Test | HackerRank", 5)], urls={}).check().blocked)
        self.assertFalse(make([], [("Practice - HackerRank", 5)], urls={}).check().blocked)

    def test_url_provider_errors_are_ignored(self) -> None:
        def boom(_h):
            raise RuntimeError("uia failed")
        g = ag.AssessmentGuard(lambda: [], window_info_provider=lambda: [ag.WindowInfo(1, "test | hackerrank", 9, 9, 3)],
                               extra_keywords=(), cache_seconds=0, url_provider=boom, log_file=_LOG,
                               windowed_process_provider=lambda: [])
        self.assertTrue(g.check().blocked)  # falls back to the title rules, no exception

    def test_optional_reader_is_safe_without_the_library(self) -> None:
        self.assertIsNone(ag.read_browser_url(0))
        self.assertIsNone(ag.read_browser_url(12345))  # off Windows / library missing -> None


class RestoreTests(unittest.TestCase):
    def test_assistance_returns_when_exam_software_closes(self) -> None:
        now = [0.0]
        state = {"procs": ["codetantra sea.exe", "chrome.exe"]}
        g = ag.AssessmentGuard(lambda: state["procs"], window_info_provider=lambda: [], extra_keywords=(),
                               cache_seconds=1.0, clock=lambda: now[0], log_file=_LOG,
                               windowed_process_provider=lambda: [], url_provider=lambda h: None)
        self.assertTrue(g.check().blocked)
        state["procs"] = ["chrome.exe"]          # user closed the exam app
        self.assertTrue(g.check().blocked)        # still within the 1 s cache
        now[0] = 1.5
        self.assertFalse(g.check().blocked)       # restored on the next check
        self.assertFalse(g.check(force=True).blocked)

    def test_controller_announces_restore(self) -> None:
        import main
        from PyQt6.QtWidgets import QApplication
        from settings import SettingsManager
        app = QApplication.instance() or QApplication([])
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        for target, kw in (("settings.is_start_with_windows_enabled", {"return_value": False}),
                           ("hotkey.keyboard.parse_hotkey", {"return_value": ()})):
            p = patch(target, **kw); p.start(); self.addCleanup(p.stop)
        c = main.AnswerOverlayController(app, SettingsManager(Path(tmp.name) / "s.json"))
        self.addCleanup(c._overlay.close)
        state = {"procs": ["codetantra sea.exe"]}
        c._guard = ag.AssessmentGuard(lambda: state["procs"], window_info_provider=lambda: [], extra_keywords=(),
                                      cache_seconds=0, log_file=_LOG, windowed_process_provider=lambda: [],
                                      url_provider=lambda h: None)
        c._poll_assessment_guard()
        self.assertIn("secure exam application", c._overlay._answer_label.text())
        self.assertFalse(c._overlay._auto_hide_timer.isActive())
        state["procs"] = []
        c._poll_assessment_guard()
        self.assertIn("available again", c._overlay._answer_label.text())
        self.assertFalse(c._guard_was_blocked)
        c._poll_assessment_guard()  # no repeat message / no crash
        self.assertFalse(c._assistance_blocked())


class DiagnosticsTests(unittest.TestCase):
    def test_log_records_category_subject_and_ignored_items(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "g.log"
            now = [0.0]
            state = {"procs": ["SafeExamBrowser.Service.exe"]}
            g = ag.AssessmentGuard(lambda: state["procs"], window_info_provider=lambda: [], extra_keywords=(),
                                   cache_seconds=0, log_file=log, windowed_process_provider=lambda: [],
                                   url_provider=lambda h: None)
            g.check(); g.check()
            state["procs"] = ["codetantra sea.exe"]
            g.check()
            state["procs"] = []
            g.check()
            lines = log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 3)  # one line per change, not per check
            self.assertIn("CLEAR | ignored: process safeexambrowser.service.exe [always-on helper service/updater", lines[0])
            self.assertIn("BLOCKED [secure-exam-app] process codetantra sea.exe", lines[1])
            self.assertTrue(lines[2].endswith("CLEAR"))

    def test_background_generic_process_is_logged_as_ignored(self) -> None:
        d = make(["secureexambrowser.exe"]).check()
        self.assertFalse(d.blocked)
        self.assertIn("background process without an open window", d.ignored[0])

    def test_log_rotates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "g.log"
            log.write_bytes(b"x" * (ag.MAX_LOG_BYTES + 10))
            make(["examplify.exe"], log=log).check()
            self.assertTrue((Path(tmp) / "g.log.1").exists())
            self.assertIn("BLOCKED", log.read_text(encoding="utf-8"))

    def test_diagnose_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(ag, "log_path", return_value=Path(tmp) / "g.log"), \
             patch.object(ag, "list_process_names", return_value=["chrome.exe", "codetantra sea.exe", "seb.service.exe"]), \
             patch.object(ag, "list_windowed_process_names", return_value=set()), \
             patch.object(ag, "list_visible_windows", return_value=[ag.WindowInfo(2, "Practice SQL | HackerRank", 900, 700, 4)]):
            text = "\n".join(ag.diagnose())
        self.assertIn("[BLOCKS ] secure-exam-app", text)
        self.assertIn("process codetantra sea.exe", text)
        self.assertIn("[ignored]", text)
        self.assertIn("practice wording", text)
        self.assertIn("RESULT: assistance DISABLED", text)

    def test_normalise_and_helper_detection(self) -> None:
        self.assertEqual(ag._normalise("codetantra sea"), "codetantrasea")
        self.assertEqual(ag._normalise("CodeTantra_SEA-x".lower()), "codetantraseax")
        self.assertTrue(ag._is_helper("safeexambrowser.service"))
        self.assertFalse(ag._is_helper("safeexambrowser.client"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
