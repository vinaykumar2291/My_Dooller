"""Detect monitored / proctored assessments and disable answer assistance.

This app is a practice tool. While a genuine exam or proctoring session is detected, every AI
feature (screenshot answers, coding help, Ask AI, paste) is disabled and a notice says exactly
what was found. Detection is local and best-effort and is split into clearly named categories:

  secure-exam-app      A known secure-exam / proctoring PROGRAM is running (Safe Exam Browser,
                       LockDown Browser, Examplify, CodeTantra SEA, Mettl secure browser, ...).
                       Their always-on helper services, updaters and installers are ignored, and
                       so are zombie processes (already closed but still listed by Windows).
  exam-browser-open    A process with an exam-browser-like name we do not recognise AND an open
                       window. A background process without a window never blocks.
  assessment-page      A browser/app window whose TITLE is a dedicated assessment or proctoring
                       product (Mettl, HireVue, ProctorU, Honorlock, ...), or a test page on a
                       platform that also offers public practice (HackerRank, HackerEarth,
                       Codility, CodeSignal, CodeTantra, ...).
  assessment-page-url  Same, but decided from the browser's address bar (more accurate than the
                       title). Needs the optional `uiautomation` package; without it the title
                       rules above are used. HackerRank /test/ is an assessment, /challenges/,
                       /domains/ and the dashboard are practice.

Ordinary browser practice pages (HackerRank practice, CodeTantra labs and practice, LeetCode,
W3Schools, ...) are NOT blocked. Closing the exam software restores assistance within seconds.

Diagnostics
  * every state change is logged to %LOCALAPPDATA%\AIAnswerOverlay\assessment_guard.log
    with the category, the exact process/window, its PID and file path, and anything that was
    seen but deliberately ignored (and why).
  * run   python assessment_guard.py --diagnose   for a full report of what is detected now.

Extra keywords can be ADDED (never removed) in
    %APPDATA%\AIAnswerOverlay\assessment_blocklist.txt      one keyword per line, '#' = comment

This module is purely a passive detector. It does NOT suspend hooks, hide windows, or tear down
any UI. The caller (main.py) decides how to respond to GuardDecision.blocked.
"""

from __future__ import annotations

import ctypes
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import urlparse

# ----------------------------------------------------------------------------- process tiers
# A. Names of secure-exam / proctoring PROGRAMS (matched inside the normalised process name:
#    spaces, '_' and '-' removed, so "codetantra sea" == "CodeTantra_SEA").
#    Covers Safe Exam Browser 2.x/3.x, Respondus LockDown Browser, ExamSoft Examplify, ProctorU,
#    Honorlock, Examity, Pearson OnVUE, HireVue, Talview, every Mercer Mettl desktop client and
#    the CodeTantra Secure Exam Application (SEA).
#    "meazure" is deliberately NOT here: meazure.exe is also an unrelated on-screen ruler tool.
KNOWN_EXAM_PROCESS_TOKENS: tuple[str, ...] = (
    "lockdownbrowser", "respondus", "safeexambrowser", "sebwindowsclient", "sebclient",
    "examplify", "examsoft", "proctoru", "proctortrack", "honorlock", "examity", "onvue",
    "hirevue", "talview", "mettl",
)
KNOWN_EXAM_PROCESS_EXACT: frozenset[str] = frozenset({"seb"})  # too short to match as a token

# Helpers of those products that run permanently and are NOT an exam session.
HELPER_SUFFIXES: tuple[str, ...] = (
    ".service", "service", "updater", "update", "installer", "uninstall", "uninstaller", "setup",
)

# Known standalone browser executables (monitored for context/URLs when open;
# the overlay works completely independently in standalone mode when none run).
BROWSER_PROCESS_NAMES: frozenset[str] = frozenset({
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
    "opera.exe", "opera_gx.exe", "vivaldi.exe", "chromium.exe",
    "arc.exe", "waterfox.exe", "zen.exe", "librewolf.exe",
    "tor.exe", "iexplore.exe", "safari.exe",
    "chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "chromium", "arc", "safari",
})

# B. Generic names that suggest an exam browser but are not a known product.
GENERIC_EXAM_PROCESS_TOKENS: tuple[str, ...] = (
    "secureexam", "exambrowser", "securebrowser", "proctor", "examus",
)

