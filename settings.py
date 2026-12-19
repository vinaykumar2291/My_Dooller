"""Application settings persistence, Windows startup, keyring storage, and settings UI."""

from __future__ import annotations

import json
import os
import sys
try:
    import winreg
except ImportError:  # non-Windows (tests / tooling); startup-registration is Windows only
    winreg = None  # type: ignore[assignment]
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import keyring
from keyring.errors import PasswordDeleteError
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ai_client import (
    AIClientError,
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    PROVIDERS,
    get_api_key_from_env,
    get_provider_config,
    list_provider_models,
)
from hotkey import DEFAULT_HOTKEY, validate_hotkey
from languages import SUPPORTED_LANGUAGES
from overlay import DEFAULT_AUTO_HIDE_SECONDS

DEFAULT_HOTKEYS: dict[str, str] = {
    "mcq": "alt+1",
    "code": "alt+2",
    "theory": "alt+4",
    "save_page": "alt+s",
    "clear_pages": "alt+c",
    "fix_error": "alt+e",
    "paste": "alt+p",
    "direct_paste": "alt+l",
    "hide": "alt+h",
    "dim": "alt+b",
    "exit": "alt+7",
}
HOTKEY_ACTION_LABELS: dict[str, str] = {
    "mcq": "Solve MCQ",
    "code": "Solve coding question",
    "theory": "Solve theory question",
    "save_page": "Save page (multi-page MCQ / code)",
    "clear_pages": "Clear saved pages",
    "fix_error": "Fix error",
    "paste": "Type / Pause / Resume (45 WPM)",
    "direct_paste": "Paste code directly",
    "hide": "Hide / Show overlay",
    "dim": "Toggle 10% brightness",
    "exit": "Close app",
}
CURRENT_SETTINGS_VERSION = 3
PRACTICE_DIFFICULTIES: tuple[str, ...] = ("Easy", "Medium", "Hard")


def _hotkeys_are_unique(hotkeys: dict[str, str]) -> bool:
    values = list(hotkeys.values())
    return len(values) == len(set(values))

APP_NAME = "AIAnswerOverlay"
KEYRING_SERVICE = "ai-answer-overlay"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
MIN_BRIGHTNESS = 10
MAX_BRIGHTNESS = 100
DEFAULT_BRIGHTNESS = 100
MIN_PASTE_WPM = 5
MAX_PASTE_WPM = 200
DEFAULT_PASTE_WPM = 45


def _keyring_username(provider: str) -> str:
    if provider == "openai":
        return "openai_api_key"
    return f"{provider}_api_key"


def clean_api_key(api_key: str) -> str:
    """Strip whitespace and accidental surrounding quotes from a pasted API key."""
    return api_key.strip().strip('"').strip("'").strip()


# Each provider may issue more than one key format (e.g. Google now issues both
# "AIza..." and newer "AQ...." Gemini keys), so every rule lists all accepted prefixes.
_KEY_PREFIX_RULES: dict[str, tuple[tuple[str, ...], str]] = {
    "openai": (("sk-",), "OpenAI API keys start with 'sk-'."),
    "gemini": (("AIza", "AQ."), "Google Gemini API keys start with 'AIza' or 'AQ.'."),
    "groq": (("gsk_",), "Groq API keys start with 'gsk_'."),
    "openrouter": (("sk-or-",), "OpenRouter API keys start with 'sk-or-'."),
}


def detect_provider_from_key(api_key: str) -> str | None:
    """Infer provider ID from well-known API key prefixes."""
    cleaned = clean_api_key(api_key)
    for provider, (prefixes, _desc) in _KEY_PREFIX_RULES.items():
        if cleaned.startswith(prefixes):
            return provider
    return None


def validate_api_key_format(provider: str, api_key: str) -> str | None:
    """Return a user-friendly error message if a key looks invalid, else None."""
    cfg = get_provider_config(provider)
    if not cfg.requires_key:
        return None
    cleaned = clean_api_key(api_key)
    if not cleaned:
        return (
            f"Please enter your {cfg.label} API key,\n"
            "or switch AI Provider to 'Ollama (Local — No API Key)'."
        )
    rule = _KEY_PREFIX_RULES.get(provider)
    if rule:
        prefixes, desc = rule
        if not cleaned.startswith(prefixes) or len(cleaned) < 16:
            return (
                f"That does not look like a valid {cfg.label} API key.\n"
                f"{desc}\n\nGet a key at:\n{cfg.key_url}"
            )
    return None


