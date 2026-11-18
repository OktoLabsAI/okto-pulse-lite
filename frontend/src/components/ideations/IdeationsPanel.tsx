import type { StageProps } from '@/components/board/BoardStageContent';
import { StageList } from '@/components/workflow/StageList';
export function IdeationsPanel(props: StageProps) { return <StageList {...props} kind="ideation" />; }
