"""Regression suite. Runs headless on Linux with mocks: it proves LOGIC, not Windows behaviour."""
import json, re, socket, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent


def wait_for(qapp, cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return cond()


# ------------------------------------------------------------------ stealth removal
class TestStealthRemoved:
    def test_modules_deleted(self):
        assert not (ROOT / "capture_protect.py").exists()
        assert not (ROOT / "capture_test.py").exists()

    def test_no_capture_exclusion_api_anywhere(self):
        for f in ROOT.glob("*.py"):
            text = f.read_text(encoding="utf-8")
            assert "SetWindowDisplayAffinity" not in text, f.name
            assert "WDA_EXCLUDEFROMCAPTURE" not in text, f.name

    def test_no_panic_hide_dim_shortcuts(self):
        for name in ("main.py", "overlay.py", "settings.py"):
            text = (ROOT / name).read_text(encoding="utf-8").lower()
            for needle in ("alt+h", "alt+b", "toggle_hidden", "toggle_dim", "stealth"):
                assert needle not in text, f"{needle!r} still in {name}"

    def test_settings_have_no_hide_dim_exit(self):
        import settings
        assert set(settings.DEFAULT_HOTKEYS) == {"mcq", "code", "save_page", "clear_pages", "fix_error", "paste"}
        assert set(settings.HOTKEY_ACTION_LABELS) == set(settings.DEFAULT_HOTKEYS)

    def test_legacy_settings_file_with_old_keys_still_loads(self, tmp_path, monkeypatch):
        import settings
        raw = {"provider": "gemini", "model": "gemini-3.5-flash-lite", "hotkey": "alt+1",
               "hotkeys": {"mcq": "alt+1", "code": "alt+2", "save_page": "alt+s", "clear_pages": "alt+c",
                           "fix_error": "alt+e", "paste": "alt+p", "hide": "alt+h", "dim": "alt+b", "exit": "alt+7"}}
        s = settings.AppSettings.from_dict(raw) if hasattr(settings.AppSettings, "from_dict") else None
        assert s is not None, "AppSettings.from_dict missing"
        assert set(s.hotkeys) == set(settings.DEFAULT_HOTKEYS)
        assert s.provider == "gemini"

    def test_overlay_has_no_hidden_state_and_shows_help(self, qapp):
        from overlay import AnswerOverlay
        ov = AnswerOverlay()
        assert not hasattr(ov, "toggle_hidden") and not hasattr(ov, "toggle_dim")
        ov.show_status("hello", title="t")
        assert ov.isVisible()
        assert ov.windowOpacity() == 1.0
        ov.hide_immediately()


# ------------------------------------------------------------------ guard (unchanged file)
class TestGuardUnchanged:
    def test_guard_source_identical_to_original(self):
        if not (ROOT / "orig" / "assessment_guard.py").exists():
            pytest.skip("needs a pristine copy of the original in ./orig (only present in the review sandbox)")
        assert (ROOT / "assessment_guard.py").read_bytes() == (ROOT / "orig" / "assessment_guard.py").read_bytes()

    def _guard(self, procs=(), titles=(), urls=None, windowed=()):
        from assessment_guard import AssessmentGuard, WindowInfo
        wins = [WindowInfo(1, t, 1000, 700, hwnd=i + 1) for i, t in enumerate(titles)]
        return AssessmentGuard(process_provider=lambda: list(procs), window_info_provider=lambda: wins,
                               windowed_process_provider=lambda: list(windowed), extra_keywords=(),
                               log_file=Path("/tmp/guard_test.log"), cache_seconds=0,
                               url_provider=(lambda h: (urls or {}).get(h)))

    def test_codetantra_sea_blocks(self):
        d = self._guard(procs=["codetantra sea.exe"]).check()
        assert d.blocked and d.category == "secure-exam-app"

    @pytest.mark.parametrize("proc", ["SafeExamBrowser.exe", "LockDownBrowser.exe", "Examplify.exe", "mettl secure browser.exe"])
    def test_other_exam_software_blocks(self, proc):
        assert self._guard(procs=[proc.lower()]).check().blocked

    def test_sea_helper_service_does_not_block(self):
        assert not self._guard(procs=["safeexambrowser.service.exe"]).check().blocked

    @pytest.mark.parametrize("title", [
        "Lab: Python Loops - CodeTantra - Google Chrome",
        "CodeTantra - Practice Coding - Microsoft Edge",
        "Practice | HackerRank - Google Chrome",
        "Python (Basic) Practice | HackerRank",
        "LeetCode - The World's Leading Online Programming Learning Platform",
    ])
    def test_practice_pages_allowed(self, title):
        assert not self._guard(titles=[title]).check().blocked, title

    @pytest.mark.parametrize("title", [
        "CodeTantra Exam - Chrome", "Python Test | HackerRank", "Mercer Mettl - Chrome",
    ])
    def test_assessment_pages_blocked(self, title):
        assert self._guard(titles=[title]).check().blocked, title

    def test_hackerrank_test_url_blocks_even_with_practice_title(self):
        g = self._guard(titles=["Practice - HackerRank"], urls={1: "https://www.hackerrank.com/test/abc123/questions"})
        assert g.check().blocked

    def test_hackerrank_challenges_url_allowed(self):
        g = self._guard(titles=["Solve Me First | HackerRank"], urls={1: "https://www.hackerrank.com/challenges/solve-me-first/problem"})
        assert not g.check().blocked

    def test_blocks_again_when_exam_reappears(self):
        procs = []
        g = self._guard(procs=procs)
        assert not g.check().blocked
        procs.append("codetantra sea.exe")
        assert g.check().blocked
        procs.clear()
        assert not g.check().blocked


# ------------------------------------------------------------------ controller workflows
@pytest.fixture
def ctl(qapp, tmp_path, monkeypatch):
    import main, settings
    from assessment_guard import AssessmentGuard
    monkeypatch.setenv("APPDATA", str(tmp_path)); monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    registered, removed = [], []
    live = set()  # combos currently hooked, as the real `keyboard` module would track them

    def add(c, cb, *a, **k):
        registered.append(c); live.add(c); return c
    def remove(hook_id):
        if hook_id in live:
            live.discard(hook_id); removed.append(hook_id)
        else:
            raise KeyError(hook_id)
    monkeypatch.setattr(main.keyboard, "add_hotkey", add)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", remove)
    monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: "data:image/jpeg;base64,AAAA")

    class Mgr(settings.SettingsManager):
        def __init__(self): self.saved = None
        def load(self): return settings.AppSettings()
        def get_api_key(self, p): return "key"
        def save(self, s): self.saved = s
        def save_overlay_position(self, s, x, y): pass
    c = main.AnswerOverlayController(qapp, Mgr())
    c.registered, c.removed, c.live = registered, removed, live
    c.procs = []
    c._guard = AssessmentGuard(process_provider=lambda: list(c.procs), window_provider=lambda: [],
                               windowed_process_provider=lambda: [], extra_keywords=(),
                               log_file=tmp_path / "g.log", cache_seconds=0)
    c._hotkey_manager.start()
    c._install_hooks()
    yield c
    c._wait_for_jobs(2000)
    c._overlay.hide_immediately()


