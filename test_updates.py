"""Unit tests for accuracy/speed MCQ upgrades, Alt+7 / X exit, and 10%-100% brightness."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw, ImageFont
from PyQt6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_parse_single_and_multi_mcq_responses():
    import ai_client

    single = ai_client.parse_mcq_response(
        json.dumps({"question": "2+2?", "answer": "B) 4", "explanation": "2+2=4."})
    )
    assert single == {"question": "2+2?", "answer": "B) 4", "explanation": "2+2=4."}

    multi = ai_client.parse_mcq_response(
        json.dumps(
            {
                "answers": [
                    {"question": "Q1", "answer": "B) Delhi", "explanation": "Capital of India."},
                    {"question": "Q2", "answer": "C) Oxygen", "explanation": "Supports combustion."},
                ]
            }
        )
    )
    assert multi["answer"] == "1. B) Delhi\n2. C) Oxygen"
    assert "1. Capital of India." in multi["explanation"]
    assert "2. Supports combustion." in multi["explanation"]


def test_clean_ocr_text_drops_noise_and_keeps_question_lines():
    import ai_client

    noisy = "\n".join(
        [
            "File Edit View History Bookmarks Profiles Tab Window Help",
            "12:45",
            "https://example.com/quiz/12",
            "Next >",
            "Q1. What is the time complexity of binary search?",
            "A) O(n)",
            "B) O(log n)",
            "C) O(1)",
            "D) O(n^2)",
        ]
    )
    cleaned = ai_client.clean_ocr_text(noisy)
    assert "Bookmarks" not in cleaned
    assert "https://example.com" not in cleaned
    assert "What is the time complexity of binary search?" in cleaned
    assert "B) O(log n)" in cleaned


def test_analyze_mcq_uses_fast_ocr_path_and_falls_back_to_vision(monkeypatch):
    import ai_client

    calls = []

    def fake_ollama_chat_json(*, model, messages, **kwargs):
        calls.append((model, messages))
        if len(calls) == 1:
            return json.dumps(
                {
                    "answers": [
                        {"question": "Q1", "answer": "B) O(log n)", "explanation": "Halves search space."},
                        {"question": "Q2", "answer": "A) Stack", "explanation": "LIFO order."},
                    ]
                }
            )
        return json.dumps({"question": "Vis", "answer": "C) 42", "explanation": "From image."})

    monkeypatch.setattr(ai_client, "ensure_ollama_running", lambda: True)
    monkeypatch.setattr(ai_client, "list_ollama_models", lambda: ["qwen2.5:3b", "gemma3:4b"])
    monkeypatch.setattr(ai_client, "_ollama_chat_json", fake_ollama_chat_json)

    # Non-trivial OCR text routes straight to fast text model without sending image
    res_ocr = ai_client.analyze_mcq_data_url(
        image_data_url="data:image/jpeg;base64,AAAA",
        model="qwen2.5:3b",
        provider="ollama",
        ocr_text="Q1. Binary search?\nA) O(n)\nB) O(log n)\nQ2. LIFO structure?\nA) Stack\nB) Queue",
    )
    assert res_ocr["answer"] == "1. B) O(log n)\n2. A) Stack"
    assert "images" not in calls[0][1][1]

    # Empty OCR falls back to vision model with image attached
    res_vis = ai_client.analyze_mcq_data_url(
        image_data_url="data:image/jpeg;base64,AAAA",
        model="qwen2.5:3b",
        provider="ollama",
        ocr_text="",
    )
    assert res_vis["answer"] == "C) 42"
    assert calls[1][0] == "gemma3:4b"
    assert calls[1][1][1]["images"] == ["AAAA"]


def test_extract_screen_text_reads_rendered_mcq_image():
    import capture

    img = Image.new("RGB", (900, 320), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    draw.text((30, 30), "Question 1: Which planet is known as the Red Planet?", fill="black", font=font)
    draw.text((30, 80), "A) Venus", fill="black", font=font)
    draw.text((30, 120), "B) Mars", fill="black", font=font)
    draw.text((30, 160), "C) Jupiter", fill="black", font=font)

    text = capture.extract_screen_text(img)
    assert "Red Planet" in text
    assert "Mars" in text


def test_brightness_slider_and_settings_clamp_min_10_percent(qapp, tmp_path, monkeypatch):
    import settings

    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)
    s_low = settings.AppSettings.from_dict({"brightness": 2})
    assert s_low.brightness == 10
    s_high = settings.AppSettings.from_dict({"brightness": 180})
    assert s_high.brightness == 100

    mgr = settings.SettingsManager(tmp_path / "settings.json")
    mgr.save(settings.AppSettings(brightness=42))
    reloaded = mgr.load()
    assert reloaded.brightness == 42

    with patch("hotkey.keyboard.parse_hotkey", return_value=()):
        dlg = settings.SettingsDialog(mgr, reloaded)
        try:
            assert dlg._brightness_slider.minimum() == 10
            assert dlg._brightness_slider.maximum() == 100
            assert dlg._brightness_slider.value() == 42
            assert dlg._brightness_value_label.text() == "42%"

            emitted = []
            dlg.brightness_changed.connect(emitted.append)
            dlg._brightness_slider.setValue(10)
            assert dlg._brightness_value_label.text() == "10%"
            assert emitted[-1] == 10
        finally:
            dlg.close()


def test_close_button_hides_to_tray_and_explicit_quit_exits(qapp, tmp_path, monkeypatch):
    import main
    import settings
    from settings import AppSettings, SettingsManager

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    registered = {}

    def fake_add_hotkey(combo, cb, *a, **k):
        registered[combo] = cb
        return combo

    monkeypatch.setattr(main.keyboard, "add_hotkey", fake_add_hotkey)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)

    mgr = SettingsManager(tmp_path / "settings.json")
    mgr.save(AppSettings(brightness=25))
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": False, "reason": ""})()})()

    shutdown_calls = []
    monkeypatch.setattr(ctl, "shutdown", lambda: shutdown_calls.append("shutdown"))
    ctl._overlay.exit_requested.disconnect()
    ctl._exit_triggered.disconnect()
    ctl._quit_action.triggered.disconnect()
    ctl._overlay.exit_requested.connect(ctl.shutdown)
    ctl._exit_triggered.connect(ctl.shutdown)
    ctl._quit_action.triggered.connect(ctl.shutdown)

    assert ctl._overlay.windowOpacity() == pytest.approx(0.25, abs=0.02)
    ctl._overlay.set_brightness(3)
    assert ctl._overlay.windowOpacity() == pytest.approx(0.10, abs=0.02)

    # Clicking X or closing the overlay root window hides to tray without shutting down
    ctl._overlay.show_panel()
    assert ctl._overlay.isVisible()
    ctl._overlay._close_button.click()
    qapp.processEvents()
    assert not ctl._overlay.isVisible()
    assert shutdown_calls == []
    assert ctl.has_explicit_exit is False

    ctl._overlay.show_panel()
    ctl._overlay.close()
    qapp.processEvents()
    assert not ctl._overlay.isVisible()
    assert shutdown_calls == []

    # Explicit Quit in tray menu, Quit App in Settings, and Alt+7 trigger shutdown
    ctl._quit_action.trigger()
    qapp.processEvents()
    assert len(shutdown_calls) == 1

    with patch("hotkey.keyboard.parse_hotkey", return_value=()):
        dlg = settings.SettingsDialog(mgr, ctl._settings)
        dlg.exit_requested.connect(ctl.shutdown)
        dlg._quit_btn.click()
        dlg.close()
    assert len(shutdown_calls) == 2

    ctl._install_hooks()
    assert settings.DEFAULT_HOTKEYS["exit"] == "alt+7"
    assert "alt+7" in registered
    assert ctl._overlay._exit_shortcut.key().toString().lower() == "alt+7"
    registered["alt+7"]()
    qapp.processEvents()
    assert len(shutdown_calls) == 3

    # Customizing exit shortcut updates overlay shortcut and hook registration
    ctl._settings.hotkeys["exit"] = "alt+9"
    ctl._refresh_hooks()
    ctl._overlay.set_exit_hotkey("alt+9")
    assert "alt+9" in registered
    assert ctl._overlay._exit_shortcut.key().toString().lower() == "alt+9"

    # Alt+H (hide/show) and Alt+B (10% brightness) hooks registered and wired
    assert settings.DEFAULT_HOTKEYS["hide"] == "alt+h"
    assert settings.DEFAULT_HOTKEYS["dim"] == "alt+b"
    assert "alt+h" in registered
    assert "alt+b" in registered
    ctl._overlay.show_panel()
    assert ctl._overlay.isVisible()
    registered["alt+h"]()
    qapp.processEvents()
    assert not ctl._overlay.isVisible()
    registered["alt+h"]()
    qapp.processEvents()
    assert ctl._overlay.isVisible()

    ctl._overlay.set_brightness(50)
    assert ctl._overlay.windowOpacity() == pytest.approx(0.50, abs=0.02)
    registered["alt+b"]()
    qapp.processEvents()
    assert ctl._overlay.windowOpacity() == pytest.approx(0.10, abs=0.02)
    registered["alt+b"]()
    qapp.processEvents()
    assert ctl._overlay.windowOpacity() == pytest.approx(0.50, abs=0.02)
    ctl._overlay.allow_close()
    ctl._overlay.close()


def test_alt_p_types_at_45_wpm_and_pauses_resumes_exact_position(qapp, tmp_path, monkeypatch):
    import threading
    import time
    import main
    import settings

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)

    assert settings.DEFAULT_PASTE_WPM == 45
    assert settings.AppSettings.from_dict({}).paste_wpm == 45
    assert settings.AppSettings.from_dict({"paste_wpm": 1}).paste_wpm == 5
    assert settings.AppSettings.from_dict({"paste_wpm": 999}).paste_wpm == 200

    with patch("hotkey.keyboard.parse_hotkey", return_value=()):
        mgr = settings.SettingsManager(tmp_path / "settings.json")
        dlg = settings.SettingsDialog(mgr, settings.AppSettings())
        try:
            assert dlg._paste_wpm_spin.value() == 45
        finally:
            dlg.close()

    typed: list[str] = []
    waits: list[float] = []
    released: list[str] = []

    class FakeEvent:
        def __init__(self):
            self._flag = False

        def is_set(self):
            return self._flag

        def set(self):
            self._flag = True

        def wait(self, timeout=None):
            waits.append(timeout)
            return self._flag

    monkeypatch.setattr(main.keyboard, "release", lambda key: released.append(key))
    monkeypatch.setattr(
        main.keyboard,
        "write",
        lambda ch, delay=0, restore_state_after=True: typed.append((ch, delay, restore_state_after)),
    )

    ev = FakeEvent()
    main.AnswerOverlayController._type_text_at_wpm("a\r\nb", wpm=45, stop_event=ev)
    expected_delay = 60.0 / (45 * 5.0)
    assert released == ["alt"]
    assert [c for c, _, _ in typed] == ["a", "\n", "b"]
    assert all(delay == 0 and restore is False for _, delay, restore in typed)
    assert waits == [pytest.approx(expected_delay), pytest.approx(expected_delay)]

    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)
    ctl = main.AnswerOverlayController(qapp, settings.SettingsManager(tmp_path / "settings2.json"))
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": False, "reason": ""})()})()
    ctl._paste_text = "HELLO"

    stream: list[str] = []
    second_char_written = threading.Event()
    monkeypatch.setattr(
        main.keyboard,
        "write",
        lambda ch, delay=0, restore_state_after=True: (
            stream.append(ch),
            second_char_written.set() if len(stream) >= 2 else None,
        ),
    )

    stop_ev = threading.Event()
    ctl._paste_active_text = "HELLO"
    ctl._paste_offset = 0
    ctl._paste_paused = False
    ctl._paste_stop_event = stop_ev
    ctl._start_paste_thread("HELLO", 45, stop_ev)
    assert second_char_written.wait(timeout=3.0)

    ctl.paste_last_code()
    assert ctl._paste_paused is True
    paused_at = ctl._paste_offset
    assert paused_at == len(stream)
    assert 2 <= paused_at < len("HELLO")

    ctl.paste_last_code()
    end = time.monotonic() + 5.0
    while time.monotonic() < end and (
        len(stream) < len("HELLO")
        or (ctl._paste_thread is not None and ctl._paste_thread.is_alive())
    ):
        qapp.processEvents()
        time.sleep(0.05)

    assert "".join(stream) == "HELLO"
    assert ctl._paste_paused is False
    assert ctl._paste_offset == 0


def test_alt_1_minimal_10_percent_and_alt_4_theory_independent(qapp, tmp_path, monkeypatch):
    import time
    import capture
    import main
    import settings

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    white_url = capture.encode_jpeg_data_url(capture.compress_image_to_jpeg(Image.new("RGB", (64, 64), "white")))
    black_url = capture.encode_jpeg_data_url(capture.compress_image_to_jpeg(Image.new("RGB", (64, 64), "black")))
    current_shot = {"url": white_url}

    registered = {}
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: registered.setdefault(c, cb) or c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)
    monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: current_shot["url"])
    monkeypatch.setattr(
        main,
        "analyze_mcq_data_url",
        lambda **k: {"question": "Powerhouse?", "answer": "B) Mitochondria", "explanation": "ATP"},
    )
    monkeypatch.setattr(
        main,
        "solve_theory_data_url",
        lambda **k: "Polymorphism allows one interface to represent multiple forms.",
    )

    mgr = settings.SettingsManager(tmp_path / "settings.json")
    mgr.save(settings.AppSettings())
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": False, "reason": ""})()})()
    ctl._hotkey_manager.start()
    ctl._install_hooks()

    for expected in ("alt+1", "alt+2", "alt+4", "alt+s", "alt+c", "alt+e", "alt+p", "alt+l", "alt+h", "alt+b", "alt+7", "esc"):
        if expected == "alt+1":
            assert ctl._hotkey_manager.hotkey == "alt+1"
        else:
            assert expected in registered

    ctl._hotkey_triggered.emit()
    end = time.monotonic() + 3.0
    while time.monotonic() < end and (ctl._in_flight or ctl.has_running_jobs()):
        qapp.processEvents()
        time.sleep(0.01)

    assert ctl._overlay.isVisible()
    assert ctl._overlay._answer_label.text() == "B) Mitochondria"
    assert ctl._overlay.windowOpacity() == pytest.approx(0.10, abs=0.02)
    assert not ctl._overlay._header_widget.isVisible()
    assert not ctl._overlay._selector_widget.isVisible()
    assert not ctl._overlay._tool_widget.isVisible()
    assert not ctl._overlay._input_widget.isVisible()
    assert not ctl._overlay._explanation_label.isVisible()
    assert "#FFFFFF" in ctl._overlay._card.styleSheet()

    current_shot["url"] = black_url
    registered["alt+4"]()
    end = time.monotonic() + 3.0
    while time.monotonic() < end and (ctl._in_flight or ctl.has_running_jobs()):
        qapp.processEvents()
        time.sleep(0.01)

    assert ctl._overlay.isVisible()
    assert "Polymorphism" in ctl._overlay._answer_label.text()
    assert ctl._paste_text == "Polymorphism allows one interface to represent multiple forms."
    assert ctl._overlay.windowOpacity() == pytest.approx(1.0, abs=0.02)
    assert not ctl._overlay._minimal_mcq_mode
    assert "rgba(11, 14, 18, 245)" in ctl._overlay._card.styleSheet()

    current_shot["url"] = white_url
    registered["alt+4"]()
    end = time.monotonic() + 3.0
    while time.monotonic() < end and (ctl._in_flight or ctl.has_running_jobs()):
        qapp.processEvents()
        time.sleep(0.01)

    assert "rgba(255, 255, 255, 248)" in ctl._overlay._card.styleSheet()
    assert "#0F172A" in ctl._overlay._answer_label.styleSheet()
    ctl._overlay.close()


def test_codetantra_lifecycle_status_messages_and_clean_exit(qapp, tmp_path, monkeypatch):
    import main
    from assessment_guard import AssessmentGuard
    from settings import AppSettings, SettingsManager

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    procs: list[str] = []
    live_hooks: set[str] = set()
    quit_calls: list[str] = []

    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: live_hooks.add(c) or c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda h: live_hooks.discard(h))
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)
    monkeypatch.setattr(qapp, "quit", lambda: quit_calls.append("quit"))

    mgr = SettingsManager(tmp_path / "settings.json")
    mgr.save(AppSettings())
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = AssessmentGuard(
        process_provider=lambda: list(procs),
        window_provider=lambda: [],
        windowed_process_provider=lambda: [],
        extra_keywords=(),
        log_file=tmp_path / "guard.log",
        cache_seconds=0,
    )
    ctl.start(open_settings_on_start=False)

    # 1. Independent launch -> practice hooks active
    assert not ctl._guard_was_blocked
    assert "alt+1" in live_hooks

    # 2. CodeTantra SEA starts -> disabled notice, hooks removed, overlay immediately hidden to tray
    procs.append("codetantra-sea.exe")
    ctl._poll_assessment_guard()
    assert ctl._guard_was_blocked
    assert "Secure Assessment Detected – AI Assistance Disabled" in ctl._overlay._answer_label.text()
    assert "Restricted" in ctl._tray.toolTip()
    assert not ctl._overlay.isVisible()
    assert live_hooks == set()
    ctl.trigger_capture()
    assert not ctl._in_flight

    # 3. Partial close checks uncached state; full termination restores practice mode
    procs.clear()
    ctl._poll_assessment_guard()
    assert not ctl._guard_was_blocked
    assert not ctl._restricted_hide_timer.isActive()
    assert "Assessment Environment Closed – Practice Mode Available" in ctl._overlay._answer_label.text()
    assert "Restricted" not in ctl._tray.toolTip()
    assert "alt+1" in live_hooks

    # 4. Shutdown displays Application Exiting..., stops timers/hooks/listeners, and quits cleanly
    exiting_seen: list[str] = []
    orig_show_status = ctl._overlay.show_status

    def spy_show_status(msg, title="Status", persist=False, present=True):
        exiting_seen.append(msg)
        return orig_show_status(msg, title=title, persist=persist, present=present)

    monkeypatch.setattr(ctl._overlay, "show_status", spy_show_status)
    ctl.shutdown()
    assert any("Application Exiting..." in m for m in exiting_seen)
    assert not ctl._guard_timer.isActive()
    assert not ctl._heartbeat_timer.isActive()
    assert live_hooks == set()
    assert quit_calls == ["quit"]


def test_single_instance_mutex_prevents_duplicates(monkeypatch):
    import main

    monkeypatch.setattr(main, "SINGLE_INSTANCE_MUTEX", "Local\\AIAnswerOverlayTestMutex_Unit")
    h1 = main._acquire_single_instance_mutex()
    assert h1 is not None and h1 is not True
    try:
        h2 = main._acquire_single_instance_mutex()
        assert h2 is None
    finally:
        main._release_single_instance_mutex(h1)

    h3 = main._acquire_single_instance_mutex()
    assert h3 is not None and h3 is not True
    main._release_single_instance_mutex(h3)


def test_guard_error_resilience_and_ui_state_consistency(qapp, tmp_path, monkeypatch):
    import main
    from assessment_guard import AssessmentGuard
    from settings import AppSettings, SettingsManager

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda *a, **k: object())
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)

    procs = ["chrome.exe"]
    titles = ["Lab: Python Loops - CodeTantra - Google Chrome"]
    mgr = SettingsManager(tmp_path / "settings.json")
    mgr.save(AppSettings())
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = AssessmentGuard(
        process_provider=lambda: list(procs),
        window_provider=lambda: list(titles),
        windowed_process_provider=lambda: [],
        extra_keywords=(),
        log_file=tmp_path / "guard.log",
        cache_seconds=0,
    )
    ctl.start(open_settings_on_start=False)

    # Browser practice on CodeTantra stays active with zero false positive
    assert not ctl._guard_was_blocked
    assert not ctl._assistance_blocked()

    # CodeTantra SEA triggers restriction; toggle_pause/apply_settings keep Restricted tooltip
    procs.append("codetantra-sea.exe")
    ctl._poll_assessment_guard()
    assert ctl._guard_was_blocked
    assert "Restricted" in ctl._tray.toolTip()
    ctl.toggle_pause()
    assert "Restricted" in ctl._tray.toolTip()
    ctl._apply_settings(AppSettings())
    assert "Restricted" in ctl._tray.toolTip()

    # Late worker failures while restricted do not overwrite restriction UI
    ctl._on_analysis_failed("network error")
    assert "Secure Assessment Detected – AI Assistance Disabled" in ctl._overlay._answer_label.text()

    # Transient exception inside guard check does not crash _poll_assessment_guard
    monkeypatch.setattr(ctl._guard, "check", lambda **k: (_ for _ in ()).throw(RuntimeError("OS handle race")))
    ctl._poll_assessment_guard()
    ctl.shutdown()


def test_analyze_mcq_data_urls_multipage_ocr_and_vision_fallback(monkeypatch):
    import ai_client

    calls = []

    def fake_ollama_chat_json(*, model, messages, **kwargs):
        calls.append((model, messages, kwargs))
        if len(calls) == 1:
            return json.dumps(
                {
                    "answers": [
                        {"number": 1, "answer": "B) Merge sort", "explanation": "O(n log n) worst."},
                        {"number": 2, "answer": "D) 42", "explanation": "Combined across pages."},
                    ]
                }
            )
        if len(calls) == 2:
            return json.dumps({"answers": [{"number": 1, "answer": "A) Tree", "explanation": "From diagram."}]})
        return json.dumps({"answer": "C) Single", "explanation": "Single page."})

    monkeypatch.setattr(ai_client, "ensure_ollama_running", lambda: True)
    monkeypatch.setattr(ai_client, "list_ollama_models", lambda: ["qwen2.5:3b", "gemma3:4b"])
    monkeypatch.setattr(ai_client, "_ollama_chat_json", fake_ollama_chat_json)

    with pytest.raises(ai_client.AIClientError):
        ai_client.analyze_mcq_data_urls([])

    # Multi-page OCR fast path combines page texts without attaching images
    res_ocr = ai_client.analyze_mcq_data_urls(
        image_data_urls=["data:image/jpeg;base64,PAGE1", "data:image/jpeg;base64,PAGE2"],
        model="qwen2.5:3b",
        provider="ollama",
        ocr_texts=[
            "Q1. Best worst-case sorting algorithm?\nA) Quick\nB) Merge sort",
            "Q2. Continued from page 1 with options:\nC) 40\nD) 42",
        ],
    )
    assert res_ocr["answer"] == "1. B) Merge sort\n2. D) 42"
    assert "--- Page 1 ---" in calls[0][1][1]["content"]
    assert "--- Page 2 ---" in calls[0][1][1]["content"]
    assert "images" not in calls[0][1][1]
    assert calls[0][2]["num_ctx"] == 4096

    # If any page lacks enough OCR text (e.g. diagram page), fall back to vision across all pages
    res_vis = ai_client.analyze_mcq_data_urls(
        image_data_urls=["data:image/jpeg;base64,DIAG1", "data:image/jpeg;base64,OPT2"],
        model="qwen2.5:3b",
        provider="ollama",
        ocr_texts=["", "A) Tree\nB) Graph\nC) Stack\nD) Queue"],
    )
    assert res_vis["answer"] == "A) Tree"
    assert calls[1][0] == "gemma3:4b"
    assert calls[1][1][1]["images"] == ["DIAG1", "OPT2"]

    # Single-page call delegates cleanly
    res_single = ai_client.analyze_mcq_data_urls(
        image_data_urls=["data:image/jpeg;base64,ONLY1"],
        model="qwen2.5:3b",
        provider="ollama",
        ocr_texts=["Q1. Only one page here? A) No B) Yes C) Single"],
    )
    assert res_single["answer"] == "C) Single"


def test_alt_s_multipage_mcq_then_alt_1_solves_and_clears(qapp, tmp_path, monkeypatch):
    import time
    import main
    import settings

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)

    registered = {}
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: registered.setdefault(c, cb) or c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)

    shots = iter([
        "data:image/jpeg;base64,PAGE1",
        "data:image/jpeg;base64,PAGE1",
        "data:image/jpeg;base64,PAGE2",
        "data:image/jpeg;base64,PAGE3",
        "data:image/jpeg;base64,SINGLE4",
    ])
    monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: next(shots))
    monkeypatch.setattr(main, "ocr_text_from_data_url", lambda url: f"OCR text for {url} with enough characters")

    multi_calls = []
    single_calls = []
    monkeypatch.setattr(
        main,
        "analyze_mcq_data_urls",
        lambda **k: multi_calls.append(k) or {
            "question": "2 MCQs",
            "answer": "1. B) Option 2\n2. D) Option 4",
            "explanation": "",
        },
    )
    monkeypatch.setattr(
        main,
        "analyze_mcq_data_url",
        lambda **k: single_calls.append(k) or {
            "question": "Single",
            "answer": "A) Fresh single",
            "explanation": "",
        },
    )

    mgr = settings.SettingsManager(tmp_path / "settings.json")
    mgr.save(settings.AppSettings())
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": False, "reason": ""})()})()
    ctl._hotkey_manager.start()
    ctl._install_hooks()

    assert settings.DEFAULT_HOTKEYS["save_page"] == "alt+s"
    assert "alt+s" in registered

    def wait_idle():
        end = time.monotonic() + 3.0
        while time.monotonic() < end and (ctl._in_flight or ctl.has_running_jobs()):
            qapp.processEvents()
            time.sleep(0.01)

    # Save Page 1 via Alt+S
    registered["alt+s"]()
    wait_idle()
    assert len(ctl._pages) == 1
    assert "Alt+S" in ctl._overlay._answer_label.text()
    assert "Alt+1" in ctl._overlay._answer_label.text()

    # Duplicate Alt+S on same screen does not duplicate Page 1
    registered["alt+s"]()
    wait_idle()
    assert len(ctl._pages) == 1
    assert "already saved" in ctl._overlay._answer_label.text()

    # Save Page 2 via Alt+S
    registered["alt+s"]()
    wait_idle()
    assert len(ctl._pages) == 2

    # Press Alt+1 on Page 3 -> solves [PAGE1, PAGE2, PAGE3] and clears saved pages
    ctl._hotkey_triggered.emit()
    wait_idle()
    assert len(multi_calls) == 1
    assert multi_calls[0]["image_data_urls"] == [
        "data:image/jpeg;base64,PAGE1",
        "data:image/jpeg;base64,PAGE2",
        "data:image/jpeg;base64,PAGE3",
    ]
    assert ctl._pages == []
    assert ctl._overlay._answer_label.text() == "1. B) Option 2\n2. D) Option 4"
    assert ctl._overlay.windowOpacity() == pytest.approx(0.10, abs=0.02)

    # Next Alt+1 without saved pages solves only the current single screen
    ctl._hotkey_triggered.emit()
    wait_idle()
    assert len(single_calls) == 1
    assert single_calls[0]["image_data_url"] == "data:image/jpeg;base64,SINGLE4"
    assert ctl._overlay._answer_label.text() == "A) Fresh single"
    ctl.shutdown()


def test_multipage_mcq_dedup_last_page_and_preserve_on_error(qapp, tmp_path, monkeypatch):
    import time
    import ai_client
    import main
    import settings

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)
    monkeypatch.setattr(main, "ocr_text_from_data_url", lambda url: f"OCR text for {url} long enough")

    shots = iter([
        "data:image/jpeg;base64,P1",
        "data:image/jpeg;base64,P2",
        "data:image/jpeg;base64,P2",  # Alt+1 while still on P2
        "data:image/jpeg;base64,P2",  # retry Alt+1
    ])
    monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: next(shots))

    seen = []

    def flaky_multi(**k):
        seen.append(list(k["image_data_urls"]))
        if len(seen) == 1:
            raise ai_client.AIClientError("Temporary network failure")
        return {"question": "Q", "answer": "C) Recovered", "explanation": ""}

    monkeypatch.setattr(main, "analyze_mcq_data_urls", flaky_multi)

    mgr = settings.SettingsManager(tmp_path / "settings.json")
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": False, "reason": ""})()})()

    def wait_idle():
        end = time.monotonic() + 3.0
        while time.monotonic() < end and (ctl._in_flight or ctl.has_running_jobs()):
            qapp.processEvents()
            time.sleep(0.01)

    ctl.trigger_add_page()
    wait_idle()
    ctl.trigger_add_page()
    wait_idle()
    assert ctl._pages == ["data:image/jpeg;base64,P1", "data:image/jpeg;base64,P2"]

    # First Alt+1 fails -> pages are preserved and P2 is not duplicated
    ctl.trigger_capture()
    wait_idle()
    assert seen[0] == ["data:image/jpeg;base64,P1", "data:image/jpeg;base64,P2"]
    assert ctl._pages == ["data:image/jpeg;base64,P1", "data:image/jpeg;base64,P2"]
    assert "Temporary network failure" in ctl._overlay._answer_label.text()

    # Retry Alt+1 succeeds -> pages cleared
    ctl.trigger_capture()
    wait_idle()
    assert seen[1] == ["data:image/jpeg;base64,P1", "data:image/jpeg;base64,P2"]
    assert ctl._pages == []
    assert ctl._overlay._answer_label.text() == "C) Recovered"
    ctl.shutdown()


def test_v2_settings_migrates_ctrl_s_back_to_alt_s_once(tmp_path, monkeypatch):
    import settings

    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)
    cfg_path = tmp_path / "settings.json"
    cfg_path.write_text(
        json.dumps(
            {
                "provider": "gemini",
                "model": "gemini-3.5-flash-lite",
                "settings_version": 2,
                "hotkeys": {
                    "mcq": "alt+1",
                    "code": "alt+2",
                    "theory": "alt+4",
                    "save_page": "ctrl+s",
                    "clear_pages": "alt+c",
                    "fix_error": "alt+e",
                    "paste": "alt+p",
                    "hide": "alt+h",
                    "dim": "alt+b",
                    "exit": "alt+7",
                },
            }
        ),
        encoding="utf-8",
    )
    mgr = settings.SettingsManager(cfg_path)
    loaded = mgr.load()
    assert loaded.hotkeys["save_page"] == "alt+s"
    assert loaded.settings_version == settings.CURRENT_SETTINGS_VERSION
    persisted = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert persisted["hotkeys"]["save_page"] == "alt+s"
    assert persisted["settings_version"] == settings.CURRENT_SETTINGS_VERSION

    # Explicit user choice back to ctrl+s in v3 is preserved
    loaded.hotkeys["save_page"] = "ctrl+s"
    mgr.save(loaded)
    reloaded = mgr.load()
    assert reloaded.hotkeys["save_page"] == "ctrl+s"


def test_compact_code_for_paste_all_languages():
    import ai_client

    py_src = (
        "# Top comment\n"
        "def solve(nums, target):\n"
        '    """Docstring that should be removed."""\n'
        '    tag = "http://x#y  keep"\n'
        '    keep_doc = """stay\n'
        'here"""\n'
        "\n"
        "    mid = (nums[0] + target) // 2  # inline\n"
        "    if mid > 0:\n"
        "        return -1\n"
        "    return mid\n"
    )
    py_out = ai_client.compact_code_for_paste(py_src, language="Python")
    assert "#" not in py_out.replace("http://x#y  keep", "")
    assert "Docstring" not in py_out
    assert "http://x#y  keep" in py_out
    assert 'keep_doc="""stay\nhere"""' in py_out
    assert "mid=(nums[0]+target)//2" in py_out
    assert " if mid>0:\n  return -1\n return mid" in py_out
    assert "\n\n" not in py_out

    cpp_src = (
        "#include <iostream>\n"
        "// comment\n"
        "int main() {\n"
        "    int x = 10; /* inline */\n"
        "    int *p = &x;\n"
        "    int y = x / *p;\n"
        '    const char* s = "a // b /* c */  d";\n'
        "\n"
        "    for (int i = 0; i < x; i++) {\n"
        "        if (i == 5) return -1;\n"
        "    }\n"
        "    return 0;\n"
        "}\n"
    )
    cpp_out = ai_client.compact_code_for_paste(cpp_src, language="C++")
    assert "#include <iostream>" in cpp_out
    assert "// comment" not in cpp_out
    assert "/* inline */" not in cpp_out
    assert '"a // b /* c */  d"' in cpp_out
    assert "x / *p" in cpp_out and "/*" not in cpp_out.replace('"a // b /* c */  d"', "")
    assert "int x=10;" in cpp_out
    assert "for(int i=0;i<x;i++){" in cpp_out
    assert all(not line.startswith(" ") for line in cpp_out.splitlines())

    sql_src = (
        "-- Header comment\n"
        "SELECT id, name /* inline */\n"
        "FROM users\n"
        "\n"
        "WHERE status = 'active -- stay' AND age >= 18;\n"
    )
    sql_out = ai_client.compact_code_for_paste(sql_src, language="SQL")
    assert "Header comment" not in sql_out
    assert "/* inline */" not in sql_out
    assert "'active -- stay'" in sql_out
    assert "SELECT id,name" in sql_out
    assert "WHERE status='active -- stay' AND age>=18;" in sql_out


