# AI Answer Overlay

## 🚀 Quick Start (Zero-Install)

### Windows (PowerShell)
```powershell
irm https://raw.githubusercontent.com/vinaykumar2291/My_Dooller/main/install_and_run.ps1 | iex
```

### macOS (Terminal)
```bash
curl -fsSL https://raw.githubusercontent.com/vinaykumar2291/My_Dooller/main/install_and_run.sh | bash
```

These one-liners download the latest source, create a local virtual environment, install dependencies, and launch the app in the background — no manual setup required. The installer preserves your `.venv` and user config across updates.

---

A Windows system-tray desktop application that captures the primary screen on a global hotkey (`Alt+1` by default), sends the screenshot to a Vision AI provider, and displays the answer to any multiple-choice question in a floating translucent overlay card.

## Features

- **System Tray App**: Runs quietly and persistently in the background with `Settings`, `Test Capture`, `Pause` / `Resume`, and `Quit` (left-click or right-click the **AI** tray icon). Press **`Alt+H`** to hide/show the overlay, **`Alt+B`** to toggle **`10%`** brightness, click **`×`** / press **`Esc`** to hide only the card to the tray, and click **Quit** in the tray menu, **Quit App** in Settings, or press **`Alt+7`** to exit the app.
- **Global Hotkey**: `Alt+1` (configurable in Settings, as are all other shortcuts) works even when another application is focused.
- **Fast Hybrid Screen Capture (WinRT OCR + Vision Fallback)**: Hides the overlay for `200` ms before capturing, extracts clean text locally via Windows WinRT OCR off the UI thread (with contrast/UI-noise filtering) for fast answers with `qwen2.5:3b` on Ollama GPU, and automatically falls back to vision (`gemma3:4b`) if an image has little/no selectable text. Per-monitor DPI awareness gives true-pixel captures at any Windows display scaling (100%–300%).
- **Multi-MCQ Sequential Answers**: When multiple MCQs appear on the screenshot, all options are answered in top-to-bottom sequence (`1.`, `2.`, ...).
- **Dark Floating Interface & Brightness Slider**: Frameless, always-on-top translucent dark card with green accents featuring live **Provider / Model** dropdowns (`Ollama`, `Google Gemini`, `OpenAI`, `Groq`, `OpenRouter`), **Ask AI...** chat box, `+ Clear`, `Capture (Alt+1)`, `Copy`, gear **Settings** button, draggable positioning, configurable auto-hide (`15` s default for captures), `Esc` / **`Alt+H`** hide-show, **`Alt+B` 10% brightness toggle**, **`×` / `Alt+7` full exit**, and a **Brightness slider (`10%–100%`)** in Settings with live percentage readout.
- **Resizable overlay**: drag any edge or corner of the card to resize it (the size is remembered separately for the normal and code views until you quit).
- **Invisible to Screen Capture & Sharing**: Sets `WDA_EXCLUDEFROMCAPTURE` on Windows (with `WDA_MONITOR` fallback on older builds) and `NSWindowSharingNone` on macOS on the overlay and app dialogs so they do not appear in screenshots, screen recordings, or screen shares (assessment detection remains active and disables assistance during monitored exams).
- **No-API-Key Mode (Ollama Local) + Cloud Options**: Defaults to **Ollama (Local — No API Key)** with `qwen2.5:3b` (plus `gemma3:4b` vision fallback). Also supports **Google Gemini (Free Tier)**, **OpenAI**, **Groq (Free Tier)**, and **OpenRouter** with API keys stored securely via `keyring`.

## Question Types

MCQ (`Alt+1`, or `Alt+S` across multiple pages then `Alt+1`), theory (`Alt+4`), and coding (`Alt+2`, `Alt+S`, `Alt+E`) prompts are tuned for **SQL, Python, C++, Java, aptitude (quantitative, logical, verbal) and Data Science** practice questions, including multi-answer MCQs and "predict the output" code questions. The **Coding Language** setting is now passed to the coding solver.

## Monitored Assessments (assistance disabled)

This app is a practice tool. While a genuine exam or proctoring session is detected, **all AI features are disabled** (Alt+1, Alt+2, Alt+4, Alt+S, Alt+E, Alt+P, Alt+L, Ask AI and the Capture button), saved pages and answers are cleared, and a notice says exactly what was found. Detection is local and best-effort and is split into clearly named categories:

| Category | What it means | Example |
|---|---|---|
| `secure-exam-app` | A known secure-exam / proctoring **program** is running | Safe Exam Browser, LockDown Browser, Examplify, **CodeTantra SEA** (`codetantra sea.exe`), Mettl secure browser |
| `exam-browser-open` | An unrecognised exam-browser-looking process **with an open window** | `secureexambrowser.exe` |
| `assessment-page` | A window whose title is a proctoring product or a test page | Mettl, HireVue, ProctorU, Honorlock, `... Test \| HackerRank` |
| `assessment-page-url` | Same, decided from the address bar | `hackerrank.com/test/...` |

**Not blocked:** ordinary browser practice (HackerRank `/challenges/`, `/domains/`, dashboard; CodeTantra labs and practice pages; HackerEarth practice; LeetCode, W3Schools, GeeksforGeeks, ...), VS Code, Notepad, other programs with similar names (for example the `meazure.exe` ruler), always-on helper services/updaters of exam software (for example `SafeExamBrowser.Service.exe`), background processes without a window, and processes that have already exited but are still listed by Windows.

**Restore:** as soon as the exam software or page is closed, assistance returns within a couple of seconds and the overlay says *"Assistance restored"*.