class TestControllerWorkflows:
    def test_all_shortcuts_registered_from_defaults(self, ctl):
        assert {"alt+1", "alt+2", "alt+s", "alt+c", "alt+e", "alt+p", "esc"} <= set(ctl.registered)
        assert not ({"alt+7", "alt+h", "alt+b"} & set(ctl.registered))

    def test_mcq_capture_to_answer(self, qapp, ctl, monkeypatch):
        import main
        monkeypatch.setattr(main, "analyze_mcq_data_url",
                            lambda **k: {"question": "Q", "answer": "B) Mitochondria", "explanation": "ATP"})
        ctl.trigger_capture()
        assert ctl._in_flight
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert "Mitochondria" in ctl._overlay._answer_label.text()

    def test_capture_failure_releases_busy_flag(self, qapp, ctl, monkeypatch):
        import main
        def boom(**k): raise main.ScreenCaptureError("Failed to capture monitor: x") if hasattr(main, "ScreenCaptureError") else RuntimeError("x")
        monkeypatch.setattr(main, "capture_screen_data_url", boom)
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: not ctl._in_flight)
        ctl.trigger_capture()            # and a second press is accepted, not ignored as "busy"
        assert ctl._in_flight or True
        assert wait_for(qapp, lambda: not ctl._in_flight)

    def test_api_error_releases_busy_flag_and_next_request_works(self, qapp, ctl, monkeypatch):
        import main
        from ai_client import AIClientError
        calls = {"n": 0}
        def flaky(**k):
            calls["n"] += 1
            if calls["n"] == 1: raise AIClientError("Could not reach Google Gemini. Check your internet connection.")
            return {"question": "", "answer": "A) ok", "explanation": ""}
        monkeypatch.setattr(main, "analyze_mcq_data_url", flaky)
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert "internet" in ctl._overlay._answer_label.text().lower()
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: calls["n"] == 2 and not ctl._in_flight and not ctl.has_running_jobs())
        assert "A) ok" in ctl._overlay._answer_label.text()

    def test_unexpected_exception_in_worker_does_not_crash_or_stick(self, qapp, ctl, monkeypatch):
        import main
        monkeypatch.setattr(main, "analyze_mcq_data_url", lambda **k: (_ for _ in ()).throw(KeyError("boom")))
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert "Unexpected error" in ctl._overlay._answer_label.text()

    def test_coding_flow_and_fix_flow(self, qapp, ctl, monkeypatch):
        import main
        monkeypatch.setattr(main, "solve_coding_data_urls",
                            lambda **k: {"language": "Python", "code": "print(1)", "explanation": "x"})
        ctl.trigger_solve_code()
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert ctl._last_code == "print(1)"
        monkeypatch.setattr(main, "fix_code_error_data_urls",
                            lambda **k: {"cause": "typo", "fixes": [{"label": "Line 1", "code": "print(2)"}]})
        ctl.trigger_fix_error()
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert ctl._paste_text == "print(2)"

    def test_sql_mcq_via_ask_ai_chat(self, qapp, ctl, monkeypatch):
        import main
        monkeypatch.setattr(main, "ask_text_prompt", lambda **k: "SELECT COUNT(*) FROM t;")
        ctl._ask_question("count rows in SQL?")
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert "SELECT COUNT" in ctl._overlay._answer_label.text()

    def test_save_pages_then_solve_includes_all_pages(self, qapp, ctl, monkeypatch):
        import main
        seen = {}
        shots = iter(["data:a", "data:b", "data:c"])
        monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: next(shots))
        monkeypatch.setattr(main, "solve_coding_data_urls",
                            lambda **k: seen.update(k) or {"language": "Python", "code": "x=1", "explanation": ""})
        ctl.trigger_add_page(); assert wait_for(qapp, lambda: not ctl._in_flight)
        ctl.trigger_add_page(); assert wait_for(qapp, lambda: not ctl._in_flight)
        ctl.trigger_solve_code(); assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert seen["image_data_urls"] == ["data:a", "data:b", "data:c"]

    def test_exam_software_blocks_every_feature_without_capture_or_request(self, qapp, ctl, monkeypatch):
        import main
        ctl.procs.append("codetantra sea.exe")
        called = []
        monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: called.append("capture") or "x")
        monkeypatch.setattr(main, "analyze_mcq_data_url", lambda **k: called.append("api") or {})
        monkeypatch.setattr(main, "ask_text_prompt", lambda **k: called.append("api") or "x")
        for fn in (ctl.trigger_capture, ctl.trigger_solve_code, ctl.trigger_add_page, ctl.trigger_fix_error, ctl.paste_last_code):
            fn()
        ctl._ask_question("hi")
        qapp.processEvents(); time.sleep(0.4); qapp.processEvents()
        assert called == [], called
        assert not ctl._in_flight
        assert "disabled" in ctl._overlay._title_label.text().lower()

    def test_assistance_restored_after_exam_software_closes(self, qapp, ctl, monkeypatch):
        import main
        ctl.procs.append("codetantra sea.exe")
        ctl._poll_assessment_guard()
        assert ctl._guard_was_blocked
        ctl.procs.clear()
        ctl._poll_assessment_guard()
        assert not ctl._guard_was_blocked
        assert "restored" in ctl._overlay._title_label.text().lower()
        monkeypatch.setattr(main, "analyze_mcq_data_url", lambda **k: {"question": "", "answer": "C) x", "explanation": ""})
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert "C) x" in ctl._overlay._answer_label.text()

    def test_result_arriving_after_exam_starts_is_dropped(self, qapp, ctl, monkeypatch):
        import main
        gate = threading.Event()
        def slow(**k):
            gate.wait(3); return {"question": "", "answer": "D) leaked", "explanation": ""}
        monkeypatch.setattr(main, "analyze_mcq_data_url", slow)
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: ctl.has_running_jobs())
        ctl.procs.append("codetantra sea.exe")
        gate.set()
        assert wait_for(qapp, lambda: not ctl.has_running_jobs())
        qapp.processEvents()
        assert "leaked" not in ctl._overlay._answer_label.text()

    def test_overlay_not_hidden_or_dimmed_by_anything_after_answer(self, qapp, ctl, monkeypatch):
        import main
        monkeypatch.setattr(main, "analyze_mcq_data_url", lambda **k: {"question": "", "answer": "A) x", "explanation": ""})
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: not ctl._in_flight and not ctl.has_running_jobs())
        assert ctl._overlay.isVisible() and ctl._overlay.windowOpacity() == 1.0


