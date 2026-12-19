#!/usr/bin/env bash
# Cross-platform launcher setup for AI Answer Overlay (macOS/Linux native bash version)
# Compatible with setup_ps_link.ps1 - run either one.

set -euo pipefail

# ─── Configuration ────────────────────────────────────────────────────────
PROJECT_PATH="${1:-$(pwd)}"
MODE="${2:-Shortcut}"  # Shortcut, Symlink, Both
DRY_RUN=false
FORCE=false
CREDIT_RESET=false

# Parse args
for arg in "$@"; do
    case $arg in
        -DryRun|--dry-run) DRY_RUN=true ;;
        -Force|--force) FORCE=true ;;
        -CreditReset|--credit-reset) CREDIT_RESET=true ;;
        -ProjectPath|--project-path) shift; PROJECT_PATH="$1" ;;
        -Mode|--mode) shift; MODE="$1" ;;
    esac
done

# ─── Helpers ──────────────────────────────────────────────────────────────
log() { echo -e "[\033[1;32mINFO\033[0m] ✅ $*"; }
warn() { echo -e "[\033[1;33mWARN\033[0m] ⚠️  $*"; }
error() { echo -e "[\033[1;31mERROR\033[0m] ❌ $*"; exit 1; }

detect_os() {
    case "$(uname -s)" in
        Darwin) echo "macOS" ;;
        Linux)  echo "Linux" ;;
        CYGWIN*|MINGW*|MSYS*) echo "Windows" ;;
        *) echo "Unknown" ;;
    esac
}

get_project_root() {
    local path="$1"
    path="$(cd "$path" && pwd -P)"
    [[ -f "$path/main.py" ]] || error "main.py not found in $path. Is this the correct project directory?"
    echo "$path"
}

get_appdata_dir() {
    local app_name="AIAnswerOverlay"
    local os="$(detect_os)"
    case "$os" in
        Windows) echo "${LOCALAPPDATA:-$APPDATA}/$app_name" ;;
        macOS)   echo "$HOME/Library/Application Support/$app_name" ;;
        *)       echo "${XDG_DATA_HOME:-$HOME/.local/share}/$app_name" ;;
    esac
}

get_desktop_dir() {
    local os="$(detect_os)"
    case "$os" in
        Windows) echo "$(cmd.exe /c "echo %USERPROFILE%\Desktop" 2>/dev/null | tr -d '\r')" ;;
        macOS)   echo "$HOME/Desktop" ;;
        *)       echo "$HOME/Desktop" ;;
    esac
}

get_user_bin_dir() {
    local os="$(detect_os)"
    case "$os" in
        Windows) echo "$HOME/bin" ;;
        *)       echo "$HOME/.local/bin" ;;
    esac
}

ensure_dir() {
    [[ -d "$1" ]] || { $DRY_RUN || mkdir -p "$1"; log "Create directory: $1"; }
}

# ─── Credit System Initialization ────────────────────────────────────────
init_credit_system() {
    local appdata_dir="$1"
    local reset="$2"
    local credits_file="$appdata_dir/credits.json"

    ensure_dir "$appdata_dir"

    if [[ "$reset" == "true" || ! -f "$credits_file" ]]; then
        local state='{
  "total_credits": 10,
  "used_credits": 0,
  "remaining": 10,
  "last_updated": "'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"'",
  "history": []
}'
        if [[ "$DRY_RUN" == "false" ]]; then
            echo "$state" > "$credits_file"
        fi
        log "Initialized demo credits: 10/10 at $credits_file"
    else
        local remaining=$(jq -r '.remaining' "$credits_file" 2>/dev/null || echo "10")
        local total=$(jq -r '.total_credits' "$credits_file" 2>/dev/null || echo "10")
        log "Existing credits found: $remaining/$total remaining"
        if [[ "$reset" == "true" ]]; then
            local state='{
  "total_credits": 10,
  "used_credits": 0,
  "remaining": 10,
  "last_updated": "'"$(date -u +%Y-%m-%dT%H:%M:%SZ)"'",
  "history": []
}'
            if [[ "$DRY_RUN" == "false" ]]; then
                echo "$state" > "$credits_file"
            fi
            log "Demo credits RESET to 10/10"
        fi
    fi
}

# ─── macOS .command Launcher ─────────────────────────────────────────────
create_macos_launcher() {
    local project_root="$1"
    local desktop_dir="$2"
    local force="$3"

    local launcher_path="$desktop_dir/AI Answer Overlay.command"
    [[ -f "$launcher_path" && "$force" != "true" ]] && { warn "Launcher exists (use -Force to overwrite): $launcher_path"; return; }
    [[ "$DRY_RUN" == "true" ]] && { log "[DryRun] Would create .command launcher: $launcher_path"; return; }

    cat > "$launcher_path" <<'EOF'
#!/bin/bash
# AI Answer Overlay Launcher (macOS)
cd "__PROJECT_ROOT__"
if command -v pwsh &> /dev/null; then
    exec pwsh -NoProfile -ExecutionPolicy Bypass -Command "& { ./run_app.ps1 }"
else
    echo "PowerShell (pwsh) not found."
    echo "Install with: brew install --cask powershell"
    read -p "Press Enter to exit..."
    exit 1
fi
EOF
    sed -i '' "s|__PROJECT_ROOT__|$project_root|g" "$launcher_path"
    chmod +x "$launcher_path"
    log "Created Desktop .command launcher: $launcher_path"
}

