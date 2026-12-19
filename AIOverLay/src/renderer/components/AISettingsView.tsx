'use client';

import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useUIStore, useSessionStore, useSettingsStore } from '../context/stores';
import { 
  LayoutDashboard, 
  ShieldCheck,
  Settings as SettingsIcon,
  Palette,
  Moon,
  Sun,
  Zap,
  Cpu,
  RefreshCw,
  Trash,
  Copy,
  CheckSquare,
  ArrowUpRight,
  Video,
  Mic,
  FileText,
  Briefcase,
  FolderOpen,
  Play,
  Heart,
  Star,
  Info,
  Close,
  Loader2,
  Circle,
  AlertTriangle,
  AlertCircle
} from 'lucide-react';
import { Button } from './ui/Button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from './ui/Card';
import { Input, Textarea } from './ui';
import { Badge } from './ui/BadgeToggle';
import { useSelector } from 'react-redux';
import { formatRelativeTime } from '../utils/helpers';

export const AISettingsView: React.FC = () => {
  const navigate = useNavigate();
  const { setActivePage } = useUIStore();
  const { models, setModels, setDefaultModel, settings, setSettings } = useSettingsStore();

  // Model testing state
  const [isTestingModel, setIsTestingModel] = React.useState(false);
  const [testResult, setTestResult] = React.useState<string | null>(null);
  const [selectedModelForTest, setSelectedModelForTest] = React.useState<string>('');

  // Toggle theme
  const toggleTheme = () => {
    setUIStore.getState().toggleTheme();
  };

  // Test model connection
  const testModel = async (model: any) => {
    setIsTestingModel(true);
    setTestResult(null);
    
    try {
      const result = await models[0]?.test?.({
        provider: model.provider,
        model: model.model,
        apiKey: model.apiKey
      });
      setTestResult(result ? '✅ Connection successful' : '❌ Connection failed');
    } catch (err) {
      setTestResult('❌ Connection failed - check your API key');
    } finally {
      setIsTestingModel(false);
    }
  };

  // Add new model
  const handleAddModel = async (e: React.FormEvent) => {
    e.preventDefault();
    const formData = new FormData(e.target as HTMLFormElement);
    const newModel: any = {
      id: 'model-' + Date.now(),
      provider: formData.get('provider') as 'openai' | 'gemini' | 'claude',
      name: formData.get('modelName') as string,
      model: formData.get('modelId') as string,
      apiKey: formData.get('apiKey') as string || undefined,
      isDefault: false,
      isFast: formData.get('isFast') === 'true',
      maxTokens: parseInt(formData.get('maxTokens') as string) || 4096,
      temperature: parseFloat(formData.get('temperature') as string) || 0.7,
    };
    
    setModels(prev => [...prev, newModel]);
    setDefaultModel(newModel.id);
    
    // Reset form
    e.target?.reset();
  };

  // Remove model
  const handleRemoveModel = (id: string) => {
    setModels(prev => prev.filter(m => m.id !== id));
    if (settings.defaultModel === id) {
      setSettings(prev => ({ ...prev, defaultModel: '' }));
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 text-gray-900">
      {/* Header */}
      <header className="border-b border-border bg-white dark:bg-gray-800 px-6 py-3 flex items-center justify-between">
        <h1 className="text-xl font-bold text-foreground tracking-tight">
          AI Model Settings <SettingsIcon className="h-4 w-4 ml-1" />
        </h1>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setActivePage('dashboard')}
        >
          ← Back
        </Button>
      </header>

      {/* Main Content */}
      <main className="max-w-6xl mx-auto px-6 py-8">
        
        {/* Current Configuration */}
        <Card className="p-6 mb-6">
          <CardHeader>
            <CardTitle>Current Configuration</CardTitle>
            <CardDescription>Active settings for AIOverLay</CardDescription>
          </CardHeader>
          
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label text-sm font-medium text-muted-foreground mb-1">Default Model</label>
              {settings.defaultModel 
                ? (
                  <div className="p-3 rounded-xl bg-primary/10 text-primary">
                    <span className="font-medium">{models.find(m => m.id === settings.defaultModel)?.name || 'Unknown'}</span>
                    <span className="text-xs text-primary/80">• Fast response enabled</span>
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">No default model set</p>
                )}
              </div>
            </div>
            
            <div>
              <label className="label text-sm font-medium text-muted-foreground mb-1">Transcription Engine</label>
              <div className="space-y-1 text-sm">
                <label 
                  key="whisper" 
                  className={`flex items-center gap-2 px-2.5 py-1 rounded border ${settings.transcriptionEngine === 'whisper' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                >
                  <span>Whisper (local)</span>
                </label>
                <label 
                  key="web-speech" 
                  className={`flex items-center gap-2 px-2.5 py-1 rounded border ${settings.transcriptionEngine === 'web-speech' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                >
                  <span>Web Speech API</span>
                </label>
                <label 
                  key="assemblyai" 
                  className={`flex items-center gap-2 px-2.5 py-1 rounded border ${settings.transcriptionEngine === 'assemblyai' ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                >
                  <span>AssemblyAI</span>
                </label>
              </div>
            </div>
            
            <div>
              <label className="label text-sm font-medium text-muted-foreground mb-1">Auto Answer Default</label>
              <div className="flex items-center gap-2">
                <Badge
                  variant={settings.autoAnswerDefault ? 'success' : 'neutral'}
                  size="sm"
                >
                  {settings.autoAnswerDefault ? 'ON' : 'OFF'}
                </Badge>
              </div>
            </div>
            
            <div>
              <label className="label text-sm font-medium text-muted-foreground mb-1">Language</label>
              <p className="text-sm text-foreground">{settings.language || 'Auto-detect'}</p>
            </div>
          </div>
        </Card>

        {/* Add New Model Form */}
        <Card className="p-6 mb-6">
          <CardHeader>
            <CardTitle>Add New AI Model</CardTitle>
            <CardDescription>Configure a new AI model for answer generation</CardDescription>
          </CardHeader>
          
          <form onSubmit={handleAddModel} className="space-y-4">
            <Input
              type="hidden"
              name="provider"
              value="openai"
            />
            
            <Input
              placeholder="Model name (e.g., GPT-4o)"
              value={models.length > 0 ? '' : ''}
              onChange={(e) => {/* handled on submit */}}
            />
            
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="label text-xs font-medium text-muted-foreground mb-1">Provider</label>
                <div className="space-y-1">
                  <label 
                    key="openai" 
                    className={`flex items-center gap-2 px-2.5 py-1 rounded border ${models.some(m => m.provider === 'openai') ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>OpenAI</span>
                  </label>
                  <label 
                    key="gemini" 
                    className={`flex items-center gap-2 px-2.5 py-1 rounded border ${models.some(m => m.provider === 'gemini') ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Google Gemini</span>
                  </label>
                  <label 
                    key="claude" 
                    className={`flex items-center gap-2 px-2.5 py-1 rounded border ${models.some(m => m.provider === 'claude') ? 'border-primary bg-primary/5 text-primary' : 'border-border hover:border-primary/50'}`}
                  >
                    <span>Anthropic Claude</span>
                  </label>
                </div>
              </div>
              
              <div>
                <label className="label text-xs font-medium text-muted-foreground mb-1">Model ID</label>
                <Input
                  placeholder="e.g., gpt-4o, gemini-1.5-flash, claude-3-5-sonnet"
                  type="text"
                />
              </div>
            </div>
            
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="label text-xs font-medium text-muted-foreground mb-1">Max Tokens</label>
                <Input
                  placeholder="4096"
                  type="number"
                  min="100"
                  max="8192"
                />
              </div>
              
              <div>
                <label className="label text-xs font-medium text-muted-foreground mb-1">Temperature</label>
                <Input
                  placeholder="0.7"
                  type="number"
                  min="0"
                  max="1"
                  step="0.1"
                />
              </div>
            </div>
            
            <div>
              <label className="label text-xs font-medium text-muted-foreground mb-1">Fast Response</label>
              <Badge
                variant="primary"
                size="sm"
                onClick={() => {/* toggle */}
              }
            >
              {' '}
              {models.length > 0 && models.some(m => m.isFast) ? 'Enabled' : 'Disabled'}
            </Badge>
            </div>
            
            <Button
              type="submit"
              variant="primary"
              className="w-full py-2.5 font-medium"
            >
              Add Model
            </Button>
          </form>
        </Card>

        {/* Configure API Keys */}
        <Card className="p-6 mb-6">
          <CardHeader>
            <CardTitle>API Key Management</CardTitle>
            <CardDescription>
              Store API keys securely. Keys are encrypted and stored locally.
            </CardDescription>
          </CardHeader>
          
          <p className="text-sm text-muted-foreground mb-4">
            AIOverLay stores API keys locally on your machine. Never share these keys.
          </p>
          
          {/* OpenAI Key */}
          <div className="space-y-3">
            <label className="label text-sm font-medium text-muted-foreground mb-1">
              OpenAI API Key
            </label>
            <div className="relative">
              <Input
                type="password"
                placeholder="sk-... (OpenAI key)"
                defaultValue:={settings.apiKeys.openai || ''}
                onChange={(e) => setSettings(prev => ({
                  ...prev,
                  apiKeys: { ...prev.apiKeys, openai: e.target.value }
                }))}
                className="pr-8"
                readOnly
              />
              <button
                onClick={() => {/* show/hide */}}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground cursor-pointer"
              >
                <Info className="h-3.5 w-3.5" />
              </button>
            </div>
            <p className="text-xs text-muted-foreground">
              Get your key from: https://platform.openai.com/account/api-keys
            </p>
          </div>
          
          {/* Google Gemini Key */}
          <div className="space-y-3">
            <label className="label text-sm font-medium text-muted-foreground mb-1">
              Google Gemini API Key
            </label>
            <div className="relative">
              <Input
                type="password"
                placeholder="AIza... (Gemini key)"
                defaultValue:={settings.apiKeys.gemini || ''}
                onChange={(e) => setSettings(prev => ({
                  ...prev,
                  apiKeys: { ...prev.apiKeys, gemini: e.target.value }
                }))}
                className="pr-8"
                readOnly
              />
              <button
                onClick={() => {/* show/hide */}}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground cursor-pointer"
              >
                <Info className="h-3.5 w-3.5" />
              </button>
            </div>
            <p className="text-xs text-muted-foreground">
              Get your key from: https://makersuite.google.com/app/apikey
            </p>
          </div>
          
          {/* Anthropic Claude Key */}
          <div className="space-y-3">
            <label className="label text-sm font-medium text-muted-foreground mb-1">
              Anthropic Claude API Key
            </label>
            <div className="relative">
              <Input
                type="password"
                placeholder="sk-ant-... (Claude key)"
                defaultValue:={settings.apiKeys.claude || ''}
                onChange={(e) => setSettings(prev => ({
                  ...prev,
                  apiKeys: { ...prev.apiKeys, claude: e.target.value }
                }))}
                className="pr-8"
                readOnly
              />
              <button
                onClick={() => {/* show/hide */}}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground cursor-pointer"
              >
                <Info className="h-3.5 w-3.5" />
              </button>
            </div>
            <p className="text-xs text-muted-foreground">
              Get your key from: https://console.anthropic.com/settings/keys
            </p>
          </div>
        </Card>

        {/* Model List */}
        <Card className="p-6">
          <CardHeader>
            <CardTitle>Configured Models</CardTitle>
            <CardDescription>Your available AI models for answer generation</CardDescription>
          </CardHeader>
          
          {models.length === 0 && (
            <Card className="p-8 text-center space-y-4">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
                <Zap className="h-6 w-6" />
              </div>
              <h3 className="font-semibold text-foreground">No models configured</h3>
              <p className="text-sm text-muted-foreground">
                Add AI models above to enable real-time answer generation.
              </p>
              <Button
                onClick={() => setActivePage('new-interview')}
                variant="primary"
                className="w-full"
              >
                Add Model Now
              </Button>
            </Card>
          )}

          {models.length > 0 && (
            <div className="space-y-2">
              {models.map((model) => {
                const isDefault = settings.defaultModel === model.id;
                const isFast = model.isFast;
                
                return (
                  <Card 
                    key={model.id} 
                    className="p-3 rounded-xl transition-all duration-200"
                    style={{ background: isDefault ? 'rgba(168, 85, 247, 0.1)' : 'transparent' }}
                  >
                    <div className="flex items-center gap-3">
                      <div className="flex-shrink-0">
                        <Badge
                          variant={isDefault ? 'primary' : 'neutral'}
                          size="sm"
                        >
                          {isDefault ? 'Default' : ''}
                        </Badge>
                        <Badge
                          variant={isFast ? 'success' : 'neutral'}
                          size="sm"
                          className="ml-2"
                        >
                          {' '}{isFast ? 'Fast' : ''}
                        </Badge>
                      </div>
                      
                      <div className="flex-1 min-w-0">
                        <div className="font-medium text-foreground truncate">
                          {model.name}
                        </div>
                        <div className="text-xs text-muted-foreground">
                          {model.model}
                        </div>
                      </div>
                      
                      <div className="flex items-center gap-2">
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 w-6 rounded-full p-1"
                          onClick={() => testModel(model)}
                        >
                          <Loader2 className="h-3.5 w-3.5" />
                        </Button>
                        
                        {isDefault ? null : (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-6 w-6 rounded-full p-1"
                            onClick={() => handleRemoveModel(model.id)}
                          >
                            <XCircle className="h-3 w-3" />
                          </Button>
                        )}
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          )}
        </Card>

        {/* Quick Actions */}
        <Card className="p-6">
          <CardHeader>
            <CardTitle>Quick Actions</CardTitle>
          </CardHeader>
          
          <div className="grid grid-cols-2 gap-3">
            <Button
              onClick={() => setDefaultModel(models[0]?.id || '')}
              variant="secondary"
              size="sm"
              disabled={models.length === 0}
              className="w-full"
            >
              Set as Default
            </Button>
            
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate('/interview-history')}
              className="w-full"
            >
              View History
            </Button>
          </div>
        </Card>

      </main>
    </div>
  );
};