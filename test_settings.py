"""Tests for settings persistence, key-prefix validation, and the Settings dialog."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import conftest_helpers  # noqa: F401
from PyQt6.QtWidgets import QApplication

import settings as settings_mod
from settings import (
    AppSettings,
    DEFAULT_HOTKEYS,
    SettingsManager,
    clean_api_key,
    detect_provider_from_key,
    validate_api_key_format,
)

_APP = QApplication.instance() or QApplication([])


class KeyValidationTests(unittest.TestCase):
    def test_clean_api_key_strips_quotes_and_space(self) -> None:
        self.assertEqual(clean_api_key('  "abc123"  '), "abc123")
        self.assertEqual(clean_api_key("'abc123'"), "abc123")

    def test_detect_provider_handles_both_gemini_prefixes(self) -> None:
        self.assertEqual(detect_provider_from_key("AIzaSyExampleKeyLooksLikeThis123"), "gemini")
        self.assertEqual(detect_provider_from_key("AQ.Ab8RN6ExampleLooksLikeThis"), "gemini")
        self.assertEqual(detect_provider_from_key("sk-or-abcdefghijklmnopqrst"), "openrouter")
        self.assertEqual(detect_provider_from_key("gsk_abcdefghijklmnopqrstuv"), "groq")
        self.assertEqual(detect_provider_from_key("sk-abcdefghijklmnopqrstuv"), "openai")
        self.assertIsNone(detect_provider_from_key("totally-unknown-format"))

    def test_validate_api_key_format_accepts_both_gemini_prefixes(self) -> None:
        self.assertIsNone(validate_api_key_format("gemini", "AIzaSy" + "x" * 20))
        self.assertIsNone(validate_api_key_format("gemini", "AQ." + "x" * 20))
        self.assertIsNotNone(validate_api_key_format("gemini", "sk-wrongprefix12345"))
        self.assertIsNotNone(validate_api_key_format("gemini", ""))
        self.assertIsNone(validate_api_key_format("ollama", ""))  # no key required


class AppSettingsTests(unittest.TestCase):
    def test_defaults_round_trip(self) -> None:
        loaded = AppSettings.from_dict({})
        self.assertEqual(loaded.hotkeys, DEFAULT_HOTKEYS)
        self.assertEqual(loaded.preferred_language, "Auto")
        self.assertTrue(loaded.enable_cache)
        self.assertTrue(loaded.enable_history)
        self.assertEqual(loaded.practice_difficulty, "Medium")

    def test_invalid_custom_hotkey_falls_back_to_default(self) -> None:
        loaded = AppSettings.from_dict({"hotkeys": {"mcq": "not a hotkey!!"}})
        self.assertEqual(loaded.hotkeys["mcq"], DEFAULT_HOTKEYS["mcq"])

    def test_duplicate_custom_hotkeys_reset_to_defaults(self) -> None:
        loaded = AppSettings.from_dict({"hotkeys": {"mcq": "alt+9", "code": "alt+9"}})
        self.assertEqual(loaded.hotkeys, DEFAULT_HOTKEYS)

    def test_valid_custom_hotkeys_are_kept(self) -> None:
        custom = dict(DEFAULT_HOTKEYS)
        custom["mcq"] = "ctrl+shift+m"
        loaded = AppSettings.from_dict({"hotkeys": custom})
        self.assertEqual(loaded.hotkeys["mcq"], "ctrl+shift+m")
        self.assertEqual(loaded.hotkeys["code"], DEFAULT_HOTKEYS["code"])

    def test_practice_seconds_clamped_and_difficulty_validated(self) -> None:
        loaded = AppSettings.from_dict({"practice_seconds_per_question": 99999, "practice_difficulty": "extreme"})
        self.assertEqual(loaded.practice_seconds_per_question, 600)
        self.assertEqual(loaded.practice_difficulty, "Medium")

    def test_model_outside_provider_list_falls_back(self) -> None:
        loaded = AppSettings.from_dict({"provider": "gemini", "model": "no-such-model"})
        cfg = settings_mod.get_provider_config("gemini")
        self.assertEqual(loaded.model, cfg.models[0])


class SettingsManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.manager = SettingsManager(Path(self.tmp.name) / "settings.json")

    def test_save_and_load_round_trip(self) -> None:
        original = AppSettings(provider="gemini", model="gemini-3.8-flash", explain_mode=True)
        original.hotkeys["paste"] = "ctrl+alt+v"
        self.manager.save(original)
        reloaded = self.manager.load()
        self.assertEqual(reloaded.model, "gemini-3.8-flash")
        self.assertTrue(reloaded.explain_mode)
        self.assertEqual(reloaded.hotkeys["paste"], "ctrl+alt+v")

    def test_load_with_missing_file_uses_defaults(self) -> None:
        loaded = self.manager.load()
        self.assertEqual(loaded.provider, settings_mod.DEFAULT_PROVIDER)

    def test_load_with_corrupt_json_falls_back(self) -> None:
        self.manager.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.manager.config_path.write_text("{not valid json", encoding="utf-8")
        loaded = self.manager.load()
        self.assertEqual(loaded.hotkeys, DEFAULT_HOTKEYS)


class SettingsDialogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.manager = SettingsManager(Path(self.tmp.name) / "settings.json")

    def test_dialog_builds_and_populates_all_new_fields(self) -> None:
        current = AppSettings(provider="gemini", model="gemini-3.8-flash", explain_mode=True,
                              preferred_language="Java", practice_seconds_per_question=45,
                              practice_difficulty="Hard")
        dlg = settings_mod.SettingsDialog(self.manager, current)
        self.assertEqual(dlg._model_combo.currentText(), "gemini-3.8-flash")
        self.assertTrue(dlg._explain_mode_cb.isChecked())
        self.assertEqual(dlg._language_combo.currentText(), "Java")
        self.assertEqual(dlg._practice_seconds_spin.value(), 45)
        self.assertEqual(dlg._practice_difficulty_combo.currentText(), "Hard")
        self.assertEqual(set(dlg._hotkey_inputs), set(DEFAULT_HOTKEYS))
        dlg.close()

    def test_save_rejects_duplicate_hotkeys(self) -> None:
        dlg = settings_mod.SettingsDialog(self.manager, AppSettings(provider="ollama"))
        dlg._hotkey_inputs["mcq"].setText("alt+9")
        dlg._hotkey_inputs["code"].setText("alt+9")
        saved = []
        dlg.settings_saved.connect(saved.append)
        with patch.object(settings_mod.QMessageBox, "warning") as warn:
            dlg._on_save()
            warn.assert_called_once()
        self.assertEqual(saved, [])
        dlg.close()

    def test_save_persists_new_fields_for_ollama(self) -> None:
        dlg = settings_mod.SettingsDialog(self.manager, AppSettings(provider="ollama"))
        dlg._explain_mode_cb.setChecked(True)
        dlg._enable_cache_cb.setChecked(False)
        dlg._language_combo.setCurrentIndex(dlg._language_combo.findText("Python"))
        dlg._hotkey_inputs["paste"].setText("ctrl+alt+v")
        saved = []
        dlg.settings_saved.connect(saved.append)
        dlg._on_save()
        self.assertEqual(len(saved), 1)
        result = saved[0]
        self.assertTrue(result.explain_mode)
        self.assertFalse(result.enable_cache)
        self.assertEqual(result.preferred_language, "Python")
        self.assertEqual(result.hotkeys["paste"], "ctrl+alt+v")
        dlg.close()

    def test_save_rejects_empty_model(self) -> None:
        dlg = settings_mod.SettingsDialog(self.manager, AppSettings(provider="ollama"))
        dlg._model_combo.setCurrentText("")
        with patch.object(settings_mod.QMessageBox, "warning") as warn:
            dlg._on_save()
            warn.assert_called_once()
        dlg.close()

    def test_refresh_models_without_key_shows_info(self) -> None:
        dlg = settings_mod.SettingsDialog(self.manager, AppSettings(provider="gemini"))
        dlg._api_key_input.clear()
        with patch.object(settings_mod.QMessageBox, "information") as info:
            dlg._on_refresh_models()
            info.assert_called_once()
        dlg.close()

    def test_refresh_models_populates_combo(self) -> None:
        dlg = settings_mod.SettingsDialog(self.manager, AppSettings(provider="gemini"))
        dlg._api_key_input.setText("AIzaFakeKeyForTest1234567890")
        with patch.object(settings_mod, "list_provider_models", return_value=["gemini-9000", "gemini-9001"]):
            dlg._on_refresh_models()
        items = [dlg._model_combo.itemText(i) for i in range(dlg._model_combo.count())]
        self.assertEqual(items, ["gemini-9000", "gemini-9001"])
        dlg.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
