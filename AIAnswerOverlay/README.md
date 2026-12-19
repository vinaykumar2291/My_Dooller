# AI Answer Overlay

A Windows system-tray desktop application that captures the primary screen on a global hotkey (`Alt+1` by default), sends the screenshot to the OpenAI Vision API, and displays the answer to any multiple-choice question in a floating translucent overlay card.

## Features

- **System Tray App**: Runs quietly in the background with `Settings`, `Test Capture`, `Pause` / `Resume`, and `Quit`.
- **Global Hotkey**: `Alt+1` (configurable in Settings) works even when another application is focused.
- **Clean Screen Capture**: Hides the overlay for `200` ms before capturing the primary monitor, resizes to max `1280` px width, and compresses as JPEG quality `80`.
- **Non-Stealing Floating Overlay**: Frameless, always-on-top translucent card with loading spinner, large answer text, optional short explanation, `Copy` / `Close` buttons, mouse dragging with remembered position, configurable auto-hide (`15` s default), and `Esc` dismissal.
- **Secure Settings**: Stores the OpenAI API key in Windows Credential Manager via `keyring`, plus model selection (`gpt-4o-mini` / `gpt-4o`), hotkey rebinding, auto-hide duration, `"Show explanation"` toggle, and `"Start with Windows"` toggle.

## Project Structure

- `main.py` — Application entry point, system tray icon/menu, and background worker orchestration
- `hotkey.py` — Global hotkey listener (`keyboard`) with dynamic re-binding and pause/resume
- `capture.py` — Primary monitor screenshot capture (`mss`) and JPEG compression (`Pillow`)
- `ai_client.py` — OpenAI Vision Chat Completions client and safe JSON response parsing
- `overlay.py` — Frameless, always-on-top translucent PyQt6 answer overlay card
- `settings.py` — Settings dialog, JSON preferences persistence, Windows startup toggle (`winreg`), and secure API key storage (`keyring`)
- `requirements.txt` — Python package dependencies

## Setup & Run

```powershell
.\.venv311\Scripts\Activate.ps1
pip install -r requirements.txt
.\.venv311\Scripts\python.exe main.py
```

For silent background launch without a console window:

```powershell
.\.venv311\Scripts\pythonw.exe main.py
```

Open **Settings** from the system tray icon to save your OpenAI API key securely in Windows Credential Manager (`keyring`).
