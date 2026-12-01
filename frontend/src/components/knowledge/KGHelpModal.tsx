/**
 * KGHelpModal — in-app help for the Knowledge Graph screen.
 *
 * Mirrors the structure of HelpPanel (centered modal, left-side index,
 * markdown body, ESC / click-outside / X to close). Content lives in
 * KGHelpContent.tsx as a static TS array — no API, no translations.
 *
 * Props shape is preserved from the previous stub so existing callers
 * keep working.
 */

import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ChevronRight, Network, X } from 'lucide-react';
import { MarkdownContent } from '@/components/shared/MarkdownContent';
import { KG_HELP_SECTIONS } from './KGHelpContent';
import { SCHEMA_VERSION } from '@/constants/kg';
import { useEscapeToClose } from '@/hooks/useEscapeToClose';
import { trapDialogTab } from '@/hooks/useDialogFocusTrap';

interface KGHelpModalProps {
  onClose: () => void;
  /** Optional section id to open on first render (deep-link). */
  initialSectionId?: string;
}

export function KGHelpModal({ onClose, initialSectionId }: KGHelpModalProps) {
  const defaultSection =
    KG_HELP_SECTIONS.find((s) => s.id === initialSectionId)?.id ??
    KG_HELP_SECTIONS[0].id;
  const [activeSection, setActiveSection] = useState(defaultSection);
  const titleId = useId();
  const anchorRef = useRef<HTMLSpanElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  useEscapeToClose(onClose, { priority: 12 });

  useEffect(() => {
    const previousFocus = document.activeElement;
    const parent = anchorRef.current?.closest<HTMLElement>('[role="dialog"]');
    const originalInert = parent?.inert ?? false;
    dialogRef.current?.focus();
    if (parent) parent.inert = true;
    return () => {
      if (parent) parent.inert = originalInert;
      if (previousFocus instanceof HTMLElement && previousFocus.isConnected) previousFocus.focus();
    };
  }, []);

  const current =
    KG_HELP_SECTIONS.find((s) => s.id === activeSection) ?? KG_HELP_SECTIONS[0];

  const overlay = (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/40"
      onClick={onClose}
      data-testid="kg-help-modal-overlay"
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className="relative w-[90vw] max-w-5xl bg-white dark:bg-gray-900 rounded-xl shadow-2xl border border-gray-200 dark:border-gray-700 flex flex-col overflow-hidden sm:flex-row"
        style={{ height: '85vh' }}
        onKeyDown={(event) => {
          trapDialogTab(event);
          if (event.key === '?' || event.key.toLowerCase() === 'r') event.stopPropagation();
        }}
        onClick={(e) => e.stopPropagation()}
        data-testid="kg-help-modal"
      >
        {/* Left sidebar — section index, same pattern as HelpPanel */}
        <nav aria-label="Help topics" className="flex shrink-0 flex-col border-b border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800/50 sm:w-56 sm:border-b-0 sm:border-r">
          <div className="px-4 py-4 border-b border-gray-200 dark:border-gray-700 flex items-center gap-2.5">
            <Network size={20} className="text-blue-500" />
            <div>
              <h2 id={titleId} className="text-sm font-bold text-gray-800 dark:text-gray-200">
                Knowledge Graph Help
              </h2>
              <p className="text-[10px] text-gray-400 mt-0.5">
                Schema version: {SCHEMA_VERSION}
              </p>
            </div>
          </div>
          <label className="block px-4 py-2 text-xs text-gray-600 dark:text-gray-300 sm:hidden">
            Help topic
            <select
              className="mt-1 w-full rounded border border-gray-300 bg-white p-2 text-sm dark:border-gray-600 dark:bg-gray-900"
              value={activeSection}
              onChange={(event) => setActiveSection(event.target.value)}
            >
              {KG_HELP_SECTIONS.map((section) => (
                <option key={section.id} value={section.id}>{section.title}</option>
              ))}
            </select>
          </label>
          <div className="hidden flex-1 overflow-y-auto py-2 sm:block">
            {KG_HELP_SECTIONS.map((section) => (
              <button
                key={section.id}
                type="button"
                onClick={() => setActiveSection(section.id)}
                aria-current={activeSection === section.id ? true : undefined}
                data-testid={`kg-help-nav-${section.id}`}
                className={`w-full text-left px-4 py-2 text-sm flex items-center gap-2.5 transition-colors ${
                  activeSection === section.id
                    ? 'bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 font-medium border-r-2 border-blue-500'
                    : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700/50'
                }`}
              >
                <span className="shrink-0 opacity-70">{section.icon}</span>
                {section.title}
                {activeSection === section.id && (
                  <ChevronRight size={12} className="ml-auto opacity-50" />
                )}
              </button>
            ))}
          </div>
        </nav>

        {/* Content area */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="flex shrink-0 items-center justify-between gap-3 border-b border-gray-200 px-4 py-3 dark:border-gray-700 sm:px-6">
            <h3 className="flex min-w-0 items-center gap-2 text-sm font-semibold text-gray-800 dark:text-gray-200">
              {current.icon}
              {current.title}
            </h3>
            <button
              type="button"
              onClick={onClose}
              className="shrink-0 p-1.5 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors"
              aria-label="Close help"
            >
              <X size={18} />
            </button>
          </div>
          <div
            className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-6"
            data-testid={`kg-help-content-${current.id}`}
          >
            {current.body.kind === 'markdown' ? (
              <MarkdownContent content={current.body.text} />
            ) : (
              current.body.node
            )}
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <span hidden ref={anchorRef} />
      {createPortal(overlay, document.body)}
    </>
  );
}
