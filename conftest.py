"""Test setup: headless Qt, and a stub for Windows-only modules so the suite runs on Linux.

NOTE: passing on Linux does NOT prove Windows behaviour (hooks, GDI capture, DPI, UIA).
"""
import os
import sys
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if "winreg" not in sys.modules:
    sys.modules["winreg"] = types.ModuleType("winreg")  # settings.py imports it at module level

import pytest


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


@pytest.fixture(autouse=True)
def _linux_keyboard_stub(monkeypatch):
    """`keyboard` shells out to `dumpkeys` on Linux; replace only the OS-dependent parts."""
    import keyboard
    monkeypatch.setattr(keyboard, "parse_hotkey", lambda h: tuple(h.split("+")))
    monkeypatch.setattr(keyboard, "is_pressed", lambda k: False)
