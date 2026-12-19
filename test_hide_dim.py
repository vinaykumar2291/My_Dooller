"""Tests for the Alt+H (hide/show) and Alt+B (dim 10% / 100%) overlay features."""

from __future__ import annotations

import os
import sys
import types
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform != "win32":
    sys.modules.setdefault("winreg", types.ModuleType("winreg"))  # settings.py imports winreg

from PyQt6.QtWidgets import QApplication

import overlay as overlay_mod
from overlay import AnswerOverlay

_APP = QApplication.instance() or QApplication([])


class HideToggleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.o = AnswerOverlay()
        self.addCleanup(self.o.close)

    def test_alt_h_hides_then_shows(self) -> None:
        self.o.show_panel()
        self.assertTrue(self.o.isVisible())
        self.o.toggle_hidden()
        self.assertFalse(self.o.isVisible())
        self.assertTrue(self.o.is_stealth_hidden)
        self.o.toggle_hidden()
        self.assertTrue(self.o.isVisible())
        self.assertFalse(self.o.is_stealth_hidden)

    def test_new_answer_does_not_pop_up_while_hidden(self) -> None:
        self.o.show_panel()
        self.o.toggle_hidden()
        self.o.show_loading("Analyzing...")
        self.o.show_answer("B) Mitochondria", "ATP is made there.")
        self.assertFalse(self.o.isVisible())
        self.o.toggle_hidden()  # reveal -> shows the stored answer
        self.assertTrue(self.o.isVisible())
        self.assertEqual(self.o._copy_text, "B) Mitochondria")

    def test_alt_h_shows_overlay_after_auto_hide(self) -> None:
        self.o.show_answer("A", "")
        self.o.hide_immediately()  # what auto-hide / Esc does
        self.assertFalse(self.o.isVisible())
        self.o.toggle_hidden()
        self.assertTrue(self.o.isVisible())

    def test_show_panel_clears_hidden_state(self) -> None:
        self.o.show_panel()
        self.o.toggle_hidden()
        self.o.show_panel()  # e.g. tray click
        self.assertTrue(self.o.isVisible())
        self.assertFalse(self.o.is_stealth_hidden)


class DimToggleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.o = AnswerOverlay()
        self.addCleanup(self.o.close)

    def test_alt_b_toggles_90_and_100_percent(self) -> None:
        self.o.show_panel()
        self.assertAlmostEqual(self.o.windowOpacity(), 1.0, places=2)
        self.o.toggle_dim()
        self.assertTrue(self.o.is_dimmed)
        self.assertAlmostEqual(self.o.windowOpacity(), 0.1, places=2)
        self.assertEqual(overlay_mod.DIM_OPACITY, 0.1)
        self.o.toggle_dim()
        self.assertFalse(self.o.is_dimmed)
        self.assertAlmostEqual(self.o.windowOpacity(), 1.0, places=2)

    def test_dim_persists_across_hide_and_show(self) -> None:
        self.o.show_panel()
        self.o.toggle_dim()
        self.o.toggle_hidden()
        self.o.toggle_hidden()
        self.assertAlmostEqual(self.o.windowOpacity(), 0.1, places=2)


class SettingsHotkeyTests(unittest.TestCase):
    def test_new_hotkeys_registered_and_unique(self) -> None:
        import settings
        self.assertEqual(settings.DEFAULT_HOTKEYS["hide"], "alt+h")
        self.assertEqual(settings.DEFAULT_HOTKEYS["dim"], "alt+b")
        self.assertEqual(set(settings.DEFAULT_HOTKEYS), set(settings.HOTKEY_ACTION_LABELS))
        self.assertEqual(len(set(settings.DEFAULT_HOTKEYS.values())), len(settings.DEFAULT_HOTKEYS))

    def test_old_settings_file_gets_new_hotkeys(self) -> None:
        import settings
        old = {"hotkeys": {"mcq": "alt+1", "code": "alt+2"}}  # saved before Alt+H/Alt+B existed
        loaded = settings.AppSettings.from_dict(old)
        self.assertEqual(loaded.hotkeys["hide"], "alt+h")
        self.assertEqual(loaded.hotkeys["dim"], "alt+b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
