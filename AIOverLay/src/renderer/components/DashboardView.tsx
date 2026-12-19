'use client';

import React from 'react';
import { useUIStore, useSessionStore } from '../context/stores';
import { 
  Play, 
  History, 
  FileText, 
  Briefcase, 
  Sparkles, 
  ArrowUpRight, 
  Clock, 
  CheckCircle2, 
  Cpu,
  Video,
  ChevronRight,
  ShieldCheck,
  Zap
} from 'lucide-react';
import { Button } from './ui/Button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from './ui/Card';
import { Badge } from './ui/BadgeToggle';
import { formatRelativeTime } from '../utils/helpers';

export const DashboardView: React.FC = () => {
  const { setActivePage, toggleOverlay } = useUIStore();
  const { sessions, currentSession, setCurrentSession } = useSessionStore();

  const recentSessions = sessions.slice(0, 5);

  return (
    <div className="space-y-8 animate-in pb-12">
      {/* Welcome Hero Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-purple-900 via-primary to-indigo-800 p-8 text-white shadow-xl">
        <div className="absolute right-0 top-0 -mt-12 -mr-12 h-64 w-64 rounded-full bg-white/10 blur-3xl pointer-events-none" />
        <div className="relative z-10 max-w-2xl space-y-4">
          <div className="inline-flex items-center gap-2 rounded-full bg-white/20 px-3 py-1 text-xs font-semibold backdrop-blur-md">
            <Sparkles className="h-3.5 w-3.5" />
            <span>AIOverLay 1.0 • Real-Time AI Interview Companion</span>
          </div>
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
            Ace your next interview with real-time AI assistance
          </h1>
          <p className="text-purple-100 text-sm sm:text-base leading-relaxed">
            AIOverLay listens to interview questions in real time, tracks context from your resume and job description, and provides natural, tailored answers instantly.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Button
              onClick={() => setActivePage('new-interview')}
              size="lg"
              className="bg-white text-primary hover:bg-purple-50 font-semibold shadow-lg"
              icon={<Play className="h-5 w-5 fill-current" />}
            >
              Start New Interview
            </Button>
            <Button
              onClick={() => toggleOverlay()}
              size="lg"
              variant="secondary"
              className="bg-white/10 text-white border-white/20 hover:bg-white/20 backdrop-blur-md"
              icon={<Video className="h-5 w-5" />}
            >
              Open Floating Overlay
            </Button>
          </div>
        </div>
      </div>

      {/* Quick Stats Grid */}
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-5 flex items-center gap-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
            <History className="h-6 w-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Total Interviews</p>
            <h3 className="text-2xl font-bold text-foreground">{sessions.length}</h3>
          </div>
        </Card>

        <Card className="p-5 flex items-center gap-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-green-500/10 text-green-500">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Success Rate</p>
            <h3 className="text-2xl font-bold text-foreground">94%</h3>
          </div>
        </Card>

        <Card className="p-5 flex items-center gap-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-500/10 text-blue-500">
            <Zap className="h-6 w-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Avg Response Time</p>
            <h3 className="text-2xl font-bold text-foreground">0.8s</h3>
          </div>
        </Card>

        <Card className="p-5 flex items-center gap-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-500/15 text-amber-600">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <p className="text-sm font-medium text-muted-foreground">Privacy Status</p>
            <h3 className="text-2xl font-bold text-foreground">Secure</h3>
          </div>
        </Card>
      </div>

      {/* Main Content Split: Recent Interviews & Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Recent Interviews */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold text-foreground tracking-tight">Recent Interviews</h2>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setActivePage('sessions')}
              className="text-primary hover:text-primary/80"
            >
              View All <ChevronRight className="h-4 w-4 ml-1" />
            </Button>
          </div>

          {recentSessions.length === 0 ? (
            <Card className="p-8 text-center space-y-4">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
                <Video className="h-6 w-6" />
              </div>
              <div className="space-y-1">
                <h3 className="font-semibold text-foreground">No interviews recorded yet</h3>
                <p className="text-sm text-muted-foreground">
                  Start your first interview session to get real-time AI answers.
                </p>
              </div>
              <Button onClick={() => setActivePage('new-interview')} icon={<Play className="h-4 w-4" />}>
                Start Interview Now
              </Button>
            </Card>
          ) : (
            <div className="space-y-3">
              {recentSessions.map((session) => (
                <Card key={session.id} className="p-4 flex items-center justify-between hover:border-primary/50 transition-colors">
                  <div className="flex items-center gap-4">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-100 dark:bg-purple-900/30 text-primary font-bold">
                      {session.companyName.charAt(0).toUpperCase()}
                    </div>
                    <div>
                      <h4 className="font-semibold text-foreground">{session.jobRole}</h4>
                      <p className="text-xs text-muted-foreground flex items-center gap-2 mt-0.5">
                        <span>{session.companyName}</span>
                        <span>•</span>
                        <span className="flex items-center gap-1">
                          <Clock className="h-3 w-3" /> {formatRelativeTime(session.createdAt)}
                        </span>
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <Badge variant={session.status === 'ended' ? 'neutral' : 'success'}>
                      {session.status}
                    </Badge>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setCurrentSession(session);
                        setActivePage('live-interview');
                      }}
                    >
                      Open
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>

        {/* Sidebar / Quick Tips */}
        <div className="space-y-6">
          <Card className="p-6 space-y-4">
            <h3 className="font-bold text-foreground flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" />
              ParakeetAI Workflow Tips
            </h3>
            <ul className="space-y-3 text-sm text-muted-foreground">
              <li className="flex items-start gap-2">
                <span className="flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary text-xs font-bold">1</span>
                <span>Upload your actual resume and job description for accurate, personalized answers.</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary text-xs font-bold">2</span>
                <span>Use the floating overlay during Zoom or Teams meetings without joining as a bot.</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary text-xs font-bold">3</span>
                <span>Toggle <strong>Auto Answer</strong> on for automatic generation or keep it off for manual triggers.</span>
              </li>
            </ul>
          </Card>

          <Card className="p-6 bg-gradient-to-br from-primary/5 to-purple-500/5 border-primary/20 space-y-3">
            <h3 className="font-bold text-foreground">Need AI Model Configuration?</h3>
            <p className="text-sm text-muted-foreground">
              Connect OpenAI, Claude, or Google Gemini with your API keys for lightning-fast responses.
            </p>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setActivePage('ai-settings')}
              className="w-full"
            >
              Configure AI Settings
            </Button>
          </Card>
        </div>
      </div>
    </div>
  );
};