# ----------------------------------------------------------------------------- title tiers
# C. Titles of dedicated proctoring / assessment products.
DEDICATED_TITLE_KEYWORDS: tuple[str, ...] = (
    "lockdown browser", "safe exam browser", "respondus", "examplify", "examsoft",
    "proctoru", "proctorio", "proctortrack", "honorlock", "examity", "meazure learning",
    "onvue", "mettl", "hirevue", "talview", "vervoe",
)
# Pages that are obviously about these products rather than an exam session.
NON_EXAM_SITE_MARKERS: tuple[str, ...] = (
    "wikipedia", "reddit", "youtube", "quora", "stack overflow", "stackoverflow", "github",
    "linkedin", "what is", "how to", "alternatives",
)

# D. Platforms with both real tests and public practice areas. The value is what happens to a
#    page of that platform when its title says nothing either way:
#      "block" - treated as a test (HackerRank etc.: tests and practice share the same look)
#      "allow" - treated as practice unless the title names an exam (CodeTantra: its secure
#                exams run in the CodeTantra SEA program, which is detected as a process)
DUAL_USE_PLATFORMS: dict[str, str] = {
    "codility": "block", "codesignal": "block", "hackerrank": "allow", "hackerearth": "block",
    "testgorilla": "block", "devskiller": "block", "amcat": "block", "elitmus": "block",
    "cocubes": "block", "wheebox": "block", "tcs ion": "block", "ion digital": "block",
    "codetantra": "allow", "hirepro": "allow",
}
PRACTICE_MARKERS: tuple[str, ...] = (
    "practice", "tutorial", "tutorials", "lesson", "lessons", "learn", "demo", "sample",
    "mock", "preparation", "prepare", "course", "problem set", "interview kit",
)
EXAM_WORDS: tuple[str, ...] = (
    "exam", "examination", "assessment", "proctored", "proctoring", "secure",
)

# URL knowledge (only used when the address bar can be read). Path = first path segment.
HACKERRANK_ASSESSMENT_PATHS = frozenset({"test", "tests"})
HACKERRANK_PRACTICE_PATHS = frozenset({
    "challenges", "domains", "dashboard", "interview", "prepare", "leaderboard", "submissions",
})

NOTICE_APP = (
    "Answer assistance is disabled: a secure exam application is running ({what}).\n"
    "This app is for practice only. Close that application to use it again."
)
NOTICE_OPEN = (
    "Answer assistance is disabled: an exam / proctoring browser is open ({what}).\n"
    "This app is for practice only. Close that window to use it again."
)
NOTICE_PAGE = (
    "Answer assistance is disabled: a monitored assessment page is open ({what}).\n"
    "This app is for practice only. Close that window or tab to use it again."
)

MAX_LOG_BYTES = 256 * 1024


@dataclass(frozen=True)
class Finding:
    """One thing the guard noticed, whether or not it blocks."""
    category: str      # secure-exam-app | exam-browser-open | assessment-page | assessment-page-url
    kind: str          # process | open-process | window
    subject: str       # e.g. "process codetantra sea.exe" / "window 'Python Test | HackerRank'"
    blocking: bool
    note: str = ""     # why it blocks / why it was ignored


@dataclass(frozen=True)
class GuardDecision:
    blocked: bool
    reason: str = ""
    matched: str = ""
    kind: str = ""       # "process", "open-process" or "window" when blocked
    category: str = ""   # see Finding.category
    ignored: tuple[str, ...] = ()  # things seen but deliberately not blocking, with the reason
    browsers_active: bool = False


@dataclass(frozen=True)
class WindowInfo:
    pid: int
    title: str
    width: int
    height: int
    hwnd: int = 0


def blocklist_path() -> Path:
    base = Path(os.environ.get("APPDATA", "").strip() or Path.home())
    return base / "AIAnswerOverlay" / "assessment_blocklist.txt"


def log_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", "").strip() or Path.home())
    return base / "AIAnswerOverlay" / "assessment_guard.log"


def load_extra_keywords(path: Path | None = None) -> tuple[str, ...]:
    """Read user-added keywords (additive only). Missing/unreadable file -> no extras."""
    target = path or blocklist_path()
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ()
    words = []
    for line in lines:
        text = line.strip().lower()
        if text and not text.startswith("#"):
            words.append(text)
    return tuple(words)


def _has_word(text: str, keyword: str) -> bool:
    """Word-boundary match so 'amcat' does not match 'amcatalog'."""
    return re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", text) is not None