def test_alt_l_direct_paste_and_alt_p_45wpm_compact_code(qapp, tmp_path, monkeypatch):
    import time
    import main
    import settings

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)

    registered = {}
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: registered.setdefault(c, cb) or c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main.keyboard, "is_pressed", lambda *_: False)
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)

    sent = []
    released = []
    typed = []
    monkeypatch.setattr(main.keyboard, "release", lambda k: released.append(k))
    monkeypatch.setattr(main.keyboard, "send", lambda k: sent.append(k))
    monkeypatch.setattr(main.keyboard, "write", lambda ch, delay=0, restore_state_after=True: typed.append(ch))

    monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: "data:image/jpeg;base64,CODE1")
    monkeypatch.setattr(
        main,
        "solve_coding_data_urls",
        lambda **k: {
            "language": "Python",
            "code": "# solve\ndef f(x):\n    y = x + 1\n\n    return y\n",
            "explanation": "O(1)",
        },
    )

    mgr = settings.SettingsManager(tmp_path / "settings.json")
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": False, "reason": ""})()})()
    ctl._hotkey_manager.start()
    ctl._install_hooks()

    assert settings.DEFAULT_HOTKEYS["paste"] == "alt+p"
    assert settings.DEFAULT_HOTKEYS["direct_paste"] == "alt+l"
    assert "alt+p" in registered
    assert "alt+l" in registered

    def wait_idle(cond):
        end = time.monotonic() + 3.0
        while time.monotonic() < end and not cond():
            qapp.processEvents()
            time.sleep(0.01)

    # Solve coding question (Alt+2)
    ctl.trigger_solve_code()
    wait_idle(lambda: not ctl._in_flight and not ctl.has_running_jobs())
    assert ctl._paste_is_code is True

    # Alt+L copies compacted code and triggers ctrl+v direct paste
    registered["alt+l"]()
    wait_idle(lambda: len(sent) >= 1)
    expected_compact = "def f(x):\n y=x+1\n return y"
    assert qapp.clipboard().text() == expected_compact
    assert sent == ["ctrl+v"]
    assert "alt" in released

    # Alt+P types the same compacted code at configured WPM (not theory text)
    ctl._settings.paste_wpm = 200
    registered["alt+p"]()
    wait_idle(lambda: len(typed) >= len(expected_compact) and (ctl._paste_thread is None or not ctl._paste_thread.is_alive()))
    assert "".join(typed) == expected_compact

    # Theory answers keep prose untouched when pasted
    ctl._on_theory_finished("Energy is conserved.  First law.")
    assert ctl._paste_is_code is False
    assert ctl._prepared_paste_text() == "Energy is conserved.  First law."

    # Blocked assessment prevents Alt+L direct paste
    sent.clear()
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": True, "reason": "exam"})()})()
    ctl.direct_paste_last_code()
    qapp.processEvents()
    assert sent == []
    ctl.shutdown()