def default_config_path() -> Path:
    """Return the per-user settings JSON path under %APPDATA%."""
    appdata = os.getenv("APPDATA", "").strip()
    base_dir = Path(appdata) if appdata else (Path.home() / ".config")
    return base_dir / APP_NAME / "settings.json"


def build_startup_command(main_script: Path | None = None) -> str:
    """Build the Windows Run registry command to launch the app silently in the tray."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'

    exe_path = Path(sys.executable)
    pythonw = exe_path.with_name("pythonw.exe")
    runner = pythonw if pythonw.is_file() else exe_path
    script = (main_script or (Path(__file__).resolve().parent / "main.py")).resolve()
    return f'"{runner}" "{script}" --tray'


def is_start_with_windows_enabled() -> bool:
    """Return True if the HKCU Run entry for AI Answer Overlay exists."""
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_start_with_windows(enabled: bool, main_script: Path | None = None) -> None:
    """Enable or disable launching AI Answer Overlay on Windows sign-in."""
    if winreg is None:
        raise OSError("Start with Windows is only available on Windows.")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, build_startup_command(main_script))
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


@dataclass
class AppSettings:
    """Serializable application preferences (excluding secret API key)."""

    provider: str = DEFAULT_PROVIDER
    model: str = DEFAULT_MODEL
    hotkey: str = DEFAULT_HOTKEY
    hotkeys: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_HOTKEYS))
    auto_hide_seconds: int = DEFAULT_AUTO_HIDE_SECONDS
    start_with_windows: bool = False
    show_explanation: bool = True
    explain_mode: bool = False
    preferred_language: str = "Auto"
    enable_cache: bool = True
    enable_history: bool = True
    practice_seconds_per_question: int = 60
    practice_difficulty: str = "Medium"
    brightness: int = DEFAULT_BRIGHTNESS
    paste_wpm: int = DEFAULT_PASTE_WPM
    overlay_x: int | None = None
    overlay_y: int | None = None
    settings_version: int = CURRENT_SETTINGS_VERSION

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AppSettings:
        raw_provider = str(raw.get("provider", DEFAULT_PROVIDER)).strip().lower()
        provider = raw_provider if raw_provider in PROVIDERS else DEFAULT_PROVIDER
        cfg = get_provider_config(provider)

        model = str(raw.get("model", cfg.models[0])).strip()
        if model not in cfg.models:
            model = cfg.models[0]

        raw_hotkey = str(raw.get("hotkey", DEFAULT_HOTKEY))
        try:
            hotkey = validate_hotkey(raw_hotkey)
        except ValueError:
            hotkey = DEFAULT_HOTKEY

        try:
            auto_hide = max(0, min(300, int(raw.get("auto_hide_seconds", DEFAULT_AUTO_HIDE_SECONDS))))
        except (TypeError, ValueError):
            auto_hide = DEFAULT_AUTO_HIDE_SECONDS

        overlay_x = raw.get("overlay_x")
        overlay_y = raw.get("overlay_y")
        pos_x = int(overlay_x) if isinstance(overlay_x, int) else None
        pos_y = int(overlay_y) if isinstance(overlay_y, int) else None

        hotkeys = dict(DEFAULT_HOTKEYS)
        raw_hotkeys = raw.get("hotkeys")
        if isinstance(raw_hotkeys, dict):
            for action in hotkeys:
                candidate = raw_hotkeys.get(action)
                if isinstance(candidate, str):
                    try:
                        hotkeys[action] = validate_hotkey(candidate)
                    except ValueError:
                        pass
        if not _hotkeys_are_unique(hotkeys):
            hotkeys = dict(DEFAULT_HOTKEYS)

        raw_version = raw.get("settings_version")
        try:
            loaded_version = int(raw_version) if raw_version is not None else 1
        except (TypeError, ValueError):
            loaded_version = 1
        if (
            loaded_version < CURRENT_SETTINGS_VERSION
            and isinstance(raw_hotkeys, dict)
            and hotkeys.get("save_page") == "ctrl+s"
            and DEFAULT_HOTKEYS["save_page"] not in hotkeys.values()
        ):
            hotkeys["save_page"] = DEFAULT_HOTKEYS["save_page"]

        try:
            practice_seconds = max(10, min(600, int(raw.get("practice_seconds_per_question", 60))))
        except (TypeError, ValueError):
            practice_seconds = 60
        difficulty = str(raw.get("practice_difficulty", "Medium")).strip().title()
        if difficulty not in PRACTICE_DIFFICULTIES:
            difficulty = "Medium"

        preferred_language = str(raw.get("preferred_language", "Auto")).strip() or "Auto"

        try:
            brightness = max(
                MIN_BRIGHTNESS,
                min(MAX_BRIGHTNESS, int(raw.get("brightness", DEFAULT_BRIGHTNESS))),
            )
        except (TypeError, ValueError):
            brightness = DEFAULT_BRIGHTNESS

        try:
            paste_wpm = max(
                MIN_PASTE_WPM,
                min(MAX_PASTE_WPM, int(raw.get("paste_wpm", DEFAULT_PASTE_WPM))),
            )
        except (TypeError, ValueError):
            paste_wpm = DEFAULT_PASTE_WPM

        return cls(
            provider=provider,
            model=model,
            hotkey=hotkey,
            hotkeys=hotkeys,
            auto_hide_seconds=auto_hide,
            start_with_windows=bool(raw.get("start_with_windows", False)),
            show_explanation=bool(raw.get("show_explanation", True)),
            explain_mode=bool(raw.get("explain_mode", False)),
            preferred_language=preferred_language,
            enable_cache=bool(raw.get("enable_cache", True)),
            enable_history=bool(raw.get("enable_history", True)),
            practice_seconds_per_question=practice_seconds,
            practice_difficulty=difficulty,
            brightness=brightness,
            paste_wpm=paste_wpm,
            overlay_x=pos_x,
            overlay_y=pos_y,
            settings_version=CURRENT_SETTINGS_VERSION,
        )


class SettingsManager:
    """Manages non-secret JSON settings, keyring API key storage, and startup toggle."""

    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = config_path or default_config_path()

    def load(self) -> AppSettings:
        """Load persisted settings, falling back cleanly to defaults."""
        data: dict[str, Any] = {}
        if self.config_path.is_file():
            try:
                parsed = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    data = parsed
            except (OSError, json.JSONDecodeError):
                data = {}

        settings = AppSettings.from_dict(data)
        if "start_with_windows" not in data:
            settings.start_with_windows = is_start_with_windows_enabled()
        if data and data.get("settings_version") != CURRENT_SETTINGS_VERSION:
            if settings.hotkeys != data.get("hotkeys"):
                try:
                    self.save(settings)
                except OSError:
                    pass
        return settings

    def save(self, settings: AppSettings) -> None:
        """Persist settings JSON to disk."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(asdict(settings), indent=2),
            encoding="utf-8",
        )

    def save_overlay_position(self, settings: AppSettings, x: int, y: int) -> None:
        """Update and persist the overlay's last known screen coordinates."""
        settings.overlay_x = int(x)
        settings.overlay_y = int(y)
        self.save(settings)

    def get_api_key(self, provider: str = DEFAULT_PROVIDER) -> str:
        """Read the provider API key from Windows Credential Manager (or env fallback)."""
        username = _keyring_username(provider)
        try:
            secret = keyring.get_password(KEYRING_SERVICE, username)
        except Exception:  # KeyringError, or an OS/backend error: fall back to the env key
            secret = None
        cleaned = (secret or "").strip()
        if cleaned:
            return cleaned
        return get_api_key_from_env(provider=provider)

    def set_api_key(self, api_key: str, provider: str = DEFAULT_PROVIDER) -> None:
        """Save or clear the provider API key in keyring."""
        username = _keyring_username(provider)
        cleaned = clean_api_key(api_key)
        if cleaned:
            keyring.set_password(KEYRING_SERVICE, username, cleaned)
            return

        try:
            keyring.delete_password(KEYRING_SERVICE, username)
        except PasswordDeleteError:
            pass


