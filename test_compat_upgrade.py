"""Compatibility tests: assessment guard, DPI/multi-monitor capture, text enhancement,
question-type prompts, Gemini integration, overlay scaling."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform != "win32":
    sys.modules.setdefault("winreg", types.ModuleType("winreg"))

from PIL import Image
from PyQt6.QtWidgets import QApplication

import ai_client
import assessment_guard as ag
import capture

_APP = QApplication.instance() or QApplication([])


_TEST_LOG = Path(tempfile.gettempdir()) / "assessment_guard_test.log"


def guard(processes=(), windows=(), extra=(), windowed=()):
    return ag.AssessmentGuard(lambda: list(processes), lambda: list(windows), extra_keywords=extra,
                              cache_seconds=0, windowed_process_provider=lambda: list(windowed),
                              log_file=_TEST_LOG)


class AssessmentGuardTests(unittest.TestCase):
    def test_normal_apps_are_not_blocked(self) -> None:
        g = guard(
            ["chrome.exe", "msedge.exe", "code.exe", "notepad.exe", "explorer.exe"],
            ["Practice SQL - Google Chrome", "main.py - Visual Studio Code", "Untitled - Notepad",
             "Microsoft Edge", "Q4 - Aptitude practice sheet"],
        )
        self.assertFalse(g.check().blocked)

    def test_proctoring_processes_block(self) -> None:
        for name in ("LockDownBrowser.exe", "SafeExamBrowser.exe", "Examplify.exe", "seb.exe",
                     "RespondusLDB.exe", "ProctorU.exe"):
            with self.subTest(name=name):
                self.assertTrue(guard([name]).check().blocked)

    def test_always_on_helper_service_is_not_an_assessment(self) -> None:
        # Installed SEB service runs all day; only the exam programs themselves should block.
        self.assertFalse(guard(["SafeExamBrowser.Service.exe", "chrome.exe"]).check().blocked)
        for name in ("SafeExamBrowser.exe", "SafeExamBrowser.Client.exe", "SafeExamBrowser.Runtime.exe"):
            with self.subTest(name=name):
                self.assertTrue(guard(["SafeExamBrowser.Service.exe", name]).check().blocked)

    def test_assessment_platform_windows_block(self) -> None:
        for title in ("Coding Test | Codility - Google Chrome", "HireVue Interview - Microsoft Edge",
                      "Mettl Online Assessment", "CodeSignal - Chrome", "Python Test | HackerRank"):
            with self.subTest(title=title):
                self.assertTrue(guard([], [title]).check().blocked)

    def test_blocked_decision_has_user_notice(self) -> None:
        d = guard(["lockdownbrowser.exe"]).check()
        self.assertIn("disabled", d.reason.lower())
        self.assertIn("practice", d.reason.lower())

    def test_extra_keywords_are_additive(self) -> None:
        self.assertTrue(guard([], ["MyCompany Hiring Portal"], extra=("hiring portal",)).check().blocked)
        # built-in keywords still apply when extras are supplied
        self.assertTrue(guard(["examplify.exe"], [], extra=("hiring portal",)).check().blocked)

    def test_extra_keyword_file_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "list.txt"
            f.write_text("# comment\n\nAcme Assess\n  Foo Portal  \n", encoding="utf-8")
            self.assertEqual(ag.load_extra_keywords(f), ("acme assess", "foo portal"))
            self.assertEqual(ag.load_extra_keywords(Path(tmp) / "missing.txt"), ())

    def test_provider_failure_does_not_crash(self) -> None:
        def boom():
            raise RuntimeError("enum failed")
        g = ag.AssessmentGuard(boom, boom, extra_keywords=(), cache_seconds=0, windowed_process_provider=boom, log_file=_TEST_LOG)
        self.assertFalse(g.check().blocked)

    def test_cache_and_force(self) -> None:
        now = [0.0]
        calls = []
        def titles():
            calls.append(1)
            return []
        g = ag.AssessmentGuard(lambda: [], titles, extra_keywords=(), cache_seconds=1.0, clock=lambda: now[0], log_file=_TEST_LOG)
        g.check(); g.check()
        self.assertEqual(len(calls), 1)
        g.check(force=True)
        self.assertEqual(len(calls), 2)
        now[0] = 5.0
        g.check()
        self.assertEqual(len(calls), 3)

    def test_real_providers_are_safe_off_windows(self) -> None:
        if not sys.platform.startswith("win"):
            self.assertEqual(ag.list_process_names(), [])
            self.assertEqual(ag.list_visible_window_titles(), [])


class DetectionAccuracyTests(unittest.TestCase):
    """False-positive fixes: secureexambrowser.exe, practice sites, normal websites."""

    def test_secureexambrowser_background_process_does_not_block(self) -> None:
        # Running but with NO open window -> lingering background process, not an exam session.
        self.assertFalse(guard(["secureexambrowser.exe", "chrome.exe"], windowed=["chrome.exe"]).check().blocked)

    def test_secureexambrowser_with_open_window_blocks_with_accurate_message(self) -> None:
        d = guard(["secureexambrowser.exe"], windowed=["secureexambrowser.exe"]).check()
        self.assertTrue(d.blocked)
        self.assertEqual(d.kind, "open-process")
        self.assertIn("secureexambrowser.exe", d.reason)
        self.assertIn("open", d.reason.lower())
        self.assertIn("close that window", d.reason.lower())

    def test_generic_helpers_never_block(self) -> None:
        for name in ("secureexambrowser.service.exe", "secureexambrowserupdater.exe", "proctorsetup.exe"):
            with self.subTest(name=name):
                self.assertFalse(guard([name], windowed=[name]).check().blocked)

    def test_known_helper_services_do_not_block_but_exam_programs_do(self) -> None:
        self.assertFalse(guard(["SafeExamBrowser.Service.exe", "LockDownBrowserUpdater.exe"]).check().blocked)
        d = guard(["SafeExamBrowser.Client.exe"]).check()
        self.assertTrue(d.blocked)
        self.assertEqual(d.kind, "process")
        self.assertIn("running", d.reason.lower())

    def test_normal_websites_and_practice_environments_work(self) -> None:
        titles = [
            "SQL Tutorial - W3Schools - Google Chrome", "Two Sum - LeetCode - Microsoft Edge",
            "GeeksforGeeks | A computer science portal", "Kaggle: Your Machine Learning Community",
            "Practice SQL | HackerRank", "HackerRank Interview Preparation Kit",
            "Codility Lessons - Sorting", "HackerEarth Practice - Arrays", "CodeSignal Learn - Python",
            "AMCAT mock test series - Chrome", "Aptitude practice - IndiaBIX", "Claude - Google Chrome",
            "Honorlock - Wikipedia", "Is ProctorU worth it? - Reddit", "What is Respondus LockDown Browser?",
            "main.py - Visual Studio Code", "Untitled - Notepad", "amcatalog.example - Chrome",
        ]
        for title in titles:
            with self.subTest(title=title):
                self.assertFalse(guard(["chrome.exe", "msedge.exe", "code.exe"], [title]).check().blocked)

    def test_genuine_assessment_pages_still_block(self) -> None:
        for title in ("Coding Test | Codility - Google Chrome", "Python Test | HackerRank",
                      "Acme Corp Assessment - HackerEarth", "CodeSignal - General Coding Assessment",
                      "Mercer | Mettl - Assessment", "HireVue - Interview", "Honorlock - Exam in progress",
                      "ProctorU Guardian - Session"):
            with self.subTest(title=title):
                d = guard([], [title]).check()
                self.assertTrue(d.blocked)
                self.assertEqual(d.kind, "window")
                self.assertIn("assessment page is open", d.reason)

    def test_word_boundaries(self) -> None:
        self.assertFalse(guard([], ["amcatalog store"]).check().blocked)
        self.assertTrue(guard([], ["AMCAT - Login"]).check().blocked)

    def test_decision_is_logged_once_per_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "g.log"
            state = {"procs": []}
            g = ag.AssessmentGuard(lambda: state["procs"], lambda: [], extra_keywords=(), cache_seconds=0,
                                   windowed_process_provider=lambda: [], log_file=log)
            g.check(); g.check()
            state["procs"] = ["examplify.exe"]
            g.check(); g.check()
            state["procs"] = []
            g.check()
            lines = log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 3)
            self.assertTrue(lines[0].endswith("CLEAR"))
            self.assertIn("BLOCKED [secure-exam-app] process examplify.exe", lines[1])
            self.assertTrue(lines[2].endswith("CLEAR"))


class ControllerBlockingTests(unittest.TestCase):
    """With an assessment detected, no AI feature may capture, send, or paste anything."""

    def setUp(self) -> None:
        import main
        from settings import SettingsManager
        self.main = main
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        reg = patch("settings.is_start_with_windows_enabled", return_value=False)  # registry is Windows-only
        reg.start()
        self.addCleanup(reg.stop)
        if not sys.platform.startswith("win"):  # keyboard.parse_hotkey needs Windows (or root/dumpkeys)
            parse = patch("hotkey.keyboard.parse_hotkey", return_value=())
            parse.start()
            self.addCleanup(parse.stop)
        self.c = main.AnswerOverlayController(_APP, SettingsManager(Path(self.tmp.name) / "s.json"))
        self.addCleanup(self.c._overlay.close)
        self.c._guard = guard(["LockDownBrowser.exe"])
        self.c._paste_text = "print('hi')"

    def test_all_entry_points_blocked(self) -> None:
        with patch.object(self.main, "capture_screen_data_url", side_effect=AssertionError("captured!")) as cap, \
             patch.object(self.main, "solve_coding_data_urls", side_effect=AssertionError("sent!")), \
             patch.object(self.main.keyboard, "send", side_effect=AssertionError("pasted!")), \
             patch.object(self.main.QTimer, "singleShot", side_effect=AssertionError("scheduled!")):
            for fn in (self.c.trigger_capture, self.c.trigger_add_page, self.c.trigger_solve_code,
                       self.c.trigger_fix_error, self.c.paste_last_code):
                fn()
            self.c._ask_question("What is 2+2?")
            cap.assert_not_called()
        self.assertTrue(self.c._overlay.isVisible())
        self.assertIn("disabled", self.c._overlay._answer_label.text().lower())
        self.assertFalse(self.c._overlay._auto_hide_timer.isActive())  # notice stays until closed by hand
        self.assertEqual(self.c._paste_text, "")  # stored answers are wiped
        self.assertFalse(self.c._in_flight)

    def test_late_result_is_dropped(self) -> None:
        self.c._on_analysis_finished({"answer": "B) X", "explanation": "e"})
        self.assertNotIn("B) X", self.c._overlay._answer_label.text())

    def test_allowed_when_no_assessment(self) -> None:
        self.c._guard = guard(["chrome.exe"], ["Practice - Chrome"])
        self.assertFalse(self.c._assistance_blocked())


class CaptureTests(unittest.TestCase):
    MONS = [
        {"left": 0, "top": 0, "width": 4480, "height": 1440},      # virtual union
        {"left": 0, "top": 0, "width": 1920, "height": 1080},      # primary
        {"left": 1920, "top": -360, "width": 2560, "height": 1440},  # second, taller, offset up
    ]

    def test_pick_monitor(self) -> None:
        self.assertIs(capture.pick_monitor(self.MONS, (3000, 200)), self.MONS[2])
        self.assertIs(capture.pick_monitor(self.MONS, (100, 100)), self.MONS[1])
        self.assertIs(capture.pick_monitor(self.MONS, (99999, 5)), self.MONS[1])  # off-screen -> primary
        self.assertIs(capture.pick_monitor(self.MONS, None), self.MONS[1])
        self.assertIs(capture.pick_monitor([self.MONS[0]], None), self.MONS[0])  # single-entry fallback

    def test_compress_various_resolutions(self) -> None:
        for size in ((3840, 2160), (2560, 1440), (1920, 1080), (1366, 768), (800, 600)):
            with self.subTest(size=size):
                data = capture.compress_image_to_jpeg(Image.new("RGB", size, (240, 240, 240)))
                out = Image.open(io.BytesIO(data))
                self.assertEqual(out.format, "JPEG")
                self.assertLessEqual(out.width, capture.DEFAULT_MAX_WIDTH)
                self.assertGreaterEqual(out.width, min(size[0], capture.MIN_TEXT_WIDTH))

    def test_text_stays_legible_after_enhancement(self) -> None:
        img = Image.new("RGB", (800, 100), "white")
        px = img.load()
        for x in range(100, 700):  # thin dark line = stand-in for small text strokes
            px[x, 50] = (60, 60, 60)
        out = Image.open(io.BytesIO(capture.compress_image_to_jpeg(img))).convert("L")
        scale = out.width / 800
        line = out.getpixel((int(400 * scale), int(50 * scale)))
        bg = out.getpixel((int(400 * scale), int(10 * scale)))
        self.assertGreater(bg - line, 100)  # strong contrast between stroke and background

    def test_dpi_helper_is_safe(self) -> None:
        result = capture.enable_dpi_awareness()
        self.assertIsInstance(result, bool)
        capture.enable_dpi_awareness()  # idempotent

    def test_capture_uses_real_monitor_rect(self) -> None:
        fake = MagicMock()
        fake.monitors = self.MONS
        fake.grab.return_value = types.SimpleNamespace(size=(2560, 1440), rgb=b"\xff" * (2560 * 1440 * 3))
        ctx = MagicMock(); ctx.__enter__.return_value = fake
        with patch.object(capture.mss, "MSS", return_value=ctx), \
             patch.object(capture, "get_reference_point", return_value=(3000, 100)):
            data = capture.capture_screen_bytes()
        fake.grab.assert_called_once_with(self.MONS[2])
        self.assertLessEqual(Image.open(io.BytesIO(data)).width, 1600)
        with patch.object(capture.mss, "MSS", return_value=ctx):
            capture.capture_primary_screen_bytes()
        self.assertEqual(fake.grab.call_args_list[-1].args[0], self.MONS[1])


class PromptAndProviderTests(unittest.TestCase):
    def test_mcq_prompt_covers_question_types(self) -> None:
        p = ai_client.SYSTEM_PROMPT
        for word in ("SQL", "Python", "C++", "Java", "aptitude", "Data Science"):
            self.assertIn(word, p)
        self.assertIn('"answer"', p)
        self.assertIn("No MCQ found", p)

    def test_code_prompt_covers_languages(self) -> None:
        for word in ("Python", "C++", "Java", "SQL", "Data Science"):
            self.assertIn(word, ai_client.CODE_SYSTEM_PROMPT)
        self.assertIn("NO_CODING_QUESTION", ai_client.CODE_SYSTEM_PROMPT)

    def test_mcq_json_contract_unchanged(self) -> None:
        out = ai_client.parse_mcq_response('{"question":"Q","answer":"A, C) x","explanation":"e"}')
        self.assertEqual(set(out), {"question", "answer", "explanation"})
        self.assertEqual(ai_client.parse_mcq_response('{"error":"No MCQ found"}'), {"error": "No MCQ found"})

    def test_gemini_integration_unchanged(self) -> None:
        cfg = ai_client.PROVIDERS["gemini"]
        self.assertEqual(cfg.base_url, "https://generativelanguage.googleapis.com/v1beta/openai/")
        self.assertEqual(cfg.models, ("gemini-3.5-flash-lite", "gemini-3.8-flash"))
        self.assertEqual(cfg.env_var, "GEMINI_API_KEY")
        self.assertEqual(set(ai_client.PROVIDERS), {"openai", "gemini", "groq", "openrouter", "ollama"})

    def test_preferred_language_reaches_model(self) -> None:
        client = MagicMock()
        client.chat.completions.create.return_value = types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="Language: Java\n```java\nclass A{}\n```\nok"))]
        )
        cfg = ai_client.PROVIDERS["gemini"]
        with patch.object(ai_client, "_build_client", return_value=(cfg, client)):
            result = ai_client.solve_coding_data_urls(["data:image/jpeg;base64,AAAA"], model="gemini-3.8-flash",
                                                     provider="gemini", preferred_language="Java")
        sent = client.chat.completions.create.call_args.kwargs["messages"][1]["content"][0]["text"]
        self.assertIn("Java", sent)
        self.assertEqual(result["language"], "Java")
        with patch.object(ai_client, "_build_client", return_value=(cfg, client)):
            ai_client.solve_coding_data_urls(["data:image/jpeg;base64,AAAA"], provider="gemini")
        sent = client.chat.completions.create.call_args.kwargs["messages"][1]["content"][0]["text"]
        self.assertNotIn("Write the solution in", sent)


class OverlayScalingTests(unittest.TestCase):
    def test_overlay_fits_screen_and_keeps_features(self) -> None:
        from overlay import AnswerOverlay, CODE_SIZE, NORMAL_SIZE
        o = AnswerOverlay()
        self.addCleanup(o.close)
        avail = o._target_screen().availableGeometry()
        w, h = o._fit_to_screen(*CODE_SIZE)
        self.assertLessEqual(w, max(300, avail.width() - 20))
        self.assertLessEqual(h, max(300, avail.height() - 20))
        self.assertEqual(o._fit_to_screen(10, 10), (10, 10))
        o.show_panel()
        self.assertTrue(o.isVisible())
        o.toggle_hidden(); self.assertFalse(o.isVisible())  # Alt+H still works
        o.toggle_hidden(); o.toggle_dim()
        self.assertAlmostEqual(o.windowOpacity(), 0.1, places=2)  # Alt+B still works (10%)


class OverlayResizeTests(unittest.TestCase):
    def setUp(self) -> None:
        from PyQt6.QtCore import QPoint
        from overlay import AnswerOverlay
        self.QPoint = QPoint
        self.o = AnswerOverlay()
        self.addCleanup(self.o.close)
        self.o.resize(420, 520)
        self.o.move(100, 100)
        self.o.show_panel()

    def drag(self, edges, dx, dy):
        start = self.QPoint(500, 500)
        self.o._begin_resize(edges, start)
        self.o._do_resize(self.QPoint(500 + dx, 500 + dy))
        self.o._end_resize()

    def test_window_is_not_fixed_size(self) -> None:
        self.assertLess(self.o.minimumWidth(), self.o.maximumWidth())
        self.assertLess(self.o.minimumHeight(), self.o.maximumHeight())

    def test_drag_bottom_right_grows(self) -> None:
        origin = (self.o.x(), self.o.y())
        self.drag((False, False, True, True), 60, 40)
        self.assertEqual((self.o.width(), self.o.height()), (480, 560))
        self.assertEqual((self.o.x(), self.o.y()), origin)  # top-left corner does not move

    def test_drag_top_left_moves_origin_and_keeps_far_corner(self) -> None:
        far = (self.o.geometry().right(), self.o.geometry().bottom())
        self.drag((True, True, False, False), -30, -20)
        self.assertEqual((self.o.width(), self.o.height()), (450, 540))
        self.assertEqual((self.o.geometry().right(), self.o.geometry().bottom()), far)

    def test_cannot_shrink_below_minimum_or_grow_past_screen(self) -> None:
        import overlay as ov
        self.drag((False, False, True, True), -5000, -5000)
        self.assertEqual((self.o.width(), self.o.height()), ov.MIN_SIZE)
        self.drag((False, False, True, True), 99999, 99999)
        self.assertLessEqual(self.o.width(), self.o.maximumWidth())
        self.assertLessEqual(self.o.height(), self.o.maximumHeight())

    def test_size_is_remembered_per_mode(self) -> None:
        self.drag((False, False, True, True), 50, 0)
        wide = self.o.width()
        self.o._set_code_mode(True)
        self.assertNotEqual(self.o.width(), wide)
        self.o._set_code_mode(False)
        self.assertEqual(self.o.width(), wide)

    def test_edge_detection_and_cursors(self) -> None:
        from PyQt6.QtCore import Qt
        P = self.QPoint
        w, h = self.o.width(), self.o.height()
        self.assertIsNone(self.o._edges_at(P(w // 2, h // 2)))
        self.assertEqual(self.o._edges_at(P(w - 3, h // 2)), (False, False, True, False))
        self.assertEqual(self.o._edges_at(P(w // 2, h - 3)), (False, False, False, True))
        self.assertEqual(self.o._edges_at(P(w - 3, h - 3)), (False, False, True, True))
        self.assertEqual(self.o._edges_at(P(2, 2)), (True, True, False, False))
        self.assertEqual(self.o._cursor_for((False, False, True, True)), Qt.CursorShape.SizeFDiagCursor)
        self.assertEqual(self.o._cursor_for((True, False, False, True)), Qt.CursorShape.SizeBDiagCursor)
        self.assertEqual(self.o._cursor_for((True, False, False, False)), Qt.CursorShape.SizeHorCursor)
        self.assertEqual(self.o._cursor_for((False, True, False, False)), Qt.CursorShape.SizeVerCursor)

    def test_resize_and_drag_do_not_break_features(self) -> None:
        self.drag((False, False, True, True), 20, 20)
        self.o.toggle_hidden(); self.assertFalse(self.o.isVisible())
        self.o.toggle_hidden(); self.assertTrue(self.o.isVisible())
        self.assertEqual((self.o.width(), self.o.height()), (440, 540))


if __name__ == "__main__":
    unittest.main(verbosity=2)
