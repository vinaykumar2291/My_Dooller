import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  Dot,
  ChevronLeft,
  ChevronRight,
  X,
  Minimize,
  Copy,
  Check,
  FileText,
  Upload,
  Terminal,
  Target,
  Search,
  Mic,
  Settings,
  Eye,
  EyeOff,
  Zap,
  Brain,
  FolderOpen,
  Trash2,
  ArrowUpRight,
  ChevronDown,
  ChevronUp
} from 'lucide-react';

const TABS = ['Code', 'STAR', 'Context'] as const;
type Tab = typeof TABS[number];

interface ResponseItem {
  id: string;
  type: 'code' | 'star';
  question: string;
  answer: {
    code?: {
      language: string;
      solution: string;
      complexity: { time: string; space: string };
      logic: string[];
    };
    star?: {
      situation: string;
      task: string;
      action: string;
      result: string;
    };
  };
  timestamp: number;
}

export const OverlayHUD: React.FC = () => {
  // Window state
  const [isVisible, setIsVisible] = useState(true);
  const [opacity, setOpacity] = useState(0.85);
  const [activeTab, setActiveTab] = useState<Tab>('Code');
  const [resumeLoaded, setResumeLoaded] = useState(false);
  const [resumeText, setResumeText] = useState('');
  const [showContextDrawer, setShowContextDrawer] = useState(false);
  const [historyIndex, setHistoryIndex] = useState(0);
  const [isStealth, setIsStealth] = useState(false);
  
  // Drag state
  const [isDragging, setIsDragging] = useState(false);
  const dragOffset = useRef({ x: 0, y: 0 });
  
  // Window ref for Electron IPC
  const windowRef = useRef<Electron.BrowserWindow | null>(null);
  
  // Sample history data
  const [history, setHistory] = useState<ResponseItem[]>([
    {
      id: '1',
      type: 'code',
      question: 'Two Sum - Find indices of two numbers that add up to target',
      answer: {
        code: {
          language: 'python',
          solution: `def twoSum(nums, target):\n    hashmap = {}\n    for i, num in enumerate(nums):\n        complement = target - num\n        if complement in hashmap:\n            return [hashmap[complement], i]\n        hashmap[num] = i\n    return []`,
          complexity: { time: 'O(n)', space: 'O(n)' },
          logic: [
            'Use hash map for O(1) lookups',
            'Store each number with its index',
            'Check if complement exists before adding current',
            'Single pass through array'
          ]
        }
      },
      timestamp: Date.now() - 300000
    },
    {
      id: '2',
      type: 'star',
      question: 'Tell me about a challenging project you led',
      answer: {
        star: {
          situation: 'Led migration of legacy monolith to microservices at scale',
          task: 'Zero-downtime migration serving 10M+ daily users',
          action: 'Designed strangler fig pattern, built CI/CD pipelines, coordinated 5 teams',
          result: 'Completed in 6 months, 40% latency reduction, $2M annual savings'
        }
      },
      timestamp: Date.now() - 600000
    }
  ]);

  // Current response based on history index
  const currentResponse = history[historyIndex] || null;
  const canGoPrev = historyIndex > 0;
  const canGoNext = historyIndex < history.length - 1;

  // Initialize window controls and screen capture protection
  useEffect(() => {
    if (typeof window !== 'undefined' && window.aiOverlay) {
      // Enable screen capture protection (WDA_EXCLUDEFROMCAPTURE)
      window.aiOverlay.overlay?.enableStealthMode?.(true);
      
      // Set initial opacity
      window.aiOverlay.overlay?.setOpacity?.(opacity);
      
      // Make window draggable from header
      window.aiOverlay.overlay?.setDraggableRegion?.('header');
    }
  }, [opacity]);

  // Handle opacity change
  const handleOpacityChange = useCallback((value: number) => {
    setOpacity(value);
    window.aiOverlay?.overlay?.setOpacity?.(value);
  }, []);

  // Toggle stealth mode (invisible to screen capture)
  const toggleStealth = useCallback(() => {
    const newStealth = !isStealth;
    setIsStealth(newStealth);
    window.aiOverlay?.overlay?.enableStealthMode?.(newStealth);
  }, [isStealth]);

  // Toggle visibility
  const toggleVisibility = useCallback(() => {
    setIsVisible(v => !v);
    window.aiOverlay?.overlay?.toggle?.(!isVisible);
  }, [isVisible]);

  // Clear history
  const clearHistory = useCallback(() => {
    setHistory([]);
    setHistoryIndex(0);
  }, []);

  // Drag handlers
  const handleDragStart = (e: React.MouseEvent) => {
    if (e.target instanceof HTMLElement && e.target.closest('button, input, [data-nodrag]')) return;
    setIsDragging(true);
    dragOffset.current = {
      x: e.clientX,
      y: e.clientY
    };
    window.aiOverlay?.overlay?.startDrag?.();
  };

  const handleDrag = (e: React.MouseEvent) => {
    if (!isDragging) return;
    const dx = e.clientX - dragOffset.current.x;
    const dy = e.clientY - dragOffset.current.y;
    window.aiOverlay?.overlay?.moveBy?.(dx, dy);
    dragOffset.current = { x: e.clientX, y: e.clientY };
  };

  const handleDragEnd = () => {
    setIsDragging(false);
  };

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key === 'Enter') {
        // Code Solve
        console.log('Code Solve triggered');
      }
      if (e.ctrlKey && e.shiftKey && e.key === 'S') {
        // STAR Answer
        console.log('STAR Answer triggered');
      }
      if (e.ctrlKey && e.key === 'h') {
        // Toggle stealth
        toggleStealth();
      }
      if (e.ctrlKey && e.key === 'ArrowLeft' && canGoPrev) {
        setHistoryIndex(i => i - 1);
      }
      if (e.ctrlKey && e.key === 'ArrowRight' && canGoNext) {
        setHistoryIndex(i => i + 1);
      }
    };
    
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [canGoPrev, canGoNext, toggleStealth]);

  // Copy to clipboard
  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
  };

  // Resume upload handler
  const handleResumeUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file && file.type === 'application/pdf') {
      const reader = new FileReader();
      reader.onload = (event) => {
        // In real app, send to backend for PDF parsing
        setResumeLoaded(true);
        setResumeText('Resume parsed and loaded...');
      };
      reader.readAsText(file);
    }
  };

  if (!isVisible) {
    return (
      <div 
        className="overlay-hidden-indicator"
        onClick={toggleVisibility}
        title="Click to show overlay"
      >
        <Dot className="text-primary" />
        <span>AIOverLay</span>
      </div>
    );
  }

  return (
    <div 
      className={`overlay-hud ${isStealth ? 'stealth' : ''}`}
      style={{ opacity }}
      onMouseDown={handleDragStart}
      onMouseMove={handleDrag}
      onMouseUp={handleDragEnd}
      onMouseLeave={handleDragEnd}
    >
      {/* Header Bar */}
      <header className="hud-header" data-draggable="true">
        {/* Stealth indicator */}
        <div className="stealth-indicator" title={isStealth ? 'Stealth ON - Invisible to screen capture' : 'Stealth OFF - Visible in screen capture'}>
          <Dot 
            className={isStealth ? 'stealth-on' : 'stealth-off'}
            size={8}
          />
        </div>

        {/* Opacity slider */}
        <div className="opacity-control" title="Opacity">
          <input
            type="range"
            min="0.3"
            max="1"
            step="0.05"
            value={opacity}
            onChange={(e) => handleOpacityChange(parseFloat(e.target.value))}
            className="opacity-slider"
          />
        </div>

        {/* Resume status pill */}
        <div className="resume-pill">
          <FileText size={12} />
          <span>{resumeLoaded ? 'Resume Loaded' : 'No Resume'}</span>
          {resumeLoaded && (
            <button 
              className="pill-btn"
              onClick={() => { setResumeLoaded(false); setResumeText(''); }}
              title="Clear resume"
            >
              <X size={10} />
            </button>
          )}
        </div>

        {/* Quick action buttons */}
        <div className="header-actions">
          <button 
            className="icon-btn"
            onClick={toggleContextDrawer}
            title={showContextDrawer ? 'Hide Context' : 'Show Context Drawer'}
            data-nodrag
          >
            <Brain size={14} />
          </button>
          <button 
            className="icon-btn"
            onClick={clearHistory}
            title="Clear History"
            data-nodrag
          >
            <Trash2 size={14} />
          </button>
          <button 
            className="icon-btn minimize-btn"
            onClick={() => window.aiOverlay?.window?.minimize?.()}
            title="Minimize"
            data-nodrag
          >
            <Minimize size={14} />
          </button>
          <button 
            className="icon-btn close-btn"
            onClick={toggleVisibility}
            title="Hide Overlay (Ctrl+H to toggle)"
            data-nodrag
          >
            <X size={14} />
          </button>
        </div>
      </header>

      {/* Tab Bar */}
      <div className="tab-bar" role="tablist">
        {TABS.map((tab) => (
          <button
            key={tab}
            role="tab"
            className={`tab-btn ${activeTab === tab ? 'active' : ''}`}
            onClick={() => { setActiveTab(tab); setShowContextDrawer(tab === 'Context'); }}
            aria-selected={activeTab === tab}
            data-nodrag
          >
            {tab === 'Code' && <Terminal size={13} />}
            {tab === 'STAR' && <Target size={13} />}
            {tab === 'Context' && <FolderOpen size={13} />}
            <span>{tab}</span>
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div className="tab-content">
        {/* CODE TAB */}
        {activeTab === 'Code' && currentResponse?.type === 'code' && (
          <div className="code-tab">
            <div className="code-header">
              <span className="question-preview">{currentResponse.question}</span>
              <div className="complexity-badges">
                <span className="badge time">Time: {currentResponse.answer.code?.complexity.time}</span>
                <span className="badge space">Space: {currentResponse.answer.code?.complexity.space}</span>
              </div>
            </div>
            
            <pre className="code-block">
              <code>{currentResponse.answer.code?.solution}</code>
            </pre>

            {currentResponse.answer.code?.logic && (
              <div className="logic-bullets">
                <h4>Logic</h4>
                <ul>
                  {currentResponse.answer.code.logic.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="tab-actions">
              <button 
                className="action-btn copy-btn"
                onClick={() => copyToClipboard(currentResponse.answer.code?.solution || '')}
                data-nodrag
              >
                <Copy size={14} />
                <span>Copy</span>
              </button>
            </div>
          </div>
        )}

        {activeTab === 'Code' && !currentResponse && (
          <div className="empty-state">
            <Terminal size={32} />
            <p>No code response yet</p>
            <span className="hint">Press Ctrl+Enter to solve</span>
          </div>
        )}

        {/* STAR TAB */}
        {activeTab === 'STAR' && currentResponse?.type === 'star' && (
          <div className="star-tab">
            <div className="question-preview">{currentResponse.question}</div>
            
            <div className="star-grid">
              {[
                { key: 'situation', label: 'Situation', icon: '📍', content: currentResponse.answer.star?.situation },
                { key: 'task', label: 'Task', icon: '🎯', content: currentResponse.answer.star?.task },
                { key: 'action', label: 'Action', icon: '⚡', content: currentResponse.answer.star?.action },
                { key: 'result', label: 'Result', icon: '📈', content: currentResponse.answer.star?.result }
              ].map(({ key, label, icon, content }) => (
                <div key={key} className="star-card">
                  <div className="star-card-header">
                    <span className="star-icon">{icon}</span>
                    <span className="star-label">{label}</span>
                  </div>
                  <p className="star-content">{content}</p>
                </div>
              ))}
            </div>

            <div className="tab-actions">
              <button 
                className="action-btn copy-btn"
                onClick={() => {
                  const star = currentResponse.answer.star;
                  const text = `Situation: ${star?.situation}\nTask: ${star?.task}\nAction: ${star?.action}\nResult: ${star?.result}`;
                  copyToClipboard(text);
                }}
                data-nodrag
              >
                <Copy size={14} />
                <span>Copy STAR</span>
              </button>
            </div>
          </div>
        )}

        {activeTab === 'STAR' && !currentResponse && (
          <div className="empty-state">
            <Target size={32} />
            <p>No STAR response yet</p>
            <span className="hint">Press Ctrl+Shift+S for STAR answer</span>
          </div>
        )}

        {/* CONTEXT DRAWER */}
        {activeTab === 'Context' && (
          <div className="context-tab">
            <div className="context-section">
              <h3>Resume Context</h3>
              <div className="resume-upload">
                <input
                  type="file"
                  accept=".pdf,.txt"
                  onChange={handleResumeUpload}
                  id="resume-upload"
                  className="file-input"
                />
                <label htmlFor="resume-upload" className="upload-btn">
                  <Upload size={16} />
                  <span>{resumeLoaded ? 'Replace Resume' : 'Upload Resume (PDF/TXT)'}</span>
                </label>
              </div>
              
              {resumeLoaded && (
                <div className="resume-preview">
                  <FileText size={16} />
                  <span>Resume loaded ✓</span>
                  <button 
                    className="clear-btn"
                    onClick={() => { setResumeLoaded(false); setResumeText(''); }}
                    data-nodrag
                  >
                    <X size={12} />
                  </button>
                </div>
              )}

              <label className="toggle-label">
                <input
                  type="checkbox"
                  checked={resumeLoaded}
                  onChange={(e) => {
                    if (!e.target.checked) {
                      setResumeLoaded(false);
                      setResumeText('');
                    }
                  }}
                />
                <span>Use resume for personalized answers</span>
              </label>
            </div>

            <div className="context-section">
              <h3>Quick Actions</h3>
              <div className="quick-actions">
                <button className="quick-btn" data-nodrag>
                  <Zap size={16} />
                  <span>Analyze Screen</span>
                  <kbd>Ctrl+Shift+A</kbd>
                </button>
                <button className="quick-btn" data-nodrag>
                  <Mic size={16} />
                  <span>Voice Input</span>
                  <kbd>Ctrl+M</kbd>
                </button>
                <button className="quick-btn" data-nodrag>
                  <Search size={16} />
                  <span>Ask Question</span>
                  <kbd>Ctrl+/</kbd>
                </button>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'Code' && !history.length && (
          <div className="empty-state">
            <Terminal size={32} />
            <p>Start your interview</p>
            <span className="hint">Press Ctrl+Enter for code solutions</span>
          </div>
        )}
      </div>

      {/* Bottom Action Bar */}
      <footer className="action-bar">
        <div className="history-nav">
          <button 
            className="nav-btn"
            onClick={() => setHistoryIndex(i => Math.max(0, i - 1))}
            disabled={!canGoPrev}
            aria-label="Previous response"
            data-nodrag
          >
            <ChevronLeft size={16} />
          </button>
          <span className="history-indicator">
            {history.length > 0 ? `${historyIndex + 1} / ${history.length}` : '—'}
          </span>
          <button 
            className="nav-btn"
            onClick={() => setHistoryIndex(i => Math.min(history.length - 1, i + 1))}
            disabled={!canGoNext}
            aria-label="Next response"
            data-nodrag
          >
            <ChevronRight size={16} />
          </button>
        </div>

        <div className="action-triggers">
          <button className="action-pill primary" data-nodrag>
            <Terminal size={14} />
            <span>Code Solve</span>
            <kbd>Ctrl+Enter</kbd>
          </button>
          <button className="action-pill secondary" data-nodrag>
            <Target size={14} />
            <span>STAR Answer</span>
            <kbd>Ctrl+Shift+S</kbd>
          </button>
          <button className="action-pill tertiary" data-nodrag>
            <Search size={14} />
            <span>Analyze Screen</span>
            <kbd>Ctrl+Shift+A</kbd>
          </button>
          <button className="action-pill ghost" data-nodrag>
            <Mic size={14} />
            <span>Ask Input</span>
            <kbd>Ctrl+/</kbd>
          </button>
        </div>

        <div className="stealth-toggle">
          <button 
            className={`stealth-btn ${isStealth ? 'active' : ''}`}
            onClick={toggleStealth}
            title="Toggle Stealth Mode (Ctrl+H)"
            data-nodrag
          >
            {isStealth ? <EyeOff size={14} /> : <Eye size={14} />}
            <span>{isStealth ? 'Stealth ON' : 'Stealth OFF'}</span>
          </button>
        </div>
      </footer>

      {/* Context Drawer Overlay */}
      {showContextDrawer && activeTab !== 'Context' && (
        <div className="context-drawer-overlay" onClick={() => setShowContextDrawer(false)}>
          <div className="context-drawer" onClick={(e) => e.stopPropagation()}>
            <div className="drawer-header">
              <h3>Resume Context</h3>
              <button onClick={() => setShowContextDrawer(false)} data-nodrag>
                <X size={16} />
              </button>
            </div>
            <div className="drawer-content">
              <div className="resume-upload">
                <input
                  type="file"
                  accept=".pdf,.txt"
                  onChange={handleResumeUpload}
                  id="drawer-resume-upload"
                  className="file-input"
                />
                <label htmlFor="drawer-resume-upload" className="upload-btn">
                  <Upload size={16} />
                  <span>{resumeLoaded ? 'Replace Resume' : 'Upload Resume'}</span>
                </label>
              </div>
              
              {resumeLoaded && (
                <label className="toggle-label">
                  <input
                    type="checkbox"
                    checked={resumeLoaded}
                    onChange={(e) => {
                      if (!e.target.checked) {
                        setResumeLoaded(false);
                        setResumeText('');
                      }
                    }}
                  />
                  <span>Use resume for personalized answers</span>
                </label>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default OverlayHUD;