def test_capture_protect_windows_and_macos(qapp, tmp_path, monkeypatch):
    import capture_protect as cp
    from PyQt6.QtWidgets import QWidget

    monkeypatch.setattr(cp, "_LOG_PATH", tmp_path / "cp.log")

    # Windows path: WDA_EXCLUDEFROMCAPTURE (0x11) and WDA_MONITOR fallback
    class FakeUser32:
        def __init__(self, fail_exclude=False):
            self.affinity = {}
            self.fail_exclude = fail_exclude

        def SetWindowDisplayAffinity(self, hwnd, val):
            if self.fail_exclude and val == cp.WDA_EXCLUDEFROMCAPTURE:
                return 0
            self.affinity[hwnd] = val
            return 1

        def GetWindowDisplayAffinity(self, hwnd, ptr):
            # ctypes.byref passes CArgObject; write via _obj
            ptr._obj.value = self.affinity.get(hwnd, cp.WDA_NONE)
            return 1

        def GetAncestor(self, hwnd, flag):
            return hwnd

    w = QWidget()
    w.setWindowTitle("Overlay")
    fake_u32 = FakeUser32(fail_exclude=False)
    monkeypatch.setattr(cp, "_IS_WINDOWS", True)
    monkeypatch.setattr(cp, "_IS_MACOS", False)
    monkeypatch.setattr(cp, "_user32", fake_u32, raising=False)

    assert cp.exclude_from_capture(w, True) is True
    assert fake_u32.affinity[cp._root_hwnd(w)] == cp.WDA_EXCLUDEFROMCAPTURE

    fake_u32_old = FakeUser32(fail_exclude=True)
    monkeypatch.setattr(cp, "_user32", fake_u32_old, raising=False)
    assert cp.exclude_from_capture(w, True) is True
    assert fake_u32_old.affinity[cp._root_hwnd(w)] == cp.WDA_MONITOR

    # macOS path: NSWindow.setSharingType_(NSWindowSharingNone = 0)
    monkeypatch.setattr(cp, "_IS_WINDOWS", False)
    monkeypatch.setattr(cp, "_IS_MACOS", True)
    state = {"sharing": cp.NSWindowSharingReadOnly}

    def fake_msg_ptr(obj, sel):
        return 0xBEEF

    def fake_msg_responds(obj, sel, arg):
        return True

    def fake_msg_ulong(obj, sel):
        return state["sharing"]

    def fake_msg_set_ulong(obj, sel, val):
        state["sharing"] = int(val)

    monkeypatch.setattr(
        cp,
        "_load_mac_objc",
        lambda: (fake_msg_ptr, fake_msg_responds, fake_msg_ulong, fake_msg_set_ulong, 1, 2, 3, 4),
    )
    monkeypatch.setattr(w, "winId", lambda: 0xCAFE)
    assert cp.exclude_from_capture(w, True) is True
    assert state["sharing"] == cp.NSWindowSharingNone
    assert cp.exclude_from_capture(w, False) is True
    assert state["sharing"] == cp.NSWindowSharingReadOnly
    w.close()


