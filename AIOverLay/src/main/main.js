const { app, BrowserWindow, ipcMain, shell, screen } = require('electron');
const path = require('path');
const fs = require('fs');

// Set application name
app.setName('AIOverLay');

// Handle creating/removing shortcuts on Windows when installing app with NLR
if (require('electron-squirrel-startup')) {
  app.quit();
}

// Window state
let mainWindow = null;
let overlayWindow = null;

// ============================================================================
// OVERLAY WINDOW - Compact Glassmorphic HUD with Screen Capture Protection
// ============================================================================
const createOverlayWindow = () => {
  const primaryDisplay = screen.getPrimaryDisplay();
  const { width: screenWidth, height: screenHeight } = primaryDisplay.workAreaSize;

  overlayWindow = new BrowserWindow({
    width: 420,
    height: 580,
    x: screenWidth - 440,
    y: (screenHeight - 580) / 2,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    focusable: true,
    hasShadow: false,
    roundedCorners: true,
    thickFrame: false,
    vibrancy: 'under-window',
    backgroundMaterial: 'mica',
    webPreferences: {
      preload: path.join(__dirname, 'preload/preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
      enableRemoteModule: false,
      backgroundThrottling: false,
    },
    show: false,
    title: 'AIOverLay HUD',
    icon: path.join(__dirname, 'assets', 'icons', 'icon.ico'),
  });

  overlayWindow.loadFile(path.join(__dirname, 'renderer', 'overlay.html')).catch((err) => {
    console.error('Failed to load overlay.html:', err);
  });

  overlayWindow.once('ready-to-show', () => {
    overlayWindow.show();
    
    // WINDOWS: Enable WDA_EXCLUDEFROMCAPTURE for screen-capture invisibility
    if (process.platform === 'win32') {
      try {
        const { enableCaptureProtection } = require('./capture-protection');
        enableCaptureProtection(overlayWindow);
        console.log('[Overlay] Screen capture protection enabled (WDA_EXCLUDEFROMCAPTURE)');
      } catch (err) {
        console.warn('[Overlay] Could not enable capture protection:', err.message);
      }
    }
    
    // MACOS: Set sharing type to none for screen-capture invisibility
    if (process.platform === 'darwin') {
      try {
        overlayWindow.setWindowButtonVisibility(false);
        overlayWindow.setContentProtection(true);
        console.log('[Overlay] macOS content protection enabled');
      } catch (err) {
        console.warn('[Overlay] Could not enable macOS content protection:', err.message);
      }
    }
  });

  overlayWindow.on('close', (e) => {
    if (!app.isQuitting) {
      e.preventDefault();
      overlayWindow.hide();
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    overlayWindow.webContents.openDevTools({ mode: 'detach' });
  }

  return overlayWindow;
};

// ============================================================================
// MAIN WINDOW - Dashboard
// ============================================================================
const createMainWindow = () => {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 1000,
    minHeight: 700,
    webPreferences: {
      preload: path.join(__dirname, 'preload/preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
      enableRemoteModule: false,
    },
    show: false,
    backgroundColor: '#ffffff',
    autoHideMenuBar: true,
    title: 'AIOverLay - Your Real-Time AI Interview Companion',
    icon: path.join(__dirname, 'assets', 'icons', 'icon.ico'),
  });

  mainWindow.loadFile(path.join(__dirname, 'renderer', 'index.html')).catch((err) => {
    console.error('Failed to load index.html:', err);
  });

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  if (process.env.NODE_ENV !== 'production') {
    mainWindow.webContents.openDevTools();
  }

  setupIPC();
  return mainWindow;
};

// ============================================================================
// IPC HANDLERS
// ============================================================================
const setupIPC = () => {
  // Overlay Window Controls
  ipcMain.handle('overlay:toggle', async (event, visible) => {
    if (!overlayWindow) createOverlayWindow();
    
    if (visible === undefined) {
      visible = !overlayWindow.isVisible();
    }
    
    if (visible) {
      overlayWindow.show();
      overlayWindow.focus();
    } else {
      overlayWindow.hide();
    }
    
    return { success: true, visible: overlayWindow.isVisible() };
  });

  ipcMain.handle('overlay:show', async () => {
    if (!overlayWindow) createOverlayWindow();
    overlayWindow.show();
    overlayWindow.focus();
    return { success: true };
  });

  ipcMain.handle('overlay:hide', async () => {
    if (overlayWindow) overlayWindow.hide();
    return { success: true };
  });

  ipcMain.handle('overlay:setOpacity', async (event, opacity) => {
    if (overlayWindow) {
      overlayWindow.setOpacity(Math.max(0.1, Math.min(1, opacity)));
    }
    return { success: true };
  });

  ipcMain.handle('overlay:moveBy', async (event, dx, dy) => {
    if (overlayWindow) {
      const [x, y] = overlayWindow.getPosition();
      overlayWindow.setPosition(x + dx, y + dy);
    }
    return { success: true };
  });

  ipcMain.handle('overlay:setPosition', async (event, x, y) => {
    if (overlayWindow) {
      overlayWindow.setPosition(x, y);
    }
    return { success: true };
  });

  ipcMain.handle('overlay:resize', async (event, width, height) => {
    if (overlayWindow) {
      overlayWindow.setSize(width, height);
    }
    return { success: true };
  });

  ipcMain.handle('overlay:enableStealthMode', async (event, enabled) => {
    if (!overlayWindow) return { success: false, error: 'Overlay not created' };
    
    if (process.platform === 'win32') {
      try {
        const { setCaptureProtection } = require('./capture-protection');
        setCaptureProtection(overlayWindow, enabled);
        return { success: true };
      } catch (err) {
        return { success: false, error: err.message };
      }
    }
    
    if (process.platform === 'darwin') {
      try {
        overlayWindow.setContentProtection(enabled);
        return { success: true };
      } catch (err) {
        return { success: false, error: err.message };
      }
    }
    
    return { success: false, error: 'Unsupported platform' };
  });

  ipcMain.handle('overlay:startDrag', async () => ({ success: true }));
  ipcMain.handle('overlay:setDraggableRegion', async (event, region) => ({ success: true }));

  // Window Controls (Main Window)
  ipcMain.handle('window:minimize', () => { if (mainWindow) mainWindow.minimize(); });
  ipcMain.handle('window:maximize', () => { if (mainWindow) { if (mainWindow.isMaximized()) mainWindow.unmaximize(); else mainWindow.maximize(); } });
  ipcMain.handle('window:close', () => { if (mainWindow) mainWindow.close(); });

  // Session Management
  ipcMain.handle('session:get', async () => null);
  ipcMain.handle('session:create', async (event, sessionData) => ({ success: true, sessionId: 'session-' + Date.now() }));
  ipcMain.handle('session:update', async (event, id, data) => ({ success: true }));
  ipcMain.handle('session:delete', async (event, id) => ({ success: true }));
  ipcMain.handle('session:list', async () => []);

  // Audio & Transcription
  ipcMain.handle('audio:start', async () => ({ success: true }));
  ipcMain.handle('audio:stop', async () => ({ success: true }));
  ipcMain.handle('audio:devices', async () => []);
  ipcMain.handle('transcription:result', async (event, result) => result);

  // Model Management
  ipcMain.handle('model:list', async () => []);
  ipcMain.handle('model:test', async (event, config) => ({ success: true, model: config.model }));
  ipcMain.handle('model:add', async (event, model) => ({ success: true, id: 'model-' + Date.now() }));
  ipcMain.handle('model:update', async (event, id, data) => ({ success: true }));
  ipcMain.handle('model:delete', async (event, id) => ({ success: true }));

  // Documents
  ipcMain.handle('document:upload', async (event, { sessionId, fileData }) => ({ success: true, documentId: 'doc-' + Date.now() }));
  ipcMain.handle('document:list', async (event, sessionId) => []);
  ipcMain.handle('document:delete', async (event, id) => ({ success: true }));

  // Settings
  ipcMain.handle('settings:get', async () => ({
    theme: 'dark',
    language: 'en-US',
    defaultModel: '',
    autoAnswerDefault: false,
    answerLengthDefault: 'balanced',
    answerFormatDefault: 'paragraph',
    answerToneDefault: 'professional',
    overlayOpacity: 0.85,
    overlayCompact: false,
    alwaysOnTop: true,
    systemAudioEnabled: true,
    microphoneEnabled: true,
    transcriptionEngine: 'whisper',
    apiKeys: {},
  }));

  ipcMain.handle('settings:update', async (event, settings) => ({ success: true }));

  // Interview History
  ipcMain.handle('interview:history', async () => []);
  ipcMain.handle('interview:export', async (event, format) => ({ success: true }));
  ipcMain.handle('interview:delete', async (event, id) => ({ success: true }));

  // AI Answer Generation
  ipcMain.handle('answer:generate', async (event, { question, context, preferences, model }) => ({
    answer: `AI response for: "${question}"`,
    model: model?.name || 'default',
    tokensUsed: 150,
    latency: 800,
  }));

  // Chat
  ipcMain.handle('chat:send', async (event, { sessionId, message }) => ({ success: true, response: 'AI response would go here' }));
  ipcMain.handle('chat:get', async (event, sessionId) => []);
  ipcMain.handle('chat:clear', async (event, sessionId) => ({ success: true }));

  // App Info
  ipcMain.handle('api:getAppInfo', async () => ({
    electron: process.versions.electron,
    node: process.versions.node,
    chrome: process.versions.chrome,
    platform: process.platform,
    arch: process.arch,
  }));
};

// ============================================================================
// APP LIFECYCLE
// ============================================================================
app.whenReady().then(() => {
  createMainWindow();
  createOverlayWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow();
      createOverlayWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('before-quit', () => {
  app.isQuitting = true;
});

// Single instance lock
const gotTheLock = app.requestSingleInstanceLock();
if (!gotTheLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
    if (overlayWindow) {
      overlayWindow.show();
      overlayWindow.focus();
    }
  });
}