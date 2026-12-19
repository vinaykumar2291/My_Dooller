"""Global hotkey listener and hotkey management."""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

import keyboard

DEFAULT_HOTKEY = "alt+1"


def normalize_hotkey(hotkey: str) -> str:
    """Normalize a hotkey expression such as 'Alt + 1' into 'alt+1'."""
    parts = [part.strip().lower() for part in hotkey.split("+") if part.strip()]
    return "+".join(parts)


def validate_hotkey(hotkey: str) -> str:
    """Validate and return a normalized hotkey string, or raise ValueError."""
    normalized = normalize_hotkey(hotkey)
    if not normalized:
        raise ValueError("Hotkey cannot be empty.")
    try:
        keyboard.parse_hotkey(normalized)
    except Exception as exc:
        raise ValueError(f"Invalid hotkey '{hotkey}': {exc}") from exc
    return normalized


class GlobalHotkeyManager:
    """Manages a re-bindable, pausable global keyboard hotkey."""

    def __init__(
        self,
        on_trigger: Callable[[], None],
        hotkey: str = DEFAULT_HOTKEY,
        debounce_seconds: float = 0.4,
    ) -> None:
        self._on_trigger = on_trigger
        self._hotkey = validate_hotkey(hotkey)
        self._debounce_seconds = debounce_seconds
        self._lock = threading.Lock()
        self._hook_id: object | None = None
        self._paused = False
        self._suspended = False  # distinct from _paused: set by the assessment guard, not the user
        self._started = False
        self._last_trigger_at = 0.0

    @property
    def hotkey(self) -> str:
        with self._lock:
            return self._hotkey

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    @property
    def is_suspended(self) -> bool:
        """True while the assessment guard has forced this hotkey's OS-level hook off."""
        with self._lock:
            return self._suspended

    def start(self) -> None:
        """Start listening for the configured global hotkey."""
        with self._lock:
            self._started = True
            if not self._paused and not self._suspended and self._hook_id is None:
                try:
                    self._register_locked(self._hotkey)
                except Exception:
                    # Do not abort app start-up; refresh() (run by the heartbeat) retries.
                    self._hook_id = None
                    logging.getLogger(__name__).exception("could not register hotkey %s", self._hotkey)

    def stop(self) -> None:
        """Stop listening and remove any registered global hotkey hook."""
        with self._lock:
            self._started = False
            self._unregister_locked()

    def pause(self) -> None:
        """Temporarily suspend the global hotkey (user-initiated, e.g. tray Pause)."""
        with self._lock:
            self._paused = True
            self._unregister_locked()

    def resume(self) -> None:
        """Resume a previously user-paused global hotkey. No-op while guard-suspended."""
        with self._lock:
            self._paused = False
            if self._started and not self._suspended and self._hook_id is None:
                self._register_locked(self._hotkey)

    def suspend(self) -> None:
        """Forcibly remove the OS-level hook because a monitored assessment was detected.

        Independent of pause()/resume(): the hook stays off even if the user had not paused it,
        and user pause state is preserved underneath so resuming after unsuspend() behaves as
        the user left it.
        """
        with self._lock:
            self._suspended = True
            self._unregister_locked()

    def unsuspend(self) -> None:
        """Allow the hook to come back once the assessment guard clears (still honours pause())."""
        with self._lock:
            self._suspended = False
            if self._started and not self._paused and self._hook_id is None:
                try:
                    self._register_locked(self._hotkey)
                except Exception:
                    self._hook_id = None
                    logging.getLogger(__name__).exception("could not re-register hotkey %s", self._hotkey)

    def refresh(self) -> None:
        """Re-register the hotkey (Windows can drop keyboard hooks after sleep/lock)."""
        with self._lock:
            self._unregister_locked()
            if self._started and not self._paused and not self._suspended:
                try:
                    self._register_locked(self._hotkey)
                except Exception:
                    self._hook_id = None

    def set_hotkey(self, new_hotkey: str) -> str:
        """Change the active hotkey, rolling back if registration fails."""
        normalized = validate_hotkey(new_hotkey)
        with self._lock:
            if normalized == self._hotkey:
                return self._hotkey

            previous = self._hotkey
            was_hooked = self._hook_id is not None
            self._unregister_locked()

            try:
                if self._started and not self._paused and not self._suspended:
                    self._register_locked(normalized)
            except Exception as exc:
                if was_hooked:
                    try:
                        self._register_locked(previous)
                    except Exception:
                        self._hook_id = None
                        logging.getLogger(__name__).exception("could not restore hotkey %s", previous)
                raise ValueError(f"Could not bind hotkey '{normalized}': {exc}") from exc

            self._hotkey = normalized
            return self._hotkey

    def _register_locked(self, hotkey: str) -> None:
        self._hook_id = keyboard.add_hotkey(hotkey, self._handle_trigger)

    def _unregister_locked(self) -> None:
        if self._hook_id is not None:
            try:
                keyboard.remove_hotkey(self._hook_id)
            except KeyError:
                pass
            finally:
                self._hook_id = None

    def _handle_trigger(self) -> None:
        now = time.monotonic()
        with self._lock:
            if self._paused:
                return
            if now - self._last_trigger_at < self._debounce_seconds:
                return
            self._last_trigger_at = now

        try:
            self._on_trigger()
        except Exception:
            logging.getLogger(__name__).exception("hotkey callback failed")


def _run_capture_test() -> None:
    """Step 2 CLI test: bind Alt+1 to capture the primary screen to test.jpg."""
    from capture import ScreenCaptureError, save_screenshot

    def on_hotkey() -> None:
        try:
            save_screenshot("test.jpg")
            print("captured", flush=True)
        except ScreenCaptureError as exc:
            print(f"capture failed: {exc}", flush=True)

    manager = GlobalHotkeyManager(on_trigger=on_hotkey, hotkey=DEFAULT_HOTKEY)
    manager.start()
    print(f"Listening for {manager.hotkey}... Press Ctrl+C to quit.", flush=True)
    try:
        while True:
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        manager.stop()


if __name__ == "__main__":
    _run_capture_test()