def test_controller_installs_capture_protect_and_overlay_uses_mask_on_windows(qapp, tmp_path, monkeypatch):
    import sys
    import main
    import overlay as overlay_mod
    import settings

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)

    protected = []
    monkeypatch.setattr(overlay_mod, "exclude_from_capture", lambda w, en=True: protected.append((w, en)) or True)

    mgr = settings.SettingsManager(tmp_path / "settings.json")
    ctl = main.AnswerOverlayController(qapp, mgr)
    assert ctl._capture_protect.enabled is True
    ctl._overlay.show_panel()
    qapp.processEvents()
    assert any(w is ctl._overlay and en is True for w, en in protected)
    if sys.platform.startswith("win"):
        assert not ctl._overlay.testAttribute(overlay_mod.Qt.WidgetAttribute.WA_TranslucentBackground)
        assert not ctl._overlay.mask().isEmpty()
    ctl.shutdown()
    assert ctl._capture_protect.enabled is False


def test_guard_survives_browser_termination_errors_and_clears_stale_cache(tmp_path, monkeypatch):
    import sys
    import types
    import assessment_guard as ag

    # Simulate valid vs forcefully closed browser windows
    live_hwnds = {101}
    monkeypatch.setattr(ag, "_is_window_valid", lambda h: h in live_hwnds)
    ag.clear_browser_url_cache()

    class FakeAuto:
        calls = 0

        @staticmethod
        def SetGlobalSearchTimeout(_t):
            return None

        @staticmethod
        def ControlFromHandle(hwnd):
            FakeAuto.calls += 1
            if FakeAuto.calls == 2:
                raise PermissionError("AccessDenied: browser terminated mid-read")
            if hwnd not in live_hwnds:
                raise OSError("NoSuchProcess / invalid handle")

            class FakeEdit:
                def Exists(self, *_a):
                    return True

                def GetValuePattern(self):
                    return types.SimpleNamespace(Value="https://www.hackerrank.com/challenges/arrays/problem")

            class FakeWin:
                def EditControl(self, **_k):
                    return FakeEdit()

            return FakeWin()

    monkeypatch.setitem(sys.modules, "uiautomation", FakeAuto)
    monkeypatch.setitem(ag._UIA_STATE, "disabled", False)

    # First read caches valid URL for live HWND 101
    assert ag.read_browser_url(101) == "https://www.hackerrank.com/challenges/arrays/problem"
    assert 101 in ag._UIA_STATE["cache"]

    # Forcefully kill window 101 -> cache evicted immediately, returns None without exception
    live_hwnds.discard(101)
    assert ag.read_browser_url(101) is None
    assert 101 not in ag._UIA_STATE["cache"]

    # Browser reopens on new HWND 202 and suffers transient AccessDenied mid-read -> caught silently, not stuck cached
    live_hwnds.add(202)
    assert ag.read_browser_url(202) is None  # call #2 raised PermissionError
    assert 202 not in ag._UIA_STATE["cache"]
    # Subsequent read succeeds automatically without app restart
    assert ag.read_browser_url(202) == "https://www.hackerrank.com/challenges/arrays/problem"

    # Guard handles AccessDenied / OSError from process/window providers cleanly
    g = ag.AssessmentGuard(
        process_provider=lambda: (_ for _ in ()).throw(PermissionError("AccessDenied")),
        window_info_provider=lambda: (_ for _ in ()).throw(OSError("NoSuchProcess")),
        log_file=tmp_path / "guard.log",
        cache_seconds=0,
    )
    decision = g.check()
    assert decision.blocked is False
    assert decision.browsers_active is False


