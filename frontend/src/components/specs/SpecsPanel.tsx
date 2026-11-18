import type { StageProps } from '@/components/board/BoardStageContent';
import { StageList } from '@/components/workflow/StageList';
export function SpecsPanel(props: StageProps) { return <StageList {...props} kind="spec" />; }