def _normalise(stem: str) -> str:
    """'CodeTantra SEA' / 'codetantra_sea' / 'CodeTantra-SEA' -> 'codetantrasea'."""
    return re.sub(r"[\s_\-]+", "", stem)


def _is_helper(stem: str) -> bool:
    return any(stem.endswith(suffix) for suffix in HELPER_SUFFIXES)


# ----------------------------------------------------------------------------- URL knowledge
def classify_url(url: str | None) -> str | None:
    """Return "assessment", "practice" or None (unknown) for a page URL."""
    if not url:
        return None
    text = url.strip()
    if "://" not in text:
        text = "https://" + text
    try:
        parsed = urlparse(text)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    first = next((seg for seg in parsed.path.lower().split("/") if seg), "")

    if host == "hackerrank.com" or host.endswith(".hackerrank.com"):
        if first in HACKERRANK_ASSESSMENT_PATHS:
            return "assessment"
        if first in HACKERRANK_PRACTICE_PATHS:
            return "practice"
        return None
    if host == "hackerearth.com" or host.endswith(".hackerearth.com"):
        return "practice" if first == "practice" else None
    # HirePro - treat all pages as practice to avoid false lockouts
    if host == "securetest.hirepro.in" or host.endswith(".securetest.hirepro.in") or host == "hirepro.in" or host.endswith(".hirepro.in"):
        return "practice"
    return None


def short_url(url: str) -> str:
    """host + path only (no query string or fragment: they can hold session tokens)."""
    text = url if "://" in url else "https://" + url
    try:
        parsed = urlparse(text)
        return f"{parsed.hostname or ''}{parsed.path}"[:80]
    except ValueError:
        return ""


_UIA_STATE: dict[str, object] = {"cache": {}, "disabled": False, "timeout_configured": False}


def _is_window_valid(hwnd: int) -> bool:
    """True when hwnd still refers to a live OS window (Windows only)."""
    if not hwnd or not sys.platform.startswith("win"):
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        return bool(user32.IsWindow(hwnd))
    except Exception:
        return False


def clear_browser_url_cache() -> None:
    """Drop cached browser address-bar entries (e.g. when browsers close/reopen)."""
    _UIA_STATE["cache"].clear()


def _prune_uia_cache(now: float) -> None:
    cache: dict[int, tuple[float, str | None]] = _UIA_STATE["cache"]
    stale = [
        hwnd for hwnd, (ts, _url) in cache.items()
        if now - ts >= 10.0 or not _is_window_valid(hwnd)
    ]
    for hwnd in stale:
        cache.pop(hwnd, None)


def read_browser_url(hwnd: int) -> str | None:
    """Best-effort: read the address bar of a Chrome/Edge/Brave window via UI Automation.

    Needs the optional `uiautomation` package (pip install uiautomation). Returns None when it
    is not installed, on any error (e.g. browser killed mid-read / AccessDenied), or off Windows.
    Results are cached briefly for live windows and evicted immediately when a window closes.
    """
    if not hwnd or not sys.platform.startswith("win") or _UIA_STATE["disabled"]:
        return None
    if not _is_window_valid(hwnd):
        _UIA_STATE["cache"].pop(hwnd, None)
        return None

    now = time.monotonic()
    _prune_uia_cache(now)
    cache: dict[int, tuple[float, str | None]] = _UIA_STATE["cache"]
    cached = cache.get(hwnd)
    if cached and now - cached[0] < 10.0:
        return cached[1]

    url: str | None = None
    read_failed = False
    try:
        import uiautomation as auto  # optional dependency

        if not _UIA_STATE["timeout_configured"]:
            set_timeout = getattr(auto, "SetGlobalSearchTimeout", None)
            if callable(set_timeout):
                try:
                    set_timeout(1.0)
                except Exception:
                    pass
            _UIA_STATE["timeout_configured"] = True

        if not _is_window_valid(hwnd):
            cache.pop(hwnd, None)
            return None
        window = auto.ControlFromHandle(hwnd)
        edit = window.EditControl(Name="Address and search bar", searchDepth=12)
        if not edit.Exists(0, 0):
            edit = window.EditControl(searchDepth=12)
        if edit.Exists(0, 0):
            value = edit.GetValuePattern().Value
            url = str(value) if value else None
    except ImportError:
        _UIA_STATE["disabled"] = True
        return None
    except Exception:
        url = None
        read_failed = True

    if read_failed or not _is_window_valid(hwnd):
        cache.pop(hwnd, None)
        return None

    cache[hwnd] = (now, url)
    return url


