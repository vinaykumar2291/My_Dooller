# AI Answer Overlay - change report

## Windows status: NOT VERIFIED
Everything below was tested on Linux (headless Qt, mocks, local sockets, a virtual X display).
The EXE was NOT rebuilt (build_exe.bat needs your Windows .venv311) and nothing was run on Windows.

## Removed (stealth / hidden behaviour)
- capture_protect.py, capture_test.py (screen-capture / screen-share invisibility). Note: they were not imported by main.py in the uploaded tree.
- Alt+H (hide until toggled), Alt+B (dim to 10%), Alt+7 (instant quit) + their Settings rows, overlay code and help text.
- Quit is available from the tray menu.

## Fixed (each reproduced on the ORIGINAL code first - tests/test_repro.py)
1. capture.py: `mss.MSS` does not exist in mss 9.x, which requirements.txt allows -> every capture failed. Now works on 9.0.1 and 10.2.0 (real grab on a virtual display).
2. main.py: one failing hotkey registration aborted start-up. Each hook is now isolated and logged.
3. main.py: shortcuts changed in Settings (code, save page, clear, fix, paste) were ignored. They are now used and re-registered when Settings are saved.
4. main.py: a request thread hung on the network kept the busy flag set forever (README claimed a 15 s release, but only for "no thread" cases). Added a 200 s hard deadline; the late result of an abandoned request is ignored.
5. hotkey.py: start() and the set_hotkey() rollback could raise; now contained and logged.
6. settings.py: unconditional `import winreg` guarded so tooling/tests import on non-Windows.

## Unchanged on purpose
assessment_guard.py is byte-identical to the original (verified by test). CodeTantra SEA, Safe Exam Browser, LockDown Browser, Mettl, HackerRank /test/ etc. still disable all assistance.
The overlay is still hidden for ~200 ms while a screenshot is taken so it does not capture itself; this will be visible in a screen share.

## This turn's addition (see ROOT_CAUSE_fsc-1.md for detail)
- Root-caused the `[fsc-1] Security Violation Detected` dialog to this app's global keyboard hook staying resident (installed but inert) while a monitored assessment was open.
- hotkey.py: added suspend()/unsuspend(), independent of the existing user pause/resume, so the OS-level hook can be fully removed and restored without disturbing a manual tray Pause.
- main.py: the guard now fully unhooks (main hotkey + all extra shortcuts) the instant a monitored assessment is detected, checks the guard before installing anything at start-up (so a hook is never installed if SEA is already running), and the periodic hook refresh no longer re-arms hooks while blocked.
- 7 new tests added, all reproduced as failing against the pre-fix code; full suite now 70 passed.

## Test results (Linux)
- Original code: 4 of 4 reproduction tests FAIL.  Fixed code: 4 of 4 PASS.
- Full suite on fixed code: 62 passed.
- Headless start-up with one hotkey refusing to register: original exit 1, fixed exit 0 with the other shortcuts registered.

## Not tested / remaining
- Windows: low-level keyboard hooks, GDI capture, DPI scaling, multi-monitor, tray, UAC/admin windows, EXE build.
- Real Chrome/Edge sessions on CodeTantra or HackerRank (guard logic was tested with simulated titles/URLs only).
- assessment_guard runs its window/URL scan on the GUI thread every 2 s; with `uiautomation` installed a slow UIA call could stall the UI briefly. Not changed (cannot be measured without Windows; changing guard threading risks weakening it).
- `_env` contains an API key: rotate it.
- build spec has a hard-coded Anaconda path and the odd hidden imports "httpx2"/"httpcore2"; not touched.
