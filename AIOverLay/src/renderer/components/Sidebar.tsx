'use client';

import React from 'react';
import { useUIStore, useSessionStore } from '../../context/stores';
import { 
  LayoutDashboard, 
  Video, 
  History, 
  FileText, 
  Briefcase, 
  FolderOpen, 
  Settings as SettingsIcon, 
  Sparkles,
  Play,
  ArrowUpRight,
  Clock,
  CheckCircle2,
  Cpu
} from 'lucide-react';
import { Button } from '../ui/Button';
import { Card } from '../ui/Card';
import { Badge } from '../ui/BadgeToggle';
import { formatRelativeTime } from '../../utils/helpers';

export const Sidebar: React.FC = () => {
  const { activePage, setActivePage, sidebarOpen, toggleSidebar } = useUIStore();
  
  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'new-interview', label: 'Start Interview', icon: Video, highlight: true },
    { id: 'sessions', label: 'Interview History', icon: History },
    { id: 'resume', label: 'Resume', icon: FileText },
    { id: 'job-description', label: 'Job Description', icon: Briefcase },
    { id: 'documents', label: 'Documents', icon: FolderOpen },
    { id: 'ai-settings', label: 'AI Settings', icon: SettingsIcon },
  ];

  return (
    <aside
      className={cn(
        'flex flex-col border-r border-border bg-white dark:bg-gray-900 transition-all duration-300 z-30',
        sidebarOpen ? 'w-64' : 'w-20'
      )}
    >
      {/* Brand Header */}
      <div className="flex items-center justify-between px-6 py-5 border-b border-border">
        <div className={cn('flex items-center gap-3 overflow-hidden', !sidebarOpen && 'justify-center w-full')}>
          <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-md shadow-primary/20">
            <Sparkles className="h-5 w-5" />
          </div>
          {sidebarOpen && (
            <div className="flex flex-col">
              <span className="font-bold text-lg tracking-tight bg-gradient-to-r from-primary to-purple-600 bg-clip-text text-transparent">
                AIOverLay
              </span>
              <span className="text-[10px] text-muted-foreground font-medium uppercase tracking-wider">
                Interview Companion
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Navigation Items */}
      <nav className="flex-1 px-3 py-4 space-y-1.5 overflow-y-auto scrollbar-thin">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = activePage === item.id;
          
          return (
            <button
              key={item.id}
              onClick={() => setActivePage(item.id)}
              className={cn(
                'w-full flex items-center gap-3 px-3.5 py-3 rounded-xl font-medium text-sm transition-all duration-200 group',
                isActive
                  ? 'bg-primary text-primary-foreground shadow-md shadow-primary/20'
                  : 'text-muted-foreground hover:bg-gray-100 dark:hover:bg-gray-800 hover:text-foreground',
                !sidebarOpen && 'justify-center px-2',
                item.highlight && !isActive && 'border border-primary/30 bg-primary/5 text-primary hover:bg-primary/10'
              )}
              title={!sidebarOpen ? item.label : undefined}
            >
              <Icon className={cn('h-5 w-5 flex-shrink-0 transition-transform group-hover:scale-110', isActive && 'text-primary-foreground')} />
              {sidebarOpen && <span className="truncate">{item.label}</span>}
              {sidebarOpen && item.highlight && !isActive && (
                <span className="ml-auto flex h-2 w-2 rounded-full bg-primary animate-pulse" />
              )}
            </button>
          );
        })}
      </nav>

      {/* Footer Info / Quick Status */}
      {sidebarOpen && (
        <div className="p-4 m-3 rounded-2xl bg-gray-50 dark:bg-gray-800/50 border border-border/50">
          <div className="flex items-center gap-3 mb-2">
            <div className="h-2 w-2 rounded-full bg-green-500 animate-pulse" />
            <span className="text-xs font-semibold text-foreground">System Ready</span>
          </div>
          <p className="text-[11px] text-muted-foreground leading-relaxed">
            AIOverLay is ready to assist in your next live interview.
          </p>
        </div>
      )}
    </aside>
  );
};