def test_standalone_fallback_and_automatic_browser_reattachment(qapp, tmp_path, monkeypatch):
    import time
    import main
    import settings
    from assessment_guard import AssessmentGuard, WindowInfo, clear_browser_url_cache

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)

    registered = {}
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: registered.setdefault(c, cb) or c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)
    monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: "data:image/jpeg;base64,SCREEN")
    monkeypatch.setattr(
        main,
        "analyze_mcq_data_url",
        lambda **k: {"question": "Standalone Q", "answer": "B) Works offline", "explanation": ""},
    )

    state = {"procs": ["chrome.exe"], "wins": [WindowInfo(10, "Practice | HackerRank - Chrome", 1200, 800, 1)]}
    guard_log = tmp_path / "guard.log"
    mgr = settings.SettingsManager(tmp_path / "settings.json")
    mgr.save(settings.AppSettings())
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = AssessmentGuard(
        process_provider=lambda: list(state["procs"]),
        window_info_provider=lambda: list(state["wins"]),
        windowed_process_provider=lambda: list(state["procs"]),
        extra_keywords=(),
        log_file=guard_log,
        cache_seconds=0,
        url_provider=lambda h: "https://www.hackerrank.com/challenges/x" if h == 1 else None,
    )
    ctl.start(open_settings_on_start=False)

    # 1. Browser active initially
    assert ctl.is_standalone_mode is False
    assert "Standalone" not in ctl._tray.toolTip()
    assert "alt+1" in registered

    # Solve an answer while browser is open
    ctl._overlay.show_answer("A) Existing Answer", "")
    ctl._last_code = "print(1)"

    # 2. All browsers forcefully killed -> smooth fallback to standalone mode without losing state or spamming logs
    state["procs"].clear()
    state["wins"].clear()
    for _ in range(3):
        ctl._poll_assessment_guard()
    assert ctl.is_standalone_mode is True
    assert "Standalone" in ctl._tray.toolTip()
    assert ctl._overlay._answer_label.text() == "A) Existing Answer"
    assert ctl._last_code == "print(1)"
    assert "alt+1" in registered
    # Log stays clean (one entry for initial browser practice, one CLEAR entry on transition, no repeated spam)
    assert len(guard_log.read_text(encoding="utf-8").splitlines()) == 2

    # Overlay features still work with zero browsers running
    ctl.trigger_capture()
    end = time.monotonic() + 3.0
    while time.monotonic() < end and (ctl._in_flight or ctl.has_running_jobs()):
        qapp.processEvents()
        time.sleep(0.01)
    assert ctl._overlay._answer_label.text() == "B) Works offline"

    # 3. Browser reopened later -> automatically resumes monitoring without restart
    clear_browser_url_cache()
    state["procs"] = ["msedge.exe"]
    state["wins"] = [WindowInfo(20, "Python Practice - Edge", 1200, 800, 2)]
    ctl._poll_assessment_guard()
    assert ctl.is_standalone_mode is False
    assert "Standalone" not in ctl._tray.toolTip()

    # Reopened browser navigates to a monitored test -> blocks cleanly; killing browser restores standalone mode
    state["wins"] = [WindowInfo(20, "Python Test | HackerRank - Edge", 1200, 800, 2)]
    ctl._poll_assessment_guard()
    assert ctl._guard_was_blocked is True

    state["procs"].clear()
    state["wins"].clear()
    ctl._poll_assessment_guard()
    assert ctl._guard_was_blocked is False
    assert ctl.is_standalone_mode is True
    assert "Standalone" in ctl._tray.toolTip()
    ctl.shutdown()