class SettingsDialog(QDialog):
    """PyQt6 settings window for configuring provider, API key, model, hotkey, and behavior."""

    settings_saved = pyqtSignal(object)
    test_capture_requested = pyqtSignal()
    brightness_changed = pyqtSignal(int)
    exit_requested = pyqtSignal()

    def __init__(
        self,
        settings_manager: SettingsManager,
        current_settings: AppSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings_manager = settings_manager
        self._current_settings = current_settings
        self._build_ui()
        self._populate_fields()
        exit_combo = self._current_settings.hotkeys.get("exit", DEFAULT_HOTKEYS["exit"])
        self._exit_shortcut = QShortcut(QKeySequence(exit_combo), self)
        self._exit_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._exit_shortcut.activated.connect(self.exit_requested.emit)

    def _build_ui(self) -> None:
        self.setWindowTitle("AI Answer Overlay — Settings")
        self.setMinimumWidth(470)
        self.setWindowFlags(
            (self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
            | Qt.WindowType.WindowStaysOnTopHint
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        # Provider dropdown
        self._provider_combo = QComboBox(self)
        for pid, cfg in PROVIDERS.items():
            self._provider_combo.addItem(cfg.label, userData=pid)
        self._provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow("AI Provider:", self._provider_combo)

        # API Key row with Show/Hide toggle and helper link
        api_col = QVBoxLayout()
        api_col.setSpacing(4)
        api_row = QHBoxLayout()
        api_row.setSpacing(6)
        self._api_key_input = QLineEdit(self)
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_input.setPlaceholderText("Paste API key and press Enter")
        self._api_key_input.textChanged.connect(self._on_api_key_text_changed)
        self._api_key_input.returnPressed.connect(self._on_save)
        api_row.addWidget(self._api_key_input, 1)

        self._toggle_key_btn = QPushButton("Show", self)
        self._toggle_key_btn.setCheckable(True)
        self._toggle_key_btn.setFixedWidth(64)
        self._toggle_key_btn.setAutoDefault(False)
        self._toggle_key_btn.toggled.connect(self._toggle_api_key_visibility)
        api_row.addWidget(self._toggle_key_btn)
        api_col.addLayout(api_row)

        self._key_link_label = QLabel("", self)
        self._key_link_label.setOpenExternalLinks(True)
        self._key_link_label.setStyleSheet("color: #64748B; font-size: 11px;")
        api_col.addWidget(self._key_link_label)
        form.addRow("API Key:", api_col)

        # Model row: editable combo (lets the user type a model not in the preset list)
        # plus a "Refresh models" button that queries the provider for its live model list.
        model_row = QHBoxLayout()
        model_row.setSpacing(6)
        self._model_combo = QComboBox(self)
        self._model_combo.setEditable(True)
        self._model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        model_row.addWidget(self._model_combo, 1)
        self._refresh_models_btn = QPushButton("Refresh models", self)
        self._refresh_models_btn.setAutoDefault(False)
        self._refresh_models_btn.clicked.connect(self._on_refresh_models)
        model_row.addWidget(self._refresh_models_btn)
        form.addRow("Model:", model_row)

        # Preferred coding language (Alt+2); "Auto" lets the AI decide from the problem.
        self._language_combo = QComboBox(self)
        self._language_combo.addItem("Auto-detect")
        self._language_combo.addItems(list(SUPPORTED_LANGUAGES))
        form.addRow("Coding Language:", self._language_combo)

        # Auto-hide seconds
        self._auto_hide_spin = QSpinBox(self)
        self._auto_hide_spin.setRange(0, 300)
        self._auto_hide_spin.setSuffix(" s")
        self._auto_hide_spin.setSpecialValueText("Never (0 s)")
        form.addRow("Auto-hide After:", self._auto_hide_spin)

        # Brightness slider (minimum 10% so the overlay stays visible)
        brightness_row = QHBoxLayout()
        brightness_row.setSpacing(8)
        self._brightness_slider = QSlider(Qt.Orientation.Horizontal, self)
        self._brightness_slider.setRange(MIN_BRIGHTNESS, MAX_BRIGHTNESS)
        self._brightness_slider.setSingleStep(1)
        self._brightness_slider.setPageStep(5)
        self._brightness_value_label = QLabel(f"{DEFAULT_BRIGHTNESS}%", self)
        self._brightness_value_label.setMinimumWidth(40)
        self._brightness_value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._brightness_slider.valueChanged.connect(self._on_brightness_slider_changed)
        brightness_row.addWidget(self._brightness_slider, 1)
        brightness_row.addWidget(self._brightness_value_label)
        form.addRow("Brightness:", brightness_row)

        # Typing speed when pasting via Alt+P (default 25 WPM)
        self._paste_wpm_spin = QSpinBox(self)
        self._paste_wpm_spin.setRange(MIN_PASTE_WPM, MAX_PASTE_WPM)
        self._paste_wpm_spin.setSuffix(" WPM")
        form.addRow("Paste Speed (Alt+P):", self._paste_wpm_spin)

        # Timed practice mode
        practice_row = QHBoxLayout()
        self._practice_seconds_spin = QSpinBox(self)
        self._practice_seconds_spin.setRange(10, 600)
        self._practice_seconds_spin.setSuffix(" s/question")
        practice_row.addWidget(self._practice_seconds_spin)
        self._practice_difficulty_combo = QComboBox(self)
        self._practice_difficulty_combo.addItems(list(PRACTICE_DIFFICULTIES))
        practice_row.addWidget(self._practice_difficulty_combo)
        form.addRow("Practice Mode:", practice_row)

        # Toggles
        self._show_explanation_cb = QCheckBox("Show short explanation below answer", self)
        form.addRow("", self._show_explanation_cb)

        self._explain_mode_cb = QCheckBox("Explain Mode (step-by-step teaching answers)", self)
        form.addRow("", self._explain_mode_cb)

        self._enable_cache_cb = QCheckBox("Skip the AI call when a screenshot repeats (faster, saves quota)", self)
        form.addRow("", self._enable_cache_cb)

        self._enable_history_cb = QCheckBox("Save solved questions to History", self)
        form.addRow("", self._enable_history_cb)

        self._start_with_windows_cb = QCheckBox("Start with Windows", self)
        form.addRow("", self._start_with_windows_cb)

        root.addLayout(form)

        # Keyboard shortcuts (one row per action; all must stay unique)
        hotkeys_label = QLabel("Keyboard Shortcuts:", self)
        hotkeys_label.setStyleSheet("font-weight: 600; margin-top: 4px;")
        root.addWidget(hotkeys_label)

        hotkeys_grid = QGridLayout()
        hotkeys_grid.setHorizontalSpacing(10)
        hotkeys_grid.setVerticalSpacing(6)
        self._hotkey_inputs: dict[str, QLineEdit] = {}
        for row, action in enumerate(DEFAULT_HOTKEYS):
            label = QLabel(HOTKEY_ACTION_LABELS[action] + ":", self)
            field_input = QLineEdit(self)
            field_input.setPlaceholderText(DEFAULT_HOTKEYS[action])
            hotkeys_grid.addWidget(label, row, 0)
            hotkeys_grid.addWidget(field_input, row, 1)
            self._hotkey_inputs[action] = field_input
        hotkeys_hint = QLabel(
            "Examples: alt+1, ctrl+shift+a, f9. Each shortcut must be different from the others.",
            self,
        )
        hotkeys_hint.setStyleSheet("color: #64748B; font-size: 11px;")
        root.addLayout(hotkeys_grid)
        root.addWidget(hotkeys_hint)

        # Buttons
        btn_row = QHBoxLayout()
        self._test_btn = QPushButton("Test Capture", self)
        self._test_btn.setAutoDefault(False)
        self._test_btn.clicked.connect(self.test_capture_requested.emit)
        btn_row.addWidget(self._test_btn)

        self._quit_btn = QPushButton("Quit App", self)
        self._quit_btn.setAutoDefault(False)
        self._quit_btn.clicked.connect(self.exit_requested.emit)
        btn_row.addWidget(self._quit_btn)

        btn_row.addStretch(1)

        self._cancel_btn = QPushButton("Hide to Tray", self)
        self._cancel_btn.setAutoDefault(False)
        self._cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self._cancel_btn)

        self._save_btn = QPushButton("Save && Start", self)
        self._save_btn.setDefault(True)
        self._save_btn.setAutoDefault(True)
        self._save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(self._save_btn)

        root.addLayout(btn_row)

    def _selected_provider_id(self) -> str:
        data = self._provider_combo.currentData()
        return str(data) if data else DEFAULT_PROVIDER

    def _populate_fields(self) -> None:
        idx = self._provider_combo.findData(self._current_settings.provider)
        self._provider_combo.blockSignals(True)
        self._provider_combo.setCurrentIndex(max(0, idx))
        self._provider_combo.blockSignals(False)

        self._sync_provider_ui(self._current_settings.provider, preferred_model=self._current_settings.model)

        lang_idx = self._language_combo.findText(self._current_settings.preferred_language)
        self._language_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)

        for action, field_input in self._hotkey_inputs.items():
            field_input.setText(self._current_settings.hotkeys.get(action, DEFAULT_HOTKEYS[action]))

        self._auto_hide_spin.setValue(self._current_settings.auto_hide_seconds)
        brightness = max(MIN_BRIGHTNESS, min(MAX_BRIGHTNESS, int(self._current_settings.brightness)))
        self._brightness_slider.blockSignals(True)
        self._brightness_slider.setValue(brightness)
        self._brightness_slider.blockSignals(False)
        self._brightness_value_label.setText(f"{brightness}%")
        paste_wpm = max(MIN_PASTE_WPM, min(MAX_PASTE_WPM, int(self._current_settings.paste_wpm)))
        self._paste_wpm_spin.setValue(paste_wpm)
        self._practice_seconds_spin.setValue(self._current_settings.practice_seconds_per_question)
        diff_idx = self._practice_difficulty_combo.findText(self._current_settings.practice_difficulty)
        self._practice_difficulty_combo.setCurrentIndex(max(0, diff_idx))

        self._show_explanation_cb.setChecked(self._current_settings.show_explanation)
        self._explain_mode_cb.setChecked(self._current_settings.explain_mode)
        self._enable_cache_cb.setChecked(self._current_settings.enable_cache)
        self._enable_history_cb.setChecked(self._current_settings.enable_history)
        self._start_with_windows_cb.setChecked(self._current_settings.start_with_windows)
        self._api_key_input.setFocus()

    def _on_brightness_slider_changed(self, value: int) -> None:
        clamped = max(MIN_BRIGHTNESS, min(MAX_BRIGHTNESS, int(value)))
        self._brightness_value_label.setText(f"{clamped}%")
        self.brightness_changed.emit(clamped)

    def _on_provider_changed(self) -> None:
        self._sync_provider_ui(self._selected_provider_id())

    def _on_api_key_text_changed(self, text: str) -> None:
        detected = detect_provider_from_key(text)
        if detected and detected != self._selected_provider_id():
            idx = self._provider_combo.findData(detected)
            if idx >= 0:
                self._provider_combo.blockSignals(True)
                self._provider_combo.setCurrentIndex(idx)
                self._provider_combo.blockSignals(False)
                cfg = get_provider_config(detected)
                self._model_combo.clear()
                self._model_combo.addItems(list(cfg.models))
                self._key_link_label.setText(
                    f'Detected {cfg.label} key. <a href="{cfg.key_url}">{cfg.key_url}</a>'
                )

    def _sync_provider_ui(self, provider_id: str, preferred_model: str | None = None) -> None:
        cfg = get_provider_config(provider_id)

        self._model_combo.clear()
        self._model_combo.addItems(list(cfg.models))
        target = preferred_model or cfg.models[0]
        model_idx = self._model_combo.findText(target)
        if model_idx >= 0:
            self._model_combo.setCurrentIndex(model_idx)
        else:
            self._model_combo.setCurrentText(target)  # custom model name typed previously

        if cfg.requires_key:
            self._api_key_input.setEnabled(True)
            self._toggle_key_btn.setEnabled(True)
            self._api_key_input.setPlaceholderText("Paste API key and press Enter")
            self._api_key_input.setText(self._settings_manager.get_api_key(provider_id))
            self._key_link_label.setText(
                f'Get key: <a href="{cfg.key_url}">{cfg.key_url}</a>'
            )
        else:
            self._api_key_input.setEnabled(False)
            self._toggle_key_btn.setEnabled(False)
            self._api_key_input.clear()
            self._api_key_input.setPlaceholderText("Not required for local Ollama")
            self._key_link_label.setText(
                f'Runs locally via Ollama (<a href="{cfg.key_url}">{cfg.key_url}</a>) — no API key needed.'
            )

    def _toggle_api_key_visibility(self, visible: bool) -> None:
        self._api_key_input.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self._toggle_key_btn.setText("Hide" if visible else "Show")

    def _on_refresh_models(self) -> None:
        """Query the provider for its current model list (requires a saved/entered API key)."""
        provider_id = self._selected_provider_id()
        cfg = get_provider_config(provider_id)
        api_key = self._api_key_input.text().strip() or self._settings_manager.get_api_key(provider_id)
        if cfg.requires_key and not api_key:
            QMessageBox.information(
                self, "API Key Needed", f"Enter your {cfg.label} API key first, then refresh."
            )
            return

        self._refresh_models_btn.setEnabled(False)
        self._refresh_models_btn.setText("Refreshing...")
        QApplication.processEvents()
        try:
            models = list_provider_models(provider_id, api_key=api_key or None)
        except AIClientError as exc:
            QMessageBox.warning(self, "Could Not Refresh Models", str(exc))
            return
        finally:
            self._refresh_models_btn.setEnabled(True)
            self._refresh_models_btn.setText("Refresh models")

        if not models:
            QMessageBox.information(
                self, "No Models Found", f"{cfg.label} did not return any models for this key."
            )
            return

        current = self._model_combo.currentText()
        self._model_combo.clear()
        self._model_combo.addItems(models)
        idx = self._model_combo.findText(current)
        self._model_combo.setCurrentIndex(idx if idx >= 0 else 0)

    def _on_save(self) -> None:
        provider_id = self._selected_provider_id()
        cfg = get_provider_config(provider_id)

        validated_hotkeys: dict[str, str] = {}
        for action, field_input in self._hotkey_inputs.items():
            try:
                validated_hotkeys[action] = validate_hotkey(field_input.text() or DEFAULT_HOTKEYS[action])
            except ValueError as exc:
                QMessageBox.warning(self, "Invalid Hotkey", f"{HOTKEY_ACTION_LABELS[action]}: {exc}")
                field_input.setFocus()
                return

        if not _hotkeys_are_unique(validated_hotkeys):
            QMessageBox.warning(
                self, "Duplicate Hotkey", "Each keyboard shortcut must be different from the others."
            )
            return

        model_name = self._model_combo.currentText().strip()
        if not model_name:
            QMessageBox.warning(self, "Missing Model", "Please choose or enter a model name.")
            self._model_combo.setFocus()
            return

        language_text = self._language_combo.currentText()
        preferred_language = "Auto" if language_text.startswith("Auto") else language_text

        new_settings = AppSettings(
            provider=provider_id,
            model=model_name,
            hotkey=validated_hotkeys["mcq"],
            hotkeys=validated_hotkeys,
            auto_hide_seconds=int(self._auto_hide_spin.value()),
            start_with_windows=self._start_with_windows_cb.isChecked(),
            show_explanation=self._show_explanation_cb.isChecked(),
            explain_mode=self._explain_mode_cb.isChecked(),
            preferred_language=preferred_language,
            enable_cache=self._enable_cache_cb.isChecked(),
            enable_history=self._enable_history_cb.isChecked(),
            practice_seconds_per_question=int(self._practice_seconds_spin.value()),
            practice_difficulty=self._practice_difficulty_combo.currentText(),
            brightness=int(self._brightness_slider.value()),
            paste_wpm=int(self._paste_wpm_spin.value()),
            overlay_x=self._current_settings.overlay_x,
            overlay_y=self._current_settings.overlay_y,
        )

        if cfg.requires_key:
            key_error = validate_api_key_format(provider_id, self._api_key_input.text())
            if key_error:
                QMessageBox.warning(self, "Invalid API Key", key_error)
                self._api_key_input.setFocus()
                self._api_key_input.selectAll()
                return
            try:
                self._settings_manager.set_api_key(self._api_key_input.text(), provider=provider_id)
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    "Keyring Error",
                    f"Could not save API key to Windows Credential Manager:\n{exc}",
                )
                return

        try:
            set_start_with_windows(new_settings.start_with_windows)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Startup Setting Warning",
                f"Could not update Windows startup setting:\n{exc}",
            )
            new_settings.start_with_windows = is_start_with_windows_enabled()

        self._settings_manager.save(new_settings)
        self._current_settings = new_settings
        self.settings_saved.emit(new_settings)
        self.accept()
