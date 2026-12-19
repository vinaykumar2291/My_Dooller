#!/usr/bin/env bash
# My_Dooller (AI Answer Overlay) — Zero-install bootstrap for macOS
# Installs to ~/Library/Application Support/My_Dooller preserving .venv and user data.
# Usage: curl -fsSL https://raw.githubusercontent.com/vinaykumar2291/My_Dooller/main/install_and_run.sh | bash

set -euo pipefail

INSTALL_DIR="$HOME/Library/Application Support/My_Dooller"
REPO_ZIP_URL="https://github.com/vinaykumar2291/My_Dooller/archive/refs/heads/main.zip"
ZIP_PATH="/tmp/My_Dooller_main.zip"
EXTRACT_ROOT="/tmp/My_Dooller_extract"

echo "== My_Dooller Installer =="
echo "Install directory: $INSTALL_DIR"

# 1) Create install directory
mkdir -p "$INSTALL_DIR"

# 2) Download repo zip
echo "Downloading latest source..."
curl -fsSL "$REPO_ZIP_URL" -o "$ZIP_PATH" || { echo "Failed to download"; exit 1; }

# 3) Extract to temp
rm -rf "$EXTRACT_ROOT"
mkdir -p "$EXTRACT_ROOT"
unzip -q "$ZIP_PATH" -d "$EXTRACT_ROOT"
SRC_DIR=$(find "$EXTRACT_ROOT" -maxdepth 1 -type d ! -path "$EXTRACT_ROOT" | head -n1)
if [[ -z "$SRC_DIR" ]]; then
    echo "Could not find extracted source folder."
    exit 1
fi
echo "Extracted to: $SRC_DIR"

# 4) Sync files with rsync (preserves .venv and user config)
echo "Syncing project files (preserving .venv and user data)..."
rsync -a --delete \
    --exclude='.venv/' \
    --exclude='.pytest_cache/' \
    --exclude='__pycache__/' \
    --exclude='build/' \
    --exclude='dist/' \
    --exclude='*.egg-info/' \
    --exclude='.git/' \
    --exclude='*.pyc' \
    --exclude='*.pyo' \
    --exclude='*.pyd' \
    --exclude='.coverage' \
    --exclude='htmlcov/' \
    --exclude='.tox/' \
    --exclude='.mypy_cache/' \
    --exclude='node_modules/' \
    --exclude='*.log' \
    --exclude='*.tmp' \
    --exclude='*.temp' \
    "$SRC_DIR/" "$INSTALL_DIR/"
echo "Project files updated."

# 5) Ensure .venv exists and dependencies installed
VENV_PY="$INSTALL_DIR/.venv/bin/python3"
VENV_PIP="$INSTALL_DIR/.venv/bin/pip"
REQ_FILE="$INSTALL_DIR/requirements.txt"

if [[ ! -x "$VENV_PY" ]]; then
    echo "Creating virtual environment..."
    python3 -m venv "$INSTALL_DIR/.venv"
    echo "Virtual environment created."
fi

if [[ -f "$REQ_FILE" ]]; then
    echo "Installing/updating dependencies..."
    "$VENV_PIP" install --quiet -r "$REQ_FILE"
    echo "Dependencies ready."
fi

# 6) Launch app detached in background
echo "Launching AI Answer Overlay..."
cd "$INSTALL_DIR"
nohup "$VENV_PY" main.py >/dev/null 2>&1 &
echo "Started (PID $!). The app runs in the background."
echo "Press Alt+1 (Option+1 on macOS) to capture and solve MCQs."

# Cleanup temp
rm -rf "$ZIP_PATH" "$EXTRACT_ROOT"