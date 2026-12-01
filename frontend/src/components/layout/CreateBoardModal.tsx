/**
 * Create Board Modal
 */

import React, { useId, useState } from 'react';
import { X } from 'lucide-react';
import toast from 'react-hot-toast';
import { showErrorToast } from '@/lib/toastError';
import { useDashboardApi } from '@/services/api';
import { useDashboardStore } from '@/store/dashboard';
import { useDialogFocusTrap } from '@/hooks/useDialogFocusTrap';
import { useEscapeToClose } from '@/hooks/useEscapeToClose';
import { usePermissions } from '@/hooks/usePermissions';

interface CreateBoardModalProps {
  isOpen: boolean;
  onClose: () => void;
  boardId?: string | null;
}

function restoreBoardLauncher(opener: HTMLElement | null): HTMLElement | null {
  if (opener?.isConnected) return null;
  return document.querySelector<HTMLElement>('[data-board-create-trigger]:not([disabled])');
}

export function CreateBoardModal({ isOpen, onClose, boardId }: CreateBoardModalProps) {
  const api = useDashboardApi();
  const { addBoard } = useDashboardStore();
  const permissions = usePermissions(boardId);
  const canCreateBoard = permissions.has('board.admin.create');
  const id = useId();

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  useEscapeToClose(onClose, { enabled: isOpen });
  const { dialogRef, onKeyDown } = useDialogFocusTrap(isOpen, 'input[name="name"]', restoreBoardLauncher);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canCreateBoard) return;

    if (!name.trim()) {
      toast.error('Name is required');
      return;
    }

    setIsLoading(true);

    try {
      const board = await api.createBoard({
        name: name.trim(),
        description: description.trim() || undefined,
      });

      addBoard(board);
      toast.success('Board created');
      setName('');
      setDescription('');
      onClose();
    } catch (err) {
      showErrorToast(err, 'Failed to create board');
    } finally {
      setIsLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={`${id}-title`}
        tabIndex={-1}
        onKeyDown={onKeyDown}
        className="modal-content max-w-md"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <h2 id={`${id}-title`} className="font-semibold text-lg">New Board</h2>
          <button type="button" aria-label="Close new board" onClick={onClose} className="p-1 hover:bg-gray-200 dark:hover:bg-gray-700 rounded">
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="modal-body space-y-4">
            <div>
              <label htmlFor={`${id}-name`} className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Name <span aria-hidden="true">*</span>
              </label>
              <input
                id={`${id}-name`}
                name="name"
                type="text"
                aria-required="true"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg dark:bg-gray-700 dark:border-gray-600"
                placeholder="E.g.: Project X"
              />
            </div>

            <div>
              <label htmlFor={`${id}-description`} className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Description
              </label>
              <textarea
                id={`${id}-description`}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg dark:bg-gray-700 dark:border-gray-600 resize-none"
                rows={3}
                placeholder="Describe the board..."
              />
            </div>
          </div>

          <div className="modal-footer">
            <button type="button" onClick={onClose} className="btn btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={isLoading || !canCreateBoard} className="btn btn-primary">
              {isLoading ? 'Creating...' : 'Create Board'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