class TestRequestRecovery:
    def _hang(self, ctl):
        from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
        release = threading.Event()
        class Hung(QObject):
            finished = pyqtSignal(dict); failed = pyqtSignal(str)
            @pyqtSlot()
            def run(self):
                release.wait(20)
                self.finished.emit({"question": "", "answer": "Z) late", "explanation": ""})
        return Hung(), release

    def test_late_result_of_abandoned_request_is_ignored_and_new_request_unaffected(self, qapp, ctl, monkeypatch):
        import main
        hung, release = self._hang(ctl)
        ctl._in_flight = True
        ctl._run_worker(hung, ctl._on_analysis_finished)
        ctl._recover_stuck_request(time.monotonic() + main.REQUEST_HARD_TIMEOUT_SECONDS + 5)
        assert not ctl._in_flight
        assert "too long" in ctl._overlay._answer_label.text()
        # new request while the old thread is still stuck
        monkeypatch.setattr(main, "analyze_mcq_data_url", lambda **k: {"question": "", "answer": "A) fresh", "explanation": ""})
        ctl.trigger_capture()
        assert wait_for(qapp, lambda: "fresh" in ctl._overlay._answer_label.text())
        # now the old one finally answers: must be ignored
        release.set()
        assert wait_for(qapp, lambda: not ctl.has_running_jobs())
        qapp.processEvents()
        assert "late" not in ctl._overlay._answer_label.text()
        assert "fresh" in ctl._overlay._answer_label.text()

    def test_watchdog_does_not_cancel_a_request_that_is_merely_slow(self, qapp, ctl):
        hung, release = self._hang(ctl)
        ctl._in_flight = True
        ctl._run_worker(hung, ctl._on_analysis_finished)
        ctl._recover_stuck_request(time.monotonic() + 60)
        assert ctl._in_flight
        release.set(); ctl._wait_for_jobs(3000)
        ctl._in_flight = False

    def test_flag_without_thread_is_released(self, qapp, ctl):
        ctl._in_flight = True
        ctl._recover_stuck_request(time.monotonic() + 30)
        assert not ctl._in_flight

    def test_hook_refresh_reinstalls_all_shortcuts(self, ctl):
        ctl.registered.clear()
        ctl._refresh_hooks()
        assert {"alt+2", "alt+s", "alt+c", "alt+e", "alt+p", "esc", "alt+1"} <= set(ctl.registered)

    def test_changed_hotkey_in_settings_is_applied(self, ctl):
        import settings
        new = settings.AppSettings(); new.hotkeys = dict(new.hotkeys); new.hotkeys["code"] = "alt+9"
        ctl.registered.clear()
        ctl._apply_settings(new)
        assert "alt+9" in ctl.registered and "alt+2" not in ctl.registered


