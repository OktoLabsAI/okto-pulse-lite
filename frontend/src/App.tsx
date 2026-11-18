import { useState } from 'react';
import { FileCheck2, Lightbulb, Microscope, Rocket } from 'lucide-react';
import { BoardStageContent, type StageTabId } from '@/components/board/BoardStageContent';
import { CreateBoardModal } from '@/components/layout/CreateBoardModal';
import { BoardSettingsModal } from '@/components/layout/BoardSettingsModal';
import { Header } from '@/components/layout/Header';
import { Sidebar } from '@/components/layout/Sidebar';
import { KnowledgeWorkspace } from '@/components/resources/KnowledgeWorkspace';
import { PulseToaster } from '@/components/shared/PulseToaster';
import { list, useQuery, type Item } from '@/services/workspace';

const STAGE_TABS = [
  { id: 'ideations', label: 'Ideations', Icon: Lightbulb,
    iconActive: 'text-amber-500 dark:text-amber-400', iconInactive: 'text-amber-500/70 dark:text-amber-400/60',
    labelActive: 'text-amber-700 dark:text-amber-300', pillActiveRing: 'ring-1 ring-amber-200 dark:ring-amber-500/30' },
  { id: 'refinements', label: 'Refinements', Icon: Microscope,
    iconActive: 'text-cyan-600 dark:text-cyan-400', iconInactive: 'text-cyan-500/70 dark:text-cyan-400/60',
    labelActive: 'text-cyan-700 dark:text-cyan-300', pillActiveRing: 'ring-1 ring-cyan-200 dark:ring-cyan-500/30' },
  { id: 'specs', label: 'Specs', Icon: FileCheck2,
    iconActive: 'text-violet-600 dark:text-violet-400', iconInactive: 'text-violet-500/70 dark:text-violet-400/60',
    labelActive: 'text-violet-700 dark:text-violet-300', pillActiveRing: 'ring-1 ring-violet-200 dark:ring-violet-500/30' },
  { id: 'tasks', label: 'Tasks', Icon: Rocket,
    iconActive: 'text-emerald-600 dark:text-emerald-400', iconInactive: 'text-emerald-500/70 dark:text-emerald-400/60',
    labelActive: 'text-emerald-700 dark:text-emerald-300', pillActiveRing: 'ring-1 ring-emerald-200 dark:ring-emerald-500/30' },
] as const;

export default function App() {
  const [activeTab, setActiveTab] = useState<StageTabId>('ideations');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [createBoardOpen, setCreateBoardOpen] = useState(false);
  const [knowledgeOpen, setKnowledgeOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedId, setSelectedId] = useState(() => localStorage.getItem('pulse-lite:last-board'));
  const boardsQuery = useQuery(signal => list('pulse-lite://workspace', 'projects', signal), [refreshKey]);
  const boards = (boardsQuery.data ?? []).filter(board => !board.archived);
  const currentBoard = boards.find(board => board.id === selectedId) ?? boards[0] ?? null;
  const refresh = () => setRefreshKey(key => key + 1);
  const selectBoard = (id: string) => {
    setSelectedId(id);
    localStorage.setItem('pulse-lite:last-board', id);
  };
  const onCreated = (board: Item) => {
    selectBoard(board.id);
    setCreateBoardOpen(false);
    refresh();
  };

  return (
    <div className="flex h-screen min-h-0 flex-col overflow-hidden bg-surface-50 dark:bg-surface-950">
      <Header currentBoard={currentBoard} onCreateBoard={() => setCreateBoardOpen(true)}
        onRefreshBoard={refresh} isRefreshing={boardsQuery.loading} sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen(open => !open)} onOpenKnowledge={() => setKnowledgeOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)} />
      <PulseToaster />
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <Sidebar isOpen={sidebarOpen} boards={boards} currentBoard={currentBoard}
          onSelectBoard={selectBoard} onCreateBoard={() => setCreateBoardOpen(true)} />
        <main className="flex min-h-0 flex-1 min-w-0 flex-col overflow-hidden p-4">
          {currentBoard ? (
            <>
              <div className="flex max-w-full shrink-0 items-center gap-1 mb-4 overflow-x-auto bg-surface-200/60 dark:bg-surface-800/60 backdrop-blur-sm rounded-xl p-0.5 w-fit border border-surface-200/40 dark:border-surface-700/30"
                data-tour-id="board.tabs" role="group" aria-label="Board views">
                {STAGE_TABS.map(tab => {
                  const isActive = activeTab === tab.id;
                  const Icon = tab.Icon;
                  return (
                    <button key={tab.id} onClick={() => setActiveTab(tab.id)} title={tab.label} aria-pressed={isActive}
                      className={`flex shrink-0 items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-sm font-medium transition-all duration-200 ${
                        isActive ? `bg-white dark:bg-surface-700 shadow-sm ${tab.pillActiveRing} ${tab.labelActive}`
                          : 'text-surface-500 dark:text-surface-400 hover:text-surface-900 dark:hover:text-white'
                      }`}>
                      <Icon size={15} className={`shrink-0 transition-colors ${isActive ? tab.iconActive : tab.iconInactive}`} />
                      {tab.label}
                    </button>
                  );
                })}
              </div>
              <div className="min-h-0 min-w-0 flex-1 overflow-hidden">
                <BoardStageContent key={currentBoard.id} activeTab={activeTab} boardId={currentBoard.id} refreshKey={refreshKey} />
              </div>
            </>
          ) : (
            <div className="h-full flex items-center justify-center">
              <div className="text-center text-gray-500 dark:text-gray-400">
                <p className="mb-4" role={boardsQuery.error ? 'alert' : undefined}>
                  {boardsQuery.error ?? (boardsQuery.loading ? 'Loading boards…' : 'Select or create a board to get started')}
                </p>
                {boardsQuery.error ? (
                  <button onClick={refresh} className="btn btn-secondary">Reload boards</button>
                ) : !boardsQuery.loading && (
                  <button onClick={() => setCreateBoardOpen(true)} className="btn btn-primary">Create Board</button>
                )}
              </div>
            </div>
          )}
        </main>
      </div>
      <CreateBoardModal isOpen={createBoardOpen} onClose={() => setCreateBoardOpen(false)} onCreated={onCreated} />
      {currentBoard && knowledgeOpen && <KnowledgeWorkspace board={currentBoard} onClose={() => setKnowledgeOpen(false)} />}
      {currentBoard && settingsOpen && <BoardSettingsModal board={currentBoard} onClose={() => setSettingsOpen(false)} onSaved={refresh} />}
    </div>
  );
}
