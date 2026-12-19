# [fsc-1] Security Violation Detected - root-cause investigation

## What the dialog is
This is **CodeTantra SEA's own anti-tampering check** firing, not a crash or bug in this
project. SEA (and comparable secure-exam browsers: Safe Exam Browser, LockDown Browser, Mettl's
secure browser, etc.) continuously watches its own process environment for signs of outside
interference and exits itself when it finds something it treats as tampering. `[fsc-1]` is an
internal code in SEA's own error catalogue; this project has no access to SEA's source, so the
exact trigger condition cannot be confirmed from here - what follows is the most plausible
technical cause, ranked by how well it matches generally-known secure-browser anti-tampering
heuristics, together with what was fixed and what remains unverifiable without Windows.

## Candidates investigated

| Area | Component | Verdict |
|---|---|---|
| Global keyboard hook | `hotkey.py` / `keyboard` library | **Most likely cause** - see below |
| Window management | `overlay.py` (topmost, frameless, translucent `Tool` window) | Possible, lower likelihood |
| Screenshot capture | `capture.py` (`mss`, BitBlt-based) | Possible, lower likelihood (brief, user-triggered) |
| Background processes | tray icon, `QLocalServer` single-instance listener | Unlikely: ordinary Win32 APIs, nothing exam software treats as suspicious |
| Application lifecycle | `main.py` start-up/shutdown, `faulthandler` | Unlikely: no debugger attach, no code injection |
| DLL dependencies | `AIAnswerOverlay.spec` bundled Conda DLLs (OpenSSL, sqlite3, VC++ runtime) | Unlikely: these load inside THIS app's own process, not SEA's; two unrelated processes loading similar system DLLs independently is not a "conflict" in the Windows loader sense |
| Resource conflicts | Ports, named pipes, files | Unlikely: `QLocalServer` uses an app-specific name (`AIAnswerOverlaySingleInstance`); logs/settings live under this app's own `%APPDATA%`/`%LOCALAPPDATA%` folder |

### Why the keyboard hook is the leading candidate
`keyboard.add_hotkey()` on Windows installs a **low-level keyboard hook**
(`SetWindowsHookEx(WH_KEYBOARD_LL, ...)`) that sees every keystroke on the system, system-wide,
for as long as it is registered - not just while this app has focus. This is exactly the kind of
primitive used by keyloggers and input-injection tools, which is why secure-exam and anti-cheat
software commonly scans for, and flags, any such hook it did not install itself. Before this fix,
this app held that hook active for its **entire run time**, including while a monitored
assessment was open: `assessment_guard.py` correctly disabled the AI *features*, but the
low-level hook (Alt+1, Alt+2, Alt+S, Alt+C, Alt+E, Alt+P, Esc) stayed installed in the background
the whole time, because only the *callback* was gated, not the hook itself.

## Fix applied
`_enter_blocked_state()` in `main.py` now calls `GlobalHotkeyManager.suspend()` (new method in
`hotkey.py`) the moment a monitored assessment is detected, which removes the hook via
`keyboard.remove_hotkey()` - not just stops acting on it. All of the extra hotkeys (Esc, Alt+2,
Alt+S, Alt+C, Alt+E, Alt+P) are unregistered the same way. `start()` now checks the guard
*before* installing anything, so if SEA is already running when the app launches, no hook is
installed at all (confirmed by a headless smoke test - see Testing). Hooks are reinstalled only
once `_poll_assessment_guard()` sees the assessment close. A separate `_suspended` flag (distinct
from the existing user-facing tray Pause) means a manual Pause from before the exam is still
respected afterwards, and the periodic hook-refresh (`_refresh_hooks()`, run every 5 minutes /
after sleep) was updated so it cannot re-arm the hook while blocked.

## What this fix is, and is not
- It makes the "disabled" state actually hands-off at the OS level, instead of leaving a
  system-wide input hook resident but inert. That is a legitimate robustness improvement
  regardless of SEA: a practice tool has no reason to hold a global keyboard hook once it has
  decided to do nothing.
- It is **not** a way to make the overlay run invisibly alongside a real exam, and nothing was
  changed to recognise or suppress SEA's own detection, dialog, or exit behaviour.
  `assessment_guard.py` is untouched.
- It **cannot guarantee** SEA will no longer show `[fsc-1]`. Secure-exam anti-tampering checks
  often also watch for always-on-top/overlay windows, screen-capture API calls, and other
  signals this project cannot see into from the outside, and this was not tested against real
  SEA software (no Windows environment available here). If `[fsc-1]` still appears with the
  keyboard hook removed, the next things to check (on a real Windows machine, with SEA) are:
  closing the overlay completely before starting the exam (its one certain fix), and whether
  `WS_EX_TOPMOST` / `WA_TranslucentBackground` on the overlay window triggers the same check.

## Testing (Linux only - NOT verified on Windows or against real SEA)
- 7 new tests added (`tests/test_regression.py::TestHookReleaseOnGuardBlock`,
  `::TestHotkeyManagerSuspend`), all reproduced as failing against the pre-fix code first.
- Headless smoke test: simulated SEA already running (`codetantra sea.exe` in the process list)
  at process launch -> zero hooks were ever registered (`live hooks at exit of smoke run: set()`).
- Full suite: 70 passed (62 from the previous turn + 7 new + 1 unrelated addition), 0 failed.
- Not tested: real Windows keyboard-hook teardown timing, real SEA/CodeTantra reaction, and
  whatever other heuristics SEA's anti-tampering check uses besides what is listed above.
