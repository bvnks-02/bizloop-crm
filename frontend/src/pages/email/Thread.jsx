import { Send } from 'lucide-react';
import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { BackLink } from '../../components/RecordActions';
import { Badge, Button, Card, cx, Empty, ErrorBox, Loading, PageHeader, Textarea } from '../../components/ui';
import { api } from '../../lib/api';
import { dateTime } from '../../lib/format';
import { useItem, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

export default function Thread() {
  const { id } = useParams();
  const { t } = useI18n();
  const [body, setBody] = useState('');
  const { data: thread, isLoading, error } = useItem(`/email/threads/${id}/`);
  const { data: messages, isLoading: messagesLoading } = useItem(`/email/threads/${id}/messages/`);
  const reply = useSave((text) => api.post(`/email/threads/${id}/reply/`, { body: text }), ['/email/threads']);

  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Thread not found')} /> : <ErrorBox error={error} />;

  const send = async (e) => {
    e.preventDefault();
    if (!body.trim()) return;
    await reply.mutateAsync(body);
    setBody('');
  };

  return (
    <div className="space-y-6">
      <PageHeader back={<BackLink to="/inbox" label="Inbox" />} title={thread.subject || t('(no subject)')}
        subtitle={<Badge tone="violet">{thread.address_label}</Badge>} />
      <Card className="divide-y divide-ink-100 dark:divide-ink-800">
        {messagesLoading ? <Loading /> : !messages?.length ? (
          <Empty title={t('No messages in this thread yet')} />
        ) : messages.map((m) => (
          <div key={m.id} className={cx('p-4', m.direction === 'OUT' && 'bg-brand/5')}>
            <div className="mb-1 flex items-center justify-between text-xs text-ink-500">
              <span className="font-semibold text-ink-700 dark:text-ink-200">
                {m.direction === 'OUT' ? (m.sent_by?.name || thread.address_label) : m.from_address}
              </span>
              <span>{dateTime(m.created_at)}</span>
            </div>
            <p className="whitespace-pre-line text-sm leading-relaxed text-ink-700 dark:text-ink-200">{m.body}</p>
          </div>
        ))}
      </Card>
      <Card className="p-4">
        <form onSubmit={send} className="space-y-3">
          <Textarea rows={4} value={body} placeholder={t('Write a reply…')} onChange={(e) => setBody(e.target.value)} />
          <div className="flex justify-end">
            <Button type="submit" icon={Send} loading={reply.isPending} disabled={!body.trim()}>{t('Reply')}</Button>
          </div>
          <ErrorBox error={reply.error} />
        </form>
      </Card>
    </div>
  );
}
