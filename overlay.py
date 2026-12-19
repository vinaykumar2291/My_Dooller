"""Frameless always-on-top PyQt6 floating Gemini/AI assistant overlay."""

from __future__ import annotations

import sys

from PyQt6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QGuiApplication,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QRegion,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ai_client import DEFAULT_MODEL, DEFAULT_PROVIDER, PROVIDERS, get_provider_config
from capture_protect import exclude_from_capture

_USE_TRANSLUCENT_WINDOW = not sys.platform.startswith("win")

DEFAULT_AUTO_HIDE_SECONDS = 15
DIM_OPACITY = 0.1
NORMAL_SIZE = (410, 520)
CODE_SIZE = (680, 660)
MIN_SIZE = (300, 260)  # smallest size the card can be dragged to
RESIZE_ZONE = 16       # px from the window edge where dragging resizes (10 shadow + 6 card)
CORNER_ZONE = 24       # px along each edge that counts as a corner
_HELP_HINT_TEXT = (
    "Alt+1: MCQ (10% minimal)  •  Alt+2: Code\n"
    "Alt+4: Theory answer  •  Alt+S/C: Pages\n"
    "Alt+E: Fix error  •  Alt+P: Type  •  Alt+L: Paste\n"
    "Or type a question below."
)

_THEMES: dict[bool, dict[str, str]] = {
    False: {
        "card_bg": "rgba(11, 14, 18, 245)",
        "card_border": "rgba(34, 197, 94, 140)",
        "divider": "rgba(34, 197, 94, 60)",
        "text": "#F1F5F9",
        "title": "#F8FAFC",
        "subtitle": "#94A3B8",
        "muted": "#64748B",
        "accent": "#22C55E",
        "accent_hover": "#16A34A",
        "combo_bg": "rgba(22, 27, 36, 240)",
        "combo_border": "rgba(34, 197, 94, 80)",
        "combo_popup": "#161B22",
        "icon_border": "rgba(148, 163, 184, 40)",
        "warn_bg": "rgba(30, 41, 35, 230)",
        "tool_bg": "rgba(22, 27, 36, 230)",
        "input_bg": "rgba(18, 22, 28, 245)",
        "code_bg": "rgba(13, 17, 23, 250)",
        "code_text": "#E2E8F0",
        "error_title": "#F87171",
        "error_text": "#FCA5A5",
        "mini_bg": "#FFFFFF",
        "mini_text": "#F8FAFC",
        "shadow": "rgba(0, 0, 0, 180)",
    },
    True: {
        "card_bg": "#FFFFFF",
        "card_border": "#E2E8F0",
        "divider": "#E2E8F0",
        "text": "#334155",
        "title": "#0F172A",
        "subtitle": "#64748B",
        "muted": "#94A3B8",
        "accent": "#16A34A",
        "accent_hover": "#15803D",
        "combo_bg": "#F8FAFC",
        "combo_border": "#CBD5E1",
        "combo_popup": "#FFFFFF",
        "icon_border": "#CBD5E1",
        "warn_bg": "#F0FDF4",
        "tool_bg": "#F8FAFC",
        "input_bg": "#FFFFFF",
        "code_bg": "#F8FAFC",
        "code_text": "#0F172A",
        "error_title": "#DC2626",
        "error_text": "#EF4444",
        "mini_bg": "#FFFFFF",
        "mini_text": "#0F172A",
        "shadow": "rgba(0, 0, 0, 35)",
    },
}


def _build_card_stylesheet(is_light: bool) -> str:
    t = _THEMES[is_light]
    return f"""
        QFrame#overlayCard {{
            background-color: {t["card_bg"]};
            border: 1px solid {t["card_border"]};
            border-radius: 14px;
        }}
        QFrame#divider {{
            background-color: {t["divider"]};
            max-height: 1px;
            min-height: 1px;
            border: none;
        }}
        QLabel {{
            color: {t["text"]};
            background: transparent;
            font-family: "Segoe UI", sans-serif;
        }}
        QComboBox {{
            background-color: {t["combo_bg"]};
            color: {t["title"]};
            border: 1px solid {t["combo_border"]};
            border-radius: 7px;
            padding: 4px 10px;
            font-family: "Segoe UI", sans-serif;
            font-size: 12px;
            font-weight: 600;
        }}
        QComboBox:hover {{
            border: 1px solid {t["accent"]};
        }}
        QComboBox::drop-down {{
            border: none;
            width: 18px;
        }}
        QComboBox QAbstractItemView {{
            background-color: {t["combo_popup"]};
            color: {t["title"]};
            selection-background-color: {t["accent"]};
            selection-color: #FFFFFF;
            border: 1px solid {t["card_border"]};
        }}
        QPushButton {{
            font-family: "Segoe UI", sans-serif;
            font-size: 12px;
            font-weight: 600;
            border-radius: 7px;
            padding: 5px 10px;
        }}
        QPushButton#iconBtn {{
            background-color: transparent;
            color: {t["muted"]};
            border: 1px solid {t["icon_border"]};
            padding: 3px 8px;
            font-size: 13px;
        }}
        QPushButton#iconBtn:hover {{
            border-color: {t["accent"]};
            color: {t["title"]};
            background-color: {t["tool_bg"]};
        }}
        QPushButton#keyWarnBtn {{
            background-color: {t["warn_bg"]};
            color: {t["text"]};
            border: 1px solid {t["card_border"]};
            padding: 5px 12px;
            text-align: left;
        }}
        QPushButton#keyWarnBtn:hover {{
            background-color: rgba(34, 197, 94, 45);
        }}
        QPushButton#toolBtn {{
            background-color: {t["tool_bg"]};
            color: {t["accent"]};
            border: 1px solid {t["card_border"]};
            padding: 5px 12px;
        }}
        QPushButton#toolBtn:hover {{
            background-color: rgba(34, 197, 94, 35);
            border-color: {t["accent"]};
        }}
        QPushButton#toolBtn:disabled {{
            color: rgba(148, 163, 184, 120);
            border-color: rgba(148, 163, 184, 70);
        }}
        QPushButton#copyButton {{
            background-color: {t["accent"]};
            color: #FFFFFF;
            border: none;
        }}
        QPushButton#copyButton:hover {{
            background-color: {t["accent_hover"]};
        }}
        QPushButton#copyButton:disabled {{
            background-color: rgba(148, 163, 184, 55);
            color: rgba(148, 163, 184, 140);
        }}
        QLineEdit#askInput {{
            background-color: {t["input_bg"]};
            color: {t["title"]};
            border: 1px solid {t["card_border"]};
            border-radius: 8px;
            padding: 7px 10px;
            font-family: "Segoe UI", sans-serif;
            font-size: 13px;
        }}
        QLineEdit#askInput:focus {{
            border: 1px solid {t["accent"]};
        }}
        QPushButton#sendBtn {{
            background-color: rgba(34, 197, 94, 30);
            color: {t["accent"]};
            border: 1px solid {t["card_border"]};
            padding: 7px 12px;
            font-size: 13px;
        }}
        QPushButton#sendBtn:hover {{
            background-color: {t["accent"]};
            color: #FFFFFF;
        }}
        QScrollArea {{
            background: transparent;
            border: none;
        }}
        QPlainTextEdit {{
            background-color: {t["code_bg"]};
            color: {t["code_text"]};
            border: 1px solid {t["card_border"]};
            border-radius: 8px;
            padding: 6px;
        }}
    """