# ─── macOS Symlink / CLI Wrapper ─────────────────────────────────────────
create_macos_symlink() {
    local project_root="$1"
    local user_bin_dir="$2"
    local force="$3"

    ensure_dir "$user_bin_dir"
    local wrapper_path="$user_bin_dir/ai-overlay"
    [[ -f "$wrapper_path" && "$force" != "true" ]] && { warn "Wrapper exists (use -Force to overwrite): $wrapper_path"; return; }
    [[ "$DRY_RUN" == "true" ]] && { log "[DryRun] Would create CLI wrapper: $wrapper_path"; return; }

    cat > "$wrapper_path" <<EOF
#!/bin/bash
# AI Answer Overlay CLI wrapper
cd "$project_root"
exec pwsh -NoProfile -ExecutionPolicy Bypass -Command "& { ./run_app.ps1 }"
EOF
    chmod +x "$wrapper_path"
    log "Created CLI wrapper: $wrapper_path"

    # Add to ~/.zshrc PATH if not present
    local zshrc="$HOME/.zshrc"
    local path_line='export PATH="$HOME/.local/bin:$PATH"'
    if [[ -f "$zshrc" ]] && ! grep -q '\.local/bin' "$zshrc"; then
        echo -e "\n$path_line" >> "$zshrc"
        log "Added $user_bin_dir to PATH in ~/.zshrc (run 'source ~/.zshrc')"
    fi
}

# ─── Windows Shortcut (via pwsh) ─────────────────────────────────────────
create_windows_shortcut() {
    local project_root="$1"
    local desktop_dir="$2"
    local force="$3"

    local shortcut_path="$desktop_dir/AI Answer Overlay.lnk"
    [[ -f "$shortcut_path" && "$force" != "true" ]] && { warn "Shortcut exists (use -Force to overwrite): $shortcut_path"; return; }
    [[ "$DRY_RUN" == "true" ]] && { log "[DryRun] Would create shortcut: $shortcut_path"; return; }

    # Use pwsh to create the shortcut via COM
    pwsh -NoProfile -Command "
        \$shell = New-Object -ComObject WScript.Shell
        \$shortcut = \$shell.CreateShortcut('$shortcut_path')
        \$shortcut.TargetPath = (Get-Command pwsh.exe).Source
        \$shortcut.Arguments = \"-NoProfile -ExecutionPolicy Bypass -Command \\\"cd '$project_root'; .\run_app.ps1\\\"\"
        \$shortcut.WorkingDirectory = '$project_root'
        \$shortcut.Description = 'AI Answer Overlay (Demo Mode: 10 credits)'
        \$shortcut.Save()
    "
    log "Created Desktop shortcut: $shortcut_path"
}

# ─── Windows CMD Shim ────────────────────────────────────────────────────
create_windows_shim() {
    local project_root="$1"
    local user_bin_dir="$2"
    local force="$3"

    ensure_dir "$user_bin_dir"
    local shim_path="$user_bin_dir/ai-overlay.cmd"
    [[ -f "$shim_path" && "$force" != "true" ]] && { warn "Shim exists (use -Force to overwrite): $shim_path"; return; }
    [[ "$DRY_RUN" == "true" ]] && { log "[DryRun] Would create shim: $shim_path"; return; }

    cat > "$shim_path" <<EOF
@echo off
cd /d "%~dp0\..\$project_root"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& { .\run_app.ps1 }"
EOF
    log "Created CMD shim: $shim_path"
}

# ─── Main ────────────────────────────────────────────────────────────────
OS="$(detect_os)"
log "Detected OS: $OS"
log "Project root: $PROJECT_PATH"

PROJECT_ROOT="$(get_project_root "$PROJECT_PATH")"
APPDATA_DIR="$(get_appdata_dir)"
DESKTOP_DIR="$(get_desktop_dir)"
USER_BIN_DIR="$(get_user_bin_dir)"

log "App data dir: $APPDATA_DIR"
log "Desktop dir:  $DESKTOP_DIR"
log "User bin dir: $USER_BIN_DIR"

# Initialize credit system
init_credit_system "$APPDATA_DIR" "$CREDIT_RESET"

# Platform-specific actions
case "$OS" in
    macOS)
        if [[ "$MODE" == "Shortcut" || "$MODE" == "Both" ]]; then
            create_macos_launcher "$PROJECT_ROOT" "$DESKTOP_DIR" "$FORCE"
        fi
        if [[ "$MODE" == "Symlink" || "$MODE" == "Both" ]]; then
            create_macos_symlink "$PROJECT_ROOT" "$USER_BIN_DIR" "$FORCE"
        fi
        ;;
    Linux)
        if [[ "$MODE" == "Shortcut" || "$MODE" == "Both" ]]; then
            create_macos_launcher "$PROJECT_ROOT" "$DESKTOP_DIR" "$FORCE"
        fi
        if [[ "$MODE" == "Symlink" || "$MODE" == "Both" ]]; then
            create_macos_symlink "$PROJECT_ROOT" "$USER_BIN_DIR" "$FORCE"
        fi
        ;;
    Windows)
        if [[ "$MODE" == "Shortcut" || "$MODE" == "Both" ]]; then
            create_windows_shortcut "$PROJECT_ROOT" "$DESKTOP_DIR" "$FORCE"
        fi
        if [[ "$MODE" == "Symlink" || "$MODE" == "Both" ]]; then
            create_windows_shim "$PROJECT_ROOT" "$USER_BIN_DIR" "$FORCE"
        fi
        ;;
    *)
        error "Unsupported OS: $OS"
        ;;
esac

log "Setup complete!"
if [[ "$OS" == "Windows" && "$MODE" =~ ^(Symlink|Both)$ ]]; then
    log "Note: Restart your terminal/PowerShell for PATH changes to take effect."
fi
if [[ "$OS" == "macOS" && "$MODE" =~ ^(Symlink|Both)$ ]]; then
    log "Note: Run 'source ~/.zshrc' or restart Terminal for PATH changes to take effect."
fi