import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import type {
  InterviewSession,
  SessionStatus,
  TranscriptEntry,
  Question,
  Answer,
  AINote,
  ChatMessage,
  AIModel,
  AppSettings,
  Document,
  AnswerLength,
  AnswerFormat,
  AnswerTone,
} from '../utils/types';

interface SessionState {
  currentSession: InterviewSession | null;
  sessions: InterviewSession[];
  transcripts: TranscriptEntry[];
  questions: Question[];
  answers: Answer[];
  aiNotes: AINote[];
  chatMessages: ChatMessage[];
  isLoading: boolean;
  error: string | null;
  
  setCurrentSession: (session: InterviewSession | null) => void;
  addSession: (session: InterviewSession) => void;
  updateSession: (id: string, updates: Partial<InterviewSession>) => void;
  deleteSession: (id: string) => void;
  setSessions: (sessions: InterviewSession[]) => void;
  
  addTranscript: (entry: TranscriptEntry) => void;
  setTranscripts: (entries: TranscriptEntry[]) => void;
  clearTranscripts: () => void;
  
  addQuestion: (question: Question) => void;
  updateQuestion: (id: string, updates: Partial<Question>) => void;
  setQuestions: (questions: Question[]) => void;
  
  addAnswer: (answer: Answer) => void;
  updateAnswer: (id: string, updates: Partial<Answer>) => void;
  setAnswers: (answers: Answer[]) => void;
  
  addAINote: (note: AINote) => void;
  setAINotes: (notes: AINote[]) => void;
  
  addChatMessage: (message: ChatMessage) => void;
  setChatMessages: (messages: ChatMessage[]) => void;
  clearChatMessages: () => void;
  
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
}

export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      currentSession: null,
      sessions: [],
      transcripts: [],
      questions: [],
      answers: [],
      aiNotes: [],
      chatMessages: [],
      isLoading: false,
      error: null,
      
      setCurrentSession: (session) => set({ currentSession: session }),
      
      addSession: (session) => set((state) => ({
        sessions: [session, ...state.sessions],
      })),
      
      updateSession: (id, updates) => set((state) => ({
        sessions: state.sessions.map((s) =>
          s.id === id ? { ...s, ...updates, updatedAt: Date.now() } : s
        ),
        currentSession: state.currentSession?.id === id
          ? { ...state.currentSession, ...updates, updatedAt: Date.now() }
          : state.currentSession,
      })),
      
      deleteSession: (id) => set((state) => ({
        sessions: state.sessions.filter((s) => s.id !== id),
        currentSession: state.currentSession?.id === id ? null : state.currentSession,
      })),
      
      setSessions: (sessions) => set({ sessions }),
      
      addTranscript: (entry) => set((state) => ({
        transcripts: [...state.transcripts, entry],
      })),
      
      setTranscripts: (entries) => set({ transcripts: entries }),
      
      clearTranscripts: () => set({ transcripts: [] }),
      
      addQuestion: (question) => set((state) => ({
        questions: [...state.questions, question],
      })),
      
      updateQuestion: (id, updates) => set((state) => ({
        questions: state.questions.map((q) =>
          q.id === id ? { ...q, ...updates } : q
        ),
      })),
      
      setQuestions: (questions) => set({ questions }),
      
      addAnswer: (answer) => set((state) => ({
        answers: [...state.answers, answer],
      })),
      
      updateAnswer: (id, updates) => set((state) => ({
        answers: state.answers.map((a) =>
          a.id === id ? { ...a, ...updates } : a
        ),
      })),
      
      setAnswers: (answers) => set({ answers }),
      
      addAINote: (note) => set((state) => ({
        aiNotes: [...state.aiNotes, note],
      })),
      
      setAINotes: (notes) => set({ aiNotes: notes }),
      
      addChatMessage: (message) => set((state) => ({
        chatMessages: [...state.chatMessages, message],
      })),
      
      setChatMessages: (messages) => set({ chatMessages: messages }),
      
      clearChatMessages: () => set({ chatMessages: [] }),
      
      setLoading: (loading) => set({ isLoading: loading }),
      
      setError: (error) => set({ error }),
    }),
    {
      name: 'aioverlay-sessions',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        sessions: state.sessions,
        currentSession: state.currentSession,
      }),
    }
  )
);

interface SettingsState {
  settings: AppSettings;
  models: AIModel[];
  isLoading: boolean;
  
  setSettings: (settings: Partial<AppSettings>) => void;
  resetSettings: () => void;
  setModels: (models: AIModel[]) => void;
  addModel: (model: AIModel) => void;
  updateModel: (id: string, updates: Partial<AIModel>) => void;
  deleteModel: (id: string) => void;
  setDefaultModel: (id: string) => void;
  setLoading: (loading: boolean) => void;
}

