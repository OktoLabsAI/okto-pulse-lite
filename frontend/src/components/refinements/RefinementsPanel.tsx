import type { StageProps } from '@/components/board/BoardStageContent';
import { StageList } from '@/components/workflow/StageList';
export function RefinementsPanel(props: StageProps) { return <StageList {...props} kind="refinement" />; }
