import React from 'react';
import { Outlet, Navigate, useLocation } from 'react-router-dom';
import { useUIStore } from './context/stores';
import { Sidebar } from './components/Sidebar';

export default function App() {
  const location = useLocation();
  const { setActivePage, activePage } = useUIStore();

  // Navigate based on active page when URL changes
  React.useEffect(() => {
    const pageMap = {
      dashboard: '/',
      new_interview: '/new-interview',
      sessions: '/sessions',
      ai_settings: '/ai-settings',
    };

    const target = pageMap[activePage] || '/';
    if (location.pathname !== target) {
      navigate(target, { replace: true });
    }
  }, [activePage, location.pathname, navigate]);

  // If no outlet rendered, show dashboard as default
  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 text-gray-900">
      <Sidebar />

      {/* Main content area */}
      <div className="flex-1 overflow-y-auto p-6">
        <Outlet />
      </div>
    </div>
  );
};

// Protected global handlers (preload will expose these)
declare global {
  interface Window {
    aiOverlay?: {
      session: {
        get: () => Promise<any>;
        create: (data: any) => Promise<any>;
        update: (id: string, data: any) => Promise<any>;
        delete: (id: string) => Promise<any>;
        list: () => Promise<any>;
      };
      audio: {
        start: () => Promise<any>;
        stop: () => Promise<any>;
        getDevices: () => Promise<any>;
      };
      models: {
        list: () => Promise<any>;
        test: (config: any) => Promise<any>;
        add: (model: any) => Promise<any>;
        update: (id: string, data: any) => Promise<any>;
        delete: (id: string) => Promise<any>;
      };
      documents: {
        upload: (sessionId: string, fileData: any) => Promise<any>;
        list: (sessionId: string) => Promise<any>;
        delete: (id: string) => Promise<any>;
      };
      settings: {
        get: () => Promise<any>;
        update: (settings: any) => Promise<any>;
      };
      interviewHistory: {
        get: () => Promise<any>;
        export: (format: string) => Promise<any>;
        delete: (id: string) => Promise<any>;
      };
      overlay: {
        toggle: (visible: boolean) => Promise<any>;
        resize: (width: number, height: number) => Promise<any>;
        move: (x: number, y: number) => Promise<any>;
        setOpacity: (opacity: number) => Promise<any>;
        show: () => Promise<any>;
        hide: () => Promise<any>;
      };
      window: {
        minimize: () => Promise<any>;
        maximize: () => Promise<any>;
        close: () => Promise<any>;
      };
      chat: {
        send: (sessionId: string, message: string) => Promise<any>;
        get: (sessionId: string) => Promise<any>;
        clear: (sessionId: string) => Promise<any>;
      };
      api: {
        getAppInfo: () => Promise<{ electron: string; node: string }>;
        testConnection: (config: any) => Promise<any>;
      };
    };
  }
}

// Prevent window errors from unhandled reprs
window.addEventListener('error', (e) => {
  console.error('Unhandled error in renderer:', e.error);
});