"""Hide this app's windows from screen recordings, screen sharing and screenshots.

Windows: SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) with WDA_MONITOR fallback.
macOS:   NSWindow.setSharingType_(NSWindowSharingNone).
The setting is re-applied on every show/WinIdChange and once per second, and verified
with GetWindowDisplayAffinity / sharingType, because Qt can recreate a native handle.
Results are logged to %LOCALAPPDATA%\\AIAnswerOverlay\\capture_protect.log
"""

from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtWidgets import QApplication, QWidget

WDA_NONE = 0x00
WDA_MONITOR = 0x01             # Older Windows: window appears as a black box in captures
WDA_EXCLUDEFROMCAPTURE = 0x11  # Windows 10 2004+: window is fully invisible in captures
GA_ROOT = 2

NSWindowSharingNone = 0
NSWindowSharingReadOnly = 1

_IS_WINDOWS = sys.platform.startswith("win")
_IS_MACOS = sys.platform == "darwin"
_LOG_PATH = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "AIAnswerOverlay" / "capture_protect.log"
_MAC_OBJC: tuple | None = None

if _IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    _user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowDisplayAffinity.restype = wintypes.BOOL
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND


def _log(message: str) -> None:
    try:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {message}\n")
    except OSError:
        pass


def _root_hwnd(widget: QWidget) -> int:
    hwnd = int(widget.winId())
    root = _user32.GetAncestor(hwnd, GA_ROOT)
    return int(root) if root else hwnd


def get_affinity(hwnd: int) -> int | None:
    value = wintypes.DWORD(0)
    if _user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(value)):
        return int(value.value)
    return None


def _load_mac_objc():
    """Load Objective-C runtime selectors and ABI-safe CFUNCTYPE wrappers for macOS NSWindow."""
    global _MAC_OBJC
    if _MAC_OBJC is not None:
        return _MAC_OBJC
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p

    fn_addr = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
    msg_ptr = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(fn_addr)
    msg_responds = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(fn_addr)
    msg_ulong = ctypes.CFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p)(fn_addr)
    msg_set_ulong = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong)(fn_addr)

    _MAC_OBJC = (
        msg_ptr,
        msg_responds,
        msg_ulong,
        msg_set_ulong,
        objc.sel_registerName(b"window"),
        objc.sel_registerName(b"respondsToSelector:"),
        objc.sel_registerName(b"sharingType"),
        objc.sel_registerName(b"setSharingType:"),
    )
    return _MAC_OBJC


def _mac_nswindow_ptr(widget: QWidget) -> int | None:
    """Resolve the native NSWindow* for a Qt widget (winId() is an NSView* on Cocoa)."""
    view_ptr = int(widget.winId())
    if not view_ptr:
        return None
    msg_ptr, msg_responds, _, _, sel_window, sel_responds, _, sel_set_sharing = _load_mac_objc()
    obj = ctypes.c_void_p(view_ptr)
    if msg_responds(obj, sel_responds, sel_window):
        win = msg_ptr(obj, sel_window)
        return int(win) if win else None
    if msg_responds(obj, sel_responds, sel_set_sharing):
        return view_ptr
    return None


def _exclude_macos(widget: QWidget, enabled: bool) -> bool:
    """Set NSWindow.sharingType = NSWindowSharingNone (0) on macOS and verify."""
    try:
        ns_win = _mac_nswindow_ptr(widget)
        if not ns_win:
            return False
        _, _, msg_ulong, msg_set_ulong, _, _, sel_sharing, sel_set_sharing = _load_mac_objc()
        wanted = NSWindowSharingNone if enabled else NSWindowSharingReadOnly
        win_ptr = ctypes.c_void_p(ns_win)
        if int(msg_ulong(win_ptr, sel_sharing)) == wanted:
            return True
        msg_set_ulong(win_ptr, sel_set_sharing, wanted)
        actual = int(msg_ulong(win_ptr, sel_sharing))
        _log(
            f"{widget.windowTitle() or type(widget).__name__}: macOS NSWindow={ns_win:#x} "
            f"wanted={wanted} actual={actual}"
        )
        return actual == wanted
    except Exception as exc:
        _log(f"macOS exclude_from_capture error: {exc!r}")
        return False


def exclude_from_capture(widget: QWidget, enabled: bool = True) -> bool:
    """Apply capture-exclusion affinity to a top-level widget and verify it."""
    if _IS_MACOS:
        return _exclude_macos(widget, enabled=enabled)
    if not _IS_WINDOWS:
        return False
    try:
        hwnd = _root_hwnd(widget)
        wanted = WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE
        if get_affinity(hwnd) == wanted:
            return True
        ok = bool(_user32.SetWindowDisplayAffinity(hwnd, wanted))
        if not ok and enabled:
            err = ctypes.get_last_error()
            _log(f"{widget.windowTitle() or type(widget).__name__}: EXCLUDEFROMCAPTURE failed (error {err}); "
                 "falling back to WDA_MONITOR")
            ok = bool(_user32.SetWindowDisplayAffinity(hwnd, WDA_MONITOR))
            wanted = WDA_MONITOR
        actual = get_affinity(hwnd)
        _log(f"{widget.windowTitle() or type(widget).__name__}: hwnd={hwnd:#x} wanted={wanted:#x} "
             f"actual={actual if actual is None else hex(actual)} ok={ok}")
        return ok and actual == wanted
    except Exception as exc:  # never let protection break the app
        _log(f"exclude_from_capture error: {exc!r}")
        return False


class CaptureProtectFilter(QObject):
    """Excludes every top-level window of the app from screen capture and keeps it that way."""

    def __init__(self, enabled: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.enabled = enabled
        if _IS_WINDOWS:
            build = sys.getwindowsversion().build
            _log(f"started; Windows build {build} "
                 f"({'supports' if build >= 19041 else 'does NOT support'} WDA_EXCLUDEFROMCAPTURE)")
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._reapply_all)
        self._timer.start()

    def _reapply_all(self) -> None:
        if not self.enabled:
            return
        for widget in QApplication.topLevelWidgets():
            if widget.isVisible():
                exclude_from_capture(widget)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if (
            self.enabled
            and isinstance(obj, QWidget)
            and obj.isWindow()
            and event.type() in (QEvent.Type.Show, QEvent.Type.WinIdChange, QEvent.Type.WindowActivate)
        ):
            exclude_from_capture(obj)
        return False
