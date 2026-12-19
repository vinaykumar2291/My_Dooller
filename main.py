"""Application entry point, system tray integration, and worker orchestration."""

from __future__ import annotations

import faulthandler
import os
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

import keyboard
from PyQt6.QtCore import QObject, Qt, QThread, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from ai_client import (
    AIClientError,
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    analyze_mcq_data_url,
    analyze_mcq_data_urls,
    ask_text_prompt,
    compact_code_for_paste,
    get_provider_config,
    fix_code_error_data_urls,
    solve_coding_data_urls,
    solve_theory_data_url,
    warmup_ollama_model,
)
from assessment_guard import AssessmentGuard, GuardDecision, clear_browser_url_cache
from capture import (
    capture_screen_data_url,
    detect_screen_is_light,
    enable_dpi_awareness,
    is_light_background_data_url,
    ocr_text_from_data_url,
)
from capture_protect import CaptureProtectFilter
from credit_manager import consume_credit, get_credit_manager
from hotkey import GlobalHotkeyManager
from overlay import AnswerOverlay
from settings import AppSettings, SettingsDialog, SettingsManager

SINGLE_INSTANCE_SERVER = "AIAnswerOverlaySingleInstance"
SINGLE_INSTANCE_MUTEX = "Local\\AIAnswerOverlaySingleInstanceMutex"
CODE_HOTKEY = "alt+2"
THEORY_HOTKEY = "alt+4"
PAGE_HOTKEY = "alt+s"
CLEAR_PAGES_HOTKEY = "alt+c"
PASTE_HOTKEY = "alt+p"
DIRECT_PASTE_HOTKEY = "alt+l"
FIX_HOTKEY = "alt+e"
HIDE_HOTKEY = "alt+h"
DIM_HOTKEY = "alt+b"
EXIT_HOTKEY = "alt+7"
MAX_CODE_PAGES = 8
# A request thread that has not returned after this long is abandoned (its late result is
# ignored) so the busy flag can never block every shortcut. Longer than the slowest configured
# network timeout (90 s x 2 attempts for coding questions, 180 s for local Ollama).
REQUEST_HARD_TIMEOUT_SECONDS = 200.0
CODE_CAPTURE_WIDTH = 1600
CODE_CAPTURE_QUALITY = 85

# Windows API constants for persistent topmost/no-activate behavior
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
GWL_EXSTYLE = -20


def error_log_path() -> Path:
    """Return %APPDATA%/AIAnswerOverlay/error.log (created on demand)."""
    base = Path(os.getenv("APPDATA", "").strip() or Path.home())
    folder = base / "AIAnswerOverlay"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "error.log"


_FAULT_LOG_HANDLE = None  # kept open for the life of the process (faulthandler needs the file)


