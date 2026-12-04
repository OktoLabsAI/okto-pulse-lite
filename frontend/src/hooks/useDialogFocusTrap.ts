import {
  type KeyboardEvent,
  type RefObject,
  useEffect,
  useRef,
} from 'react';

const FOCUSABLE_SELECTOR = [
  'button:not([disabled])',
  '[href]',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  'summary:not([tabindex="-1"])',
  '[tabindex]:not([tabindex="-1"])',
].join(',');

function focusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter((element) => {
    if (element.closest('[hidden], [inert], [aria-hidden="true"]')) return false;
    if (element.tagName === 'SUMMARY' && !element.hasAttribute('tabindex')) {
      const details = element.parentElement;
      if (!(details instanceof HTMLDetailsElement) || details.querySelector(':scope > summary') !== element) return false;
    }
    const visibility = getComputedStyle(element).visibility;
    if (visibility === 'hidden' || visibility === 'collapse') return false;
    for (let ancestor: HTMLElement | null = element; ancestor && ancestor !== container; ancestor = ancestor.parentElement) {
      if (getComputedStyle(ancestor).display === 'none') return false;
      if (ancestor !== element && ancestor instanceof HTMLDetailsElement && !ancestor.open
          && !ancestor.querySelector(':scope > summary')?.contains(element)) return false;
    }
    return true;
  });
}

export function trapDialogTab(event: KeyboardEvent<HTMLDivElement>) {
  const dialog = event.currentTarget;
  if (event.key !== 'Tab' || event.defaultPrevented || !dialog.contains(event.target as Node)) return;
  const focusables = focusableElements(dialog);
  if (focusables.length === 0) {
    event.preventDefault();
    dialog.focus();
    return;
  }
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  const active = document.activeElement;
  if (event.shiftKey && (active === first || active === dialog)) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && active === last) {
    event.preventDefault();
    first.focus();
  }
}

export interface DialogFocusTrap {
  dialogRef: RefObject<HTMLDivElement>;
  onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => void;
}

/**
 * Keeps keyboard focus inside a mounted dialog and restores the opener on
 * unmount. Mutation permissions are deliberately unrelated to focusability:
 * when every action is disabled, the dialog container itself receives focus.
 */
export function useDialogFocusTrap(
  active = true,
  initialFocusSelector?: string,
  restoreFocusFallback?: (opener: HTMLElement | null) => HTMLElement | null,
): DialogFocusTrap {
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!active) return undefined;
    const previouslyFocused =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    const focusInitial = () => {
      const container = dialogRef.current;
      if (!container) return;
      if (container.contains(document.activeElement)) return;
      const preferred = initialFocusSelector
        ? container.querySelector<HTMLElement>(initialFocusSelector)
        : null;
      (preferred ?? focusableElements(container)[0] ?? container).focus();
    };
    const usesAnimationFrame = typeof requestAnimationFrame === 'function';
    const frame = usesAnimationFrame
      ? requestAnimationFrame(focusInitial)
      : window.setTimeout(focusInitial, 0);

    return () => {
      if (usesAnimationFrame && typeof cancelAnimationFrame === 'function') {
        cancelAnimationFrame(frame);
      } else {
        window.clearTimeout(frame);
      }
      const explicitRestoreTarget = restoreFocusFallback?.(previouslyFocused) ?? null;
      const restoreTarget = explicitRestoreTarget?.isConnected
        ? explicitRestoreTarget
        : previouslyFocused?.isConnected
          ? previouslyFocused
          : null;
      if (restoreTarget?.isConnected) restoreTarget.focus();
    };
  }, [active, initialFocusSelector, restoreFocusFallback]);

  return { dialogRef, onKeyDown: trapDialogTab };
}
