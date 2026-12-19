"""
Demo Credit Manager for AI Answer Overlay.

Provides a 10-credit demo mode shared across all features.
Credits persist across restarts via a local JSON state file.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class CreditState:
    """Persistent demo credit state."""
    total_credits: int = 10
    used_credits: int = 0
    remaining: int = 10
    last_updated: str = ""
    history: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self):
        if not self.last_updated:
            self.last_updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        # Ensure remaining is consistent
        self.remaining = max(0, self.total_credits - self.used_credits)


class CreditManager:
    """
    Manages 10-credit demo mode across all features.
    Thread-safe, persists to disk immediately on each deduction.
    """

    _instance: Optional[CreditManager] = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, app_name: str = "AIAnswerOverlay", credits_file: Optional[Path] = None):
        if hasattr(self, '_initialized'):
            return
        self._initialized = True
        self._lock = threading.RLock()

        # Determine app data directory
        if credits_file is not None:
            self.credits_file = credits_file
        else:
            self.credits_file = self._get_credits_path(app_name)

        self._state = self._load_state()
        self._ensure_parent_dir()

    def _get_credits_path(self, app_name: str) -> Path:
        """Get the platform-appropriate path for credits.json."""
        if sys.platform.startswith("win"):
            base = Path(os.environ.get("LOCALAPPDATA", "") or os.environ.get("APPDATA", "") or Path.home() / "AppData" / "Local")
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support"
        else:
            base = Path(os.environ.get("XDG_DATA_HOME", "") or Path.home() / ".local" / "share")
        return base / app_name / "credits.json"

    def _ensure_parent_dir(self) -> None:
        """Ensure the parent directory exists."""
        self.credits_file.parent.mkdir(parents=True, exist_ok=True)

    def _load_state(self) -> CreditState:
        """Load credit state from disk, or create new with 10 credits."""
        try:
            if self.credits_file.exists():
                with open(self.credits_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                state = CreditState(**data)
                # Validate consistency
                state.remaining = max(0, state.total_credits - state.used_credits)
                return state
        except (json.JSONDecodeError, OSError, TypeError):
            pass
        # Default: fresh 10 credits
        return CreditState()

    def _save_state(self) -> None:
        """Persist state to disk atomically."""
        self._state.last_updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._state.remaining = max(0, self._state.total_credits - self._state.used_credits)
        tmp_file = self.credits_file.with_suffix('.tmp')
        try:
            with open(tmp_file, 'w', encoding='utf-8') as f:
                json.dump(asdict(self._state), f, indent=2)
            tmp_file.replace(self.credits_file)
        except OSError:
            if tmp_file.exists():
                tmp_file.unlink(missing_ok=True)
            raise

    def reset(self) -> None:
        """Reset credits to 10 (for testing)."""
        with self._lock:
            self._state = CreditState()
            self._save_state()

    @property
    def remaining(self) -> int:
        """Get remaining credits (thread-safe)."""
        with self._lock:
            return self._state.remaining

    @property
    def used(self) -> int:
        """Get used credits (thread-safe)."""
        with self._lock:
            return self._state.used_credits

    @property
    def total(self) -> int:
        """Get total credits (always 10 for demo)."""
        return self._state.total_credits

    @property
    def is_exhausted(self) -> bool:
        """Check if demo credits are exhausted."""
        with self._lock:
            return self._state.remaining <= 0

    def consume(self, feature_name: str) -> tuple[bool, int]:
        """
        Try to consume 1 credit for a feature.

        Returns:
            (success, remaining_credits)
            - success=True: credit deducted, remaining returned
            - success=False: no credits left, remaining=0
        """
        with self._lock:
            if self._state.remaining <= 0:
                return False, 0

            self._state.used_credits += 1
            self._state.remaining = max(0, self._state.total_credits - self._state.used_credits)
            self._state.last_updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

            # Add to history
            self._state.history.append({
                "feature": feature_name,
                "timestamp": self._state.last_updated,
                "remaining_after": self._state.remaining
            })

            # Keep history bounded (last 100 entries)
            if len(self._state.history) > 100:
                self._state.history = self._state.history[-100:]

            remaining = self._state.remaining
            self._save_state()
            return True, remaining

    def get_status_message(self) -> str:
        """Get a user-friendly status message."""
        with self._lock:
            if self._state.remaining > 0:
                return f"Credits left: {self._state.remaining}/{self._state.total_credits}"
            else:
                return f"No credits left. Demo limit ({self._state.total_credits}/{self._state.total_credits}) reached."

    def get_history(self) -> list[dict[str, Any]]:
        """Get credit usage history."""
        with self._lock:
            return list(self._state.history)

    def get_state_dict(self) -> dict[str, Any]:
        """Get full state as dict for debugging."""
        with self._lock:
            return asdict(self._state)


# Global singleton instance
_credit_manager: Optional[CreditManager] = None


def get_credit_manager(app_name: str = "AIAnswerOverlay", credits_file: Optional[Path] = None) -> CreditManager:
    """Get the global CreditManager singleton."""
    global _credit_manager
    if _credit_manager is None:
        _credit_manager = CreditManager(app_name, credits_file)
    return _credit_manager


def consume_credit(feature_name: str) -> tuple[bool, int]:
    """
    Convenience function to consume 1 credit for a feature.

    Usage in hotkey handlers:
        success, remaining = consume_credit("MCQ")
        if not success:
            overlay.show_error("No credits left. Demo limit (10/10) reached.")
            return
        # ... proceed with feature

    Returns:
        (success, remaining_credits)
    """
    return get_credit_manager().consume(feature_name)


def check_credits_available() -> bool:
    """Quick check if any credits remain."""
    return get_credit_manager().remaining > 0


def get_remaining_credits() -> int:
    """Get remaining credit count."""
    return get_credit_manager().remaining


def reset_demo_credits() -> None:
    """Reset demo credits to 10 (for testing)."""
    get_credit_manager().reset()


# ─── CLI for testing ─────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Demo Credit Manager CLI")
    parser.add_argument("--reset", action="store_true", help="Reset credits to 10")
    parser.add_argument("--status", action="store_true", help="Show current status")
    parser.add_argument("--history", action="store_true", help="Show usage history")
    parser.add_argument("--consume", type=str, help="Consume 1 credit for feature")
    args = parser.parse_args()

    cm = get_credit_manager()

    if args.reset:
        cm.reset()
        print("✅ Credits reset to 10/10")

    if args.consume:
        success, remaining = cm.consume(args.consume)
        if success:
            print(f"✅ Credit consumed for '{args.consume}'. Remaining: {remaining}/10")
        else:
            print(f"❌ No credits left! Demo limit (10/10) reached.")

    if args.status or not any(vars(args).values()):
        print(cm.get_status_message())
        print(f"Total: {cm.total}, Used: {cm.used}, Remaining: {cm.remaining}")

    if args.history:
        history = cm.get_history()
        if history:
            print("\nUsage History:")
            for entry in history:
                print(f"  {entry['timestamp']} | {entry['feature']:15} | Remaining: {entry['remaining_after']}/10")
        else:
            print("\nNo history yet.")