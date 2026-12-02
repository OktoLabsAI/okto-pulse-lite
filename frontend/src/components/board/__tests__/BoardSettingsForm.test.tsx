import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { BoardSettingsForm } from '../BoardSettingsForm';
import type { BoardSettings } from '@/types';

const baseSettings: BoardSettings = {
  max_scenarios_per_card: 2,
  skip_test_coverage_global: false,
  skip_rules_coverage_global: false,
  skip_trs_coverage_global: false,
  skip_code_evidence_coverage_global: false,
  skip_contract_coverage_global: false,
  skip_ir_coverage_global: false,
  skip_or_coverage_global: false,
  skip_decisions_coverage_global: false,
  reviewer_separation_mode: 'enforce',
  require_task_validation: false,
  min_confidence: 70,
  min_completeness: 70,
  max_drift: 30,
};

describe('BoardSettingsForm — Task Validation threshold labels', () => {
  it.each([
    ['Min Confidence', 'min_confidence'],
    ['Min Completeness', 'min_completeness'],
    ['Max Drift', 'max_drift'],
  ])('announces %s and saves its value from the keyboard', (label, setting) => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={{ ...baseSettings, require_task_validation: true }} onChange={onChange} />);
    const input = screen.getByRole('spinbutton', { name: label });
    expect(screen.getByLabelText(label)).toBe(input);
    input.focus();
    fireEvent.change(input, { target: { value: '81' } });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onChange).toHaveBeenCalledExactlyOnceWith({ [setting]: 81 });
  });
});

describe('BoardSettingsForm — missing reference policy', () => {
  it('defaults to advisory without writing and saves only the human selection', () => {
    const onChange = vi.fn();
    const { rerender } = render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    const field = screen.getByRole('combobox', { name: 'Missing reference closeout' });
    expect(field).toHaveValue('advisory');
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.change(field, { target: { value: 'blocking' } });
    expect(onChange).toHaveBeenCalledExactlyOnceWith({ missing_link_gate: 'blocking' });
    rerender(<BoardSettingsForm settings={{ ...baseSettings, missing_link_gate: 'blocking' }} onChange={onChange} />);
    expect(field).toHaveValue('blocking');
    rerender(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    expect(field).toHaveValue('advisory');
  });
});

describe('BoardSettingsForm — graph query policy', () => {
  it('shows the legacy default without writing and follows Board/template changes', () => {
    const onChange = vi.fn();
    const { rerender } = render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    const field = screen.getByRole('spinbutton', { name: 'Graph query timeout (ms)' });
    expect(field).toHaveValue(15000);
    expect(onChange).not.toHaveBeenCalled();
    rerender(<BoardSettingsForm settings={{ ...baseSettings, kg_query_timeout_ms: 2000 }} onChange={onChange} />);
    expect(field).toHaveValue(2000);
    fireEvent.change(field, { target: { value: '30000' } });
    fireEvent.blur(field);
    expect(onChange).toHaveBeenCalledExactlyOnceWith({ kg_query_timeout_ms: 30000 });
  });

  it.each(['', '0', '30001', '1.5'])('does not save invalid timeout %s', (value) => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    const field = screen.getByRole('spinbutton', { name: 'Graph query timeout (ms)' });
    fireEvent.change(field, { target: { value } });
    fireEvent.blur(field);
    expect(onChange).not.toHaveBeenCalled();
    expect(field).toHaveValue(15000);
  });
});

describe('BoardSettingsForm — Bug Learning policy', () => {
  it('reads omission as advisory without writing a default', () => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    expect(screen.getByRole('combobox', { name: 'Bug Learning closeout' })).toHaveValue('advisory');
    expect(onChange).not.toHaveBeenCalled();
  });

  it('patches only the selected policy and follows the current Board/template', () => {
    const onChange = vi.fn();
    const { rerender } = render(<BoardSettingsForm settings={{ ...baseSettings, bug_learning_closeout: 'blocking', skip_cognitive_consolidation: true }} onChange={onChange} />);
    const select = screen.getByRole('combobox', { name: 'Bug Learning closeout' });
    expect(select).toHaveValue('blocking');
    fireEvent.change(select, { target: { value: 'advisory' } });
    expect(onChange).toHaveBeenCalledExactlyOnceWith({ bug_learning_closeout: 'advisory' });
    rerender(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    expect(select).toHaveValue('advisory');
  });
});

