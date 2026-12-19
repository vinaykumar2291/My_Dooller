"""Tests confirming capture exclusion is wired and active on app windows."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class CaptureProtectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_capture_protect_imported_in_app(self) -> None:
        main_src = (ROOT / "main.py").read_text(encoding="utf-8")
        overlay_src = (ROOT / "overlay.py").read_text(encoding="utf-8")
        self.assertIn("CaptureProtectFilter", main_src)
        self.assertIn("exclude_from_capture", overlay_src)

    def test_overlay_calls_exclude_from_capture_on_show(self) -> None:
        import overlay as overlay_mod
        from PyQt6.QtCore import Qt
        from overlay import AnswerOverlay

        calls = []
        with patch.object(overlay_mod, "exclude_from_capture", side_effect=lambda w, en=True: calls.append((w, en)) or True):
            overlay = AnswerOverlay()
            overlay.show_panel()
            self.addCleanup(overlay.close)

            flags = overlay.windowFlags()
            self.assertTrue(flags & Qt.WindowType.WindowStaysOnTopHint)
            self.assertFalse(flags & Qt.WindowType.WindowTransparentForInput)
            self.assertTrue(overlay.isVisible())
            self.assertTrue(any(w is overlay and en is True for w, en in calls))


if __name__ == "__main__":
    unittest.main(verbosity=2)
