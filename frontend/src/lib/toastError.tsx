import { isValidElement, type ReactElement } from 'react';
import toast from 'react-hot-toast';

interface ErrorDetails { summary: string; details: string; copyText: string }

export function isPulseErrorMessage(value: unknown): value is ReactElement<ErrorDetails> {
  return isValidElement<ErrorDetails>(value) && typeof value.props.copyText === 'string';
}

export function showErrorToast(error: unknown, fallback = 'Unable to save changes') {
  toast.error(error instanceof Error ? error.message : fallback);
}