describe('BoardSettingsForm — Bug regression policy', () => {
  it('uses the native defaults and sends only the changed setting', () => {
    const onChange = vi.fn();
    const { rerender } = render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    const toggle = screen.getByRole('switch', { name: 'Require Bug regression coverage' });
    const severity = screen.getByRole('combobox', { name: 'Minimum Bug severity for regression coverage' });

    expect(toggle).toBeChecked();
    expect(severity).toHaveValue('minor');
    expect(onChange).not.toHaveBeenCalled();

    fireEvent.change(severity, { target: { value: 'major' } });
    fireEvent.click(toggle);
    expect(onChange.mock.calls).toEqual([
      [{ bug_test_gate_min_severity: 'major' }],
      [{ require_test_task_for_bug: false }],
    ]);

    rerender(<BoardSettingsForm settings={{ ...baseSettings, require_test_task_for_bug: false, bug_test_gate_min_severity: 'critical' }} onChange={onChange} />);
    expect(toggle).not.toBeChecked();
    expect(severity).toBeDisabled();
    expect(severity).toHaveValue('critical');
    rerender(<BoardSettingsForm settings={{ ...baseSettings, bug_test_gate_min_severity: 'legacy' }} onChange={onChange} />);
    expect(severity).toBeEnabled();
    expect(severity).toHaveValue('minor');
    expect(onChange).toHaveBeenCalledTimes(2);
  });
});

describe('BoardSettingsForm — coverage overrides', () => {
  it('configures the Board-wide Code Evidence Matrix skip independently', () => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);

    const toggle = screen.getByRole('switch', {
      name: 'Skip Code Evidence Matrix coverage',
    });
    expect(toggle).toHaveAttribute('aria-checked', 'false');

    fireEvent.click(toggle);

    expect(onChange).toHaveBeenCalledWith({
      skip_code_evidence_coverage_global: true,
    });
    expect(onChange).not.toHaveBeenCalledWith(
      expect.objectContaining({ skip_trs_coverage_global: true }),
    );
  });
});

