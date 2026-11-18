import { IdeationsPanel } from '@/components/ideations/IdeationsPanel';
import { RefinementsPanel } from '@/components/refinements/RefinementsPanel';
import { SpecsPanel } from '@/components/specs/SpecsPanel';
import { KanbanBoard } from '@/components/kanban/KanbanBoard';

export type StageTabId = 'ideations' | 'refinements' | 'specs' | 'tasks';
export interface StageProps { boardId: string; refreshKey: number }

const PANELS = { ideations: IdeationsPanel, refinements: RefinementsPanel, specs: SpecsPanel, tasks: KanbanBoard };

export function BoardStageContent({ activeTab, ...props }: StageProps & { activeTab: StageTabId }) {
  const Panel = PANELS[activeTab];
  return <Panel {...props} />;
}
