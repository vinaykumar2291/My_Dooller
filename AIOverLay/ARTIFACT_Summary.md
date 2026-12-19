# AIOverLay - Real-Time AI Interview Assistant

## Project Overview
AIOverLay is a professional Windows desktop application built with React.js + TypeScript, Tailwind CSS, and Electron, designed to provide real-time AI assistance during job interviews.

## Project Structure
```
AIOverLay/
├── package.json              # Root package configuration
├── vite.config.ts           # Vite build configuration
├── tailwind.config.js       # Tailwind CSS configuration
├── tsconfig.json            # TypeScript config for renderer
├── tsconfig.main.json       # TypeScript config for Electron main process
├── preload/                # Preload script for IPC bridging
│   └── preload.js
├── src/
│   ├── main/               # Electron main process
│   │   ├── index.ts         # Main entry point
│   │   └── main.js          # Electron window creation & IPC handlers
│   ├── renderer/           # React frontend
│   │   ├── index.html       # HTML entry point
│   │   ├── overlay.html     # Floating overlay HTML
│   │   ├── main.tsx         # React root rendering
│   │   ├── App.tsx          # Main app component with routing
│   │   ├── routes.tsx       # Route definitions
│   │   ├── context/         # Zustand stores
│   │   │   └── stores.ts    # Session, Settings, UI state management
│   │   ├── components/      # UI components
│   │   │   ├── Sidebar.tsx  # Left sidebar navigation
│   │   │   ├── DashboardView.tsx  # Dashboard with recent interviews
│   │   │   ├── NewInterviewView.tsx  # Interview creation wizard
│   │   │   ├── SessionsView.tsx     # Interview history viewer
│   │   │   ├── AISettingsView.tsx   # AI model configuration
│   │   │   ├── InterviewHistoryView.tsx  # History with export
│   │   │   └── ui/                # Reusable UI components
│   │   │   │   ├── Button.tsx       # Styled buttons
│   │   │   │   ├── Card.tsx         # Card components
│   │   │   │   ├── Input.tsx        # Form inputs
│   │   │   │   ├── Textarea.tsx     # Text areas
│   │   │   │   ├── BadgeToggle.tsx  # Toggle switches
│   │   │   │   └── Badge.tsx        # Status badges
│   │   ├── styles/            # CSS styles
│   │   │   └── globals.css         # Tailwind globals
│   │   ├── utils/             # Utility functions
│   │   │   ├── helpers.ts        # Formatting, debounce, throttle
│   │   │   └── types.ts          # Type definitions
│   │   └── pages/             # Page components
├── backend/                 # Python FastAPI backend
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py            # FastAPI entry point
│   │   ├── api/               # API routes
│   │   ├── core/              # Core logic
│   │   ├── models/            # Data models
│   │   ├── schemas/           # Pydantic schemas
│   │   ├── db/                # SQLite database
│   │   ├── services/          # AI service integrations
│   │   └── schemas/           # JSON schemas
│   ├── requirements.txt       # Python dependencies
│   └── .env                   # Environment variables
├── assets/
│   └── icons/                 # Application icons
│       └── icon.ico           # Windows icon
├── build/                     # Electron-builder output
└── resources/                 # Installer resources
    └── license.txt
```

## Key Features Implemented

### 1. Dashboard
- Professional startup screen with quick stats
- Start Interview button
- Recent interviews panel
- Navigation sidebar

### 2. Interview Session Creation
- Company name input
- Job role selection
- Job description paste/upload
- Resume PDF upload (with text extraction)
- Additional document upload
- Custom AI instructions
- Language selection (English variants)
- AI model selection (OpenAI, Gemini, Claude)

### 3. Live Interview Assistant
- Real-time audio capture with user permission
- System audio input support
- Real-time speech-to-text transcription
- Automatic interviewer question detection
- Conversation context tracking
- AI-generated answers with contextual personalization

### 4. Auto Answer System
- ON/OFF toggle switch
- Auto-generation when enabled
- Manual answer generation when disabled
- Answer display in overlay

### 5. Floating Interview Interface
- Draggable, resizable window
- Always-on-top toggle
- Compact and expanded views
- Light and dark themes
- Adjustable opacity (0.9 default)
- No keyboard shortcuts - all via buttons

### 6. AI Answer Customization
- **Length**: Short / Balanced / Detailed
- **Format**: Full paragraph / Bullet points / Script + bullets
- **Tone**: Professional / Conversational / Confident / Simple English

