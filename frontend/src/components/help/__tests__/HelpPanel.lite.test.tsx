import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { HelpPanel } from '../HelpPanel';

describe('Pulse Lite Help', () => {
  it('explains local startup and the public MCP catalog', () => {
    render(<HelpPanel onClose={vi.fn()} />);
    const guide = screen.getByRole('dialog', { name: 'Help Guide' });
    fireEvent.click(screen.getByRole('button', { name: 'Quickstart' }));
    expect(screen.getByRole('heading', { name: 'Welcome to Pulse Lite' })).toBeVisible();
    expect(guide).toHaveTextContent('based on Okto Pulse');
    expect(guide).toHaveTextContent('pulse-lite serve --home ./pulse-lite-data');
    expect(guide).toHaveTextContent('pulse_next');
    expect(guide).toHaveTextContent('pulse_report_progress');

    fireEvent.click(screen.getByRole('button', { name: 'Agents & MCP' }));
    expect(guide).toHaveTextContent('19 tools');
    expect(guide).toHaveTextContent('pulse-lite://guides/bootstrap');
    expect(guide).toHaveTextContent('pulse_read');
    expect(guide).toHaveTextContent('board access checked');
  });

  it('describes the optional review and Test Card paths alongside the remaining gates', () => {
    render(<HelpPanel onClose={vi.fn()} />);
    const guide = screen.getByRole('dialog', { name: 'Help Guide' });
    fireEvent.click(screen.getByRole('button', { name: /^Specs$/ }));
    expect(guide).toHaveTextContent(/Approved.*optional review outcome/i);

    fireEvent.click(screen.getByRole('button', { name: 'Governance & rules' }));
    expect(guide).toHaveTextContent(/The author can submit\s+it/);

    fireEvent.click(screen.getByRole('button', { name: 'Bug tracking' }));
    expect(guide).toHaveTextContent(/A Test Card can coordinate separate test work/);
    expect(guide).toHaveTextContent(/Amendment.*still uses a bound Test Card and scenario/);
  });

  it('wraps keyboard focus using the visible mobile topic selector', () => {
    render(<HelpPanel initialSectionId="board-settings" onClose={vi.fn()} />);
    const guide = screen.getByRole('dialog', { name: 'Help Guide' });
    const sidebar = within(guide).getByRole('navigation');
    sidebar.style.display = 'none';
    const close = within(guide).getByRole('button', { name: 'Close help' });
    const topic = within(guide).getByRole('combobox', { name: 'Help topic' });

    expect(guide).toHaveFocus();
    fireEvent.keyDown(guide, { key: 'Tab', shiftKey: true });
    expect(topic).toHaveFocus();
    fireEvent.keyDown(topic, { key: 'Tab' });
    expect(close).toHaveFocus();
    fireEvent.keyDown(close, { key: 'Tab', shiftKey: true });
    expect(topic).toHaveFocus();
  });

  it('documents the native default of three scenarios per Test Card', () => {
    render(<HelpPanel initialSectionId="board-settings" onClose={vi.fn()} />);
    const limit = screen.getByRole('row', { name: /max_scenarios_per_card/ });
    expect(within(limit).getByRole('cell', { name: '3' })).toBeInTheDocument();
  });
});
