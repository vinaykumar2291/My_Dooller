# AIOverLay Quick Launchers

## 📁 Files in This Folder

| File | Description | Best For |
|------|-------------|----------|
| **`START_INTERVIEW.bat`** | Batch file - shows console window | See startup logs |
| **`START_INTERVIEW.ps1`** | PowerShell script - cleaner UI | Normal use |
| **`START_INTERVIEW.vbs`** | VBScript - completely silent | No console window |
| **`CREATE_DESKTOP_SHORTCUT.ps1`** | Creates desktop shortcut | One-time setup |

---

## 🚀 **Quick Start (Easiest Way)**

### **Option 1: Create Desktop Shortcut (Recommended)**
1. Right-click **`CREATE_DESKTOP_SHORTCUT.ps1`** → **Run with PowerShell**
2. Click "Yes" when prompted
3. **Done!** You now have `AIOverLay - Interview Proctor` on your Desktop
4. **Just double-click it** anytime to start your interview

### **Option 2: Direct Double-Click**
1. Double-click **`START_INTERVIEW.bat`** (shows console)
   OR
2. Double-click **`START_INTERVIEW.ps1`** (may need "Run with PowerShell")
   OR
3. Double-click **`START_INTERVIEW.vbs`** (silent, no console)

---

## 🎯 **What Happens When You Double-Click**

1. **First time only**: Installs dependencies (1-2 minutes)
2. **Starts AIOverLay**: Opens dashboard at `http://localhost:5173`
3. **Electron window appears** automatically
4. **You're ready** for your interview!

---

## 📋 **Interview Workflow**

After the dashboard opens:
```
1. Click "Start New Interview" (big purple button)
2. Fill in:
   • Company name
   • Job role  
   • Paste job description OR upload PDF
   • Upload your resume (PDF)
3. Click "Start Interview"
4. Click "Open Floating Overlay" (top-right)
5. The overlay floats over Zoom/Teams/Meet
6. AI listens and gives you answers in real-time!
```

---

## ⚡ **Keyboard Shortcuts**

| Key | Action |
|-----|--------|
| **F11** | Toggle fullscreen (in Electron) |
| **Ctrl+Shift+I** | Open DevTools (debug) |
| **Ctrl+R** | Reload app |

---

## 🔧 **Troubleshooting**

| Problem | Solution |
|---------|----------|
| "Script execution disabled" | Run PowerShell as Admin: `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser` |
| Shortcut doesn't work | Right-click shortcut → Properties → check "Run as administrator" |
| "AIOverLay not found" | Make sure files are in: `C:\Users\vinay\OneDrive\Desktop\project\AIOverLay\` |
| Dependencies fail | Open PowerShell in AIOverLay folder → run `npm install` manually |
| White screen | Wait 10 seconds, or close and reopen |

---

## 📂 **File Locations**

```
AIOverLay/
├── START_INTERVIEW.bat          ← Double-click this (shows console)
├── START_INTERVIEW.ps1          ← Double-click this (cleaner)
├── START_INTERVIEW.vbs          ← Double-click this (silent)
├── CREATE_DESKTOP_SHORTCUT.ps1  ← Run ONCE to make desktop icon
├── package.json
├── src/
├── backend/
└── assets/icons/icon.ico        ← Used for shortcut icon
```

---

## 🎉 **That's It!**

**Just double-click `START_INTERVIEW.bat` or the desktop shortcut** and AIOverLay will launch automatically for your interview. No PowerShell commands needed!

---

*AIOverLay - Your Real-Time AI Interview Companion*  
*Tagline: Ace your next interview with real-time AI assistance*