# ----------------------------------------------------------------------------- Windows providers
def list_processes() -> list[tuple[int, str]]:
    """Return (pid, lower-case exe name) for every LIVE process (Windows only).

    Windows keeps a process in the list after it has exited while any program still holds a
    handle to it (a "zombie"; it has 0 threads). Those are skipped so that closing exam
    software restores assistance immediately. Never raises on AccessDenied / exited processes.
    """
    if not sys.platform.startswith("win"):
        return []
    try:
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
            ]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]

        snapshot = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if not snapshot or snapshot == wintypes.HANDLE(-1).value:
            return []
        found: list[tuple[int, str]] = []
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snapshot, ctypes.byref(entry))
            while ok:
                try:
                    if entry.cntThreads > 0:  # 0 threads = already exited (zombie)
                        found.append((int(entry.th32ProcessID), str(entry.szExeFile).lower()))
                except Exception:
                    pass
                ok = k32.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            try:
                k32.CloseHandle(snapshot)
            except Exception:
                pass
        return found
    except Exception:
        return []


def list_process_names() -> list[str]:
    """Lower-case names of all live processes (Windows only; [] elsewhere)."""
    return [name for _pid, name in list_processes()]


def process_path(pid: int) -> str:
    """Full path of a process's exe (for diagnostics only). '' if it cannot be read."""
    if not sys.platform.startswith("win"):
        return ""
    try:
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buffer = ctypes.create_unicode_buffer(1024)
            if k32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return buffer.value
        finally:
            k32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def list_visible_windows() -> list[WindowInfo]:
    """Visible, titled top-level windows not owned by this app (Windows only)."""
    if not sys.platform.startswith("win"):
        return []
    try:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        own_pid = os.getpid()
        windows: list[WindowInfo] = []
        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _lparam):  # noqa: ANN001
            try:
                if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == 0 or pid.value == own_pid:
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                buffer = ctypes.create_unicode_buffer(length + 1)
                copied = user32.GetWindowTextW(hwnd, buffer, length + 1)
                if copied <= 0 or not buffer.value.strip():
                    return True
                rect = wintypes.RECT()
                if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    return True
                windows.append(WindowInfo(int(pid.value), buffer.value, rect.right - rect.left,
                                          rect.bottom - rect.top, int(hwnd or 0)))
            except Exception:
                pass
            return True

        user32.EnumWindows(enum_proc_type(callback), 0)
        return windows
    except Exception:
        return []


def list_visible_window_titles() -> list[str]:
    return [w.title.lower() for w in list_visible_windows()]


def list_windowed_process_names() -> set[str]:
    """Names of processes that currently own a real (non-tiny) visible window."""
    try:
        pid_to_name = dict(list_processes())
        names: set[str] = set()
        for win in list_visible_windows():
            if win.width >= 80 and win.height >= 40 and win.pid in pid_to_name:
                names.add(pid_to_name[win.pid])
        return names
    except Exception:
        return set()


