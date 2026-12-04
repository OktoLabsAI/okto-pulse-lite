import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ShareBoardModal } from './src/components/layout/ShareBoardModal';
import { PolicyWaiverRequestDialog } from './src/components/policy-compliance/PolicyWaiverDialogs';
import { ApiProvider } from './src/contexts/ApiContext';
import { portalAdapter } from './src/adapters';
import type { SemanticFindingDetail } from './src/types/policy-governance';
import './src/index.css';

const board = 'fixture-board';
const finding: SemanticFindingDetail = {
  projection: 'detail', finding_id: 'fixture-finding', receipt_id: 'fixture-receipt', board_id: board,
  entity_type: 'spec', subject_id: 'fixture-spec', subject_version: 7, validation_edition: null,
  lifecycle_state: 'current', guideline_id: 'fixture-guideline', guideline_revision_id: 'fixture-revision',
  binding_id: 'fixture-binding', metric_id: 'fixture-metric', metric_code: 'Architecture.Segregation:v2',
  currentness: 'current', currentness_reasons: [], created_at: '2026-11-30T00:00:00Z',
  metric_result_id: 'fixture-result', binding_revision: 3, rationale: 'Keep the application boundary explicit.',
  evidence_refs: [{source_type:'spec', source_id:'fixture-spec', source_version:7, content_hash:'a'.repeat(64)}],
  pinpoints: [],
};

function ComponentFixture() {
  const [active, setActive] = useState<'share' | 'waiver' | null>(null);
  const close = () => setActive(null);
  return <>
    <main data-standalone-share={String(Boolean(portalAdapter.ShareBoardModal))} className="p-6">
      <button type="button" onClick={() => setActive('share')}>Open Share Board</button>
      <button type="button" onClick={() => setActive('waiver')}>Open waiver request</button>
    </main>
    <ShareBoardModal isOpen={active === 'share'} onClose={close} boardId={board} boardName="Fixture Board" />
    {active === 'waiver' && <PolicyWaiverRequestDialog
      boardId={board} finding={finding} onClose={close}
      onCompleted={() => { throw new Error('The isolated capture does not submit a waiver'); }}
    />}
  </>;
}

createRoot(document.getElementById('root')!).render(<ApiProvider><ComponentFixture /></ApiProvider>);