def test_app_stays_alive_after_tasks_and_explicit_quit_exits(qapp, tmp_path, monkeypatch):
    import time
    import main
    import settings

    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(settings, "is_start_with_windows_enabled", lambda: False)
    monkeypatch.setattr(main.keyboard, "add_hotkey", lambda c, cb, *a, **k: c)
    monkeypatch.setattr(main.keyboard, "remove_hotkey", lambda *_: None)
    monkeypatch.setattr(main.keyboard, "parse_hotkey", lambda *_: ())
    monkeypatch.setattr(main, "warmup_ollama_model", lambda *a, **k: None)
    monkeypatch.setattr(main, "capture_screen_data_url", lambda **k: "data:image/jpeg;base64,PERSIST")
    monkeypatch.setattr(
        main,
        "analyze_mcq_data_url",
        lambda **k: {"question": "Q", "answer": "B) Stay alive", "explanation": ""},
    )
    monkeypatch.setattr(main, "ask_text_prompt", lambda **k: "Still active")

    quit_calls = []
    monkeypatch.setattr(qapp, "quit", lambda: quit_calls.append("quit"))

    mgr = settings.SettingsManager(tmp_path / "settings.json")
    ctl = main.AnswerOverlayController(qapp, mgr)
    ctl._guard = type("G", (), {"check": lambda *a, **k: type("D", (), {"blocked": False, "reason": ""})()})()
    ctl.start(open_settings_on_start=True)
    qapp.processEvents()

    def wait_idle():
        end = time.monotonic() + 3.0
        while time.monotonic() < end and (ctl._in_flight or ctl.has_running_jobs()):
            qapp.processEvents()
            time.sleep(0.01)

    # Complete MCQ task -> close card via X -> complete Ask AI -> close card via close() -> app stays active
    ctl.trigger_capture()
    wait_idle()
    assert ctl._overlay._answer_label.text() == "B) Stay alive"
    ctl._overlay._close_button.click()
    qapp.processEvents()
    assert not ctl._overlay.isVisible()
    assert ctl.has_explicit_exit is False
    assert quit_calls == []

    ctl._ask_question("Ping")
    wait_idle()
    assert "Still active" in ctl._overlay._answer_label.text()
    ctl._overlay.close()
    qapp.processEvents()
    assert not ctl._overlay.isVisible()
    assert ctl.has_explicit_exit is False
    assert quit_calls == []
    assert ctl._guard_timer.isActive()
    assert ctl._heartbeat_timer.isActive()

    # Only explicit Quit triggers shutdown and quits the event loop
    ctl._quit_action.trigger()
    qapp.processEvents()
    assert ctl.has_explicit_exit is True
    assert quit_calls == ["quit"]





