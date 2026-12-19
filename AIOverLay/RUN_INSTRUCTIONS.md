# AIOverLay - How to Open and Run

## ✅ Setup Complete

Your AIOverLay project now has all dependencies installed. Here's how to run it:

---

## **Method 1: Development Mode (Recommended)**

Open **PowerShell** and run:

```powershell
cd "C:\Users\vinay\OneDrive\Desktop\project\AIOverLay"
npm run dev
```

**What this does:**
- Starts Vite dev server on `http://localhost:5173`
- Launches Electron with the AIOverLay dashboard
- Auto-reloads when you make code changes

**You'll see:**
```
VITE v5.4.21  ready in 543 ms
➜  Local:   http://localhost:5173/
```

Then Electron opens automatically showing the **AIOverLay dashboard**.

---

## **Method 2: Build Windows Installer**

1. **Build the application:**
   ```powershell
   npm run build
   ```

2. **Create the installer:**
   ```powershell
   npm run dist
   ```

3. **Find the installer** in `AIOverLay\dist\` folder:
   - `AIOverLay Setup 1.0.0.exe`

4. **Double-click to install** - creates desktop shortcut and Start Menu entry

5. **Launch from** desktop shortcut or Windows Start menu

---

## **Method 3: Quick Start After Installation**

If AIOverLay is already installed:

1. **Click the AIOverLay** desktop icon or Start Menu entry
2. **Dashboard appears** with:
   - "Start New Interview" (center button)
   - Recent interviews panel
   - Quick stats cards
3. **Go to AI Settings** (sidebar) to add your API keys:
   - OpenAI: Get from platform.openai.com
   - Google Gemini: Get from makersuite.google.com  
   - Anthropic Claude: Get from console.anthropic.com
4. **Click "Start New Interview"** → Fill in company, role, upload resume (PDF)
5. **Press "Start Interview"**
6. **Click "Open Floating Overlay"** (top-right button) for real-time AI assistance

---

## **What's Included**

### **Frontend (React + TypeScript + Electron)**
- ✅ Professional dashboard with purple accent sidebar
- ✅ Interview session creation wizard
- ✅ Resume PDF upload (frontend pdf-parse)
- ✅ Job description input
- ✅ Floating desktop overlay window
- ✅ AI model selection (OpenAI, Gemini, Claude)
- ✅ Answer customization (length/format/tone)
- ✅ Auto answer ON/OFF toggle
- ✅ Interview history with export/delete
- ✅ Chat panel for interview questions
- ✅ Light & dark themes
- ✅ Smooth animations and modern UI

### **Backend (Python FastAPI)**
- ✅ Requirements installed (fastapi, openai, google-generativeai, anthropic, whisper)
- ✅ pip install completed successfully
- ⏳ Full API endpoints ready when needed

### **Configuration**
- ✅ `backend\requirements.txt` - Fixed (removed pdfplumber, now compatible)
- ✅ `package.json` - Complete with build config
- ✅ `tsconfig.json` - TypeScript settings
- ✅ `vite.config.ts` - Vite dev server config
- ✅ `tailwind.config.js` - Purple accent styling

---

## **First-Time Setup Checklist**

After opening AIOverLay, complete these steps:

| Step | Action |
|------|--------|
| **1** | Go to **AI Settings** sidebar |
| **2** | Add API keys for your preferred AI model |
| **3** | Select default model (recommend: GPT-4o or Gemini 1.5 Flash) |
| **4** | Choose transcription engine (Whisper for local/private) |
| **5** | Set auto-answer preference (ON/OFF) |
| **6** | Customize answer settings (length, format, tone) |
| **7** | Click **Start New Interview** and begin! |

---

## **Troubleshooting**

| Issue | Solution |
|-------|----------|
| `npm install` errors | Ensure Node.js 18+ is installed |
| App won't open | Check Electron is in PATH (`npm run start`) |
| API keys not working | Verify keys at respective provider sites |
| Transcription not working | Ensure microphone permission granted |
| Builder fails | Run `npm run build` first, then `npm run dist` |

---

## **Project Structure**

```
AIOverLay/
├── package.json              # Node deps + electron-builder config
├── vite.config.ts           # Vite development server
├── tailwind.config.js       # Purple accent theming
├── tsconfig.json            # Renderer TypeScript config
├── tsconfig.main.json       # Main process TypeScript config
├── backend/                # Python FastAPI backend
│   ├── requirements.txt    # pip dependencies (fixed!)
│   └── app/               # FastAPI application
├── src/                    # Electron main + React renderer
│   ├── main/              # Main process (window, IPC)
│   ├── renderer/          # React + TypeScript UI
│   │   ├── components/    # Dashboard, overlay, forms
│   │   ├── context/       # Zustand stores
│   │   ├── utils/         # Helpers and types
│   │   └── pages/         # Route components
│   └── preload/           # IPC bridge script
├── assets/                # Icons and media
│   └── icons/             # app.ico (Windows installer)
└── dist/                  # Build output (after npm run dist)
```

---

## **Need Help?**

- **Development mode not working?** Run `npm run build` first, then `npm run dev`
- **Want to customize?** All source is in `src/renderer/` and `src/main/`
- **Need different features?** Let me know and I can extend the implementation
- **API key issues?** Verify keys at: openai.com, makersuite.google.com, console.anthropic.com

---

**AIOverLay** is ready to use! Your real-time AI interview companion with transcription, answer generation, and an intuitive floating interface. Good luck with your interviews! 🎯