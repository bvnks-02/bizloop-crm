import { AlertTriangle, ArrowLeft, Check, Eye, FileUp, Pencil, Search, Send, Sparkles, UserX } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  Badge, Button, Card, ConfirmDialog, cx, ErrorBox, Field, IconButton, Input, Loading, Modal, PageHeader, PlainButton, ProgressBar, Select,
  Textarea, useToast,
} from '../../components/ui';
import { api } from '../../lib/api';
import { dateTime } from '../../lib/format';
import { useDebounced, useItem, useList, useOptions, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

const PARALLEL = 3;
const TONE = { PENDING: 'gray', READY: 'green', REVIEW: 'amber', SKIPPED: 'gray', SENDING: 'blue', SENT: 'violet' };
const LABEL = { PENDING: 'To write', READY: 'Ready', REVIEW: 'To review', SKIPPED: 'Skipped', SENDING: 'Sending', SENT: 'Sent' };
const FLAGS = {
  INVENTS: 'May state something that is not in your data.',
  OFF_PROMPT: 'May not do what you asked.',
  UNCHECKED: 'The automatic check did not run. Read it carefully.',
  NOT_CONCERNED: 'This person does not seem concerned by your request.',
};
const ORDER = { REVIEW: 0, READY: 1, PENDING: 2, SENDING: 3, SKIPPED: 4, SENT: 5 };
const isHeader = (line) => /(^|[\t;,])\s*(e-?mail|mail|courriel|adresse e-?mail|email address)\s*($|[\t;,])/i.test(line);

// Excel often saves CSV files in Windows-1252: read them as UTF-8 only when they really are.
function decode(buffer) {
  try { return new TextDecoder('utf-8', { fatal: true }).decode(buffer); } catch { return new TextDecoder('windows-1252').decode(buffer); }
}

function Choice({ active, title, hint, onClick }) {
  return (
    <PlainButton onClick={onClick} aria-pressed={active}
      className={cx('min-h-11 flex-1 border p-3 text-start', active ? 'border-brand bg-brand/5' : 'border-ink-200 hover:border-ink-300 dark:border-ink-700')}>
      <span className="block text-sm font-semibold">{title}</span>
      <span className="mt-0.5 block text-xs text-ink-500">{hint}</span>
    </PlainButton>
  );
}

function ContactPicker({ value, onChange }) {
  const { t } = useI18n();
  const [q, setQ] = useState('');
  const { data } = useList('/contacts/', { search: useDebounced(q), page_size: 30, isActive: true });
  const rows = (data?.results || []).filter((c) => c.email);
  const toggle = (id) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  return (
    <div className="space-y-2">
      <div className="relative">
        <Search size={16} className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-ink-400" />
        <Input className="ps-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('Search contacts')} aria-label={t('Search contacts')} />
      </div>
      <div className="max-h-56 overflow-y-auto rounded-lg border border-ink-200 dark:border-ink-700">
        {rows.length === 0 && <p className="p-3 text-sm text-ink-500">{t('No contact with an email address')}</p>}
        {rows.map((c) => (
          <label key={c.id} className="flex min-h-11 cursor-pointer items-center gap-3 px-3 text-sm hover:bg-ink-50 dark:hover:bg-ink-800">
            <input type="checkbox" className="h-4 w-4 accent-brand" checked={value.includes(c.id)} onChange={() => toggle(c.id)} />
            <span className="min-w-0 flex-1 truncate">{[c.first_name, c.last_name].filter(Boolean).join(' ') || c.email}</span>
            <span className="truncate text-xs text-ink-500">{c.email}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

function NewBatch() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const file = useRef(null);
  const addresses = useOptions('/email/addresses/', (a) => ({ value: a.id, label: a.address }));
  const { data: recent } = useList('/email/draft-batches/', { page_size: 5 });
  const [v, setV] = useState({ prompt: '', kind: 'LETTER', is_prospecting: false, address: '', table: '', contacts: [] });
  const [source, setSource] = useState('table');
  const set = (k, x) => setV((s) => ({ ...s, [k]: x }));
  const address = v.address || addresses[0]?.value || '';
  const create = useSave((body) => api.post('/email/draft-batches/', body), ['/email/draft-batches']);
  const lines = v.table.trim().split('\n').filter((l) => l.trim());
  const people = source === 'table' ? Math.max(0, lines.length - 1) : v.contacts.length;
  const headerMissing = source === 'table' && lines.length > 0 && !isHeader(lines[0]);
  const submit = async (e) => {
    e.preventDefault();
    try {
      const b = await create.mutateAsync({ ...v, address, table: source === 'table' ? v.table : '', contacts: source === 'contacts' ? v.contacts : [] });
      navigate(`/write/${b.id}`);
    } catch { /* shown below */ }
  };
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t('Write emails')} subtitle={t('Say what you want and who it is for. You approve every email before it leaves.')} />
      <form onSubmit={submit} className="space-y-5">
        <Card className="space-y-5 p-5">
          <Field label={t('What should the emails say?')} required>
            <Textarea rows={4} autoFocus maxLength={4000} value={v.prompt} onChange={(e) => set('prompt', e.target.value)}
              placeholder={t('Example: a polite reminder in French, ask when the signed form will be ready.')} />
          </Field>
          <Field label={t('Who is it for?')}>
            <div className="mb-3 flex gap-2">
              <Choice active={source === 'table'} title={t('A table')} hint={t('Paste from Excel or choose a CSV file')} onClick={() => setSource('table')} />
              <Choice active={source === 'contacts'} title={t('CRM contacts')} hint={t('Pick people you already have')} onClick={() => setSource('contacts')} />
            </div>
            {source === 'table' ? (
              <>
                <Textarea rows={6} className="font-mono text-xs" value={v.table} onChange={(e) => set('table', e.target.value)} aria-label={t('A table')}
                  placeholder={'email;name;company;document\namina@example.com;Amina;Exemple SARL;BC-318'} />
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  <p className={cx('text-xs', headerMissing ? 'text-red-600' : 'text-ink-500')}>{t('The first row names the columns. One of them must be "email".')}</p>
                  <input ref={file} type="file" accept=".csv,.txt,.tsv,text/csv" className="hidden" onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (f) set('table', decode(await f.arrayBuffer()));
                    e.target.value = '';
                  }} />
                  <Button size="sm" variant="secondary" icon={FileUp} onClick={() => file.current?.click()}>{t('Choose a CSV file')}</Button>
                </div>
              </>
            ) : <ContactPicker value={v.contacts} onChange={(x) => set('contacts', x)} />}
          </Field>
          <Field label={t('Template')}>
            <div className="flex flex-col gap-2 sm:flex-row">
              <Choice active={v.kind === 'LETTER'} title={t('Letter')} hint={t('Reads like a personal email')} onClick={() => set('kind', 'LETTER')} />
              <Choice active={v.kind === 'DOCUMENT'} title={t('Document')} hint={t('Logo, title and a table of facts')} onClick={() => set('kind', 'DOCUMENT')} />
            </div>
          </Field>
          <Field label={t('Send from')}>
            <Select options={addresses} placeholder={false} value={address} onChange={(e) => set('address', Number(e.target.value))} />
          </Field>
          <label className="flex min-h-11 cursor-pointer items-start gap-3 text-sm">
            <input type="checkbox" className="mt-0.5 h-4 w-4 accent-brand" checked={v.is_prospecting} onChange={(e) => set('is_prospecting', e.target.checked)} />
            <span><span className="font-semibold">{t('These people do not know us yet')}</span><span className="block text-xs text-ink-500">{t('Adds an unsubscribe link and leaves out anyone who already used it.')}</span></span>
          </label>
        </Card>
        <ErrorBox error={create.error} />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-ink-500">{t('Your request and the columns of the table go to an AI service. Email addresses do not.')}</p>
          <Button type="submit" size="lg" icon={Sparkles} loading={create.isPending} disabled={!v.prompt.trim() || !people || !address || headerMissing}>
            {t('Write the drafts')}{people > 0 && ` (${people})`}
          </Button>
        </div>
      </form>
      {recent?.results?.length > 0 && (
        <div className="mt-10">
          <h2 className="mb-2 text-sm font-bold">{t('Recent')}</h2>
          <Card className="divide-y divide-ink-100 dark:divide-ink-800">
            {recent.results.map((b) => (
              <Link key={b.id} to={`/write/${b.id}`} className="flex min-h-11 items-center gap-3 px-4 py-2 text-sm hover:bg-ink-50 dark:hover:bg-ink-800">
                <span className="min-w-0 flex-1 truncate">{b.prompt}</span>
                <span className="shrink-0 text-xs text-ink-500">{b.drafts.filter((d) => d.status === 'SENT').length}/{b.drafts.length} · {dateTime(b.created_at)}</span>
              </Link>
            ))}
          </Card>
        </div>
      )}
    </div>
  );
}

function Preview({ draft, onClose }) {
  const { t } = useI18n();
  const { data, error } = useItem(`/email/drafts/${draft.id}/preview/`, { staleTime: 0, gcTime: 0 });
  return (
    <Modal open onClose={onClose} title={draft.subject} size="lg">
      <ErrorBox error={error} />
      {data ? <iframe title={t('Preview')} sandbox="" srcDoc={data.html} className="h-[65vh] w-full rounded-lg border border-ink-200 bg-white dark:border-ink-700" /> : !error && <Loading />}
    </Modal>
  );
}

function DraftCard({ draft, busy, error, onPatch, onRun, onSend }) {
  const { t } = useI18n();
  const [edit, setEdit] = useState(null);
  const [preview, setPreview] = useState(false);
  const open = ['READY', 'REVIEW'].includes(draft.status);
  const facts = Object.entries(draft.data);
  return (
    <Card className={cx('p-4 sm:p-5', draft.status === 'REVIEW' && 'border-amber', ['SENT', 'SKIPPED'].includes(draft.status) && 'opacity-70')}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 truncate text-sm font-semibold">{draft.to_address}</span>
        <Badge tone={TONE[draft.status]}>{busy ? t('Working…') : t(LABEL[draft.status])}</Badge>
        {draft.edited && <span className="text-xs text-ink-500">{t('Edited by you')}</span>}
      </div>
      {facts.length > 0 && <p className="mt-1 text-xs text-ink-500">{facts.map(([k, x]) => `${k}: ${x}`).join(' · ')}</p>}
      {(draft.flags.length > 0 || draft.missing.length > 0) && draft.status !== 'SENT' && (
        <ul className="mt-3 space-y-1 rounded-lg bg-amber/10 p-3 text-sm">
          {draft.flags.map((f) => <li key={f} className="flex gap-2"><AlertTriangle size={16} className="mt-0.5 shrink-0" />{t(FLAGS[f])}</li>)}
          {draft.missing.length > 0 && <li className="flex gap-2"><AlertTriangle size={16} className="mt-0.5 shrink-0" />{t('Missing')}: {draft.missing.join(', ')}</li>}
        </ul>
      )}
      {edit ? (
        <form className="mt-3 space-y-3" onSubmit={async (e) => { e.preventDefault(); if (await onPatch(draft, edit)) setEdit(null); }}>
          <Input value={edit.subject} aria-label={t('Subject')} onChange={(e) => setEdit({ ...edit, subject: e.target.value })} />
          <Textarea rows={9} value={edit.body} aria-label={t('Message')} onChange={(e) => setEdit({ ...edit, body: e.target.value })} />
          <div className="flex gap-2">
            <Button type="submit" size="sm" icon={Check} loading={busy} disabled={!edit.subject.trim() || !edit.body.trim()}>{t('Save')}</Button>
            <Button size="sm" variant="ghost" onClick={() => setEdit(null)}>{t('Cancel')}</Button>
          </div>
        </form>
      ) : draft.body && (
        <div className="mt-3">
          <p className="text-sm font-semibold">{draft.subject}</p>
          <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-ink-700 dark:text-ink-200">{draft.body}</p>
        </div>
      )}
      {error && <div className="mt-3"><ErrorBox error={error} /></div>}
      {!edit && !busy && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {open && <Button size="sm" icon={Send} onClick={() => onSend(draft)}>{t('Approve and send')}</Button>}
          {open && <Button size="sm" variant="secondary" icon={Pencil} onClick={() => setEdit({ subject: draft.subject, body: draft.body })}>{t('Edit')}</Button>}
          {open && <Button size="sm" variant="secondary" icon={Eye} onClick={() => setPreview(true)}>{t('Preview')}</Button>}
          {(open || draft.status === 'PENDING') && <Button size="sm" variant="ghost" icon={Sparkles} onClick={() => onRun(draft, 'write', { force: true })}>{t(draft.body ? 'Write again' : 'Write')}</Button>}
          {draft.status === 'SKIPPED' && <Button size="sm" variant="secondary" icon={Sparkles} onClick={() => onRun(draft, 'write', { force: true })}>{t('Write anyway')}</Button>}
          {open && <IconButton icon={UserX} label={t('Skip this person')} onClick={() => onRun(draft, 'skip')} />}
          {draft.status === 'SENT' && draft.thread && <Link className="text-sm text-brand hover:underline" to={`/inbox/${draft.thread}`}>{t('Open the conversation')}</Link>}
        </div>
      )}
      {preview && <Preview draft={draft} onClose={() => setPreview(false)} />}
    </Card>
  );
}

