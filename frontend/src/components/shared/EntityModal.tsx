import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { Maximize2, Minimize2, RefreshCw, X } from 'lucide-react';
import { useEscapeToClose } from '@/hooks/useEscapeToClose';

export const fieldClass = 'w-full px-3 py-2 border border-gray-300 rounded-lg dark:bg-gray-700 dark:border-gray-600';

export function Field({ name, children }: { name: string; children: ReactNode }) {
  return <label className="block space-y-1 text-sm font-medium text-gray-700 dark:text-gray-300"><span>{name}</span>{children}</label>;
}

interface ModalProps {
  title: ReactNode;
  children: ReactNode;
  onClose: () => void;
  onRefresh?: () => void;
  loading?: boolean;
  badge?: ReactNode;
  headerAction?: ReactNode;
  variant?: 'board' | 'form' | 'document' | 'document-form' | 'card' | 'workspace';
  closeLabel?: string;
}

export function EntityModal({ title, children, onClose, onRefresh, loading, badge, headerAction, variant = 'form', closeLabel = 'Close' }: ModalProps) {
  const titleId = useId();
  const dialog = useRef<HTMLDivElement>(null);
  const [expanded, setExpanded] = useState(false);
  const documentStyle = variant === 'document' || variant === 'document-form';
  const expandable = variant === 'document' || variant === 'card';
  const frame = documentStyle
    ? `bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full flex flex-col ${expanded ? 'max-w-[95vw] h-[95vh]' : variant === 'document' ? 'max-w-3xl h-[90vh]' : 'max-w-2xl max-h-[90vh]'}`
    : `modal-content ${expanded ? '!max-w-[95vw] !h-[95vh]' : variant === 'board' ? 'max-w-md' : variant === 'form' ? 'max-w-lg max-h-[90vh]' : ''}`;
  const tools = 'p-1.5 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors';
  useEscapeToClose(onClose);
  useEffect(() => {
    const trigger = document.activeElement;
    if (!dialog.current?.contains(trigger)) dialog.current?.focus();
    return () => { if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus(); };
  }, []);
  return (
    <div className={documentStyle ? 'fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4' : 'modal-overlay'} onClick={onClose}>
      <div className={frame} ref={dialog} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}
        onClick={event => event.stopPropagation()} onKeyDown={event => {
          if (event.key !== 'Tab') return;
          const controls = [...event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href]')];
          const edge = event.shiftKey ? controls[0] : controls.at(-1);
          if (document.activeElement === edge && controls.length) {
            event.preventDefault();
            (event.shiftKey ? controls.at(-1) : controls[0])?.focus();
          }
        }}>
        <div className={documentStyle ? 'flex items-center justify-between gap-2 px-6 py-4 border-b border-gray-200 dark:border-gray-700' : 'modal-header flex-wrap gap-2'}>
          <div className="flex min-w-0 items-center gap-3">
            {badge}
            <h2 id={titleId} className="text-lg font-semibold text-gray-900 dark:text-white truncate">{title}</h2>
          </div>
          <div className="ml-auto flex shrink-0 items-center gap-1">
            {headerAction}
            {onRefresh && <button type="button" aria-label="Refresh" title="Refresh" className={tools} onClick={onRefresh}>
              <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
            </button>}
            {expandable && <button type="button" aria-label={expanded ? 'Collapse' : 'Expand'} title={expanded ? 'Collapse' : 'Expand'} className={tools}
              onClick={() => setExpanded(value => !value)}>{expanded ? <Minimize2 size={16} /> : <Maximize2 size={16} />}</button>}
            <button type="button" aria-label={closeLabel} onClick={onClose} className={documentStyle ? 'p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300' : 'p-1 hover:bg-gray-200 dark:hover:bg-gray-700 rounded'}><X size={20} /></button>
          </div>
        </div>
        {children}
      </div>
    </div>
  );
}