class SpinnerWidget(QWidget):
    """Lightweight animated loading spinner drawn with QPainter."""

    def __init__(self, size: int = 24, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._angle = 0
        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._advance)

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        self._angle = (self._angle + 10) % 360
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(3.0, 3.0, self.width() - 6.0, self.height() - 6.0)

        track_pen = QPen(QColor(74, 222, 128, 45), 2.8)
        painter.setPen(track_pen)
        painter.drawEllipse(rect)

        gradient = QConicalGradient(rect.center(), -self._angle)
        gradient.setColorAt(0.0, QColor("#4ADE80"))
        gradient.setColorAt(0.7, QColor("#22C55E"))
        gradient.setColorAt(1.0, QColor(74, 222, 128, 0))

        arc_pen = QPen(gradient, 2.8)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        painter.drawArc(rect, -self._angle * 16, 250 * 16)


class AnswerOverlay(QWidget):
    """Dark, green-accented floating overlay card for Gemini Q&A and MCQ answers."""

    position_changed = pyqtSignal(int, int)
    closed = pyqtSignal()
    settings_requested = pyqtSignal()
    capture_requested = pyqtSignal()
    ask_submitted = pyqtSignal(str)
    provider_model_changed = pyqtSignal(str, str)
    clear_pages_requested = pyqtSignal()
    exit_requested = pyqtSignal()

    def __init__(
        self,
        auto_hide_seconds: int = DEFAULT_AUTO_HIDE_SECONDS,
        show_explanation: bool = True,
        initial_position: tuple[int, int] | None = None,
        provider: str = DEFAULT_PROVIDER,
        model: str = DEFAULT_MODEL,
        has_api_key: bool = False,
        brightness: int = 100,
    ) -> None:
        super().__init__(None)
        self._auto_hide_seconds = max(0, int(auto_hide_seconds))
        self._show_explanation = bool(show_explanation)
        self._last_pos: QPoint | None = (
            QPoint(initial_position[0], initial_position[1]) if initial_position else None
        )
        self._drag_offset: QPoint | None = None
        self._copy_text = ""
        self._chat_history: list[tuple[str, str]] = []
        self._provider = provider
        self._model = model
        self._has_api_key = has_api_key
        self._brightness_percent = max(10, min(100, int(brightness)))
        self._stealth_hidden = False
        self._dimmed = False
        self._minimal_mcq_mode = False
        self._is_light_theme = True
        self._code_mode = False
        self._allow_close = False
        self._normal_size = NORMAL_SIZE   # remembered by the user's resizing, per mode
        self._code_size = CODE_SIZE
        self._resize_edges: tuple[bool, bool, bool, bool] | None = None  # left, top, right, bottom
        self._resize_start_geo = None
        self._resize_start_mouse = None

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self.hide_immediately)

        self._copy_feedback_timer = QTimer(self)
        self._copy_feedback_timer.setSingleShot(True)
        self._copy_feedback_timer.timeout.connect(self._reset_copy_button)

        self._configure_window()
        self._build_ui()
        self._exit_shortcut = QShortcut(QKeySequence("Alt+7"), self)
        self._exit_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._exit_shortcut.activated.connect(self.exit_requested.emit)
        self.set_brightness(brightness)
        self.set_provider_model(provider, model, has_api_key)

    def _configure_window(self) -> None:
        self.setWindowTitle("AI Answer Overlay")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        if _USE_TRANSLUCENT_WINDOW:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        else:
            # Windows SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) fails with error 8
            # on UpdateLayeredWindow (WA_TranslucentBackground); styled opaque backing +
            # rounded QRegion mask + setWindowOpacity supports both 10%-100% alpha and 0x11.
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setMinimumSize(*MIN_SIZE)
        self.setMaximumSize(*self._max_size())
        self.resize(*self._fit_to_screen(*self._normal_size))

    def _build_ui(self) -> None:
        outer_layout = QVBoxLayout(self)
        margin = 10 if _USE_TRANSLUCENT_WINDOW else 0
        outer_layout.setContentsMargins(margin, margin, margin, margin)

        self._card = QFrame(self)
        self._card.setObjectName("overlayCard")
        self._card.setStyleSheet(_build_card_stylesheet(self._is_light_theme))

        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 40))
        shadow.setEnabled(_USE_TRANSLUCENT_WINDOW)
        self._shadow = shadow
        self._card.setGraphicsEffect(shadow)
        self._apply_window_backing()

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(14, 12, 14, 12)
        card_layout.setSpacing(8)

        self._header_widget = QWidget(self._card)
        self._header_widget.setStyleSheet("background: transparent;")
        header_row = QHBoxLayout(self._header_widget)
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(6)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self._title_label = QLabel("AI Answer Overlay", self._header_widget)
        self._title_label.setStyleSheet("font-size: 13px; font-weight: 700; color: #F8FAFC;")
        title_col.addWidget(self._title_label)

        self._subtitle_label = QLabel("Local AI (No API Key) • Alt+1 Capture", self._header_widget)
        self._subtitle_label.setStyleSheet("font-size: 11px; color: #94A3B8;")
        title_col.addWidget(self._subtitle_label)
        header_row.addLayout(title_col, 1)

        self._gear_button = QPushButton("⚙", self._header_widget)
        self._gear_button.setObjectName("iconBtn")
        self._gear_button.setToolTip("Settings")
        self._gear_button.clicked.connect(self._open_settings)
        header_row.addWidget(self._gear_button)

        self._close_button = QPushButton("×", self._header_widget)
        self._close_button.setObjectName("iconBtn")
        self._close_button.setToolTip("Hide to Tray (Esc)")
        self._close_button.clicked.connect(self.hide_immediately)
        header_row.addWidget(self._close_button)
        card_layout.addWidget(self._header_widget)

        self._selector_widget = QWidget(self._card)
        self._selector_widget.setStyleSheet("background: transparent;")
        selector_row = QHBoxLayout(self._selector_widget)
        selector_row.setContentsMargins(0, 0, 0, 0)
        selector_row.setSpacing(6)

        self._provider_combo = QComboBox(self._selector_widget)
        for pid, cfg in PROVIDERS.items():
            short_label = cfg.label.replace(" (Free Tier)", "").replace(" (Local — No API Key)", " (Local)")
            self._provider_combo.addItem(short_label, userData=pid)
        self._provider_combo.currentIndexChanged.connect(self._on_selector_changed)
        selector_row.addWidget(self._provider_combo, 1)

        self._model_combo = QComboBox(self._selector_widget)
        self._model_combo.currentIndexChanged.connect(self._on_model_changed)
        selector_row.addWidget(self._model_combo, 1)
        card_layout.addWidget(self._selector_widget)

        # Inline key warning strip (hidden once API key is set)
        self._key_banner = QWidget(self._card)
        self._key_banner.setStyleSheet("background: transparent;")
        banner_layout = QVBoxLayout(self._key_banner)
        banner_layout.setContentsMargins(0, 2, 0, 2)
        banner_layout.setSpacing(4)

        self._key_status_label = QLabel("Gemini API key not set.", self._key_banner)
        self._key_status_label.setStyleSheet("font-size: 11px; font-weight: 600; color: #FACC15;")
        banner_layout.addWidget(self._key_status_label)

        self._link_key_btn = QPushButton("Add Gemini API Key", self._key_banner)
        self._link_key_btn.setObjectName("keyWarnBtn")
        self._link_key_btn.clicked.connect(self._open_settings)
        banner_layout.addWidget(self._link_key_btn)
        card_layout.addWidget(self._key_banner)

        self._div1 = QFrame(self._card)
        self._div1.setObjectName("divider")
        card_layout.addWidget(self._div1)

        # Scrollable content area
        self._scroll = QScrollArea(self._card)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._body_widget = QWidget()
        self._body_widget.setStyleSheet("background: transparent;")
        self._body_layout = QVBoxLayout(self._body_widget)
        self._body_layout.setContentsMargins(2, 6, 2, 6)
        self._body_layout.setSpacing(8)

        # Loading indicator
        self._loading_container = QWidget(self._body_widget)
        self._loading_container.setStyleSheet("background: transparent;")
        loading_layout = QHBoxLayout(self._loading_container)
        loading_layout.setContentsMargins(0, 4, 0, 4)
        loading_layout.setSpacing(10)
        self._spinner = SpinnerWidget(22, self._loading_container)
        self._loading_label = QLabel("Asking Gemini...", self._loading_container)
        self._loading_label.setStyleSheet("font-size: 13px; color: #CBD5E1;")
        loading_layout.addWidget(self._spinner)
        loading_layout.addWidget(self._loading_label, 1)
        self._loading_container.hide()
        self._body_layout.addWidget(self._loading_container)

        # Answer / Error / Chat display
        self._answer_label = QLabel(_HELP_HINT_TEXT, self._body_widget)
        self._answer_label.setWordWrap(True)
        self._answer_label.setStyleSheet("font-size: 13px; color: #94A3B8;")
        self._answer_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._body_layout.addWidget(self._answer_label)

        # Monospace viewer used for full coding solutions (Alt+2)
        self._code_view = QPlainTextEdit(self._body_widget)
        self._code_view.setReadOnly(True)
        self._code_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._code_view.setMinimumHeight(390)
        code_font = QFont("Consolas")
        code_font.setStyleHint(QFont.StyleHint.Monospace)
        code_font.setPointSize(10)
        self._code_view.setFont(code_font)
        self._code_view.setStyleSheet(
            f"QPlainTextEdit {{ background-color: rgba(18, 22, 28, 245); color: #E2E8F0;"
            " border: 1px solid rgba(74, 222, 128, 70); border-radius: 8px; padding: 6px; }"
        )
        self._code_view.hide()
        self._body_layout.addWidget(self._code_view)

        self._explanation_label = QLabel("", self._body_widget)
        self._explanation_label.setWordWrap(True)
        self._explanation_label.setStyleSheet("font-size: 13px; color: #CBD5E1; line-height: 1.35;")
        self._explanation_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._explanation_label.hide()
        self._body_layout.addWidget(self._explanation_label)

        self._settings_button = QPushButton("Open Settings", self._body_widget)
        self._settings_button.setObjectName("copyButton")
        self._settings_button.clicked.connect(self._open_settings)
        self._settings_button.hide()
        self._body_layout.addWidget(self._settings_button, alignment=Qt.AlignmentFlag.AlignLeft)

        self._body_layout.addStretch(1)
        self._scroll.setWidget(self._body_widget)
        card_layout.addWidget(self._scroll, 1)

        self._div2 = QFrame(self._card)
        self._div2.setObjectName("divider")
        card_layout.addWidget(self._div2)

        self._tool_widget = QWidget(self._card)
        self._tool_widget.setStyleSheet("background: transparent;")
        tool_row = QHBoxLayout(self._tool_widget)
        tool_row.setContentsMargins(0, 0, 0, 0)
        tool_row.setSpacing(8)

        self._new_chat_btn = QPushButton("+ Clear", self._tool_widget)
        self._new_chat_btn.setObjectName("toolBtn")
        self._new_chat_btn.setToolTip("Clear current answer/chat")
        self._new_chat_btn.clicked.connect(self._clear_content)
        tool_row.addWidget(self._new_chat_btn)

        self._capture_btn = QPushButton("Capture (Alt+1)", self._tool_widget)
        self._capture_btn.setObjectName("toolBtn")
        self._capture_btn.setToolTip("Capture screen (or saved pages) and solve MCQ")
        self._capture_btn.clicked.connect(self.capture_requested.emit)
        tool_row.addWidget(self._capture_btn)

        self._copy_button = QPushButton("Copy", self._tool_widget)
        self._copy_button.setObjectName("toolBtn")
        self._copy_button.setEnabled(False)
        self._copy_button.clicked.connect(self._copy_answer)
        tool_row.addWidget(self._copy_button)

        card_layout.addWidget(self._tool_widget)

        self._input_widget = QWidget(self._card)
        self._input_widget.setStyleSheet("background: transparent;")
        input_row = QHBoxLayout(self._input_widget)
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(6)

        self._ask_input = QLineEdit(self._input_widget)
        self._ask_input.setObjectName("askInput")
        self._ask_input.setPlaceholderText("Ask AI...")
        self._ask_input.returnPressed.connect(self._submit_ask)
        self._ask_input.textChanged.connect(lambda _: self._auto_hide_timer.stop())
        input_row.addWidget(self._ask_input, 1)

        self._send_btn = QPushButton("➤", self._input_widget)
        self._send_btn.setObjectName("sendBtn")
        self._send_btn.setToolTip("Send question")
        self._send_btn.clicked.connect(self._submit_ask)
        input_row.addWidget(self._send_btn)

        card_layout.addWidget(self._input_widget)
        outer_layout.addWidget(self._card)
        self._card.setMouseTracking(True)
        self._card.installEventFilter(self)  # lets the card's inner border resize the window too

    def set_auto_hide_seconds(self, seconds: int) -> None:
        self._auto_hide_seconds = max(0, int(seconds))

    def set_show_explanation(self, enabled: bool) -> None:
        self._show_explanation = bool(enabled)

    def set_position(self, x: int, y: int) -> None:
        self._last_pos = QPoint(int(x), int(y))

    @property
    def is_stealth_hidden(self) -> bool:
        return self._stealth_hidden

    @property
    def is_dimmed(self) -> bool:
        return self._dimmed

    def _apply_window_backing(self) -> None:
        if _USE_TRANSLUCENT_WINDOW:
            return
        t = _THEMES[self._is_light_theme]
        self.setStyleSheet(f"AnswerOverlay {{ background-color: {t['mini_bg']}; }}")

    def _update_window_mask(self) -> None:
        if _USE_TRANSLUCENT_WINDOW or self.width() <= 0 or self.height() <= 0:
            return
        radius = 8.0 if self._minimal_mcq_mode else 14.0
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), radius, radius)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def _apply_effective_opacity(self) -> None:
        opacity = (
            DIM_OPACITY
            if (self._dimmed or self._minimal_mcq_mode)
            else (self._brightness_percent / 100.0)
        )
        self.setWindowOpacity(opacity)

    def set_adaptive_theme(self, is_light: bool) -> None:
        self._is_light_theme = bool(is_light)
        t = _THEMES[self._is_light_theme]
        self._apply_window_backing()
        self._subtitle_label.setStyleSheet(f"font-size: 11px; color: {t['subtitle']};")
        self._loading_label.setStyleSheet(f"font-size: 13px; color: {t['muted']};")
        self._explanation_label.setStyleSheet(f"font-size: 13px; color: {t['muted']}; line-height: 1.35;")
        self._code_view.setStyleSheet(
            f"QPlainTextEdit {{ background-color: rgba(18, 22, 28, 245); color: #E2E8F0;"
            " border: 1px solid rgba(74, 222, 128, 70); border-radius: 8px; padding: 6px; }"
        )
        if self._minimal_mcq_mode:
            self._card.setStyleSheet(
                f"QFrame#overlayCard {{ background-color: {t['mini_bg']}; border: none; border-radius: 8px; }}"
                f"QScrollArea {{ background-color: {t['mini_bg']}; border: none; }}"
                f"QLabel {{ background: transparent; color: {t['mini_text']}; font-family: \"Segoe UI\", sans-serif; }}"
            )
        else:
            self._card.setStyleSheet(_build_card_stylesheet(self._is_light_theme))

    def _set_minimal_mcq_mode(self, enabled: bool) -> None:
        if enabled and not self._minimal_mcq_mode:
            self._remember_current_size()
        self._minimal_mcq_mode = bool(enabled)
        show_full = not self._minimal_mcq_mode
        for widget in (
            self._header_widget,
            self._selector_widget,
            self._div1,
            self._div2,
            self._tool_widget,
            self._input_widget,
        ):
            widget.setVisible(show_full)

        t = _THEMES[self._is_light_theme]
        if self._minimal_mcq_mode:
            self._key_banner.hide()
            self._shadow.setEnabled(False)
            self._card.setStyleSheet(
                f"QFrame#overlayCard {{ background-color: {t['mini_bg']}; border: none; border-radius: 8px; }}"
                f"QScrollArea {{ background-color: {t['mini_bg']}; border: none; }}"
                f"QLabel {{ background: transparent; color: {t['mini_text']}; font-family: \"Segoe UI\", sans-serif; }}"
            )
            self.setMinimumSize(140, 56)
            self.resize(300, 96)
        else:
            self._shadow.setEnabled(_USE_TRANSLUCENT_WINDOW)
            self._card.setStyleSheet(_build_card_stylesheet(self._is_light_theme))
            cfg = get_provider_config(self._provider)
            self._key_banner.setVisible(cfg.requires_key and not self._has_api_key)
            self.setMinimumSize(*MIN_SIZE)
            target = self._code_size if self._code_mode else self._normal_size
            width, height = self._fit_to_screen(*target)
            if (self.width(), self.height()) != (width, height):
                self.resize(width, height)
        self._apply_window_backing()
        self._update_window_mask()
        self._apply_effective_opacity()

    def set_brightness(self, percent: int) -> None:
        """Apply overlay window brightness/opacity, clamped to at least 10%."""
        self._brightness_percent = max(10, min(100, int(percent)))
        self._dimmed = False
        self._apply_effective_opacity()

    def toggle_dim(self) -> None:
        """Alt+B: toggle between 10% brightness (dim) and configured brightness."""
        self._dimmed = not self._dimmed
        self._apply_effective_opacity()

    def toggle_hidden(self) -> None:
        """Alt+H: hide the overlay or reveal it again with its current content."""
        if self._stealth_hidden or self.isVisible():
            self._stealth_hidden = not self._stealth_hidden
        else:
            self._stealth_hidden = False

        if self._stealth_hidden:
            self.hide_immediately()
        else:
            self._present(activate=False)

    def set_exit_hotkey(self, combo: str) -> None:
        """Keep the overlay close shortcut synced with settings."""
        clean = (combo or "alt+7").strip() or "alt+7"
        self._exit_shortcut.setKey(QKeySequence(clean))

    def allow_close(self) -> None:
        """Allow the overlay root window to close during explicit app shutdown."""
        self._allow_close = True

    def set_provider_model(self, provider: str, model: str, has_api_key: bool) -> None:
        """Sync the header selectors and API-key status banner."""
        self._provider = provider
        self._model = model
        self._has_api_key = has_api_key
        cfg = get_provider_config(provider)

        self._provider_combo.blockSignals(True)
        idx = self._provider_combo.findData(cfg.id)
        self._provider_combo.setCurrentIndex(max(0, idx))
        self._provider_combo.blockSignals(False)

        self._model_combo.blockSignals(True)
        self._model_combo.clear()
        self._model_combo.addItems(list(cfg.models))
        midx = self._model_combo.findText(model)
        self._model_combo.setCurrentIndex(max(0, midx))
        self._model_combo.blockSignals(False)

        short_name = cfg.label.split(" (")[0]
        self._subtitle_label.setText(
            f"{short_name} • Alt+1 MCQ • Alt+2 Code • Alt+4 Theory • Alt+E Fix"
        )

        if not self._minimal_mcq_mode and cfg.requires_key and not has_api_key:
            self._key_status_label.setText(f"{short_name} API key not set.")
            self._link_key_btn.setText(f"Add {short_name} API Key")
            self._key_banner.show()
        else:
            self._key_banner.hide()

    def show_panel(self) -> None:
        """Open the floating overlay interactively without auto-hiding."""
        self._stealth_hidden = False
        self._set_minimal_mcq_mode(False)
        self._auto_hide_timer.stop()
        self._present(activate=True)
        self._ask_input.setFocus()

    def show_loading(self, message: str = "Analyzing screenshot...") -> None:
        """Show the floating overlay with an active loading spinner."""
        self._set_minimal_mcq_mode(False)
        self._auto_hide_timer.stop()
        self._copy_feedback_timer.stop()
        self._reset_copy_button()
        self._copy_text = ""
        self._copy_button.setEnabled(False)
        self._settings_button.hide()

        t = _THEMES[self._is_light_theme]
        self._title_label.setText("Answer")
        self._title_label.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['accent']};")
        self._loading_label.setText(message)
        self._loading_container.show()
        self._spinner.start()

        self._answer_label.hide()
        self._code_view.hide()
        self._explanation_label.hide()

        self._present(activate=False)

    def show_answer(self, answer: str, explanation: str = "") -> None:
        """Display the MCQ answer and optional short explanation."""
        self._set_code_mode(False)
        self._set_minimal_mcq_mode(False)  # Keep full overlay with all features visible
        self._spinner.stop()
        self._loading_container.hide()
        self._copy_feedback_timer.stop()
        self._reset_copy_button()

        t = _THEMES[self._is_light_theme]
        font_size = 15 if "\n" in answer else 18
        mini_text = _THEMES[self._is_light_theme]["mini_text"]
        self._answer_label.setStyleSheet(
            f"font-size: {font_size}px; font-weight: 700; color: {t['text']}; background: transparent;"
        )
        self._answer_label.setText(answer)
        self._answer_label.show()

        self._explanation_label.clear()
        self._explanation_label.hide()
        self._settings_button.hide()

        self._copy_text = answer
        self._copy_button.setEnabled(bool(answer.strip()))

        if "\n" in answer:
            lines = answer.count("\n") + 1
            height = min(360, max(96, 44 + lines * 28))
            self.resize(340, height)

        self._present(activate=False)
        self._restart_auto_hide()

    def show_theory(self, answer: str, title: str = "Theory Answer") -> None:
        self._set_minimal_mcq_mode(False)
        self._set_code_mode(False)
        self._auto_hide_timer.stop()
        self._spinner.stop()
        self._loading_container.hide()
        self._copy_feedback_timer.stop()
        self._reset_copy_button()
        self._settings_button.hide()

        t = _THEMES[self._is_light_theme]
        self._title_label.setText(title)
        self._title_label.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['accent']};")

        self._answer_label.setStyleSheet(f"font-size: 13.5px; color: {t['text']}; line-height: 1.4;")
        self._answer_label.setText(answer)
        self._answer_label.show()
        self._explanation_label.clear()
        self._explanation_label.hide()

        self._copy_text = answer
        self._copy_button.setEnabled(bool(answer.strip()))
        self._copy_button.show()

        self._present(activate=False)
        QTimer.singleShot(0, lambda: self._scroll.verticalScrollBar().setValue(0))

    def show_chat_reply(self, prompt: str, reply: str) -> None:
        """Display an Ask AI question and Gemini response in the scrollable card."""
        self._set_minimal_mcq_mode(False)
        self._set_code_mode(False)
        self._auto_hide_timer.stop()
        self._spinner.stop()
        self._loading_container.hide()
        self._copy_feedback_timer.stop()
        self._reset_copy_button()
        self._settings_button.hide()

        t = _THEMES[self._is_light_theme]
        self._chat_history.append((prompt, reply))
        self._title_label.setText("AI Answer Overlay")
        self._title_label.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['title']};")

        formatted_blocks = []
        for q, a in self._chat_history[-6:]:
            formatted_blocks.append(f"You: {q}\n\n{a}")
        self._answer_label.setStyleSheet(f"font-size: 13.5px; color: {t['text']};")
        self._answer_label.setText("\n\n────────────────────\n\n".join(formatted_blocks))
        self._answer_label.show()
        self._explanation_label.clear()
        self._explanation_label.hide()

        self._copy_text = reply
        self._copy_button.setEnabled(bool(reply.strip()))
        self._copy_button.show()

        self._present(activate=True)
        QTimer.singleShot(
            0,
            lambda: self._scroll.verticalScrollBar().setValue(
                self._scroll.verticalScrollBar().maximum()
            ),
        )

    def show_error(self, message: str, show_settings_button: bool = False) -> None:
        """Display an error message inside the floating overlay card."""
        self._set_minimal_mcq_mode(False)
        self._set_code_mode(False)
        self._spinner.stop()
        self._loading_container.hide()
        self._copy_feedback_timer.stop()
        self._reset_copy_button()

        t = _THEMES[self._is_light_theme]
        self._title_label.setText("Error")
        self._title_label.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['error_title']};")

        self._answer_label.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {t['error_text']};")
        self._answer_label.setText(message)
        self._answer_label.show()

        self._explanation_label.clear()
        self._explanation_label.hide()

        self._copy_text = ""
        self._copy_button.setEnabled(False)
        if show_settings_button:
            self._settings_button.show()
        else:
            self._settings_button.hide()
        self._copy_button.show()

        self._present(activate=False)
        self._restart_auto_hide()

    def _set_code_mode(self, enabled: bool) -> None:
        """Switch between the compact card and the wider code-viewer layout."""
        self._code_view.setVisible(enabled)
        self._remember_current_size()
        self._code_mode = enabled
        self.setMaximumSize(*self._max_size())
        width, height = self._fit_to_screen(*(self._code_size if enabled else self._normal_size))
        if (self.width(), self.height()) != (width, height):
            self.resize(width, height)

    def show_status(
        self,
        message: str,
        title: str = "Status",
        persist: bool = False,
        present: bool = True,
    ) -> None:
        """Show a short informational message (e.g. 'Page 2 saved').

        With persist=True the message stays until the user closes it (x button or Esc).
        """
        self._set_minimal_mcq_mode(False)
        self._set_code_mode(False)
        self._spinner.stop()
        self._loading_container.hide()
        self._copy_feedback_timer.stop()
        self._reset_copy_button()

        t = _THEMES[self._is_light_theme]
        self._title_label.setText(title)
        self._title_label.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['accent']};")
        self._answer_label.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {t['text']};")
        self._answer_label.setText(message)
        self._answer_label.show()
        self._explanation_label.clear()
        self._explanation_label.hide()

        self._copy_text = ""
        self._copy_button.setEnabled(False)
        self._settings_button.hide()

        if present:
            self._present(activate=False)
        else:
            self.hide_immediately()
        if persist:
            self._auto_hide_timer.stop()
        elif present:
            self._restart_auto_hide()

    def show_code(
        self,
        language: str,
        code: str,
        explanation: str = "",
        title: str = "Code Solution",
        copy_text: str | None = None,
        header: str | None = None,
    ) -> None:
        """Display code (a full solution or error fixes) in a monospace viewer (no auto-hide)."""
        self._auto_hide_timer.stop()
        self._spinner.stop()
        self._loading_container.hide()
        self._copy_feedback_timer.stop()
        self._reset_copy_button()
        self._set_minimal_mcq_mode(False)
        self._set_code_mode(True)

        t = _THEMES[self._is_light_theme]
        self._title_label.setText(title)
        self._title_label.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['accent']};")

        self._answer_label.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {t['accent']};")
        if header is not None:
            self._answer_label.setText(header)
        else:
            self._answer_label.setText(f"Language: {language}" if language else "Full solution")
        self._answer_label.show()

        self._code_view.setPlainText(code)
        self._code_view.moveCursor(self._code_view.textCursor().MoveOperation.Start)

        clean_explanation = explanation.strip()
        if self._show_explanation and clean_explanation:
            self._explanation_label.setText(clean_explanation)
            self._explanation_label.show()
        else:
            self._explanation_label.clear()
            self._explanation_label.hide()

        self._copy_text = copy_text if copy_text is not None else code
        self._copy_button.setEnabled(bool(self._copy_text.strip()))
        self._settings_button.hide()
        self._copy_button.show()

        self._present(activate=False)

    def hide_immediately(self) -> None:
        """Hide the overlay immediately and stop timers/animations."""
        self._auto_hide_timer.stop()
        self._spinner.stop()
        if self.isVisible():
            self.hide()
            self.closed.emit()

    def _present(self, activate: bool = False) -> None:
        if self._stealth_hidden:
            return
        self._apply_effective_opacity()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not activate)
        self._position_on_screen()
        self.show()
        self.raise_()
        if activate:
            self.activateWindow()

    def _target_screen(self):
        """Screen that holds the saved position (so the overlay can live on any monitor)."""
        if self._last_pos is not None:
            screen = QGuiApplication.screenAt(self._last_pos)
            if screen is not None:
                return screen
        return QGuiApplication.primaryScreen()

    def _fit_to_screen(self, width: int, height: int) -> tuple[int, int]:
        """Shrink the card on small / high-scaling displays so it never exceeds the screen."""
        screen = self._target_screen()
        if screen is None:
            return width, height
        avail = screen.availableGeometry()
        return min(width, max(300, avail.width() - 20)), min(height, max(300, avail.height() - 20))

    def _position_on_screen(self) -> None:
        screen = self._target_screen()
        if screen is None:
            return
        avail = screen.availableGeometry()

        if self._last_pos is None:
            x = avail.right() - self.width() - 24
            y = avail.top() + 24
            self._last_pos = QPoint(x, y)

        clamped_x = max(avail.left(), min(self._last_pos.x(), avail.right() - self.width()))
        clamped_y = max(avail.top(), min(self._last_pos.y(), avail.bottom() - self.height()))
        self._last_pos = QPoint(clamped_x, clamped_y)
        self.move(self._last_pos)

    def _restart_auto_hide(self) -> None:
        self._auto_hide_timer.stop()
        if self._auto_hide_seconds > 0:
            self._auto_hide_timer.start(self._auto_hide_seconds * 1000)

    def _copy_answer(self) -> None:
        if not self._copy_text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._copy_text)
        self._copy_button.setText("Copied!")
        self._copy_feedback_timer.start(1200)
        if self._auto_hide_timer.isActive():
            self._restart_auto_hide()

    def _reset_copy_button(self) -> None:
        self._copy_button.setText("Copy")

    def _clear_content(self) -> None:
        self._set_minimal_mcq_mode(False)
        self._set_code_mode(False)
        self.clear_pages_requested.emit()
        self._auto_hide_timer.stop()
        self._chat_history.clear()
        self._copy_text = ""
        self._copy_button.setEnabled(False)
        self._settings_button.hide()
        t = _THEMES[self._is_light_theme]
        self._title_label.setText("AI Answer Overlay")
        self._title_label.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {t['title']};")
        self._answer_label.setStyleSheet(f"font-size: 13px; color: {t['subtitle']};")
        self._answer_label.setText(_HELP_HINT_TEXT)
        self._answer_label.show()
        self._explanation_label.clear()
        self._explanation_label.hide()

    def _submit_ask(self) -> None:
        prompt = self._ask_input.text().strip()
        if not prompt:
            return
        self._ask_input.clear()
        self.ask_submitted.emit(prompt)

    def _on_selector_changed(self) -> None:
        provider_id = str(self._provider_combo.currentData() or DEFAULT_PROVIDER)
        cfg = get_provider_config(provider_id)
        self._model_combo.blockSignals(True)
        self._model_combo.clear()
        self._model_combo.addItems(list(cfg.models))
        self._model_combo.blockSignals(False)
        model_name = self._model_combo.currentText() or cfg.models[0]
        self.provider_model_changed.emit(provider_id, model_name)

    def _on_model_changed(self) -> None:
        provider_id = str(self._provider_combo.currentData() or DEFAULT_PROVIDER)
        model_name = self._model_combo.currentText()
        if model_name:
            self.provider_model_changed.emit(provider_id, model_name)

    def _open_settings(self) -> None:
        self._auto_hide_timer.stop()
        self.settings_requested.emit()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        try:
            self._update_window_mask()
            exclude_from_capture(self, True)
        except Exception:
            pass

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        try:
            self._update_window_mask()
        except Exception:
            pass

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._allow_close:
            super().closeEvent(event)
            return
        event.ignore()
        self.hide_immediately()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide_immediately()
            event.accept()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ resizing
    def _max_size(self) -> tuple[int, int]:
        screen = self._target_screen()
        if screen is None:
            return (4000, 4000)
        avail = screen.availableGeometry()
        return (max(MIN_SIZE[0], avail.width()), max(MIN_SIZE[1], avail.height()))

    def _remember_current_size(self) -> None:
        """Store the current size as the user's preferred size for the current mode."""
        if self._minimal_mcq_mode:
            return
        size = (self.width(), self.height())
        if self._code_mode:
            self._code_size = size
        else:
            self._normal_size = size

    def _edges_at(self, pos: QPoint) -> tuple[bool, bool, bool, bool] | None:
        """Which window edges (left, top, right, bottom) a point near the border touches."""
        x, y, w, h = pos.x(), pos.y(), self.width(), self.height()
        left, right = x < RESIZE_ZONE, x >= w - RESIZE_ZONE
        top, bottom = y < RESIZE_ZONE, y >= h - RESIZE_ZONE
        # Near a corner: grab both edges so diagonal resizing is easy to hit.
        if (x < CORNER_ZONE or x >= w - CORNER_ZONE) and (y < CORNER_ZONE or y >= h - CORNER_ZONE):
            left, right = x < CORNER_ZONE, x >= w - CORNER_ZONE
            top, bottom = y < CORNER_ZONE, y >= h - CORNER_ZONE
        if not (left or right or top or bottom):
            return None
        return (left, top, right, bottom)

    @staticmethod
    def _cursor_for(edges: tuple[bool, bool, bool, bool] | None) -> Qt.CursorShape:
        if edges is None:
            return Qt.CursorShape.ArrowCursor
        left, top, right, bottom = edges
        if (left and top) or (right and bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        return Qt.CursorShape.SizeVerCursor

    def _set_resize_cursor(self, edges: tuple[bool, bool, bool, bool] | None) -> None:
        shape = self._cursor_for(edges)
        for widget in (self, self._card):
            if edges is None:
                widget.unsetCursor()
            else:
                widget.setCursor(shape)

    def _begin_resize(self, edges: tuple[bool, bool, bool, bool], global_pos: QPoint) -> None:
        self._resize_edges = edges
        self._resize_start_geo = self.geometry()
        self._resize_start_mouse = global_pos
        self._auto_hide_timer.stop()

    def _do_resize(self, global_pos: QPoint) -> None:
        if self._resize_edges is None or self._resize_start_geo is None:
            return
        left, top, right, bottom = self._resize_edges
        geo = self._resize_start_geo
        dx = global_pos.x() - self._resize_start_mouse.x()
        dy = global_pos.y() - self._resize_start_mouse.y()
        max_w, max_h = self.maximumWidth(), self.maximumHeight()

        new_left, new_top, new_right, new_bottom = geo.left(), geo.top(), geo.right(), geo.bottom()
        if right:
            new_right = geo.right() + dx
        if bottom:
            new_bottom = geo.bottom() + dy
        if left:
            new_left = geo.left() + dx
        if top:
            new_top = geo.top() + dy

        width = max(MIN_SIZE[0], min(max_w, new_right - new_left + 1))
        height = max(MIN_SIZE[1], min(max_h, new_bottom - new_top + 1))
        x = geo.right() - width + 1 if left else geo.left()
        y = geo.bottom() - height + 1 if top else geo.top()
        self.setGeometry(x, y, width, height)

    def _end_resize(self) -> None:
        if self._resize_edges is None:
            return
        self._resize_edges = None
        self._resize_start_geo = None
        self._resize_start_mouse = None
        self._remember_current_size()
        self._last_pos = self.pos()
        self.position_changed.emit(self._last_pos.x(), self._last_pos.y())

    def eventFilter(self, obj, event):  # noqa: N802
        """Let the card's inner border (its padding) start and drive a resize."""
        if obj is self._card:
            kind = event.type()
            if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
                pos = self._card.mapTo(self, event.position().toPoint())
                if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                    edges = self._edges_at(pos)
                    if edges is not None:
                        self._begin_resize(edges, event.globalPosition().toPoint())
                        return True
                elif kind == QEvent.Type.MouseMove:
                    if self._resize_edges is not None:
                        self._do_resize(event.globalPosition().toPoint())
                        return True
                    if not (event.buttons() & Qt.MouseButton.LeftButton):
                        self._set_resize_cursor(self._edges_at(pos))
                elif kind == QEvent.Type.MouseButtonRelease and self._resize_edges is not None:
                    self._end_resize()
                    return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self._edges_at(event.position().toPoint())
            if edges is not None:
                self._begin_resize(edges, event.globalPosition().toPoint())
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._auto_hide_timer.stop()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._resize_edges is not None:
            self._do_resize(event.globalPosition().toPoint())
            event.accept()
            return
        if self._drag_offset is None and not (event.buttons() & Qt.MouseButton.LeftButton):
            self._set_resize_cursor(self._edges_at(event.position().toPoint()))
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            self._last_pos = target
            self.move(target)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._resize_edges is not None:
            self._end_resize()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            self._last_pos = self.pos()
            self.position_changed.emit(self._last_pos.x(), self._last_pos.y())
            event.accept()
            return
        super().mouseReleaseEvent(event)