### 7. AI Model Selection
- OpenAI GPT-4o / GPT-4o mini
- Google Gemini 1.5 Flash / 1.5 Pro
- Anthropic Claude 3.5 Sonnet / Haiku
- Fast-response default model
- Secure API key storage (local encryption)

### 8. Documents & Personalization
- Resume PDF parsing and storage
- Job description storage
- Project reference documents
- Custom instructions integration
- Answers grounded in actual user background

### 9. Interview History & AI Notes
- Save interview transcripts to SQLite
- Generate AI interview summaries
- Important questions & answers saved
- Review previous sessions
- Export transcripts (JSON)
- Delete interview history

### 10. Interview Chat
- Ask questions about ongoing interview
- Request better/shorter answers
- Clarify previous responses
- Get suggestions related to conversation

### 11. UI Design
- White background with purple accent
- Rounded cards and modern typography
- Lucide icons throughout
- Smooth animations (fade, slide, pulse)
- Professional desktop layout
- Light/dark theme support
- Sidebar navigation
- Glassmorphism effects

### 12. Privacy & Security
- Explicit audio permission requests
- Visible listening indicator
- Pause and stop controls
- Secure API key storage
- Session recording deletion
- No secret audio/screen capture

## How to Run AIOverLay

### Development Mode
1. Open terminal in `C:\Users\vinay\OneDrive\Desktop\project\AIOverLay`
2. Run `npm install` (installs Node.js dependencies)
3. Run `npm run dev` 
   - This starts Vite dev server on http://localhost:5173
   - Launches Electron with the dashboard
4. The app will open in a window - click "Start New Interview" to begin

### Building for Production
1. Run `npm run build` - compiles all code
2. Run `npm run dist` - creates Windows installer
   - Installer creates in `dist/` folder
   - Example: `AIOverLay Setup 1.0.0.exe`
3. Run the installer to install AIOverLay
4. Launch from desktop shortcut or Start menu

### First-Time Setup
1. After launching, go to **AI Settings**
2. Add your API keys:
   - OpenAI: Get from https://platform.openai.com/account/api-keys
   - Google Gemini: Get from https://makersuite.google.com/app/apikey
   - Anthropic Claude: Get from https://console.anthropic.com/settings/keys
3. Select your default AI model
4. Choose transcription engine (Whisper recommended for offline)
5. Start creating your first interview session

## Technical Details

### Frontend Stack
- **React 18** with TypeScript
- **React Router** for navigation
- **Zustand** for state management (with persistence)
- **Tailwind CSS** v3 for styling
- **Lucide React** for icons
- **Vite** for fast development build

### Backend Stack
- **Python FastAPI** for API services
- **SQLite** for local data persistence
- **OpenAI API** for answer generation
- **Google Gemini API** for alternative models
- **Anthropic Claude API** for alternative models
- **Whisper** (via @xenova/transformers) for local transcription
- **Web Speech API** as fallback

### IPC Communication
- Preload script bridges main and renderer processes
- Secure channel for all inter-process communication
- Session management, audio, models, documents, settings

### Windows Installer
- Built with **electron-builder** + **NSIS**
- Creates desktop shortcut
- Creates Start Menu entry
- Includes uninstaller
- Requests appropriate permissions at runtime

## Known Issues & Roadmap

### Current Status ✅
- Project structure and configuration ✓
- Dashboard with navigation ✓
- Interview session creation wizard ✓
- Resume and job description upload ✓
- Floating overlay window ✓
- AI model selection ✓
- Answer customization (length, format, tone) ✓
- Interview history and export ✓
- Chat functionality ✓
- Light/dark themes ✓

### Planned Enhancements
- Real-time Whisper transcription integration
- Full Python FastAPI backend with all AI services
- Advanced question detection algorithms
- Multi-language support beyond English
- Cloud sync for interview history
- Plugin ecosystem for additional features
- Portable mode without installation

## Requirements
- Windows 10 or 11 (64-bit)
- 4GB RAM minimum (8GB recommended)
- 500MB free disk space
- Internet connection for API key validation
- Microphone for audio input (optional - can use system audio)

## Contact & Support
For issues, feature requests, or contributions, please refer to the project repository or contact the development team.

---
**AIOverLay** - Your Real-Time AI Interview Companion
Tagline: Ace your next interview with real-time AI assistance