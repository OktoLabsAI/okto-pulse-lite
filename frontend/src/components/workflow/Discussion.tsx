import { useState, type FormEvent } from 'react';
import { call, details, useQuery, type Item } from '@/services/workspace';
import { Field, fieldClass } from '@/components/shared/EntityModal';
import { MarkdownContent } from '@/components/shared/MarkdownContent';
import { showErrorToast } from '@/lib/toastError';

export function Discussion({ subject }: { subject: Item }) {
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [replyTo, setReplyTo] = useState('');
  const query = useQuery(signal => details(subject.ref, 'messages', signal), [subject.ref, revision]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true);
    try {
      await call('message_post', {
        project_id: subject.project_id, subject_ref: subject.ref, text: String(values.get('text')).trim(),
        kind: replyTo ? 'answer' : values.get('kind'), ...(replyTo ? { reply_to: replyTo } : {}),
      });
      form.reset();
      setReplyTo('');
      setRevision(value => value + 1);
    } catch (error) {
      showErrorToast(error);
    } finally {
      setBusy(false);
    }
  }

  return <div className="modal-body space-y-4">
    {query.error && <p role="alert">{query.error}</p>}
    {query.data?.map(message => <div key={message.id} className="rounded-lg border border-gray-200 p-3 dark:border-gray-700">
      <p className="text-xs font-semibold uppercase text-gray-500">{message.kind}</p>
      <MarkdownContent content={message.text ?? ''} />
      {message.kind === 'question' && <button className="btn btn-secondary text-xs" onClick={() => setReplyTo(message.id)}>Reply</button>}
    </div>)}
    {!query.loading && !query.data?.length && <p className="text-sm text-gray-500">No messages yet</p>}
    <form onSubmit={submit} className="space-y-3">
      {replyTo ? <button type="button" className="btn btn-secondary text-xs" onClick={() => setReplyTo('')}>Cancel reply</button>
        : <Field name="Kind"><select className={fieldClass} name="kind"><option value="note">Note</option><option value="question">Question</option></select></Field>}
      <Field name={replyTo ? 'Answer' : 'Message'}><textarea className={fieldClass} name="text" required rows={3} /></Field>
      <button type="submit" className="btn btn-primary" disabled={busy}>Post {replyTo ? 'answer' : 'message'}</button>
    </form>
  </div>;
}