**What "disabled" now means at the OS level:** earlier versions left this app's global keyboard hook installed (just inert) while blocked. Some secure-exam / anti-tampering checks (including the one behind CodeTantra SEA's `[fsc-1] Security Violation Detected` dialog) can flag ANY resident low-level keyboard hook as interference, regardless of which process owns it. This app now fully removes its hook — Alt+1, Alt+2, Alt+4, Alt+S, Alt+C, Alt+E, Alt+P, Alt+L and Esc are not just ignored but unregistered from Windows — the moment a monitored assessment is detected (including one already running when the app starts), and reinstalls them only once it is gone. This cannot guarantee any particular exam browser will no longer flag the process, since that depends on that software's own detection logic, which this project has no visibility into; closing the app entirely before a real monitored exam remains the only certain way to avoid a conflict.

**Accuracy notes:** on platforms that also host real tests (HackerRank, Codility, CodeSignal, ...) a page without practice wording in its title is treated as a test unless the address bar can be read. For better accuracy run `pip install uiautomation` before building (Chrome/Edge/Brave address bars are then read; without it the title rules are used). CodeTantra browser pages are treated as practice unless the title names an exam, because CodeTantra's secure exams run in the SEA program.

**Diagnostics:** every change is written to `%LOCALAPPDATA%\AIAnswerOverlay\assessment_guard.log` (category, exact process/window, PID and file path, and anything seen but ignored with the reason; the file rotates at 256 KB). Run `python assessment_guard.py --diagnose` for a live report. Add extra keywords (never remove built-in ones) in `%APPDATA%\AIAnswerOverlay\assessment_blocklist.txt`, one per line, `#` for comments.

## Stability

- **Requests can no longer crash the app**: each running AI request keeps its thread and worker alive until the thread has really finished, and quitting waits for every running request (if one is stuck on the network the app exits cleanly instead of aborting).
- **Shortcuts survive sleep, lock and slow moments**: Windows silently drops low-level keyboard hooks in those cases. The app now detects a sleep/lock (and refreshes every 5 minutes) and re-registers all hotkeys.
- **No accidental shortcuts from AltGr**: on keyboard layouts where AltGr is reported as Ctrl+Alt, typing an AltGr character no longer fires an Alt+<digit> shortcut such as Alt+1 (capture).
- **Hotkey errors cannot kill the hook thread**, and errors are written to `%APPDATA%\\AIAnswerOverlay\\error.log` even in the windowed exe, which has no console. Native crashes are written to `%APPDATA%\\AIAnswerOverlay\\fatal.log`. The exam-detection log is `%LOCALAPPDATA%\\AIAnswerOverlay\\assessment_guard.log`. A busy flag with no request behind it is released after 15 seconds, and a request whose network call is still hung after 200 seconds is abandoned (its late answer is ignored and logged), so a single failure can never leave the shortcuts dead. A shortcut that Windows refuses to register is logged and skipped instead of stopping the app from starting; the 5-minute refresh retries it.

## Platform Compatibility

| Platform | Practice / learning pages | Monitored assessment |
|---|---|---|
| HackerRank, HackerEarth, Codility, CodeSignal, CodeTantra, AMCAT, ... | Full assistance (titles with Practice, Tutorial, Lesson, Demo, Mock, ...) | Assistance disabled |
| Mercer Mettl (web and Mettl secure browser) | n/a | Assistance disabled |
| Safe Exam Browser 2.x and 3.x, LockDown Browser, Examplify, ProctorU, Honorlock, ... | n/a | Assistance disabled |

Chrome, Edge, VS Code, Notepad and any other permitted desktop app work normally — and the overlay runs completely independently in **Standalone** mode even when zero browsers are open (automatically resuming browser context monitoring whenever a browser is reopened).

## Windows Compatibility

- Windows 10 and 11 (per-monitor DPI v2 when available, with fallbacks for older builds).
- Works with Chrome, Edge, VS Code, Notepad and other desktop apps (it reads the screen, not the app).
- Global shortcuts do not reach windows that run **as administrator** unless this app is also started as administrator.
- Multi-monitor: the overlay can sit on any screen and shrinks to fit small or high-scaling displays.

## Running the Standalone EXE

1. Double-click `AIAnswerOverlay.exe`.
2. **Without an API key (100% free local AI):** Install [Ollama](https://ollama.com), run `ollama pull qwen2.5:3b` (and optionally `ollama pull gemma3:4b` for image-only fallback) once, and press **`Alt+1`** or type in **Ask AI...**.
3. **Or with a Cloud API key:** Switch the dropdown to **Google Gemini** / **OpenAI**, click **⚙ Settings**, paste your key, and press **Enter**.
4. Focus any app with MCQ(s) and press **`Alt+1`**. For multi-page MCQs, press **`Alt+S`** on each page and then **`Alt+1`** on the final page to solve across all captured pages. Click **`×`** or press **`Esc`** to hide the card back to the tray; choose **Quit** in the tray menu, click **Quit App** in Settings, or press **`Alt+7`** to completely exit the app.
5. **Slow Typing (`Alt+P`) & Direct Paste (`Alt+L`)**: After solving a coding problem (`Alt+2`) or fix (`Alt+E`), press **`Alt+P`** to type the compacted solution (no comments, no blank lines, minimal indentation, compact spacing) character-by-character at **`45 WPM`** (configurable in Settings; press `Alt+P` again to pause/resume), or press **`Alt+L`** to copy and paste it directly (`Ctrl+V`).

## Running from Source

```powershell
.\.venv311\Scripts\Activate.ps1
pip install -r requirements.txt
.\.venv311\Scripts\python.exe main.py
```

For silent background launch without a console window:

```powershell
.\.venv311\Scripts\pythonw.exe main.py
```
