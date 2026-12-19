'use client';

import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useUIStore, useSessionStore } from '../context/stores';
import { 
  LayoutDashboard, 
  FileText, 
  Briefcase, 
  FolderOpen,
  Settings as SettingsIcon,
  Video,
  Mic,
  Headphones,
  Upload,
  Palette,
  Moon,
  Sun,
  Settings,
  Send,
  Shield,
  Trash,
  XCircle,
  CheckSquare,
  Copy,
  RefreshCw
} from 'lucide-react';
import { Button } from './ui/Button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from './ui/Card';
import { Input, Textarea } from './ui';
import { useSelector } from 'react-redux';
import { formatRelativeTime } from '../utils/helpers';

export const NewInterviewView: React.FC = () => {
  const navigate = useNavigate();
  const { setActivePage, setOverlayVisible, setOverlayCompact, setOverlayOpacity } = useUIStore();
  const { addSession, setCurrentSession, clearTranscripts, setTranscripts } = useSessionStore();

  // State for interview creation
  const [formData, setFormData] = React.useState({
    companyName: '',
    jobRole: '',
    jobDescription: '',
    resumeText: '',
    additionalDocuments: [],
    customInstructions: '',
    language: 'en-US',
    aiModel: 'default',
    answerLength: 'balanced',
    answerFormat: 'paragraph',
    answerTone: 'professional',
    autoAnswer: false,
  });

  const [selectedFiles, setSelectedFiles] = React.useState<File[]>([]);
  const [isLoading, setIsLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [isAudioRecording, setIsAudioRecording] = React.useState(false);
  const [audioLevel, setAudioLevel] = React.useState(0);

  // File handling
  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const validFiles = files.filter(f => f.type === 'application/pdf');
    setSelectedFiles(validFiles);
    setFormData(prev => ({
      ...prev,
      resumeText: '', // Reset resume text until processed
    }));
  };

  const removeFile = (index: number) => {
    const newFiles = [...selectedFiles];
    newFiles.splice(index, 1);
    setSelectedFiles(newFiles);
  };

  // Start recording audio
  const startAudioRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      setIsAudioRecording(true);
      setAudioLevel(0);
      
      // Simulate audio level monitoring
      const updateLevel = () => {
        if (isAudioRecording) {
          // In real impl, get actual level from stream
          setAudioLevel(Math.random() * 100);
          requestAnimationFrame(updateLevel);
        }
      };
      updateLevel();
      
      // Stop after 5 seconds for demo
      setTimeout(() => {
        stopAudioRecording();
      }, 5000);
    } catch (err) {
      console.error('Microphone access denied:', err);
      setError('Could not access microphone. Please allow permissions.');
    }
  };

  const stopAudioRecording = () => {
    setIsAudioRecording(false);
    setAudioLevel(0);
  };

  // Create session
  const handleCreateSession = async () => {
    setIsLoading(true);
    setError(null);

    try {
      const newSession: any = {
        id: 'session-' + Date.now(),
        companyName: formData.companyName,
        jobRole: formData.jobRole,
        jobDescription: formData.jobDescription,
        resumeText: formData.resumeText || '',
        additionalDocuments: selectedFiles.map(f => ({
          id: 'doc-' + Date.now() + '-' + Math.random().toString(36).substr(2, 9),
          name: f.name,
          type: 'resume',
          content: '', // Will be processed later
          fileName: f.name,
          fileSize: f.size,
          uploadedAt: Date.now(),
        })),
        customInstructions: formData.customInstructions,
        language: formData.language,
        aiModel: formData.aiModel,
        answerLength: formData.answerLength,
        answerFormat: formData.answerFormat,
        answerTone: formData.answerTone,
        autoAnswer: formData.autoAnswer,
        status: 'created',
        createdAt: Date.now(),
        updatedAt: Date.now(),
      };

      addSession(newSession);
      setCurrentSession(newSession);
      
      // Navigate to live interview
      navigate('/');
      setActivePage('live-interview');
      setOverlayVisible(true);
      
    } catch (err) {
      setError('Failed to create interview session. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  // Handle language change
  const handleLanguageChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData(prev => ({ ...prev, language: e.target.value }));
  };

  // Handle model change
  const handleModelChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData(prev => ({ ...prev, aiModel: e.target.value }));
  };

  // Handle answer length change
  const handleLengthChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData(prev => ({ ...prev, answerLength: e.target.value as 'short' | 'balanced' | 'detailed' }));
  };

  // Handle answer format change
  const handleFormatChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData(prev => ({ ...prev, answerFormat: e.target.value as 'paragraph' | 'bullets' | 'script_bullets' }));
  };

  // Handle answer tone change
  const handleToneChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData(prev => ({ ...prev, answerTone: e.target.value as 'professional' | 'conversational' | 'confident' | 'simple' }));
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 text-gray-900">
      {/* Header */}
      <header className="border-b border-border bg-white dark:bg-gray-800 px-6 py-3 flex items-center justify-between">
        <h1 className="text-xl font-bold text-foreground tracking-tight">Create New Interview Session</h1>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setActivePage('dashboard');
            navigate('/');
          }}
        >
          ← Back
        </Button>
      </header>

      {/* Main Content */}
      <main className="max-w-6xl mx-auto px-6 py-8">
        {error && (
          <Card className="mb-6 p-4 bg-red-50 dark:bg-red-900/30 border border-red-500/20 rounded-xl">
            <p className="text-sm text-red-600">{error}</p>
          </Card>
        )}

        {/* Interview Form */}
        <div className="space-y-6">
          
          {/* Company & Role Section */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>Interview Details</CardTitle>
              <CardDescription>Enter the basics for your interview session</CardDescription>
            </CardHeader>
            
            <form className="grid gap-4">
              <Input
                type="text"
                placeholder="Company name"
                value={formData.companyName}
                onChange={(e) => setFormData(prev => ({ ...prev, companyName: e.target.value }))}
                required
              />
              <Input
                type="text"
                placeholder="Job role"
                value={formData.jobRole}
                onChange={(e) => setFormData(prev => ({ ...prev, jobRole: e.target.value }))}
                required
              />
            </form>
          </Card>

          {/* Job Description Section */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>Job Description</CardTitle>
            </CardHeader>
            <Textarea
              placeholder="Paste the job description here..."
              value={formData.jobDescription}
              onChange={(e) => setFormData(prev => ({ ...prev, jobDescription: e.target.value }))}
              rows={4}
            />
          </Card>

          {/* Resume Upload Section */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>Resume Upload</CardTitle>
              <CardDescription>Upload your resume (PDF) for personalized answers</CardDescription>
            </CardHeader>
            
            <div className="flex items-center gap-3 border border-border rounded-xl p-4 cursor-pointer hover:border-primary/50 transition-colors">
              <input
                type="file"
                accept=".pdf"
                onChange={handleFileSelect}
                className="hidden"
                multiple={false}
              />
              <div>
                <Upload className="h-5 w-5 text-muted-foreground" />
                <span className="text-sm text-muted-foreground">Click to upload PDF</span>
              </div>
              {selectedFiles.length > 0 && (
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium text-foreground">
                    {selectedFiles[0].name}
                  </span>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={removeFile}
                    className="h-6 w-6 rounded-full bg-red-100 text-red-500 flex items-center justify-center text-xs"
                  >
                    <XCircle className="h-3 w-3" />
                  </Button>
                </div>
              )}
            </div>
            
            {selectedFiles.length > 0 && selectedFiles[0].size > 10 * 1024 * 1024 && (
              <p className="mt-2 text-xs text-red-500">
                File size exceeds 10MB limit
              </p>
            )}
          </Card>

          {/* Additional Documents Section */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>Additional Documents</CardTitle>
              <CardDescription>Upload project descriptions, references, or other materials</CardDescription>
            </CardHeader>
            
            <div className="flex items-center gap-3 border border-border rounded-xl p-2 cursor-pointer hover:border-primary/50 transition-colors">
              <input
                type="file"
                accept=".pdf,.doc,.docx,.txt"
                onChange={handleFileSelect}
                className="hidden"
                multiple={true}
              />
              <div>
                <Upload className="h-5 w-5 text-muted-foreground" />
                <span className="text-sm text-muted-foreground">Add more files</span>
              </div>
            </div>
            
            {selectedFiles.length > 1 && (
              <p className="mt-2 text-xs text-muted-foreground">
                +{selectedFiles.length - 1} additional files
              </p>
            )}
          </Card>

          {/* Custom Instructions */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>Custom AI Instructions</CardTitle>
              <CardDescription>Optional: Provide specific guidance for the AI</CardDescription>
            </CardHeader>
            <Textarea
              placeholder="e.g., Focus on technical skills, emphasize leadership experience, etc."
              value={formData.customInstructions}
              onChange={(e) => setFormData(prev => ({ ...prev, customInstructions: e.target.value }))}
              rows={3}
            />
          </Card>

          {/* Language & Model Selection */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>AI Configuration</CardTitle>
            </CardHeader>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="label text-sm font-medium text-foreground mb-2">Language</label>
                <div className="space-y-1">
                  <label 
                    key="en-us" 
                    className={`flex items-center gap-2 px-3 py-1.5 rounded-lg cursor-pointer ${formData.language === 'en-US' ? 'bg-primary/10 text-primary' : 'text-muted-foreground hover:bg-gray-100 dark:hover:bg-gray-800'}`}
                  >
                    <span>English (en-US)</span>
                  </label>
                  <label 
                    key="en-in" 
                    className={`flex items-center gap-2 px-3 py-1.5 rounded-lg cursor-pointer ${formData.language === 'en-IN' ? 'bg-primary/10 text-primary' : 'text-muted-foreground hover:bg-gray-100 dark:hover:bg-gray-800'}`}
                  >
                    <span>English (en-IN)</span>
                  </label>
                </div>
              </div>
              
              <div>
                <label className="label text-sm font-medium text-foreground mb-2">AI Model</label>
                <div className="space-y-1">
                  <label 
                    key="openai" 
                    className={`flex items-center gap-2 px-3 py-1.5 rounded-lg cursor-pointer ${formData.aiModel === 'openai' ? 'bg-primary/10 text-primary' : 'text-muted-foreground hover:bg-gray-100 dark:hover:bg-gray-800'}`}
                  >
                    <span>OpenAI GPT-4o</span>
                  </label>
                  <label 
                    key="gemini" 
                    className={`flex items-center gap-2 px-3 py-1.5 rounded-lg cursor-pointer ${formData.aiModel === 'gemini' ? 'bg-primary/10 text-primary' : 'text-muted-foreground hover:bg-gray-100 dark:hover:bg-gray-800'}`}
                  >
                    <span>Google Gemini 1.5 Flash</span>
                  </label>
                  <label 
                    key="claude" 
                    className={`flex items-center gap-2 px-3 py-1.5 rounded-lg cursor-pointer ${formData.aiModel === 'claude' ? 'bg-primary/10 text-primary' : 'text-muted-foreground hover:bg-gray-100 dark:hover:bg-gray-800'}`}
                  >
                    <span>Anthropic Claude 3.5 Sonnet</span>
                  </label>
                </div>
              </div>
            </div>
          </Card>

          {/* Answer Customization */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>Answer Settings</CardTitle>
            </CardHeader>
            <div className="grid grid-cols-3 gap-4">
              <div>
                <label className="label text-xs font-medium text-muted-foreground mb-1">Length</label>
                <div className="space-y-1 text-xs">
                  <label 
                    key="short" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerLength === 'short' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Short</span>
                  </label>
                  <label 
                    key="balanced" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerLength === 'balanced' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Balanced</span>
                  </label>
                  <label 
                    key="detailed" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerLength === 'detailed' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Detailed</span>
                  </label>
                </div>
              </div>
              
              <div>
                <label className="label text-xs font-medium text-muted-foreground mb-1">Format</label>
                <div className="space-y-1 text-xs">
                  <label 
                    key="paragraph" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerFormat === 'paragraph' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Paragraph</span>
                  </label>
                  <label 
                    key="bullets" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerFormat === 'bullets' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Bullet Points</span>
                  </label>
                  <label 
                    key="script_bullets" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerFormat === 'script_bullets' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Script + Bullets</span>
                  </label>
                </div>
              </div>
              
              <div>
                <label className="label text-xs font-medium text-muted-foreground mb-1">Tone</label>
                <div className="space-y-1 text-xs">
                  <label 
                    key="professional" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerTone === 'professional' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Professional</span>
                  </label>
                  <label 
                    key="conversational" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerTone === 'conversational' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Conversational</span>
                  </label>
                  <label 
                    key="confident" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerTone === 'confident' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Confident</span>
                  </label>
                  <label 
                    key="simple" 
                    className={`flex items-center gap-2 px-2 py-1 rounded border ${formData.answerTone === 'simple' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Simple English</span>
                  </label>
                </div>
              </div>
            </div>
          </Card>

          {/* Auto Answer Toggle */}
          <Card className="p-6">
            <CardHeader>
              <CardTitle>Auto Answer</CardTitle>
              <CardDescription>
                Toggle automatic answer generation during interviews
              </CardDescription>
            </CardHeader>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="h-5 w-5 rounded-full bg-gray-300 flex items-center justify-center">
                  <span className="text-xs font-bold text-gray-600">
                    {formData.autoAnswer ? 'ON' : 'OFF'}
                  </span>
                </div>
                <span className="text-sm text-foreground">
                  Auto-generate answers when questions are detected
                </span>
              </div>
              <Button
                onClick={() => setFormData(prev => ({ ...prev, autoAnswer: !prev.autoAnswer }))}
                variant="secondary"
                size="sm"
                className="flex items-center gap-2"
              >
                <ShieldCheck className="h-4 w-4" />
                Toggle
              </Button>
            </div>
          </Card>

          {/* Start Interview Button */}
          <Card className="p-6 border-t border-border pt-6">
            <Button
              onClick={handleCreateSession}
              disabled={isLoading || !formData.companyName || !formData.jobRole}
              className="w-full py-3 text-lg font-bold"
              loading={isLoading}
              icon={<Play className="h-5 w-5 mx-2" />}
            >
              {isLoading ? 'Starting...' : formData.autoAnswer ? 'Start with Auto Answer' : 'Start Interview'}
            </Button>
            
            {isLoading && (
              <p className="mt-3 text-sm text-muted-foreground">Creating interview session...</p>
            )}
          </Card>

        </div>
      </main>
    </div>
  );
};