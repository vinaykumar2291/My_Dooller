import React from 'react';
import { Route, Routes, useRoutes } from 'react-router-dom';

// Dashboard routes
import { DashboardView } from './components/DashboardView';
import { NewInterviewView } from './components/NewInterviewView';
import { SessionsView } from './components/SessionsView';
import { AISettingsView } from './components/AISettingsView';
import { InterviewHistoryView } from './components/InterviewHistoryView';

// Protected route wrapper
const ProtectedRoute = ({ children }: { children: React.ReactNode }) => {
  return <div>{children}</div>;
};

export const RoutesComponent = () => {
  return (
    <Routes>
      <Route path="/" element={<DashboardView />} />
      <Route path="/new-interview" element={<NewInterviewView />} />
      <Route path="/sessions" element={<SessionsView />} />
      <Route path="/ai-settings" element={<AISettingsView />} />
      <Route path="/interview-history" element={<InterviewHistoryView />} />
    </Routes>
  );
};