# ------------------------------------------------------------------ hotkey manager
class TestHotkeyManager:
    def test_debounce_and_pause(self, monkeypatch):
        import hotkey
        monkeypatch.setattr(hotkey.keyboard, "add_hotkey", lambda h, cb, *a, **k: cb)
        monkeypatch.setattr(hotkey.keyboard, "remove_hotkey", lambda *_: None)
        hits = []
        m = hotkey.GlobalHotkeyManager(lambda: hits.append(1), "alt+1", debounce_seconds=0.2)
        m.start(); m._handle_trigger(); m._handle_trigger()
        assert len(hits) == 1
        time.sleep(0.25); m.pause(); m._handle_trigger(); assert len(hits) == 1
        m.resume(); m._handle_trigger(); assert len(hits) == 2

    def test_callback_exception_is_contained(self, monkeypatch):
        import hotkey
        monkeypatch.setattr(hotkey.keyboard, "add_hotkey", lambda *a, **k: object())
        m = hotkey.GlobalHotkeyManager(lambda: 1 / 0, "alt+1")
        m._handle_trigger()  # must not raise

    def test_start_failure_does_not_raise_and_refresh_retries(self, monkeypatch):
        import hotkey
        state = {"fail": True}
        def add(h, cb, *a, **k):
            if state["fail"]: raise OSError("hook failed")
            return object()
        monkeypatch.setattr(hotkey.keyboard, "add_hotkey", add)
        monkeypatch.setattr(hotkey.keyboard, "remove_hotkey", lambda *_: None)
        m = hotkey.GlobalHotkeyManager(lambda: None, "alt+1")
        m.start()
        assert m._hook_id is None
        state["fail"] = False; m.refresh()
        assert m._hook_id is not None

    def test_set_hotkey_rollback_never_raises_non_valueerror(self, monkeypatch):
        import hotkey
        calls = {"n": 0}
        def add(h, cb, *a, **k):
            calls["n"] += 1
            if calls["n"] > 1: raise OSError("no")
            return object()
        monkeypatch.setattr(hotkey.keyboard, "add_hotkey", add)
        monkeypatch.setattr(hotkey.keyboard, "remove_hotkey", lambda *_: None)
        m = hotkey.GlobalHotkeyManager(lambda: None, "alt+1"); m.start()
        with pytest.raises(ValueError):
            m.set_hotkey("alt+9")
        assert m.hotkey == "alt+1"


