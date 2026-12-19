const { contextBridge, ipcRenderer } = require('electron');

// Protected API that will be exposed to renderer process
contextBridge.exposeInMainWorld('aiOverlay, {
  // Session management
  session: {
    get: () => ipcRenderer.invoke('session:get'),
    create: (data) => ipcRenderer.invoke('session:create', data),
    update: (id, data) => ipcRenderer.invoke('session:update', id, data),
    delete: (id) => ipcRenderer.invoke('session:delete', id),
    list: () => ipcRenderer.invoke('session:list'),
  },

  // Audio/Transcription
  audio: {
    start: () => ipcRenderer.invoke('audio:start'),
    stop: () => ipcRenderer.invoke('audio:stop'),
    getDevices: () => ipcRenderer.invoke('audio:devices'),
  },

  // AI Model management
  models: {
    list: () => ipcRenderer.invoke('model:list'),
    test: (config) => ipcRenderer.invoke('model:test', config),
    add: (model) => ipcRenderer.invoke('model:add', model),
    update: (id, data) => ipcRenderer.invoke('model:update', id, data),
    delete: (id) => ipcRenderer.invoke('model:delete', id),
  },

  // Document management
  documents: {
    upload: (sessionId, fileData) => ipcRenderer.invoke('document:upload', sessionId, fileData),
    list: (sessionId) => ipcRenderer.invoke('document:list', sessionId),
    delete: (id) => ipcRenderer.invoke('document:delete', id),
  },

  // Settings
  settings: {
    get: () => ipcRenderer.invoke('settings:get'),
    update: (settings) => ipcRenderer.invoke('settings:update', settings),
  },

  // Interview history
  interviewHistory: {
    get: () => ipcRenderer.invoke('interview:history'),
    export: (format) => ipcRenderer.invoke('interview:export', format),
    delete: (id) => ipcRenderer.invoke('interview:delete', id),
  },

  // Overlay control
  overlay: {
    toggle: (visible) => ipcRenderer.invoke('overlay:toggle', visible),
    resize: (width, height) => ipcRenderer.invoke('overlay:resize', width, height),
    move: (x, y) => ipcRenderer.invoke('overlay:move', x, y),
    setOpacity: (opacity) => ipcRenderer.invoke('overlay:opacity', opacity),
    show: () => ipcRenderer.invoke('overlay:show'),
    hide: () => ipcRenderer.invoke('overlay:hide'),
  },

  // Window controls
  window: {
    minimize: () => ipcRenderer.invoke('window:minimize'),
    maximize: () => ipcRenderer.invoke('window:maximize'),
    close: () => ipcRenderer.invoke('window:close'),
  },

  // Chat functionality
  chat: {
    send: (sessionId, message) => ipcRenderer.invoke('chat:send', sessionId, message),
    get: (sessionId) => ipcRenderer.invoke('chat:get', sessionId),
    clear: (sessionId) => ipcRenderer.invoke('chat:clear', sessionId),
  },

  // API info
  api: {
    getAppInfo: () => {
      const { version } = process;
      return { electron: process.versions.electron, node: process.versions.node };
    },
    testConnection: (config) => ipcRenderer.invoke('model:test', config),
  },
});