"""Diagnostic: shows which windows your screen recorder can see.

Run:  python capture_test.py      (then start your screen recorder and record the screen)

Three windows appear:
  1. CONTROL      - normal window (your recorder SHOULD see this)
  2. OPAQUE       - excluded from capture
  3. TRANSLUCENT  - excluded from capture, built like the overlay (frameless, translucent)
"""
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from capture_protect import exclude_from_capture, get_affinity, _root_hwnd


def make(title, text, x, y, color, translucent=False, protect=True):
    w = QWidget()
    w.setWindowTitle(title)
    flags = Qt.WindowType.WindowStaysOnTopHint
    if translucent:
        flags |= Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    w.setWindowFlags(flags)
    w.setStyleSheet(f"QWidget#c {{ background: {color}; border-radius: 12px; }} QLabel {{ color: white; font-size: 18px; }}")
    inner = QWidget(w); inner.setObjectName("c")
    lay = QVBoxLayout(w); lay.addWidget(inner)
    l2 = QVBoxLayout(inner); l2.addWidget(QLabel(text))
    w.resize(420, 160); w.move(x, y)
    w.show()
    ok = exclude_from_capture(w) if protect else None
    hw = _root_hwnd(w)
    print(f"{title:12} protect_ok={ok}  affinity={get_affinity(hw)!r}  (0x11=hidden, 0=visible)")
    return w


app = QApplication(sys.argv)
a = make("CONTROL", "1. CONTROL\nShould be VISIBLE in recording", 80, 80, "#aa2222", protect=False)
b = make("OPAQUE", "2. OPAQUE\nShould be HIDDEN in recording", 80, 280, "#226622")
c = make("TRANSLUCENT", "3. TRANSLUCENT (overlay style)\nShould be HIDDEN in recording", 80, 480, "#222288", translucent=True)
print("\nRecord your screen now for ~5 seconds, then close these windows with Ctrl+C or Alt+F4.")
sys.exit(app.exec())