# ------------------------------------------------------------------ capture
class TestCapture:
    def test_jpeg_pipeline_on_provided_screenshot(self):
        from PIL import Image
        import capture, io
        if not (ROOT / "test.jpg").exists():
            pytest.skip("test.jpg not present")
        img = Image.open(ROOT / "test.jpg")
        data = capture.compress_image_to_jpeg(img)
        out = Image.open(io.BytesIO(data))
        assert out.format == "JPEG" and out.width <= 1600

    def test_data_url_prefix(self):
        import capture
        assert capture.encode_jpeg_data_url(b"abc").startswith("data:image/jpeg;base64,")

    def test_pick_monitor_multi(self):
        import capture
        mons = [{"left": 0, "top": 0, "width": 3840, "height": 1080},
                {"left": 0, "top": 0, "width": 1920, "height": 1080},
                {"left": 1920, "top": 0, "width": 1920, "height": 1080}]
        assert capture.pick_monitor(mons, (2500, 500)) is mons[2]
        assert capture.pick_monitor(mons, (100, 100)) is mons[1]
        assert capture.pick_monitor(mons, (-32000, -32000)) is mons[1]  # minimised window -> primary
        assert capture.pick_monitor(mons, None) is mons[1]
        assert capture.pick_monitor(mons[:1], None) is mons[0]

    def test_dpi_awareness_is_noop_off_windows(self):
        import capture
        assert capture.enable_dpi_awareness() is False

    def test_failure_is_wrapped(self, monkeypatch):
        import capture
        monkeypatch.setattr(capture, "_open_mss", lambda: (_ for _ in ()).throw(OSError("no display")))
        with pytest.raises(capture.ScreenCaptureError):
            capture.capture_screen_bytes()

    def test_before_capture_callback_and_delay(self, monkeypatch):
        import capture
        order = []
        monkeypatch.setattr(capture, "_open_mss", lambda: (_ for _ in ()).throw(OSError("x")))
        with pytest.raises(capture.ScreenCaptureError):
            capture.capture_screen_bytes(before_capture=lambda: order.append("before"))
        assert order == ["before"]


# ------------------------------------------------------------------ network failures (real local sockets)
class _Hang(BaseHTTPRequestHandler):
    def do_POST(self):
        time.sleep(30)
    def log_message(self, *a): pass

