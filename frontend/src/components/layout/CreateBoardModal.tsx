import { useState, type FormEvent } from 'react';
import toast from 'react-hot-toast';
import { showErrorToast } from '@/lib/toastError';
import { EntityModal, Field, fieldClass } from '@/components/shared/EntityModal';
import { save, type Item } from '@/services/workspace';

export function CreateBoardModal({ isOpen, onClose, onCreated }: { isOpen: boolean; onClose: () => void; onCreated: (item: Item) => void }) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || loading) return;
    setLoading(true);
    try {
      const { entity } = await save('project', { name: name.trim(), purpose: description.trim() || name.trim() });
      toast.success('Board created');
      setName('');
      setDescription('');
      onCreated(entity);
    } catch (error) {
      showErrorToast(error, 'Failed to create board');
    } finally {
      setLoading(false);
    }
  }

  if (!isOpen) return null;
  return <EntityModal title="New Board" onClose={onClose} variant="board">
    <form onSubmit={submit}>
      <div className="modal-body space-y-4">
        <Field name="Name *"><input required autoFocus value={name} onChange={event => setName(event.target.value)} className={fieldClass} placeholder="E.g.: Project X" /></Field>
        <Field name="Description"><textarea value={description} onChange={event => setDescription(event.target.value)} className={fieldClass + ' resize-none'} rows={3} placeholder="Describe the board..." /></Field>
      </div>
      <div className="modal-footer">
        <button type="button" onClick={onClose} className="btn btn-secondary">Cancel</button>
        <button type="submit" disabled={loading || !name.trim()} className="btn btn-primary">{loading ? 'Creating...' : 'Create Board'}</button>
      </div>
    </form>
  </EntityModal>;
}
