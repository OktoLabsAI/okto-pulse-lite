import { useEffect, useRef, useState } from 'react';
import { BookOpen, ChevronDown, Menu, Moon, PanelLeftClose, PanelLeftOpen, Plus, RefreshCw, Settings, Sun } from 'lucide-react';
import pulseWordmark from '@/assets/pulse-wordmark.svg';
import pulseWordmarkLight from '@/assets/pulse-wordmark-light.svg';
import { useTheme } from '@/hooks/useTheme';
import type { Item } from '@/services/workspace';

interface HeaderProps {
  currentBoard: Item | null;
  sidebarOpen: boolean;
  isRefreshing: boolean;
  onToggleSidebar: () => void;
  onCreateBoard: () => void;
  onRefreshBoard: () => void;
  onOpenKnowledge: () => void;
  onOpenSettings: () => void;
}

const MENU_ROW = 'w-full text-left px-4 py-2 text-sm text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 flex items-center gap-2';

export function Header({ currentBoard, sidebarOpen, isRefreshing, onToggleSidebar, onCreateBoard, onRefreshBoard, onOpenKnowledge, onOpenSettings }: HeaderProps) {
  const [showMenu, setShowMenu] = useState(false);
  const menu = useRef<HTMLDivElement>(null);
  const { theme, toggle } = useTheme();
  useEffect(() => {
    if (!showMenu) return;
    const dismiss = (event: PointerEvent) => {
      if (!menu.current?.contains(event.target as Node)) setShowMenu(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setShowMenu(false);
    };
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('keydown', escape);
    };
  }, [showMenu]);

  return (
    <header className="px-4 py-2 border-b backdrop-blur-md bg-white/80 dark:bg-black/90 border-surface-200/50 dark:border-gray-800/60 relative z-20">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button onClick={onToggleSidebar} className="p-1.5 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 hover:bg-gray-100 dark:hover:bg-white/10 rounded-lg transition-colors"
            title={sidebarOpen ? 'Hide sidebar' : 'Show sidebar'} aria-expanded={sidebarOpen}>
            {sidebarOpen ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
          </button>
          <div className="flex items-center">
            <img src={pulseWordmarkLight} alt="Okto Pulse" className="h-7 w-auto dark:hidden" />
            <img src={pulseWordmark} alt="Okto Pulse" className="h-7 w-auto hidden dark:block" />
          </div>
          {currentBoard && <span className="text-sm text-gray-500 dark:text-gray-400">/ {currentBoard.title}</span>}
        </div>
        <div className="flex items-center gap-3">
          {currentBoard && (
            <button onClick={onRefreshBoard} disabled={isRefreshing} className="btn btn-secondary flex items-center gap-1 text-sm" title="Refresh board" data-tour-id="board.refresh">
              <RefreshCw size={16} className={isRefreshing ? 'animate-spin' : ''} />
            </button>
          )}
          <div className="relative" ref={menu}>
            <button aria-label="Menu" aria-expanded={showMenu} onClick={() => setShowMenu(open => !open)}
              className={`btn btn-secondary flex items-center gap-1 text-sm ${showMenu ? 'ring-2 ring-blue-300' : ''}`}>
              <Menu size={16} /><ChevronDown size={12} />
            </button>
            {showMenu && (
              <div className="absolute right-0 top-full mt-2 w-56 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg shadow-xl z-50 py-1">
                <button className={MENU_ROW} onClick={() => { setShowMenu(false); onCreateBoard(); }}><Plus size={14} />New Dashboard</button>
                {currentBoard && <button className={MENU_ROW} onClick={() => { setShowMenu(false); onOpenKnowledge(); }}><BookOpen size={14} />Knowledge Workspace</button>}
                <hr className="my-1 border-gray-200 dark:border-gray-700" />
                {currentBoard && <button className={MENU_ROW} onClick={() => { setShowMenu(false); onOpenSettings(); }}><Settings size={14} />Board</button>}
                <button className={MENU_ROW} onClick={() => { setShowMenu(false); toggle(); }}>
                  {theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
                  {theme === 'dark' ? 'Light Mode' : 'Dark Mode'}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