describe('BoardSettingsForm — reviewer attribution', () => {
  it('shows a legacy enforce setting as a warning and offers both advisory modes', () => {
    render(<BoardSettingsForm settings={baseSettings} onChange={vi.fn()} />);

    const group = screen.getByTestId('reviewer-separation-mode');
    expect(group.querySelectorAll('button')).toHaveLength(2);
    expect(screen.queryByTestId('reviewer-separation-mode-enforce')).not.toBeInTheDocument();
    expect(screen.queryByTestId('toggle-agent-self-answering')).not.toBeInTheDocument();
    expect(screen.getByTestId('reviewer-separation-mode-warn')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('patches reviewer_separation_mode when a policy is selected', () => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);

    fireEvent.click(screen.getByTestId('reviewer-separation-mode-off'));

    expect(onChange).toHaveBeenCalledWith({ reviewer_separation_mode: 'off' });
  });

  it('uses the creation default and refuses an unknown policy', () => {
    const { rerender } = render(
      <BoardSettingsForm
        settings={{ ...baseSettings, reviewer_separation_mode: undefined }}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByTestId('reviewer-separation-mode-warn')).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    rerender(
      <BoardSettingsForm
        settings={{ ...baseSettings, reviewer_separation_mode: 'invalid' as never }}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByRole('alert')).toHaveTextContent('Reviewer separation policy is incompatible');
    expect(screen.queryByTestId('reviewer-separation-mode-off')).not.toBeInTheDocument();

  });
});

describe('BoardSettingsForm — requirement lint languages', () => {
  it('renders the five supported languages with none selected by default', () => {
    render(<BoardSettingsForm settings={baseSettings} onChange={vi.fn()} />);
    const group = screen.getByTestId('lint-languages');
    expect(group.querySelectorAll('button')).toHaveLength(5);
    for (const code of ['pt-BR', 'en-US', 'es-ES', 'de-DE', 'fr-FR']) {
      expect(screen.getByTestId(`lint-language-${code}`)).toHaveAttribute(
        'aria-pressed',
        'false',
      );
    }
  });

  it('selecting a language patches lint_languages with the added code', () => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    fireEvent.click(screen.getByTestId('lint-language-de-DE'));
    expect(onChange).toHaveBeenCalledWith({ lint_languages: ['de-DE'] });
  });

  it('deselecting a language removes only that code, preserving order', () => {
    const onChange = vi.fn();
    render(
      <BoardSettingsForm
        settings={{ ...baseSettings, lint_languages: ['pt-BR', 'de-DE'] }}
        onChange={onChange}
      />,
    );
    expect(screen.getByTestId('lint-language-pt-BR')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    fireEvent.click(screen.getByTestId('lint-language-pt-BR'));
    expect(onChange).toHaveBeenCalledWith({ lint_languages: ['de-DE'] });
  });
});

describe('BoardSettingsForm — spec validation metric gates', () => {
  it('renders all six thresholds even when task validation or the former Spec gate is disabled', () => {
    render(
      <BoardSettingsForm
        settings={{ ...baseSettings, require_task_validation: false, require_spec_validation: false }}
        onChange={vi.fn()}
      />,
    );

    expect(screen.getByTestId('bsf-num-min_spec_confidence')).toHaveValue(70);
    expect(screen.getByTestId('bsf-num-min_spec_clarity')).toHaveValue(80);
    expect(screen.getByTestId('bsf-num-min_spec_assertiveness')).toHaveValue(80);
    expect(screen.getByTestId('bsf-num-min_spec_decidability')).toHaveValue(80);
    expect(screen.getByTestId('bsf-num-max_spec_ambiguity')).toHaveValue(30);
    expect(screen.getByTestId('bsf-num-min_spec_planning_completeness')).toHaveValue(70);

    const thresholds = screen.getByTestId('spec-validation-thresholds');
    expect(thresholds.children).toHaveLength(6);
    for (const metric of [
      'min_spec_confidence',
      'min_spec_clarity',
      'min_spec_assertiveness',
      'min_spec_decidability',
      'min_spec_planning_completeness',
      'max_spec_ambiguity',
    ]) {
      expect(screen.getByTestId(`bsf-row-${metric}`)).toContainElement(
        screen.getByTestId(`bsf-num-${metric}`),
      );
    }
  });

  it.each([
    ['bsf-num-min_spec_confidence', 'min_spec_confidence', 73],
    ['bsf-num-min_spec_clarity', 'min_spec_clarity', 81],
    ['bsf-num-min_spec_assertiveness', 'min_spec_assertiveness', 82],
    ['bsf-num-min_spec_decidability', 'min_spec_decidability', 83],
    ['bsf-num-min_spec_planning_completeness', 'min_spec_planning_completeness', 92],
    ['bsf-num-max_spec_ambiguity', 'max_spec_ambiguity', 24],
  ] as const)('commits %s on blur', (testId, key, value) => {
    const onChange = vi.fn();
    render(
      <BoardSettingsForm
        settings={{ ...baseSettings, require_spec_validation: true }}
        onChange={onChange}
      />,
    );

    const input = screen.getByTestId(testId);
    fireEvent.change(input, { target: { value: String(value) } });
    fireEvent.blur(input);

    expect(onChange).toHaveBeenCalledWith({ [key]: value });
  });
});

describe('BoardSettingsForm — execution report evidence mode', () => {
  it('defaults to off and offers the three modes', () => {
    render(<BoardSettingsForm settings={baseSettings} onChange={vi.fn()} />);
    const group = screen.getByTestId('impact-evidence-mode');
    expect(group.querySelectorAll('button')).toHaveLength(3);
    expect(screen.getByTestId('impact-evidence-mode-off')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('selecting a mode patches impact_evidence_mode', () => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);
    fireEvent.click(screen.getByTestId('impact-evidence-mode-advisory'));
    expect(onChange).toHaveBeenCalledWith({ impact_evidence_mode: 'advisory' });
  });

  it('the shortcut toggle flips between require and off', () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <BoardSettingsForm settings={baseSettings} onChange={onChange} />,
    );
    fireEvent.click(screen.getByTestId('toggle-impact-evidence-gate'));
    expect(onChange).toHaveBeenCalledWith({ impact_evidence_mode: 'require' });

    rerender(
      <BoardSettingsForm
        settings={{ ...baseSettings, impact_evidence_mode: 'require' }}
        onChange={onChange}
      />,
    );
    fireEvent.click(screen.getByTestId('toggle-impact-evidence-gate'));
    expect(onChange).toHaveBeenLastCalledWith({ impact_evidence_mode: 'off' });
  });

  it.each(['banana', null])('refuses invalid Impact Evidence policy %j without editing', (mode) => {
    const onChange = vi.fn();
    render(<BoardSettingsForm
      settings={{ ...baseSettings, impact_evidence_mode: mode as never }}
      onChange={onChange}
    />);
    expect(screen.getByRole('alert')).toHaveTextContent('Impact Evidence policy is incompatible');
    expect(screen.queryByTestId('impact-evidence-mode-off')).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe('BoardSettingsForm — agent-mediated Code Traceability', () => {
  it('renders the permanent source-blind disclosure without repository controls', () => {
    render(<BoardSettingsForm settings={baseSettings} onChange={vi.fn()} />);

    expect(screen.getByText('Agent-mediated Code Traceability')).toBeInTheDocument();
    expect(screen.getByTestId('code-traceability-source-blind-disclosure')).toHaveTextContent(
      'Pulse does not access source code',
    );
    expect(screen.queryByLabelText(/repository|provider|checkout|filesystem/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /connect|sync|clone|probe|submit|check/i })).not.toBeInTheDocument();
  });

  it('offers only Advisory and Blocking, with Advisory as the safe default', () => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);

    const mode = screen.getByLabelText<HTMLSelectElement>(
      'Code Traceability enforcement mode',
    );
    expect(mode).toHaveValue('advisory');
    expect(Array.from(mode.options, (option) => option.value)).toEqual([
      'advisory',
      'blocking',
    ]);
    expect(
      screen.getByTestId('code-traceability-enforcement-guidance'),
    ).toHaveTextContent(
      'Missing Technical Anchors or Code Evidence does not block applicable transitions',
    );
    expect(
      screen.getByTestId('code-traceability-enforcement-guidance'),
    ).toHaveTextContent(
      'repeat repository analysis after entity-version or source-head drift',
    );

    fireEvent.change(mode, { target: { value: 'blocking' } });

    expect(onChange).toHaveBeenCalledWith({
      code_traceability: expect.objectContaining({
        mode: 'blocking',
        evidence_attestation: 'preferred',
        target_resolution: 'advisory',
        accepted_attestor_policy: 'granular_permission',
        receipt_content: 'safe_excerpt',
      }),
    });
  });

  it.each([null, { mode: 'off' }])('refuses incompatible policy %j without a write', (policy) => {
    const onChange = vi.fn();
    render(<BoardSettingsForm
      settings={{ ...baseSettings, code_traceability: policy } as unknown as BoardSettings}
      onChange={onChange}
    />);
    expect(screen.getByRole('alert')).toHaveTextContent('Code Traceability settings are incompatible');
    expect(screen.queryByLabelText('Code Traceability enforcement mode')).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it('explains the current-coverage requirement in Blocking mode', () => {
    render(
      <BoardSettingsForm
        settings={{
          ...baseSettings,
          code_traceability: {
            mode: 'blocking',
            evidence_attestation: 'required',
            target_resolution: 'required_current_receipt',
            accepted_attestor_policy: 'granular_permission',
            minimum_trust: 'single_attestation',
            preflight_freshness_seconds: 1800,
            overlap_policy: 'warn',
            observed_state_policy: 'allow_dirty_attestation',
            receipt_content: 'safe_excerpt',
          },
        }}
        onChange={vi.fn()}
      />,
    );

    expect(
      screen.getByTestId('code-traceability-enforcement-guidance'),
    ).toHaveTextContent(
      'Missing requirements selected by the Code Evidence, Technical Anchor and attestation sub-policies become blockers',
    );
  });
  it('edits receipt resolution, freshness in minutes and minimum trust', () => {
    const onChange = vi.fn();
    render(<BoardSettingsForm settings={baseSettings} onChange={onChange} />);

    fireEvent.change(screen.getByRole('combobox', { name: 'Target resolution receipt requirement' }), {
      target: { value: 'required_current_receipt' },
    });
    expect(onChange).toHaveBeenLastCalledWith({
      code_traceability: expect.objectContaining({ target_resolution: 'required_current_receipt' }),
    });

    fireEvent.change(screen.getByRole('spinbutton', { name: 'Receipt freshness in minutes' }), {
      target: { value: '5' },
    });
    expect(onChange).toHaveBeenLastCalledWith({
      code_traceability: expect.objectContaining({ preflight_freshness_seconds: 300 }),
    });

    fireEvent.change(screen.getByRole('combobox', { name: 'Minimum receipt trust' }), {
      target: { value: 'corroborated' },
    });
    expect(onChange).toHaveBeenLastCalledWith({
      code_traceability: expect.objectContaining({ minimum_trust: 'corroborated' }),
    });
  });

  it.each([
    ['Accepted attestor policy', 'accepted_attestor_policy', 'granular_permission_and_board_allowlist'],
    ['Evidence receipt requirement', 'evidence_attestation', 'required'],
    ['Implementation overlap policy', 'overlap_policy', 'block_parallel'],
    ['Observed source state policy', 'observed_state_policy', 'require_committed_attestation'],
    ['Receipt content retention', 'receipt_content', 'metadata_only'],
  ] as const)('edits %s and preserves the other saved policy values', (label, field, value) => {
    const onChange = vi.fn();
    const saved: NonNullable<BoardSettings['code_traceability']> = {
      mode: 'blocking',
      evidence_attestation: 'preferred',
      target_resolution: 'required_current_receipt',
      accepted_attestor_policy: 'granular_permission',
      minimum_trust: 'corroborated',
      preflight_freshness_seconds: 300,
      overlap_policy: 'warn',
      observed_state_policy: 'allow_dirty_attestation',
      receipt_content: 'safe_excerpt',
    };
    const { rerender } = render(
      <BoardSettingsForm settings={{ ...baseSettings, code_traceability: saved }} onChange={onChange} />,
    );
    const control = screen.getByRole('combobox', { name: label });
    expect(control).toHaveValue(saved[field]);

    fireEvent.change(control, { target: { value } });
    const updated = { ...saved, [field]: value };
    expect(onChange).toHaveBeenCalledExactlyOnceWith({ code_traceability: updated });
    rerender(<BoardSettingsForm settings={{ ...baseSettings, code_traceability: updated }} onChange={onChange} />);
    expect(screen.getByRole('combobox', { name: label })).toHaveValue(value);
  });

  it.each([null, 'off'])('refuses incompatible Delivery Evidence %j without a write', (mode) => {
    const onChange = vi.fn();
    render(<BoardSettingsForm
      settings={{ ...baseSettings, delivery_evidence_gate: mode } as unknown as BoardSettings}
      onChange={onChange}
    />);
    expect(screen.getByRole('alert')).toHaveTextContent('Delivery Evidence policy is incompatible');
    expect(screen.queryByTestId('delivery-evidence-gate-mode-blocking')).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

});