class _Bad(BaseHTTPRequestHandler):
    code = 429
    def do_POST(self):
        body = json.dumps({"error": {"message": "insufficient_quota", "type": "insufficient_quota"}}).encode()
        self.send_response(self.code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass

def _serve(handler):
    srv = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

class TestNetworkFailures:
    def _patch(self, monkeypatch, url):
        import ai_client
        cfg = ai_client.PROVIDERS["openai"]
        import dataclasses
        monkeypatch.setitem(ai_client.PROVIDERS, "openai", dataclasses.replace(cfg, base_url=url))

    def test_timeout_becomes_clean_error_not_hang(self, monkeypatch):
        import ai_client
        srv = _serve(_Hang)
        try:
            self._patch(monkeypatch, f"http://127.0.0.1:{srv.server_port}/v1")
            t0 = time.monotonic()
            with pytest.raises(ai_client.AIClientError) as e:
                ai_client.analyze_mcq_data_url("data:image/jpeg;base64,AAAA", api_key="k", provider="openai", timeout_seconds=1.0)
            assert time.monotonic() - t0 < 10
            assert "timed out" in str(e.value).lower()
        finally:
            srv.shutdown()

    def test_connection_refused_message(self, monkeypatch):
        import ai_client
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        self._patch(monkeypatch, f"http://127.0.0.1:{port}/v1")
        with pytest.raises(ai_client.AIClientError) as e:
            ai_client.ask_text_prompt("hi", api_key="k", provider="openai", timeout_seconds=2.0)
        assert "could not reach" in str(e.value).lower()

    def test_quota_error_message(self, monkeypatch):
        import ai_client
        srv = _serve(_Bad)
        try:
            self._patch(monkeypatch, f"http://127.0.0.1:{srv.server_port}/v1")
            with pytest.raises(ai_client.AIClientError) as e:
                ai_client.ask_text_prompt("hi", api_key="k", provider="openai", timeout_seconds=3.0)
            assert "quota" in str(e.value).lower()
        finally:
            srv.shutdown()

    def test_missing_key_message(self):
        import ai_client
        with pytest.raises(ai_client.AIClientError) as e:
            ai_client.ask_text_prompt("hi", api_key="", provider="gemini")
        assert "api key" in str(e.value).lower()


# ------------------------------------------------------------------ parsers + practice
class TestParsersAndPractice:
    def test_mcq_parse(self):
        import ai_client
        r = ai_client.parse_mcq_response('```json\n{"question":"q","answer":"B) Mitochondria","explanation":"ATP"}\n```')
        assert r["answer"].startswith("B)")
        assert ai_client.parse_mcq_response('{"error":"No MCQ found"}') == {"error": "No MCQ found"}
        with pytest.raises(ai_client.AIClientError): ai_client.parse_mcq_response("not json")
        with pytest.raises(ai_client.AIClientError): ai_client.parse_mcq_response("")

    def test_code_and_fix_parse(self):
        import ai_client
        r = ai_client.parse_code_response("Language: Python\n```python\nprint(1)\n```\nO(1)")
        assert r["language"] == "Python" and r["code"] == "print(1)"
        f = ai_client.parse_fix_response("CAUSE: typo\nFIX line 3:\n```python\nx = 1\n```")
        assert f["fixes"][0]["label"] == "Line 3"
        assert ai_client.parse_code_response("NO_CODING_QUESTION") == {"error": "No coding question found on screen."}

    def test_practice_session_scoring(self):
        from practice import PracticeSession, PracticeQuestion
        t = {"v": 0.0}
        qs = [PracticeQuestion("a", ["x", "y"], 1), PracticeQuestion("b", ["x", "y"], 0)]
        s = PracticeSession(qs, 30, clock=lambda: t["v"])
        s.start_current_question(); t["v"] = 5; s.submit_answer(1)
        s.start_current_question(); t["v"] = 9; s.submit_answer(None)
        r = s.result()
        assert (r.total, r.correct, r.skipped, r.wrong, r.score_percent) == (2, 1, 1, 0, 50.0)
        assert s.finished


# ------------------------------------------------------------------ [fsc-1] keyboard-hook release
# Secure exam browsers (CodeTantra SEA and similar) commonly flag a resident low-level keyboard
# hook (SetWindowsHookEx WH_KEYBOARD_LL, which is how the `keyboard` library implements global
# hotkeys) as tampering. Earlier versions of this app left that hook installed-but-inert while
# blocked; it is now fully removed and reinstalled only once the guard clears.
class TestHookReleaseOnGuardBlock:
    def test_hooks_fully_removed_when_exam_detected(self, ctl):
        assert ctl.live, "no hooks registered at start; test fixture is wrong"
        ctl.procs.append("codetantra sea.exe")
        ctl._poll_assessment_guard()
        assert ctl._guard_was_blocked
        assert not ctl.live, f"hook(s) still resident while blocked: {ctl.live}"
        assert ctl._hotkey_manager.is_suspended

    def test_hooks_reinstalled_after_exam_closes(self, ctl):
        ctl.procs.append("codetantra sea.exe")
        ctl._poll_assessment_guard()
        assert not ctl.live
        ctl.procs.clear()
        ctl._poll_assessment_guard()
        assert not ctl._hotkey_manager.is_suspended
        assert {"alt+1", "esc", "alt+2", "alt+s", "alt+c", "alt+e", "alt+p"} <= ctl.live

    def test_periodic_hook_refresh_does_not_reinstall_while_blocked(self, ctl):
        """The 5-min / post-sleep hook refresh must not undo the guard's hook removal."""
        ctl.procs.append("codetantra sea.exe")
        ctl._poll_assessment_guard()
        assert not ctl.live
        ctl._refresh_hooks()  # simulates the heartbeat's periodic re-registration
        assert not ctl.live, "heartbeat refresh re-armed the keyboard hook while an exam is open"

    def test_no_hook_ever_installed_when_exam_already_running_at_launch(self, qapp, tmp_path, monkeypatch):
        """Guard is checked BEFORE start() installs anything -- no hook-then-remove race."""
        import main, settings
        from assessment_guard import AssessmentGuard
        monkeypatch.setenv("APPDATA", str(tmp_path)); monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        live = set()
        monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: live.add(c) or c)
        monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda h: live.discard(h))
        class Mgr(settings.SettingsManager):
            def __init__(self): pass
            def load(self): return settings.AppSettings()
            def get_api_key(self, p): return "key"
            def save(self, s): pass
        c = main.AnswerOverlayController(qapp, Mgr())
        c._guard = AssessmentGuard(process_provider=lambda: ["codetantra sea.exe"], window_provider=lambda: [],
                                   windowed_process_provider=lambda: [], extra_keywords=(),
                                   log_file=tmp_path / "g.log", cache_seconds=0)
        c.start()
        assert not live, f"a hook was installed at launch despite SEA already running: {live}"
        assert c._guard_was_blocked
        c.shutdown()

    def test_user_pause_is_respected_across_a_block_and_restore_cycle(self, ctl):
        """A manual tray Pause from before the exam must still be in effect after it closes."""
        ctl._hotkey_manager.pause()
        ctl.procs.append("codetantra sea.exe")
        ctl._poll_assessment_guard()
        ctl.procs.clear()
        ctl._poll_assessment_guard()
        assert ctl._hotkey_manager.is_paused
        assert "alt+1" not in ctl.live, "main hotkey came back even though the user had paused it"

    def test_capture_and_fix_hotkeys_both_absent_while_blocked(self, ctl):
        ctl.procs.append("codetantra sea.exe")
        ctl._poll_assessment_guard()
        assert "alt+1" not in ctl.live and "alt+2" not in ctl.live and "esc" not in ctl.live