function Batch({ id }) {
  const { t } = useI18n();
  const toast = useToast();
  const { data: batch, error, isLoading } = useItem(`/email/draft-batches/${id}/`, { staleTime: Infinity, refetchOnWindowFocus: false });
  const [drafts, setDrafts] = useState(null);
  const [busy, setBusy] = useState({});
  const [errors, setErrors] = useState({});
  const [confirm, setConfirm] = useState(null);
  const [sending, setSending] = useState(false);
  const started = useRef(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const call = async (draft, fn) => {
    setBusy((b) => ({ ...b, [draft.id]: true }));
    setErrors((e) => ({ ...e, [draft.id]: null }));
    try {
      const next = await fn();
      setDrafts((list) => list.map((d) => (d.id === next.id ? next : d)));
      return true;
    } catch (e) {
      setErrors((s) => ({ ...s, [draft.id]: e }));
      return false;
    } finally {
      setBusy((b) => ({ ...b, [draft.id]: false }));
    }
  };
  const run = (draft, action, body) => call(draft, () => api.post(`/email/drafts/${draft.id}/${action}/`, body || {}));
  const patch = (draft, body) => call(draft, () => api.patch(`/email/drafts/${draft.id}/`, body));

  useEffect(() => {
    if (!batch || started.current === batch.id) return;
    started.current = batch.id;
    setDrafts(batch.drafts);
    const queue = batch.drafts.filter((d) => d.status === 'PENDING');
    const worker = async () => { while (queue.length && alive.current) await run(queue.shift(), 'write'); };
    Array.from({ length: PARALLEL }, worker);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [batch]);

  if (isLoading || (!drafts && !error)) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  const count = (s) => drafts.filter((d) => d.status === s).length;
  const ready = drafts.filter((d) => d.status === 'READY');
  const written = drafts.length - count('PENDING');
  const send = async (list) => {
    setConfirm(null);
    setSending(true);
    let ok = 0;
    for (const d of list) if (alive.current && await run(d, 'send')) ok += 1; // one at a time
    setSending(false);
    toast(`${t('Sent')}: ${ok}/${list.length}`);
  };
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t('Check your emails')} back={<Link to="/write" className="inline-flex items-center gap-1 text-sm text-brand hover:underline"><ArrowLeft size={14} className="rtl:rotate-180" />{t('Write emails')}</Link>}
        actions={<Button icon={Send} loading={sending} disabled={!ready.length} onClick={() => setConfirm(ready)}>{t('Send the ready ones')} ({ready.length})</Button>} />
      <Card className="mb-5 p-4">
        <p className="whitespace-pre-wrap text-sm">{batch.prompt}</p>
        <p className="mt-2 text-xs text-ink-500">{t('Send from')} {batch.from_address}</p>
        {written < drafts.length ? <div className="mt-3"><ProgressBar value={(written / drafts.length) * 100} /></div> : (
          <p className="mt-3 flex flex-wrap gap-2" role="status">{['REVIEW', 'READY', 'SKIPPED', 'SENT'].filter(count).map((s) => <Badge key={s} tone={TONE[s]}>{count(s)} · {t(LABEL[s])}</Badge>)}</p>
        )}
      </Card>
      <div className="space-y-4">
        {[...drafts].sort((a, b) => ORDER[a.status] - ORDER[b.status] || a.id - b.id).map((d) => (
          <DraftCard key={d.id} draft={d} busy={busy[d.id]} error={errors[d.id]} onPatch={patch} onRun={run} onSend={(x) => setConfirm([x])} />
        ))}
      </div>
      <ConfirmDialog open={Boolean(confirm)} variant="primary" confirmLabel="Send" onClose={() => setConfirm(null)} onConfirm={() => send(confirm)}
        title={t('Send now?')} message={confirm?.length === 1 ? confirm[0].to_address : `${confirm?.length || 0} ${t('emails will be sent. This cannot be undone.')}`} />
    </div>
  );
}

export default function Writer() {
  const { id } = useParams();
  return id ? <Batch key={id} id={id} /> : <NewBatch />;
}