const defaultSettings: AppSettings = {
  theme: 'system',
  language: 'en-US',
  defaultModel: '',
  autoAnswerDefault: false,
  answerLengthDefault: 'balanced',
  answerFormatDefault: 'paragraph',
  answerToneDefault: 'professional',
  overlayOpacity: 0.95,
  overlayCompact: false,
  alwaysOnTop: true,
  audioInputDevice: 'default',
  audioOutputDevice: 'default',
  systemAudioEnabled: true,
  microphoneEnabled: true,
  transcriptionEngine: 'whisper',
  apiKeys: {},
};

export const useSettingsStore = create<SettingsState>()(
  persist(
    (set) => ({
      settings: defaultSettings,
      models: [],
      isLoading: false,
      
      setSettings: (newSettings) => set((state) => ({
        settings: { ...state.settings, ...newSettings },
      })),
      
      resetSettings: () => set({ settings: defaultSettings }),
      
      setModels: (models) => set({ models }),
      
      addModel: (model) => set((state) => ({
        models: [...state.models, model],
      })),
      
      updateModel: (id, updates) => set((state) => ({
        models: state.models.map((m) =>
          m.id === id ? { ...m, ...updates } : m
        ),
      })),
      
      deleteModel: (id) => set((state) => ({
        models: state.models.filter((m) => m.id !== id),
        settings: {
          ...state.settings,
          defaultModel: state.settings.defaultModel === id ? '' : state.settings.defaultModel,
        },
      })),
      
      setDefaultModel: (id) => set((state) => ({
        settings: { ...state.settings, defaultModel: id },
      })),
      
      setLoading: (loading) => set({ isLoading: loading }),
    }),
    {
      name: 'aioverlay-settings',
      storage: createJSONStorage(() => localStorage),
    }
  )
);

interface UIState {
  theme: 'light' | 'dark';
  sidebarOpen: boolean;
  overlayVisible: boolean;
  overlayCompact: boolean;
  overlayOpacity: number;
  activePage: string;
  listening: boolean;
  autoAnswer: boolean;
  processing: boolean;
  audioLevel: number;
  
  setTheme: (theme: 'light' | 'dark') => void;
  toggleTheme: () => void;
  setSidebarOpen: (open: boolean) => void;
  toggleSidebar: () => void;
  setOverlayVisible: (visible: boolean) => void;
  toggleOverlay: () => void;
  setOverlayCompact: (compact: boolean) => void;
  setOverlayOpacity: (opacity: number) => void;
  setActivePage: (page: string) => void;
  setListening: (listening: boolean) => void;
  setAutoAnswer: (autoAnswer: boolean) => void;
  setProcessing: (processing: boolean) => void;
  setAudioLevel: (level: number) => void;
}

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      theme: 'light',
      sidebarOpen: true,
      overlayVisible: false,
      overlayCompact: false,
      overlayOpacity: 0.95,
      activePage: 'dashboard',
      listening: false,
      autoAnswer: false,
      processing: false,
      audioLevel: 0,
      
      setTheme: (theme) => {
        document.documentElement.classList.toggle('dark', theme === 'dark');
        set({ theme });
      },
      
      toggleTheme: () => set((state) => {
        const newTheme = state.theme === 'light' ? 'dark' : 'light';
        document.documentElement.classList.toggle('dark', newTheme === 'dark');
        return { theme: newTheme };
      }),
      
      setSidebarOpen: (open) => set({ sidebarOpen: open }),
      
      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
      
      setOverlayVisible: (visible) => set({ overlayVisible: visible }),
      
      toggleOverlay: () => set((state) => ({ overlayVisible: !state.overlayVisible })),
      
      setOverlayCompact: (compact) => set({ overlayCompact: compact }),
      
      setOverlayOpacity: (opacity) => set({ overlayOpacity: opacity }),
      
      setActivePage: (page) => set({ activePage: page }),
      
      setListening: (listening) => set({ listening }),
      
      setAutoAnswer: (autoAnswer) => set({ autoAnswer }),
      
      setProcessing: (processing) => set({ processing }),
      
      setAudioLevel: (level) => set({ audioLevel: level }),
    }),
    {
      name: 'aioverlay-ui',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        theme: state.theme,
        sidebarOpen: state.sidebarOpen,
        overlayCompact: state.overlayCompact,
        overlayOpacity: state.overlayOpacity,
        activePage: state.activePage,
      }),
    }
  )
);