# ----------------------------------------------------------------------------- the guard
class AssessmentGuard:
    """Cached check used before every AI action.

    PURELY A DETECTOR: Does not modify UI state, suspend hooks, or hide windows.
    The caller decides how to respond to GuardDecision.blocked.
    """

    def __init__(
        self,
        process_provider: Callable[[], Iterable[str]] | None = None,
        window_provider: Callable[[], Iterable[str]] | None = None,
        extra_keywords: Iterable[str] | None = None,
        cache_seconds: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        windowed_process_provider: Callable[[], Iterable[str]] | None = None,
        log_file: Path | None = None,
        window_info_provider: Callable[[], Iterable[WindowInfo]] | None = None,
        url_provider: Callable[[int], str | None] | None = None,
    ) -> None:
        self._process_provider = process_provider or list_process_names
        self._window_provider = window_provider
        self._window_info_provider = window_info_provider
        if window_provider is None and window_info_provider is None:
            self._window_info_provider = list_visible_windows
        self._windowed_provider = windowed_process_provider or list_windowed_process_names
        self._url_provider = url_provider or read_browser_url
        self._extra = tuple(extra_keywords) if extra_keywords is not None else load_extra_keywords()
        self._cache_seconds = cache_seconds
        self._clock = clock
        self._log_file = log_file if log_file is not None else log_path()
        self._cached: GuardDecision | None = None
        self._cached_at = 0.0
        self._last_logged: tuple[bool, str, tuple[str, ...]] | None = None

    # -- public -------------------------------------------------------------------------
    def check(self, force: bool = False) -> GuardDecision:
        now = self._clock()
        if not force and self._cached is not None and now - self._cached_at < self._cache_seconds:
            return self._cached
        decision = self._evaluate()
        self._cached, self._cached_at = decision, now
        self._log_change(decision)
        return decision

    def findings(self) -> list[Finding]:
        """Everything the guard currently notices (blocking or not). Used by --diagnose."""
        return self._collect()

    # -- evaluation ---------------------------------------------------------------------
    @staticmethod
    def _has_active_browser(processes: Iterable[str]) -> bool:
        for proc in processes:
            name = str(proc or "").strip().lower()
            if name in BROWSER_PROCESS_NAMES:
                return True
        return False

    def has_active_browser(self) -> bool:
        """True if at least one supported web browser process is currently running."""
        try:
            return self._has_active_browser(self._process_provider())
        except Exception:
            return False

    def _evaluate(self) -> GuardDecision:
        found, browsers_active = self._collect_with_browser_state()
        ignored = tuple(f"{f.subject} [{f.note}]" for f in found if not f.blocking)
        for finding in found:
            if finding.blocking:
                template = {"secure-exam-app": NOTICE_APP, "exam-browser-open": NOTICE_OPEN}.get(
                    finding.category, NOTICE_PAGE)
                return GuardDecision(True, template.format(what=finding.subject), finding.subject,
                                     finding.kind, finding.category, ignored, browsers_active=browsers_active)
        return GuardDecision(False, ignored=ignored, browsers_active=browsers_active)

    def _windows(self) -> list[WindowInfo]:
        try:
            if self._window_info_provider is not None:
                return [
                    WindowInfo(w.pid, str(w.title or "").lower(), w.width, w.height, w.hwnd)
                    for w in self._window_info_provider()
                    if w is not None
                ]
            return [WindowInfo(0, str(t or "").lower(), 0, 0, 0) for t in self._window_provider()]
        except Exception:
            return []

    def _collect_with_browser_state(self) -> tuple[list[Finding], bool]:
        try:
            processes = [str(p).lower() for p in self._process_provider() if p]
        except Exception:
            processes = []
        browsers_active = self._has_active_browser(processes)
        if not browsers_active:
            clear_browser_url_cache()
        findings = self._process_findings(processes)
        findings.extend(self._title_findings(self._windows()))
        return findings, browsers_active

    def _collect(self) -> list[Finding]:
        findings, _ = self._collect_with_browser_state()
        return findings

    def _process_findings(self, processes: list[str]) -> list[Finding]:
        out: list[Finding] = []
        windowed: set[str] | None = None  # fetched lazily: only needed for generic matches

        for name in processes:
            stem = name[:-4] if name.endswith(".exe") else name
            norm = _normalise(stem)
            subject = f"process {name}"

            is_known = stem in KNOWN_EXAM_PROCESS_EXACT or any(t in norm for t in KNOWN_EXAM_PROCESS_TOKENS)
            if is_known:
                if _is_helper(norm):
                    out.append(Finding("secure-exam-app", "process", subject, False,
                                       "always-on helper service/updater, not an exam session"))
                else:
                    out.append(Finding("secure-exam-app", "process", subject, True,
                                       "known secure-exam software is running"))
                continue

            if any(word in norm for word in self._extra):
                out.append(Finding("secure-exam-app", "process", subject, True, "matches your blocklist"))
                continue

            if any(t in norm for t in GENERIC_EXAM_PROCESS_TOKENS):
                if _is_helper(norm):
                    out.append(Finding("exam-browser-open", "open-process", subject, False,
                                       "helper service/updater"))
                    continue
                if windowed is None:
                    try:
                        windowed = {str(n).lower() for n in self._windowed_provider()}
                    except Exception:
                        windowed = set()
                if name in windowed:
                    out.append(Finding("exam-browser-open", "open-process", subject, True,
                                       "exam-browser-like process with an open window"))
                else:
                    out.append(Finding("exam-browser-open", "open-process", subject, False,
                                       "background process without an open window"))
        return out

    def _title_findings(self, windows: list[WindowInfo]) -> list[Finding]:
        out: list[Finding] = []
        for win in windows:
            title = win.title
            shown = title.strip()[:60]
            subject = f"window '{shown}'"

            if any(word in title for word in self._extra):
                out.append(Finding("assessment-page", "window", subject, True, "matches your blocklist"))
                continue

            non_exam_page = any(_has_word(title, m) for m in NON_EXAM_SITE_MARKERS)
            dedicated = next((w for w in DEDICATED_TITLE_KEYWORDS if _has_word(title, w)), None)
            if dedicated:
                if non_exam_page:
                    out.append(Finding("assessment-page", "window", subject, False,
                                       f"article/forum page about {dedicated}"))
                else:
                    out.append(Finding("assessment-page", "window", subject, True,
                                       f"dedicated assessment/proctoring product: {dedicated}"))
                    continue

            platform = next((p for p in DUAL_USE_PLATFORMS if _has_word(title, p)), None)
            if platform is None:
                continue
            if non_exam_page:
                out.append(Finding("assessment-page", "window", subject, False,
                                   f"article/forum page about {platform}"))
                continue

            # 1) the address bar is the most reliable signal
            url = self._safe_url(win.hwnd)
            verdict = classify_url(url)
            if verdict == "assessment":
                out.append(Finding("assessment-page-url", "window", f"page {short_url(url)}", True,
                                   f"{platform} assessment URL"))
                continue
            if verdict == "practice":
                out.append(Finding("assessment-page-url", "window", subject, False,
                                   f"{platform} practice URL ({short_url(url)})"))
                continue

            # 2) otherwise judge the title
            if any(_has_word(title, m) for m in PRACTICE_MARKERS):
                out.append(Finding("assessment-page", "window", subject, False,
                                   f"{platform} page with practice wording"))
            elif DUAL_USE_PLATFORMS[platform] == "allow" and not any(_has_word(title, w) for w in EXAM_WORDS):
                out.append(Finding("assessment-page", "window", subject, False,
                                   f"{platform} page, no exam wording (browser practice)"))
            else:
                out.append(Finding("assessment-page", "window", subject, True,
                                   f"{platform} page that looks like a test"))
        return out

    def _safe_url(self, hwnd: int) -> str | None:
        if not hwnd:
            return None
        try:
            return self._url_provider(hwnd)
        except Exception:
            return None

    # -- logging ------------------------------------------------------------------------
    def _log_change(self, decision: GuardDecision) -> None:
        state = (decision.blocked, decision.matched, decision.ignored)
        if state == self._last_logged:
            return
        self._last_logged = state
        try:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)
            if self._log_file.exists() and self._log_file.stat().st_size > MAX_LOG_BYTES:
                self._log_file.replace(self._log_file.with_suffix(".log.1"))
            if decision.blocked:
                line = f"BLOCKED [{decision.category}] {decision.matched}"
                if decision.kind in ("process", "open-process"):
                    line += self._process_details(decision.matched)
            else:
                line = "CLEAR"
            if decision.ignored:
                line += " | ignored: " + "; ".join(decision.ignored)
            with self._log_file.open("a", encoding="utf-8") as fh:
                fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {line}\n")
        except OSError:
            pass

    @staticmethod
    def _process_details(matched: str) -> str:
        """' (pid 1234, C:\\path\\app.exe)' for the matched process, when it can be read."""
        name = matched.removeprefix("process ").strip()
        try:
            for pid, proc in list_processes():
                if proc == name:
                    path = process_path(pid)
                    return f" (pid {pid}{', ' + path if path else ''})"
        except Exception:
            pass
        return ""


def diagnose() -> list[str]:
    """Human-readable report of what the guard sees right now."""
    guard = AssessmentGuard(cache_seconds=0)
    lines = [f"Platform: {sys.platform}", f"Log file: {guard._log_file}",
             f"Extra keywords: {', '.join(guard._extra) or '(none)'}"]
    if not sys.platform.startswith("win"):
        lines.append("Not Windows: process and window detection are unavailable here.")
    for finding in guard.findings():
        state = "BLOCKS " if finding.blocking else "ignored"
        lines.append(f"  [{state}] {finding.category:20} {finding.subject}  -> {finding.note}")
    decision = guard.check(force=True)
    lines.append("RESULT: " + (f"assistance DISABLED - {decision.matched} ({decision.category})"
                               if decision.blocked else "assistance ENABLED"))
    return lines


if __name__ == "__main__":
    if "--diagnose" in sys.argv:
        print("\n".join(diagnose()))
    else:
        print("Usage: python assessment_guard.py --diagnose")