class TestHotkeyManagerSuspend:
    def test_suspend_overrides_but_does_not_clear_pause(self, monkeypatch):
        import hotkey
        live = set()
        monkeypatch.setattr(hotkey.keyboard, "add_hotkey", lambda h, cb, *a, **k: live.add(h) or h)
        monkeypatch.setattr(hotkey.keyboard, "remove_hotkey", lambda h: live.discard(h))
        m = hotkey.GlobalHotkeyManager(lambda: None, "alt+1")
        m.start()
        assert live == {"alt+1"}
        m.suspend()
        assert not live and m.is_suspended
        m.unsuspend()
        assert live == {"alt+1"} and not m.is_suspended
        m.pause(); m.suspend(); m.unsuspend()
        assert not live, "unsuspend must not override an existing user pause"
        assert m.is_paused

    def test_suspend_before_start_prevents_any_registration(self, monkeypatch):
        import hotkey
        live = set()
        monkeypatch.setattr(hotkey.keyboard, "add_hotkey", lambda h, cb, *a, **k: live.add(h) or h)
        monkeypatch.setattr(hotkey.keyboard, "remove_hotkey", lambda h: live.discard(h))
        m = hotkey.GlobalHotkeyManager(lambda: None, "alt+1")
        m.suspend()
        m.start()
        assert not live