def log_unexpected(exc_type, exc_value, exc_tb) -> None:
    """Append an error to error.log. Never raises (safe in a windowed exe with no stderr)."""
    try:
        with open(error_log_path(), "a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n")
            fh.write("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
    except Exception:
        pass


def install_crash_guard() -> None:
    """Log unexpected errors to error.log instead of letting PyQt close the whole app.

    Also records native crashes (faulthandler) and errors raised inside threads and
    destructors, so a problem shows up in the log instead of a silent shutdown.
    """
    global _FAULT_LOG_HANDLE
    sys.excepthook = log_unexpected
    threading.excepthook = lambda args: log_unexpected(args.exc_type, args.exc_value, args.exc_traceback)
    sys.unraisablehook = lambda u: log_unexpected(
        type(u.exc_value) if u.exc_value is not None else RuntimeError, u.exc_value or RuntimeError(u.err_msg), u.exc_traceback
    )
    try:  # windowed exes have no stderr, so point faulthandler at a file
        _FAULT_LOG_HANDLE = open(error_log_path().with_name("fatal.log"), "a", encoding="utf-8")
        faulthandler.enable(file=_FAULT_LOG_HANDLE, all_threads=True)
    except Exception:
        pass


def create_tray_icon() -> QIcon:
    """Create a crisp programmatic system tray icon without external image assets."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#2563EB"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(4, 4, 56, 56, 14, 14)

    painter.setPen(QColor("#FFFFFF"))
    font = QFont("Segoe UI", 24, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "AI")
    painter.end()

    return QIcon(pixmap)


class AIAnalysisWorker(QObject):
    """Runs single- or multi-page MCQ analysis off the Qt GUI thread."""

    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(
        self,
        image_data_url: str = "",
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        provider: str = DEFAULT_PROVIDER,
        analyzer: Callable[..., dict[str, str]] | None = None,
        ocr_text: str | None = None,
        image_data_urls: list[str] | None = None,
        ocr_texts: list[str] | None = None,
        clear_pages_on_success: bool = False,
    ) -> None:
        super().__init__()
        self._image_data_url = image_data_url
        self._image_data_urls = list(image_data_urls) if image_data_urls is not None else None
        self._model = model
        self._api_key = api_key
        self._provider = provider
        self._analyzer = analyzer
        self._ocr_text = ocr_text
        self._ocr_texts = list(ocr_texts) if ocr_texts is not None else None
        self.clear_pages_on_success = bool(clear_pages_on_success)

    @pyqtSlot()
    def run(self) -> None:
        pages = self._image_data_urls if self._image_data_urls is not None else [self._image_data_url]
        try:
            if len(pages) > 1:
                analyze = self._analyzer or analyze_mcq_data_urls
                kwargs: dict[str, object] = {
                    "image_data_urls": list(pages),
                    "api_key": self._api_key,
                    "model": self._model,
                    "provider": self._provider,
                }
                if self._analyzer is None:
                    ocr_texts = self._ocr_texts
                    if ocr_texts is None:
                        ocr_texts = [ocr_text_from_data_url(url) for url in pages]
                    kwargs["ocr_texts"] = ocr_texts
                result = analyze(**kwargs)
            else:
                analyze = self._analyzer or analyze_mcq_data_url
                single_url = pages[0] if pages else self._image_data_url
                kwargs = {
                    "image_data_url": single_url,
                    "api_key": self._api_key,
                    "model": self._model,
                    "provider": self._provider,
                }
                if self._analyzer is None:
                    ocr_text = self._ocr_text
                    if ocr_text is None:
                        ocr_text = ocr_text_from_data_url(single_url)
                    if ocr_text:
                        kwargs["ocr_text"] = ocr_text
                result = analyze(**kwargs)
        except AIClientError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(f"Unexpected error: {exc}")
            return

        self.finished.emit(result)


class AIChatWorker(QObject):
    """Runs Ask AI text questions off the Qt GUI thread."""

    finished = pyqtSignal(str, str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        prompt: str,
        history: list[dict[str, str]] | None = None,
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        provider: str = DEFAULT_PROVIDER,
        asker: Callable[..., str] | None = None,
    ) -> None:
        super().__init__()
        self._prompt = prompt
        self._history = history
        self._model = model
        self._api_key = api_key
        self._provider = provider
        self._asker = asker

    @pyqtSlot()
    def run(self) -> None:
        ask = self._asker or ask_text_prompt
        try:
            reply = ask(
                prompt=self._prompt,
                history=self._history,
                api_key=self._api_key,
                model=self._model,
                provider=self._provider,
            )
        except AIClientError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(f"Unexpected error: {exc}")
            return

        self.finished.emit(self._prompt, reply)


class CodeSolveWorker(QObject):
    """Runs the multi-page coding-question request off the Qt GUI thread."""

    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(
        self,
        image_data_urls: list[str],
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        provider: str = DEFAULT_PROVIDER,
        preferred_language: str = "Auto",
    ) -> None:
        super().__init__()
        self._image_data_urls = image_data_urls
        self._model = model
        self._api_key = api_key
        self._provider = provider
        self._preferred_language = preferred_language

    @pyqtSlot()
    def run(self) -> None:
        try:
            result = solve_coding_data_urls(
                image_data_urls=self._image_data_urls,
                api_key=self._api_key,
                model=self._model,
                provider=self._provider,
            )
        except AIClientError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(f"Unexpected error: {exc}")
            return

        self.finished.emit(result)


class FixErrorWorker(QObject):
    """Runs the 'fix only the failing lines' request off the Qt GUI thread."""

    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(
        self,
        error_image: str,
        problem_images: list[str],
        code: str,
        fix_history: list[str],
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        provider: str = DEFAULT_PROVIDER,
    ) -> None:
        super().__init__()
        self._error_image = error_image
        self._problem_images = problem_images
        self._code = code
        self._fix_history = fix_history
        self._model = model
        self._api_key = api_key
        self._provider = provider

    @pyqtSlot()
    def run(self) -> None:
        try:
            result = fix_code_error_data_urls(
                error_image_data_url=self._error_image,
                problem_image_data_urls=self._problem_images,
                code=self._code,
                fix_history=self._fix_history,
                api_key=self._api_key,
                model=self._model,
                provider=self._provider,
            )
        except AIClientError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(f"Unexpected error: {exc}")
            return

        self.finished.emit(result)


class TheorySolveWorker(QObject):
    finished = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        image_data_url: str,
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        provider: str = DEFAULT_PROVIDER,
        solver: Callable[..., str] | None = None,
        ocr_text: str | None = None,
    ) -> None:
        super().__init__()
        self._image_data_url = image_data_url
        self._model = model
        self._api_key = api_key
        self._provider = provider
        self._solver = solver
        self._ocr_text = ocr_text

    @pyqtSlot()
    def run(self) -> None:
        solve = self._solver or solve_theory_data_url
        try:
            kwargs: dict[str, object] = {
                "image_data_url": self._image_data_url,
                "api_key": self._api_key,
                "model": self._model,
                "provider": self._provider,
            }
            if self._solver is None:
                ocr_text = self._ocr_text
                if ocr_text is None:
                    ocr_text = ocr_text_from_data_url(self._image_data_url)
                if ocr_text:
                    kwargs["ocr_text"] = ocr_text
            reply = solve(**kwargs)
        except AIClientError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(f"Unexpected error: {exc}")
            return

        self.finished.emit(reply)


class AnswerOverlayController(QObject):
    """Coordinates hotkey, screenshot capture, worker thread, overlay, and tray icon."""

    _hotkey_triggered = pyqtSignal()
    _escape_triggered = pyqtSignal()
    _code_triggered = pyqtSignal()
    _theory_triggered = pyqtSignal()
    _page_triggered = pyqtSignal()
    _clear_pages_triggered = pyqtSignal()
    _paste_triggered = pyqtSignal()
    _direct_paste_triggered = pyqtSignal()
    _fix_triggered = pyqtSignal()
    _hide_triggered = pyqtSignal()
    _dim_triggered = pyqtSignal()
    _exit_triggered = pyqtSignal()

    def __init__(
        self,
        app: QApplication,
        settings_manager: SettingsManager | None = None,
    ) -> None:
        super().__init__(app)
        self._app = app
        self._settings_manager = settings_manager or SettingsManager()
        self._settings: AppSettings = self._settings_manager.load()
        self._in_flight_flag = False
        self._in_flight_since = 0.0
        self._in_flight = False
        # Every running request keeps a strong reference to BOTH its QThread and worker until the
        # thread has really finished. (Overwriting a single "current worker" attribute let Python
        # free a worker that a thread was still running, which crashes Qt.)
        self._jobs: dict[QThread, QObject] = {}
        self._abandoned: set[QObject] = set()  # workers whose result must be ignored (timed out)
        self._last_heartbeat = time.monotonic()
        self._last_hook_refresh = time.monotonic()
        self._esc_hook: object | None = None
        self._exit_hook: object | None = None
        self._extra_hooks: list[object] = []
        self._pages: list[str] = []
        self._last_code = ""
        self._last_code_language = ""
        self._paste_text = ""
        self._paste_is_code = False
        self._paste_stop_event = threading.Event()
        self._paste_thread: threading.Thread | None = None
        self._paste_paused = False
        self._paste_offset = 0
        self._paste_active_text = ""
        self._paste_lock = threading.Lock()
        self._shutting_down = False
        self._explicit_exit = False
        self._problem_pages: list[str] = []
        self._fix_history: list[str] = []
        self._settings_dialog: SettingsDialog | None = None
        self._instance_server: QLocalServer | None = None
        self._guard = AssessmentGuard()
        self._guard_was_blocked = False
        self._browsers_active: bool | None = None
        self._standalone_mode = False
        self._guard_timer = QTimer(self)
        self._guard_timer.setInterval(2000)
        self._guard_timer.timeout.connect(self._poll_assessment_guard)
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(5000)
        self._heartbeat_timer.timeout.connect(self._heartbeat)
        self._restricted_hide_timer = QTimer(self)
        self._restricted_hide_timer.setSingleShot(True)
        self._restricted_hide_timer.setInterval(3000)
        self._restricted_hide_timer.timeout.connect(self._hide_overlay_while_restricted)

        # Persistent window flags timer - keeps overlay on top without stealing focus
        self._window_flags_timer = QTimer(self)
        self._window_flags_timer.setInterval(2000)
        self._window_flags_timer.timeout.connect(self._refresh_window_flags)

        initial_pos = (
            (self._settings.overlay_x, self._settings.overlay_y)
            if self._settings.overlay_x is not None and self._settings.overlay_y is not None
            else None
        )
        self._overlay = AnswerOverlay(
            auto_hide_seconds=self._settings.auto_hide_seconds,
            show_explanation=self._settings.show_explanation,
            initial_position=initial_pos,
            provider=self._settings.provider,
            model=self._settings.model,
            has_api_key=self._has_key_for_current_provider(),
            brightness=self._settings.brightness,
        )
        self._overlay.position_changed.connect(self._on_overlay_moved)
        self._overlay.settings_requested.connect(self._open_settings)
        self._overlay.capture_requested.connect(self.trigger_capture)
        self._overlay.ask_submitted.connect(self._ask_question)
        self._overlay.provider_model_changed.connect(self._on_provider_model_changed)
        self._overlay.clear_pages_requested.connect(self._clear_pages)
        self._overlay.exit_requested.connect(self.shutdown)
        self._overlay.set_exit_hotkey(self._hotkey_for("exit", EXIT_HOTKEY))

        self._capture_protect = CaptureProtectFilter(enabled=True, parent=self)
        self._app.installEventFilter(self._capture_protect)

        self._hotkey_manager = GlobalHotkeyManager(
            on_trigger=self._main_hotkey_fired,
            hotkey=self._settings.hotkey,
        )

        self._hotkey_triggered.connect(self.trigger_capture)
        self._escape_triggered.connect(self._handle_escape)
        self._code_triggered.connect(self.trigger_solve_code)
        self._theory_triggered.connect(self.trigger_solve_theory)
        self._page_triggered.connect(self.trigger_add_page)
        self._clear_pages_triggered.connect(self._clear_pages_from_hotkey)
        self._paste_triggered.connect(self.paste_last_code)
        self._direct_paste_triggered.connect(self.direct_paste_last_code)
        self._fix_triggered.connect(self.trigger_fix_error)
        self._hide_triggered.connect(self._overlay.toggle_hidden)
        self._dim_triggered.connect(self._overlay.toggle_dim)
        self._exit_triggered.connect(self.shutdown)

        self._setup_tray()

    def _setup_tray(self) -> None:
        self._tray = QSystemTrayIcon(create_tray_icon(), self)
        self._tray.setToolTip(f"AI Answer Overlay ({self._hotkey_manager.hotkey})")

        # Keep a strong reference on self so PyQt6 does not garbage-collect the QMenu.
        self._tray_menu = QMenu()
        self._settings_action = QAction("Settings", self._tray_menu)
        self._test_capture_action = QAction("Test Capture", self._tray_menu)
        self._pause_action = QAction("Pause", self._tray_menu)
        self._quit_action = QAction("Quit", self._tray_menu)

        self._settings_action.triggered.connect(self._open_settings)
        self._test_capture_action.triggered.connect(self.trigger_capture)
        self._pause_action.triggered.connect(self.toggle_pause)
        self._quit_action.triggered.connect(self.shutdown)

        self._tray_menu.addAction(self._settings_action)
        self._tray_menu.addAction(self._test_capture_action)
        self._tray_menu.addAction(self._pause_action)
        self._tray_menu.addSeparator()
        self._tray_menu.addAction(self._quit_action)

        self._tray.setContextMenu(self._tray_menu)
        self._tray.activated.connect(self._on_tray_activated)

    def start(self, open_settings_on_start: bool = False) -> None:
        """Start the system tray icon, single-instance listener, and global hotkey.

        Checked BEFORE any hook is installed: if a monitored assessment is already running at
        launch, the app never puts a keyboard hook in place at all, instead of installing one and
        removing it a moment later.
        """
        self._tray.show()
        self._guard_timer.start()
        self._heartbeat_timer.start()
        self._window_flags_timer.start()

        decision = self._safe_guard_check(force=True)
        self._sync_browser_mode(decision)
        if decision.blocked:
            self._hotkey_manager.suspend()  # must come before start(): keeps it from ever hooking
            self._hotkey_manager.start()
            self._enter_blocked_state(decision.reason)
        else:
            self._hotkey_manager.start()
            self._install_hooks()

        if "--smoke-test" not in sys.argv:
            QLocalServer.removeServer(SINGLE_INSTANCE_SERVER)
            server = QLocalServer(self)
            server.newConnection.connect(self._on_instance_message)
            if server.listen(SINGLE_INSTANCE_SERVER):
                self._instance_server = server

            if self._settings.provider == "ollama":
                threading.Thread(
                    target=warmup_ollama_model,
                    args=(self._settings.model,),
                    daemon=True,
                ).start()

            if open_settings_on_start and not decision.blocked:
                self._sync_theme_from_screen()
                QTimer.singleShot(100, self._overlay.show_panel)

    @pyqtSlot()
    def _on_instance_message(self) -> None:
        if self._instance_server is None:
            return
        while self._instance_server.hasPendingConnections():
            conn = self._instance_server.nextPendingConnection()
            if conn is not None:
                conn.waitForReadyRead(100)
                conn.readAll()
                conn.disconnectFromServer()
                conn.deleteLater()
        if self._guard_was_blocked:
            self._show_tray_notice(
                "AI Assistance Restricted",
                "Secure Assessment Detected – AI Assistance Disabled. Close the exam app to resume practice.",
            )
        else:
            self._sync_theme_from_screen()
            self._overlay.show_panel()

    @property
    def _in_flight(self) -> bool:
        return self._in_flight_flag

    @_in_flight.setter
    def _in_flight(self, value: bool) -> None:
        self._in_flight_flag = bool(value)
        self._in_flight_since = time.monotonic() if value else 0.0

    # ------------------------------------------------------------------ hotkey hooks
    @staticmethod
    def _altgr_conflict(combo: str) -> bool:
        """True when Ctrl is held but the hotkey has no Ctrl in it.

        On layouts with an AltGr key, AltGr is reported as Ctrl+Alt, so typing a character such
        as AltGr+<digit> would otherwise fire an Alt+<digit> shortcut such as capture by accident.
        """
        try:
            return "ctrl" not in combo.lower() and keyboard.is_pressed("ctrl")
        except Exception:
            return False

    def _main_hotkey_fired(self) -> None:
        try:
            if not self._altgr_conflict(self._hotkey_manager.hotkey):
                self._hotkey_triggered.emit()
        except Exception:
            log_unexpected(*sys.exc_info())

    def _make_hook(self, signal, combo: str, respect_pause: bool):
        """Build a hotkey callback that can never raise into the keyboard hook thread."""

        def callback() -> None:
            try:
                if self._altgr_conflict(combo):
                    return
                if respect_pause:
                    self._emit_if_active(signal)
                else:
                    signal.emit()
            except Exception:
                log_unexpected(*sys.exc_info())

        return callback

    def _hotkey_for(self, action: str, default: str) -> str:
        """Shortcut for an action: the value saved in Settings, else the built-in default."""
        configured = getattr(self._settings, "hotkeys", {}).get(action)
        return configured or default

    @staticmethod
    def _format_hotkey(combo: str) -> str:
        return "+".join(part.capitalize() for part in combo.split("+") if part.strip())

    def _add_hook(self, combo: str, callback) -> object | None:
        """Register one global hotkey. A failure is logged and skipped so that one bad shortcut
        can never stop the app from starting or leave the other shortcuts unregistered."""
        try:
            return keyboard.add_hotkey(combo, callback)
        except Exception:
            log_unexpected(*sys.exc_info())
            return None

    def _install_hooks(self) -> None:
        """Register every global hotkey except the main capture key (owned by the manager)."""
        self._esc_hook = self._add_hook("esc", self._make_hook(self._escape_triggered, "esc", False))
        exit_combo = self._hotkey_for("exit", EXIT_HOTKEY)
        self._exit_hook = self._add_hook(
            exit_combo,
            self._make_hook(self._exit_triggered, exit_combo, False),
        )
        for action, default, signal, respect_pause in (
            ("code", CODE_HOTKEY, self._code_triggered, True),
            ("theory", THEORY_HOTKEY, self._theory_triggered, True),
            ("save_page", PAGE_HOTKEY, self._page_triggered, True),
            ("clear_pages", CLEAR_PAGES_HOTKEY, self._clear_pages_triggered, True),
            ("paste", PASTE_HOTKEY, self._paste_triggered, True),
            ("direct_paste", DIRECT_PASTE_HOTKEY, self._direct_paste_triggered, True),
            ("fix_error", FIX_HOTKEY, self._fix_triggered, True),
            ("hide", HIDE_HOTKEY, self._hide_triggered, False),
            ("dim", DIM_HOTKEY, self._dim_triggered, False),
        ):
            combo = self._hotkey_for(action, default)
            hook = self._add_hook(combo, self._make_hook(signal, combo, respect_pause))
            if hook is not None:
                self._extra_hooks.append(hook)

    def _remove_hooks(self) -> None:
        if self._esc_hook is not None:
            try:
                keyboard.remove_hotkey(self._esc_hook)
            except (KeyError, ValueError):
                pass
            self._esc_hook = None
        if self._exit_hook is not None:
            try:
                keyboard.remove_hotkey(self._exit_hook)
            except (KeyError, ValueError):
                pass
            self._exit_hook = None
        for hook_id in self._extra_hooks:
            try:
                keyboard.remove_hotkey(hook_id)
            except (KeyError, ValueError):
                pass
        self._extra_hooks.clear()

    def _stop_keyboard_listener(self) -> None:
        """Clear all registered keyboard hotkeys/hooks cleanly on shutdown."""
        listener = getattr(keyboard, "_listener", None)
        if listener is None:
            return
        try:
            lock = getattr(listener, "lock", None)
            if lock is not None:
                lock.acquire()
            try:
                for attr in ("blocking_keys", "nonblocking_keys"):
                    store = getattr(listener, attr, None)
                    if hasattr(store, "clear"):
                        store.clear()
                for attr in ("blocking_hooks", "handlers"):
                    seq = getattr(listener, attr, None)
                    if isinstance(seq, list):
                        seq.clear()
            finally:
                if lock is not None:
                    lock.release()
            unhook_hotkeys = getattr(keyboard, "unhook_all_hotkeys", None)
            if callable(unhook_hotkeys):
                unhook_hotkeys()
        except Exception:
            log_unexpected(*sys.exc_info())

    def _refresh_hooks(self) -> None:
        """Re-register all hotkeys. Windows silently drops low-level keyboard hooks after
        sleep / lock / a slow callback, which made the shortcuts stop working.

        Skipped while a monitored assessment is blocking assistance: the hooks were deliberately
        removed in _enter_blocked_state() and must stay off until the guard clears, not be
        reinstalled by this periodic refresh.
        """
        if self._guard_was_blocked:
            return
        try:
            self._remove_hooks()
            self._install_hooks()
            self._hotkey_manager.refresh()
        except Exception:
            log_unexpected(*sys.exc_info())
        self._last_hook_refresh = time.monotonic()

    def _install_hooks(self) -> None:
        """Register every global hotkey except the main capture key (owned by the manager)."""
        self._esc_hook = self._add_hook("esc", self._make_hook(self._escape_triggered, "esc", False))
        exit_combo = self._hotkey_for("exit", EXIT_HOTKEY)
        self._exit_hook = self._add_hook(
            exit_combo,
            self._make_hook(self._exit_triggered, exit_combo, False),
        )
        for action, default, signal, respect_pause in (
            ("code", CODE_HOTKEY, self._code_triggered, True),
            ("theory", THEORY_HOTKEY, self._theory_triggered, True),
            ("save_page", PAGE_HOTKEY, self._page_triggered, True),
            ("clear_pages", CLEAR_PAGES_HOTKEY, self._clear_pages_triggered, True),
            ("paste", PASTE_HOTKEY, self._paste_triggered, True),
            ("direct_paste", DIRECT_PASTE_HOTKEY, self._direct_paste_triggered, True),
            ("fix_error", FIX_HOTKEY, self._fix_triggered, True),
            ("hide", HIDE_HOTKEY, self._hide_triggered, False),
            ("dim", DIM_HOTKEY, self._dim_triggered, False),
        ):
            combo = self._hotkey_for(action, default)
            hook = self._add_hook(combo, self._make_hook(signal, combo, respect_pause))
            if hook is not None:
                self._extra_hooks.append(hook)
            else:
                log_unexpected(RuntimeError(f"Failed to register hotkey: {combo} for action {action}"))

    @pyqtSlot()
    def _heartbeat(self) -> None:
        """Every 5 s: if the PC slept/locked (clock jumped) or 30 seconds passed, refresh hooks.
        Windows frequently drops low-level keyboard hooks, so we refresh aggressively."""
        if not self._shutting_down and not self._tray.isVisible():
            self._tray.show()
        now = time.monotonic()
        slept = now - self._last_heartbeat > 20.0
        self._last_heartbeat = now
        # Refresh hooks every 30 seconds (was 300s) - Windows drops hooks frequently
        if slept or now - self._last_hook_refresh > 30.0:
            self._refresh_hooks()
        self._recover_stuck_request(now)

    def _recover_stuck_request(self, now: float) -> None:
        """Self-heal: "busy" with no request thread running for 15 s means a step failed without
        releasing the flag (which would silently disable every shortcut until restart)."""
        if not self._in_flight:
            return
        waited = now - self._in_flight_since
        if not self.has_running_jobs():
            if waited > 15.0:
                self._log_watchdog("request flag stuck with no running request; released by watchdog")
                self._in_flight = False
                self._overlay.show_error("The last request did not finish. You can try again.")
        elif waited > REQUEST_HARD_TIMEOUT_SECONDS:
            # The network call is hung (the SDK timeout did not fire). Abandon it: its thread keeps
            # running until Python gets the socket back, but its late result will be ignored.
            self._abandon_running_jobs()
            self._log_watchdog(f"request still running after {waited:.0f}s; abandoned by watchdog")
            self._in_flight = False
            self._overlay.show_error("The request took too long and was cancelled. You can try again.")

    @pyqtSlot()
    def _refresh_window_flags(self) -> None:
        """Refresh window flags to keep overlay TOPMOST and NOACTIVATE on Windows.
        Runs every 2s to counter full-screen apps that may reset z-order."""
        if sys.platform.startswith("win") and self._overlay is not None:
            try:
                hwnd = int(self._overlay.winId())
                if hwnd:
                    import ctypes
                    from ctypes import wintypes
                    user32 = ctypes.WinDLL("user32", use_last_error=True)
                    user32.SetWindowPos.argtypes = [
                        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                        ctypes.c_int, ctypes.c_int, wintypes.UINT
                    ]
                    user32.SetWindowPos.restype = wintypes.BOOL
                    # HWND_TOPMOST = -1, SWP_NOMOVE|SWP_NOSIZE|SWP_NOACTIVATE|SWP_SHOWWINDOW
                    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                      SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
                    # Also ensure WS_EX_NOACTIVATE is set
                    GWL_EXSTYLE = -20
                    WS_EX_NOACTIVATE = 0x08000000
                    WS_EX_TOPMOST = 0x00000008
                    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                    if not (style & WS_EX_NOACTIVATE):
                        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOPMOST)
            except Exception:
                pass  # Never let window flag maintenance crash the app

    @staticmethod
    def _log_watchdog(message: str) -> None:
        try:
            raise RuntimeError(message)
        except RuntimeError:
            log_unexpected(*sys.exc_info())

    def _abandon_running_jobs(self) -> None:
        for thread, worker in list(self._jobs.items()):
            try:
                if thread.isRunning():
                    self._abandoned.add(worker)
            except RuntimeError:
                self._jobs.pop(thread, None)

    def _is_stale_result(self) -> bool:
        """True when the signal being handled comes from a request that was already abandoned."""
        return self.sender() in self._abandoned

    @property
    def has_explicit_exit(self) -> bool:
        """True only after shutdown() has been explicitly requested by Quit/Exit."""
        return self._explicit_exit

    @pyqtSlot()
    def shutdown(self) -> None:
        """Cleanly tear down hooks, listeners, worker threads, overlay, and quit."""
        if self._shutting_down:
            return
        self._shutting_down = True
        self._explicit_exit = True

        try:
            self._overlay.show_status("Application Exiting...", title="Exiting", persist=True)
            QApplication.processEvents()
        except Exception:
            pass

        self._stop_active_paste(wait=True)
        self._guard_timer.stop()
        self._heartbeat_timer.stop()
        self._restricted_hide_timer.stop()
        self._window_flags_timer.stop()
        if hasattr(self, "_capture_protect"):
            self._capture_protect.enabled = False
            self._capture_protect._timer.stop()
            self._app.removeEventFilter(self._capture_protect)
        if hasattr(self._overlay, "_auto_hide_timer"):
            self._overlay._auto_hide_timer.stop()
        if hasattr(self._overlay, "_copy_feedback_timer"):
            self._overlay._copy_feedback_timer.stop()

        self._hotkey_manager.stop()
        self._remove_hooks()
        self._stop_keyboard_listener()

        if self._instance_server is not None:
            self._instance_server.close()
            self._instance_server = None
            QLocalServer.removeServer(SINGLE_INSTANCE_SERVER)

        self._abandon_running_jobs()
        self._wait_for_jobs(1500)

        self._overlay.hide_immediately()
        if hasattr(self._overlay, "allow_close"):
            self._overlay.allow_close()
        self._overlay.close()
        if self._settings_dialog is not None:
            self._settings_dialog.close()

        self._tray.hide()
        self._app.quit()

    def _sync_theme_from_data_url(self, image_data_url: str) -> None:
        detected = is_light_background_data_url(image_data_url)
        if detected is not None:
            self._overlay.set_adaptive_theme(detected)

    def _sync_theme_from_screen(self) -> None:
        if self._guard_was_blocked:
            return
        geo = self._overlay.frameGeometry()
        rect = (geo.x(), geo.y(), geo.width(), geo.height()) if geo.width() > 0 else None
        detected = detect_screen_is_light(rect)
        if detected is not None:
            self._overlay.set_adaptive_theme(detected)

    @property
    def is_standalone_mode(self) -> bool:
        """True when zero supported browser processes are running."""
        return self._standalone_mode

    def _sync_browser_mode(self, decision: object) -> None:
        browsers_active = getattr(decision, "browsers_active", None)
        if browsers_active is None:
            return
        active_bool = bool(browsers_active)
        if self._browsers_active == active_bool:
            return
        self._browsers_active = active_bool
        self._standalone_mode = not active_bool
        clear_browser_url_cache()
        self._update_tray_tooltip()

    def _safe_guard_check(self, force: bool = False) -> GuardDecision:
        """Query AssessmentGuard safely so transient OS process errors never crash timers."""
        try:
            return self._guard.check(force=force)
        except Exception:
            log_unexpected(*sys.exc_info())
            return GuardDecision(False)

    def _update_tray_tooltip(self) -> None:
        if self._guard_was_blocked:
            self._tray.setToolTip("AI Answer Overlay (Restricted – Assessment Running)")
        elif self._hotkey_manager.is_paused:
            self._tray.setToolTip("AI Answer Overlay (Paused)")
        elif self._standalone_mode:
            self._tray.setToolTip(f"AI Answer Overlay ({self._hotkey_manager.hotkey}) – Standalone")
        else:
            self._tray.setToolTip(f"AI Answer Overlay ({self._hotkey_manager.hotkey})")

    def _assistance_blocked(self) -> bool:
        """True (and a notice is shown) when a monitored assessment is detected.

        Called at the start of every AI feature: screenshot answers, coding help, error
        fixing, Ask AI and paste. Nothing is captured or sent while blocked.
        """
        decision = self._safe_guard_check()
        self._sync_browser_mode(decision)
        if not decision.blocked:
            self._guard_was_blocked = False
            return False
        # Show the restricted notice (only once per blocked session)
        if not self._guard_was_blocked:
            self._enter_blocked_state(decision.reason)
        else:
            # Already in blocked state - show a brief reminder
            self._overlay.show_status(
                "AI Assistance Disabled – Secure Assessment Running\n"
                "Close the exam application to re-enable answer assistance.",
                title="Assistance Disabled",
                persist=False,
            )
        return True

    def _show_tray_notice(self, title: str, message: str) -> None:
        """Display a small non-intrusive system tray notification when supported."""
        try:
            if self._tray.isVisible() and QSystemTrayIcon.supportsMessages():
                self._tray.showMessage(
                    title,
                    message,
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
        except Exception:
            pass

    @pyqtSlot()
    def _hide_overlay_while_restricted(self) -> None:
        """No-op: overlay stays visible and on top even during assessments.
        Kept for timer compatibility but does not hide the window."""
        pass

    def _enter_blocked_state(self, reason: str) -> None:
        was_blocked = self._guard_was_blocked
        self._restricted_hide_timer.stop()
        self._pages.clear()
        self._problem_pages.clear()
        self._fix_history.clear()
        self._paste_text = ""
        self._paste_is_code = False
        self._reset_paste_state()
        self._abandon_running_jobs()
        self._last_code = ""
        self._last_code_language = ""
        self._in_flight = False
        self._guard_was_blocked = True
        # Do NOT suspend hotkeys, remove hooks, or hide the window.
        # Keep overlay visible, responsive, and on top. Only disable AI features.
        self._tray.setToolTip("AI Answer Overlay (Restricted – Assessment Running)")

        notice = (
            f"Secure Assessment Detected – AI Assistance Disabled\n\n{reason}"
            if reason
            else "Secure Assessment Detected – AI Assistance Disabled"
        )
        # Show status but keep the overlay visible and interactive for non-AI functions
        self._overlay.show_status(notice, title="Assistance disabled", persist=True, present=True)
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.close()
        if not was_blocked:
            self._show_tray_notice(
                "AI Assistance Restricted",
                "Secure Assessment Detected – AI features disabled. Overlay stays visible for non-AI use.",
            )

    def _exit_blocked_state(self) -> None:
        """Re-enable AI features when assessment ends. Overlay never hid, hooks never torn down."""
        self._restricted_hide_timer.stop()
        decision = self._safe_guard_check(force=True)
        self._sync_browser_mode(decision)
        if decision.blocked:
            self._guard_was_blocked = True
            return
        self._guard_was_blocked = False
        self._hotkey_manager.unsuspend()
        self._update_tray_tooltip()
        self._overlay.show_status(
            "Assessment Environment Closed – Practice Mode Available\n"
            "Answer assistance is available again - all shortcuts work as usual.",
            title="Assistance restored",
        )
        self._show_tray_notice(
            "Practice Mode Available",
            "Assessment Environment Closed – Practice Mode Available.",
        )

    @pyqtSlot()
    def _poll_assessment_guard(self) -> None:
        """Every 2 s: clear answers when an assessment appears, and say so when it is gone.
        Requires 2 consecutive consistent readings to avoid flapping messages."""
        if self._shutting_down:
            return
        decision = self._safe_guard_check()
        self._sync_browser_mode(decision)
        
        # Track consecutive consistent readings
        if decision.blocked:
            self._blocked_streak = getattr(self, '_blocked_streak', 0) + 1
            self._clear_streak = 0
        else:
            self._clear_streak = getattr(self, '_clear_streak', 0) + 1
            self._blocked_streak = 0

        # Enter blocked state only after 2 consecutive blocked readings
        if decision.blocked and not self._guard_was_blocked and self._blocked_streak >= 2:
            self._enter_blocked_state(decision.reason)
        # Exit blocked state only after 2 consecutive clear readings
        elif not decision.blocked and self._guard_was_blocked and self._clear_streak >= 2:
            # Verify directly (uncached) that all monitored assessment processes have terminated.
            verified = self._safe_guard_check(force=True)
            self._sync_browser_mode(verified)
            if verified.blocked:
                self._guard_was_blocked = True
                return
            self._exit_blocked_state()
            self._overlay.show_status(
                "Assessment Environment Closed – Practice Mode Available\n"
                "Answer assistance is available again - all shortcuts work as usual.",
                title="Assistance restored",
            )
            self._show_tray_notice(
                "Practice Mode Available",
                "Assessment Environment Closed – Practice Mode Available.",
            )
        elif not decision.blocked and not self._guard_was_blocked:
            self._guard_was_blocked = False

    def _result_blocked(self) -> bool:
        """Drop AI results that arrive after an assessment was detected."""
        if self._shutting_down:
            return True
        decision = self._safe_guard_check(force=True)
        self._sync_browser_mode(decision)
        if decision.blocked:
            self._enter_blocked_state(decision.reason)
            return True
        return False

    def _check_credits(self, feature_name: str) -> bool:
        """Credit check disabled - always allow."""
        return True

    @pyqtSlot()
    def trigger_capture(self) -> None:
        """Hide overlay, wait 200ms, capture screen, show spinner, and query OpenAI."""
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("MCQ"):
            return

        self._in_flight = True
        self._overlay.hide_immediately()
        QTimer.singleShot(200, self._capture_and_start_worker)

    @pyqtSlot()
    def _capture_and_start_worker(self) -> None:
        if self._assistance_blocked():
            return
        try:
            image_data_url = capture_screen_data_url(delay_ms=0)
        except Exception as exc:  # ANY capture failure must release the busy flag
            self._in_flight = False
            self._overlay.show_error(str(exc))
            return

        pages = list(self._pages)
        used_saved_pages = bool(pages)
        if pages:
            if pages[-1] != image_data_url:
                pages.append(image_data_url)
        else:
            pages = [image_data_url]

        self._sync_theme_from_data_url(image_data_url)
        api_key = self._settings_manager.get_api_key(self._settings.provider)
        worker = AIAnalysisWorker(
            image_data_url=pages[0],
            image_data_urls=pages,
            model=self._settings.model,
            api_key=api_key,
            provider=self._settings.provider,
            clear_pages_on_success=used_saved_pages,
        )
        self._run_worker(worker, self._on_analysis_finished)

    @pyqtSlot(dict)
    def _on_analysis_finished(self, result: dict) -> None:
        if self._is_stale_result():
            return
        self._in_flight = False
        if self._result_blocked():
            return
        if "error" in result and result["error"]:
            self._overlay.show_error(str(result["error"]))
            return

        # AI client returns {"answers": [{"number": 1, "answer": "B) text", "explanation": "..."}, ...]}
        answers = result.get("answers", [])
        if not answers:
            self._overlay.show_error("No answer returned by AI.")
            return

        # Use the first answer (or concatenate multiple)
        if len(answers) == 1:
            answer = str(answers[0].get("answer", "")).strip()
            explanation = str(answers[0].get("explanation", "")).strip()
        else:
            # Multiple MCQs - format all answers
            answer_parts = []
            explanation_parts = []
            for a in answers:
                num = a.get("number", "?")
                ans = a.get("answer", "")
                expl = a.get("explanation", "")
                answer_parts.append(f"Q{num}: {ans}")
                if expl:
                    explanation_parts.append(f"Q{num}: {expl}")
            answer = "\n".join(answer_parts)
            explanation = "\n".join(explanation_parts)

        if not answer:
            self._overlay.show_error("No answer returned by AI.")
            return

        if getattr(self.sender(), "clear_pages_on_success", False):
            self._pages.clear()
        self._overlay.show_answer(answer=answer, explanation=explanation)

    @pyqtSlot(str)
    def _on_analysis_failed(self, error_message: str) -> None:
        if self._is_stale_result():
            return
        self._in_flight = False
        if self._shutting_down or self._guard_was_blocked:
            return
        lower = error_message.lower()
        needs_settings = "api key" in lower or "quota" in lower or "settings" in lower
        self._overlay.show_error(error_message, show_settings_button=needs_settings)

    def _emit_if_active(self, signal) -> None:
        """Forward a hotkey press to Qt unless the app is paused."""
        try:
            if not self._hotkey_manager.is_paused:
                signal.emit()
        except Exception:
            log_unexpected(*sys.exc_info())

    def _run_worker(self, worker: QObject, finished_slot: Callable[..., None]) -> None:
        thread = QThread(self)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(finished_slot)
        worker.failed.connect(self._on_analysis_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(self._on_thread_finished)

        self._jobs[thread] = worker  # strong refs until the thread has really finished
        thread.start()

    @pyqtSlot()
    def _on_thread_finished(self) -> None:
        thread = self.sender()
        worker = self._jobs.pop(thread, None)
        if worker is not None:
            self._abandoned.discard(worker)
            worker.deleteLater()
        if thread is not None:
            thread.deleteLater()

    def has_running_jobs(self) -> bool:
        for thread in list(self._jobs):
            try:
                if thread.isRunning():
                    return True
            except RuntimeError:  # C++ object already deleted
                self._jobs.pop(thread, None)
        return False

    def _wait_for_jobs(self, timeout_ms: int) -> bool:
        """Wait up to timeout_ms in total for every request thread. True if all have finished."""
        deadline = time.monotonic() + timeout_ms / 1000.0
        for thread in list(self._jobs):
            try:
                if thread.isRunning():
                    thread.quit()
                    remaining = max(1, int((deadline - time.monotonic()) * 1000))
                    thread.wait(remaining)
            except RuntimeError:
                pass
        return not self.has_running_jobs()

    @pyqtSlot()
    def trigger_add_page(self) -> None:
        """Alt+S: save the current screen as the next page of a multi-page question."""
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("Save Page"):
            return
        if len(self._pages) >= MAX_CODE_PAGES:
            mcq_key = self._format_hotkey(self._hotkey_manager.hotkey)
            code_key = self._format_hotkey(self._hotkey_for("code", CODE_HOTKEY))
            clear_key = self._format_hotkey(self._hotkey_for("clear_pages", CLEAR_PAGES_HOTKEY))
            self._overlay.show_status(
                f"Page limit reached ({MAX_CODE_PAGES}). Press {mcq_key} (MCQ), {code_key} (Code), or {clear_key} to clear.",
                title="Pages full",
            )
            return

        self._in_flight = True
        self._overlay.hide_immediately()
        QTimer.singleShot(200, self._capture_page)

    @pyqtSlot()
    def _capture_page(self) -> None:
        if self._assistance_blocked():
            return
        try:
            data_url = capture_screen_data_url(
                max_width=CODE_CAPTURE_WIDTH, quality=CODE_CAPTURE_QUALITY, delay_ms=0
            )
        except Exception as exc:  # ANY capture failure must release the busy flag
            self._in_flight = False
            self._overlay.show_error(str(exc))
            return

        self._in_flight = False
        self._sync_theme_from_data_url(data_url)
        save_key = self._format_hotkey(self._hotkey_for("save_page", PAGE_HOTKEY))
        mcq_key = self._format_hotkey(self._hotkey_manager.hotkey)
        code_key = self._format_hotkey(self._hotkey_for("code", CODE_HOTKEY))
        count = len(self._pages)
        if self._pages and self._pages[-1] == data_url:
            self._overlay.show_status(
                f"This page is already saved ({count} saved). Open the next page, then press {save_key},\n"
                f"or press {mcq_key} (MCQ) or {code_key} (Code) to solve.",
                title=f"Pages saved: {count}",
            )
            return

        self._pages.append(data_url)
        count = len(self._pages)
        self._overlay.show_status(
            f"Page {count} saved.\nOpen the next page and press {save_key} again,\n"
            f"or press {mcq_key} (MCQ) or {code_key} (Code) to solve (the current screen is included).",
            title=f"Pages saved: {count}",
        )

    @pyqtSlot()
    def trigger_solve_code(self) -> None:
        """Alt+2: solve a coding question using saved pages plus the current screen."""
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("Code Solve"):
            return

        self._in_flight = True
        self._overlay.hide_immediately()
        QTimer.singleShot(200, self._capture_and_solve_code)

    @pyqtSlot()
    def _capture_and_solve_code(self) -> None:
        if self._assistance_blocked():
            return
        try:
            data_url = capture_screen_data_url(
                max_width=CODE_CAPTURE_WIDTH, quality=CODE_CAPTURE_QUALITY, delay_ms=0
            )
        except Exception as exc:  # ANY capture failure must release the busy flag
            self._in_flight = False
            self._overlay.show_error(str(exc))
            return

        if not self._pages or self._pages[-1] != data_url:
            self._pages.append(data_url)

        self._sync_theme_from_data_url(data_url)
        count = len(self._pages)
        plural = "page" if count == 1 else "pages"
        self._overlay.show_loading(f"Solving coding question ({count} {plural})...")

        api_key = self._settings_manager.get_api_key(self._settings.provider)
        worker = CodeSolveWorker(
            image_data_urls=list(self._pages),
            model=self._settings.model,
            api_key=api_key,
            provider=self._settings.provider,
            preferred_language=self._settings.preferred_language,
        )
        self._run_worker(worker, self._on_code_finished)

    @pyqtSlot(dict)
    def _on_code_finished(self, result: dict) -> None:
        if self._is_stale_result():
            return
        self._in_flight = False
        if self._result_blocked():
            return
        if result.get("error"):
            self._overlay.show_error(str(result["error"]))
            return

        code = str(result.get("code", "")).strip("\n")
        if not code.strip():
            self._overlay.show_error("No code returned by AI. Press Alt+2 to try again.")
            return

        language = str(result.get("language", "")).strip()
        self._problem_pages = list(self._pages)
        self._pages.clear()
        self._last_code = code
        self._last_code_language = language
        self._reset_paste_state()
        self._paste_text = code
        self._paste_is_code = True
        self._fix_history.clear()
        self._overlay.show_code(
            language=language,
            code=code,
            explanation=str(result.get("explanation", "")).strip(),
        )

    @pyqtSlot()
    def trigger_solve_theory(self) -> None:
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("Theory"):
            return

        self._in_flight = True
        self._overlay.hide_immediately()
        QTimer.singleShot(200, self._capture_and_solve_theory)

    @pyqtSlot()
    def _capture_and_solve_theory(self) -> None:
        if self._assistance_blocked():
            return
        try:
            data_url = capture_screen_data_url(
                max_width=CODE_CAPTURE_WIDTH, quality=CODE_CAPTURE_QUALITY, delay_ms=0
            )
        except Exception as exc:
            self._in_flight = False
            self._overlay.show_error(str(exc))
            return

        self._sync_theme_from_data_url(data_url)
        self._overlay.show_loading("Solving theory question...")
        api_key = self._settings_manager.get_api_key(self._settings.provider)
        worker = TheorySolveWorker(
            image_data_url=data_url,
            model=self._settings.model,
            api_key=api_key,
            provider=self._settings.provider,
        )
        self._run_worker(worker, self._on_theory_finished)

    @pyqtSlot(str)
    def _on_theory_finished(self, reply: str) -> None:
        if self._is_stale_result():
            return
        self._in_flight = False
        if self._result_blocked():
            return
        clean_reply = reply.strip()
        if not clean_reply:
            self._overlay.show_error("No theory answer returned by AI. Press Alt+4 to try again.")
            return
        self._reset_paste_state()
        self._paste_text = clean_reply
        self._paste_is_code = False
        self._overlay.show_theory(clean_reply)

    @pyqtSlot()
    def trigger_fix_error(self) -> None:
        """Alt+E: read the error on screen and return only the corrected line(s)."""
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("Fix Error"):
            return

        self._in_flight = True
        self._overlay.hide_immediately()
        QTimer.singleShot(200, self._capture_and_fix_error)

    @pyqtSlot()
    def _capture_and_fix_error(self) -> None:
        if self._assistance_blocked():
            return
        try:
            data_url = capture_screen_data_url(
                max_width=CODE_CAPTURE_WIDTH, quality=CODE_CAPTURE_QUALITY, delay_ms=0
            )
        except Exception as exc:  # ANY capture failure must release the busy flag
            self._in_flight = False
            self._overlay.show_error(str(exc))
            return

        self._sync_theme_from_data_url(data_url)
        self._overlay.show_loading("Finding the error...")
        api_key = self._settings_manager.get_api_key(self._settings.provider)
        worker = FixErrorWorker(
            error_image=data_url,
            problem_images=list(self._problem_pages),
            code=self._last_code,
            fix_history=list(self._fix_history),
            model=self._settings.model,
            api_key=api_key,
            provider=self._settings.provider,
        )
        self._run_worker(worker, self._on_fix_finished)

    @pyqtSlot(dict)
    def _on_fix_finished(self, result: dict) -> None:
        if self._is_stale_result():
            return
        self._in_flight = False
        if self._result_blocked():
            return
        if result.get("error"):
            self._overlay.show_error(str(result["error"]))
            return

        fixes = result.get("fixes") or []
        if not fixes:
            self._overlay.show_error("No fix returned by AI. Press Alt+E to try again.")
            return

        cause = str(result.get("cause", "")).strip()
        display_parts = [f"── {fix['label']} ──\n{fix['code']}" for fix in fixes]
        display_text = "\n\n".join(display_parts)
        copy_text = "\n\n".join(fix["code"] for fix in fixes)

        self._reset_paste_state()
        self._paste_text = copy_text
        self._paste_is_code = True
        summary = cause or "fix"
        self._fix_history.append(f"{summary} -> " + " | ".join(f"{f['label']}: {f['code'][:120]}" for f in fixes))
        self._fix_history = self._fix_history[-5:]

        count = len(fixes)
        header = f"Fix for {count} place{'s' if count != 1 else ''} — replace only these lines"
        self._overlay.show_code(
            language="",
            code=display_text,
            explanation=cause,
            title="Error Fix",
            copy_text=copy_text,
            header=header,
        )

    def _stop_active_paste(self, wait: bool = False) -> None:
        stop_event = getattr(self, "_paste_stop_event", None)
        if stop_event is not None:
            stop_event.set()
        thread = getattr(self, "_paste_thread", None)
        if wait and thread is not None and thread.is_alive():
            thread.join(timeout=0.6)

    def _reset_paste_state(self) -> None:
        self._stop_active_paste(wait=True)
        with self._paste_lock:
            self._paste_paused = False
            self._paste_offset = 0
            self._paste_active_text = ""

    def _prepared_paste_text(self) -> str:
        """Return paste text, stripping comments/blank lines and compacting code."""
        if self._paste_is_code:
            compacted = compact_code_for_paste(self._paste_text, language=self._last_code_language)
            if compacted.strip():
                return compacted
        return self._paste_text

    @pyqtSlot()
    def paste_last_code(self) -> None:
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("Paste"):
            return
        if self._paste_thread is not None and self._paste_thread.is_alive():
            self._stop_active_paste(wait=True)
            with self._paste_lock:
                self._paste_paused = self._paste_offset < len(self._paste_active_text)
            self._show_tray_notice("Typing Paused", "Press Alt+P again to resume from this position.")
            return

        with self._paste_lock:
            resuming = self._paste_paused and self._paste_offset < len(self._paste_active_text)
            if resuming:
                remaining_text = self._paste_active_text[self._paste_offset:]
                self._paste_paused = False
            else:
                prepared = self._prepared_paste_text()
                if not prepared.strip():
                    self._overlay.show_status(
                        "No answer to paste yet. Solve a question first.",
                        title="Nothing to paste",
                    )
                    return
                normalized = prepared.replace("\r\n", "\n").replace("\r", "\n")
                self._paste_active_text = normalized
                self._paste_offset = 0
                self._paste_paused = False
                remaining_text = normalized

        if self._overlay.isActiveWindow():
            self._overlay.hide_immediately()

        wpm = max(5, min(200, int(getattr(self._settings, "paste_wpm", 45))))
        self._paste_stop_event = threading.Event()
        stop_event = self._paste_stop_event
        QTimer.singleShot(
            150,
            lambda txt=remaining_text, speed=wpm, ev=stop_event: self._start_paste_thread(txt, speed, ev),
        )

    @pyqtSlot()
    def direct_paste_last_code(self) -> None:
        """Alt+L: copy compacted code/answer to clipboard and paste directly via Ctrl+V."""
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("Direct Paste"):
            return

        self._reset_paste_state()
        prepared = self._prepared_paste_text()
        if not prepared.strip():
            self._overlay.show_status(
                "No answer to paste yet. Solve a question first.",
                title="Nothing to paste",
            )
            return

        normalized = prepared.replace("\r\n", "\n").replace("\r", "\n")
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(normalized)

        if self._overlay.isActiveWindow():
            self._overlay.hide_immediately()

        QTimer.singleShot(150, self._trigger_clipboard_paste)

    def _trigger_clipboard_paste(self) -> None:
        if self._shutting_down or self._assistance_blocked():
            return
        threading.Thread(target=self._send_ctrl_v_after_alt_release, daemon=True).start()

    def _send_ctrl_v_after_alt_release(self) -> None:
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline and not self._shutting_down:
            try:
                if not keyboard.is_pressed("alt"):
                    break
            except Exception:
                break
            time.sleep(0.02)
        if self._shutting_down or self._guard_was_blocked:
            return
        try:
            keyboard.release("alt")
            keyboard.send("ctrl+v")
        except Exception:
            log_unexpected(*sys.exc_info())

    def _start_paste_thread(self, text: str, wpm: int, stop_event: threading.Event) -> None:
        if stop_event.is_set() or self._assistance_blocked():
            return
        thread = threading.Thread(
            target=self._run_paste_worker,
            args=(text, wpm, stop_event),
            daemon=True,
        )
        self._paste_thread = thread
        thread.start()

    def _run_paste_worker(self, text: str, wpm: int, stop_event: threading.Event) -> None:
        completed = self._type_text_at_wpm(
            text,
            wpm,
            stop_event,
            on_char_typed=self._advance_paste_offset,
        )
        if completed:
            with self._paste_lock:
                self._paste_paused = False
                self._paste_offset = 0
                self._paste_active_text = ""

    def _advance_paste_offset(self) -> None:
        with self._paste_lock:
            self._paste_offset += 1

    @staticmethod
    def _type_text_at_wpm(
        text: str,
        wpm: int,
        stop_event: threading.Event,
        on_char_typed: Callable[[], None] | None = None,
    ) -> bool:
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        char_delay = 60.0 / (max(1, int(wpm)) * 5.0)
        try:
            keyboard.release("alt")
            for idx, ch in enumerate(normalized):
                if stop_event.is_set():
                    return False
                keyboard.write(ch, delay=0, restore_state_after=False)
                if on_char_typed is not None:
                    on_char_typed()
                if idx + 1 < len(normalized) and stop_event.wait(char_delay):
                    return False
            return True
        except Exception:
            log_unexpected(*sys.exc_info())
            return False

    @pyqtSlot()
    def _clear_pages(self) -> None:
        self._pages.clear()

    @pyqtSlot()
    def _clear_pages_from_hotkey(self) -> None:
        if self._in_flight:
            return
        self._pages.clear()
        self._overlay.show_status("Saved pages cleared.", title="Pages cleared")

    def _has_key_for_current_provider(self) -> bool:
        cfg = get_provider_config(self._settings.provider)
        if not cfg.requires_key:
            return True
        return bool(self._settings_manager.get_api_key(self._settings.provider))

    @pyqtSlot(str)
    def _ask_question(self, prompt: str) -> None:
        """Send an Ask AI prompt to Gemini/provider in a background QThread."""
        if self._assistance_blocked():
            return
        if self._in_flight:
            return
        if not self._check_credits("Ask AI"):
            return

        self._in_flight = True
        cfg = get_provider_config(self._settings.provider)
        short_name = cfg.label.split(" (")[0]
        self._overlay.show_loading(f"Asking {short_name}...")

        history_msgs: list[dict[str, str]] = []
        for q, a in self._overlay._chat_history:
            history_msgs.append({"role": "user", "content": q})
            history_msgs.append({"role": "assistant", "content": a})

        api_key = self._settings_manager.get_api_key(self._settings.provider)
        worker = AIChatWorker(
            prompt=prompt,
            history=history_msgs,
            model=self._settings.model,
            api_key=api_key,
            provider=self._settings.provider,
        )
        self._run_worker(worker, self._on_chat_finished)

    @pyqtSlot(str, str)
    def _on_chat_finished(self, prompt: str, reply: str) -> None:
        if self._is_stale_result():
            return
        self._in_flight = False
        if self._result_blocked():
            return
        self._overlay.show_chat_reply(prompt=prompt, reply=reply)

    @pyqtSlot(str, str)
    def _on_provider_model_changed(self, provider: str, model: str) -> None:
        self._settings.provider = provider
        self._settings.model = model
        self._settings_manager.save(self._settings)
        self._overlay.set_provider_model(
            provider=provider,
            model=model,
            has_api_key=self._has_key_for_current_provider(),
        )

    @pyqtSlot()
    def _handle_escape(self) -> None:
        if self._overlay.isVisible():
            self._overlay.hide_immediately()

    @pyqtSlot()
    def toggle_pause(self) -> None:
        if self._hotkey_manager.is_paused:
            self._hotkey_manager.resume()
            self._pause_action.setText("Pause")
        else:
            self._hotkey_manager.pause()
            self._pause_action.setText("Resume")
        self._update_tray_tooltip()

    @pyqtSlot(int, int)
    def _on_overlay_moved(self, x: int, y: int) -> None:
        self._settings_manager.save_overlay_position(self._settings, x, y)

    @pyqtSlot()
    def _open_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return

        dialog = SettingsDialog(
            settings_manager=self._settings_manager,
            current_settings=self._settings,
        )
        dialog.settings_saved.connect(self._apply_settings)
        dialog.brightness_changed.connect(self._overlay.set_brightness)
        dialog.rejected.connect(lambda: self._overlay.set_brightness(self._settings.brightness))
        dialog.exit_requested.connect(self.shutdown)
        dialog.test_capture_requested.connect(self.trigger_capture)
        dialog.finished.connect(self._clear_settings_dialog)
        self._settings_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        QTimer.singleShot(0, dialog.activateWindow)

    @pyqtSlot(object)
    def _apply_settings(self, updated: AppSettings) -> None:
        previous_hotkey = self._settings.hotkey
        if updated.hotkey != previous_hotkey:
            try:
                self._hotkey_manager.set_hotkey(updated.hotkey)
            except ValueError as exc:
                QMessageBox.warning(
                    None,
                    "Hotkey Binding Error",
                    f"Could not bind hotkey '{updated.hotkey}':\n{exc}",
                )
                updated.hotkey = previous_hotkey
                self._settings_manager.save(updated)

        hotkeys_changed = updated.hotkeys != self._settings.hotkeys
        self._settings = updated
        if hotkeys_changed:
            self._refresh_hooks()
        self._overlay.set_auto_hide_seconds(updated.auto_hide_seconds)
        self._overlay.set_show_explanation(updated.show_explanation)
        self._overlay.set_brightness(updated.brightness)
        self._overlay.set_exit_hotkey(self._hotkey_for("exit", EXIT_HOTKEY))
        self._overlay.set_provider_model(
            provider=updated.provider,
            model=updated.model,
            has_api_key=self._has_key_for_current_provider(),
        )

        self._update_tray_tooltip()

    @pyqtSlot()
    def _clear_settings_dialog(self) -> None:
        self._settings_dialog = None

    @pyqtSlot(QSystemTrayIcon.ActivationReason)
    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if not self._guard_was_blocked:
                self._sync_theme_from_screen()
            self._overlay.show_panel()


def _notify_running_instance() -> bool:
    """If an instance is already running, ask it to show Settings and return True."""
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_SERVER)
    if socket.waitForConnected(250):
        socket.write(b"SHOW_SETTINGS")
        socket.flush()
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True
    return False


def _acquire_single_instance_mutex() -> object | None:
    """Acquire an OS-level named mutex on Windows; returns None if another instance owns it."""
    if not sys.platform.startswith("win"):
        return True
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        handle = k32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX)
        last_err = ctypes.get_last_error()
        if not handle:
            return True
        if last_err == 183:  # ERROR_ALREADY_EXISTS
            k32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return True


def _release_single_instance_mutex(handle: object | None) -> None:
    if handle is None or handle is True or not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)
    except Exception:
        pass


def main() -> int:
    install_crash_guard()
    enable_dpi_awareness()  # crisp UI and true-pixel captures at any Windows display scaling
    app = QApplication(sys.argv)
    app.setApplicationName("AI Answer Overlay")
    app.setQuitOnLastWindowClosed(False)

    is_smoke_test = "--smoke-test" in sys.argv
    start_in_tray = "--tray" in sys.argv

    instance_mutex = None
    if not is_smoke_test:
        instance_mutex = _acquire_single_instance_mutex()
        if instance_mutex is None:
            _notify_running_instance()
            return 0
        if _notify_running_instance():
            _release_single_instance_mutex(instance_mutex)
            return 0

    try:
        controller = AnswerOverlayController(app)
        controller.start(open_settings_on_start=(not start_in_tray and not is_smoke_test))

        if "--smoke-test" in sys.argv:
            import keyring

            backend = keyring.get_keyring()
            menu = controller._tray.contextMenu()
            menu_items = [a.text() for a in menu.actions() if not a.isSeparator()] if menu else []
            dlg = SettingsDialog(controller._settings_manager, controller._settings)
            dlg.close()

            result_path = None
            idx = sys.argv.index("--smoke-test")
            if idx + 1 < len(sys.argv) and not sys.argv[idx + 1].startswith("-"):
                result_path = sys.argv[idx + 1]

            def finish_smoke_test() -> None:
                if result_path:
                    from pathlib import Path

                    Path(result_path).write_text(
                        f"OK|backend={type(backend).__name__}|hotkey={controller._hotkey_manager.hotkey}|menu={','.join(menu_items)}",
                        encoding="utf-8",
                    )
                controller.shutdown()

            QTimer.singleShot(250, finish_smoke_test)

        code = 0
        while not controller.has_explicit_exit:
            code = app.exec()
            if controller.has_explicit_exit or is_smoke_test:
                break
            # Keep the persistent tray/overlay event loop alive unless explicitly exited
            app.setQuitOnLastWindowClosed(False)
            if not controller._tray.isVisible():
                controller._tray.show()

        if controller.has_running_jobs():
            # A request is still waiting on the network. Letting Python tear Qt down with a live
            # QThread aborts the process ("QThread: Destroyed while thread is still running"),
            # so finish exiting right away instead.
            try:
                if _FAULT_LOG_HANDLE is not None:
                    _FAULT_LOG_HANDLE.flush()
            finally:
                _release_single_instance_mutex(instance_mutex)
                os._exit(code)
        try:
            faulthandler.disable()
        except Exception:
            pass
        return code
    finally:
        _release_single_instance_mutex(instance_mutex)


if __name__ == "__main__":
    raise SystemExit(main())
