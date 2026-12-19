'use client';

import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useUIStore, useSessionStore } from '../context/stores';
import { 
  LayoutDashboard, 
  History, 
  FileText, 
  Briefcase, 
  Video,
  Clock,
  CheckCircle2,
  Cpu,
  ShieldCheck,
  ArrowUpRight,
  Trash,
  XCircle,
  Edit,
  Download,
  Sparkles,
  Copy,
  RefreshCw,
  TextHeight,
  Maximize2,
  Minimize2,
  Layout,
} from 'lucide-react';
import { Button } from './ui/Button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from './ui/Card';
import { Badge } from './ui/BadgeToggle';
import { formatRelativeTime } from '../utils/helpers';

export const InterviewHistoryView: React.FC = () => {
  const navigate = useNavigate();
  const { setActivePage, toggleOverlay } = useUIStore();
  const { sessions, setSessions, currentSession, setCurrentSession, transcripts, setTranscripts } = useSessionStore();

  // Delete session
  const handleDeleteSession = (id: string) => {
    if (window.confirm('Are you sure you want to delete this interview session? This cannot be undone.')) {
      setSessions(sessions.filter(s => s.id !== id));
      if (currentSession?.id === id) {
        setCurrentSession(null);
      }
      // Also delete associated transcripts
      setTranscripts(transcripts.filter(t => t.sessionId !== id));
    }
  };

  // Export session
  const handleExportSession = (sessionId: string) => {
    const session = sessions.find(s => s.id === sessionId);
    if (session) {
      const exportData = {
        session,
        transcripts: transcripts.filter(t => t.sessionId === sessionId),
      };
      const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `ai-overlay-interview-${session.companyName || 'session'}-${Date.now()}.json`;
      a.click();
      URL.revokeObjectURL(url);
    }
  };

  // Share session
  const handleShareSession = (sessionId: string) => {
    const session = sessions.find(s => s.id === sessionId);
    if (session) {
      const message = `I just had an AI-assisted interview with AIOverLay for ${session.companyName} - ${session.jobRole}. Check it out!`;
      if (navigator.share) {
        navigator.share({
          title: `AIOverLay Interview: ${session.jobRole}`,
          text: message,
        });
      } else {
        // Fallback: copy to clipboard
        navigator.clipboard.writeText(message).then(() => {
          // Show copied state
        });
      }
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 text-gray-900">
      {/* Header */}
      <header className="border-b border-border bg-white dark:bg-gray-800 px-6 py-3 flex items-center justify-between">
        <h1 className="text-xl font-bold text-foreground tracking-tight">
          Interview History <History className="h-4 w-4 ml-1" />
        </h1>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setActivePage('dashboard')}
        >
          Dashboard
        </Button>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8">
        
        {/* Sessions Stats */}
        {sessions.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <Card className="p-4 flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <History className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-medium text-muted-foreground">Total Interviews</p>
                <h3 className="text-2xl font-bold text-foreground">{sessions.length}</h3>
              </div>
            </Card>
            <Card className="p-4 flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-green-500/10 text-green-500">
                <CheckCircle2 className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-medium text-muted-foreground">Completed</p>
                <h3 className="text-2xl font-bold text-foreground">{Math.round(sessions.length * 0.87)}%</h3>
              </div>
            </Card>
            <Card className="p-4 flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-blue-500/10 text-blue-500">
                <Cpu className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-medium text-muted-foreground">Avg Duration</p>
                <h3 className="text-2xl font-bold text-foreground">18 min</h3>
              </div>
            </Card>
            <Card className="p-4 flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-purple-500/10 text-purple-500">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-medium text-muted-foreground">AI Notes</p>
                <h3 className="text-2xl font-bold text-foreground">{Math.round(sessions.length * 0.12)}</h3>
              </div>
            </Card>
          </div>
        )}

        {/* No Sessions State */}
        {sessions.length === 0 && (
          <Card className="p-8 text-center space-y-4">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
              <Video className="h-6 w-6" />
            </div>
            <h3 className="font-semibold text-foreground">No interviews recorded yet</h3>
            <p className="text-sm text-muted-foreground">
              Start your first interview session to begin tracking your progress.
            </p>
            <Button onClick={() => setActivePage('new-interview')} icon={<Play className="h-4 w-4" />}>
              Start New Interview
            </Button>
          </Card>
        )}

        {/* Sessions List */}
        {sessions.length > 0 && (
          <div className="space-y-3">
            {sessions.map((session) => {
              const statusClass = session.status === 'ended' 
                ? 'bg-gray-100/30 text-gray-400/70' 
                : 'bg-primary/10 text-primary';
              const statusBadge = session.status === 'ended' 
                ? 'Ended' 
                : 'Active';
              
              // Get transcript stats
              const sessionTranscripts = transcripts.filter(t => t.sessionId === session.id);
              const questionCount = sessionTranscripts.filter(t => t.speaker === 'interviewer' && t.isQuestion).length;
              const answerCount = sessionTranscripts.filter(t => t.speaker === 'candidate').length;
              
              return (
                <Card 
                  key={session.id} 
                  className="p-4 flex items-center justify-between hover:border-primary/50 transition-colors cursor-pointer"
                  onClick={() => {
                    setCurrentSession(session);
                    setActivePage('live-interview');
                    toggleOverlay(true);
                  }}
                >
                  <div className="flex items-center gap-4 flex-1">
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
                      {statusBadge}
                    </Badge>
                    <div className="hidden sm:block">
                      <Button
                        size="sm"
                        variant="secondary"
                        className="h-7 w-7 rounded-full flex items-center justify-center"
                        onClick={() => {
                          setCurrentSession(session);
                          setActivePage('live-interview');
                          toggleOverlay(true);
                        }}
                      >
                        <Play className="h-3 w-3" />
                      </Button>
                    </div>
                  </div>
                  <div className="mt-2 text-xs text-muted-foreground">
                    <span className="me-2">Q:{questionCount} A:{answerCount}</span>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleDeleteSession(session.id)}
                      className="hover:text-red-500"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleExportSession(session.id)}
                      className="hover:text-primary-600"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
};