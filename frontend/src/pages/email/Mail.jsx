import {
  Archive, ArchiveRestore, ArrowLeft, FileText, Forward, Inbox as InboxIcon, Mail as MailIcon, MailOpen, Paperclip,
  Pencil, Plus, RefreshCw, Reply, ReplyAll, Search, Send, Star, Trash2, X,
} from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  Badge, Button, ConfirmDialog, cx, Empty, ErrorBox, Field, IconButton, Input, Loading, Modal, Pagination, Select,
  Textarea, useToast,
} from '../../components/ui';
import { FormModal } from '../../components/ui/Form';
import { api, ApiError, download } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { dateTime, relative } from '../../lib/format';
import { useDebounced, useItem, useList, useSave } from '../../lib/hooks';
import { IS_MAIL_HOST } from '../../lib/host';
import { useI18n } from '../../lib/i18n';

const BOXES = [
  { key: 'inbox', label: 'Inbox', icon: InboxIcon, count: 'unread' },
  { key: 'unread', label: 'Unread', icon: MailIcon },
  { key: 'starred', label: 'Starred', icon: Star },
  { key: 'sent', label: 'Sent', icon: Send },
  { key: 'archive', label: 'Archive', icon: Archive },
  { key: 'trash', label: 'Trash', icon: Trash2 },
];
const REFRESH_MS = 30000;
const INVALIDATE = ['/email/threads'];

function formData(values, files) {
  const fd = new FormData();
  Object.entries(values).forEach(([k, v]) => {
    if (v === undefined || v === null || v === '') return;
    fd.append(k, typeof v === 'boolean' ? String(v) : v);
  });
  files.forEach((f) => fd.append('attachments', f));
  return fd;
}

function fileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function FilePicker({ files, setFiles }) {
  const { t } = useI18n();
  const input = useRef(null);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <input ref={input} type="file" multiple className="hidden"
        onChange={(e) => { setFiles([...files, ...e.target.files]); e.target.value = ''; }} />
      <Button type="button" size="sm" variant="secondary" icon={Paperclip} onClick={() => input.current.click()}>{t('Attach')}</Button>
      {files.map((f, i) => (
        <span key={`${f.name}-${i}`} className="inline-flex items-center gap-1 rounded-full bg-ink-100 px-2.5 py-1 text-xs dark:bg-ink-800">
          {f.name} <span className="text-ink-400">{fileSize(f.size)}</span>
          <button type="button" aria-label={t('Remove')} onClick={() => setFiles(files.filter((_, j) => j !== i))}><X size={12} /></button>
        </span>
      ))}
    </div>
  );
}

function Recipients({ values, set, showCc, setShowCc }) {
  const { t } = useI18n();
  return (
    <>
      <Field label={t('To')} required>
        <div className="flex gap-2">
          <Input className="flex-1" value={values.to} placeholder="name@company.com, …" onChange={(e) => set('to', e.target.value)} />
          {!showCc && <Button type="button" size="sm" variant="ghost" onClick={() => setShowCc(true)}>{t('Cc/Bcc')}</Button>}
        </div>
      </Field>
      {showCc && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Cc"><Input value={values.cc} onChange={(e) => set('cc', e.target.value)} /></Field>
          <Field label="Bcc"><Input value={values.bcc} onChange={(e) => set('bcc', e.target.value)} /></Field>
        </div>
      )}
    </>
  );
}

function ComposeModal({ open, onClose, addresses, templates, defaultAddress }) {
  const { t } = useI18n();
  const toast = useToast();
  const navigate = useNavigate();
  const { user } = useAuth();
  const blank = { address: '', to: '', cc: '', bcc: '', subject: '', body: '' };
  const [values, setValues] = useState(blank);
  const [files, setFiles] = useState([]);
  const [showCc, setShowCc] = useState(false);
  const [errors, setErrors] = useState({});
  const set = (k, v) => setValues((s) => ({ ...s, [k]: v }));
  const send = useSave((fd) => api.post('/email/threads/compose/', fd), INVALIDATE);

  useEffect(() => {
    if (open) {
      setValues({ ...blank, address: defaultAddress || (addresses.length === 1 ? String(addresses[0].id) : '') });
      setFiles([]); setShowCc(false); setErrors({}); send.reset();
    }
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async (e) => {
    e.preventDefault();
    setErrors({});
    try {
      const msg = await send.mutateAsync(formData(values, files));
      toast(t('Sent'));
      onClose();
      navigate(`/inbox/${msg.thread}?box=sent`);
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fieldErrors());
    }
  };
  const applyTemplate = (id) => {
    const tpl = templates.find((x) => String(x.id) === id);
    if (tpl) setValues((s) => ({ ...s, subject: tpl.subject || s.subject, body: tpl.body }));
  };
  const hasSignature = Boolean(user?.profile?.email_signature?.trim());

  return (
    <Modal open={open} onClose={onClose} title={t('New message')} size="lg"
      footer={(
        <>
          <Button variant="secondary" onClick={onClose}>{t('Discard')}</Button>
          <Button type="submit" form="compose-form" icon={Send} loading={send.isPending}>{t('Send')}</Button>
        </>
      )}>
      <form id="compose-form" onSubmit={submit} className="space-y-4" noValidate>
        <ErrorBox error={send.error && !Object.keys(errors).some((k) => k in values) ? send.error : null} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('From')} required error={errors.address}>
            <Select value={values.address} onChange={(e) => set('address', e.target.value)}
              options={addresses.map((a) => ({ value: String(a.id), label: a.label ? `${a.label} <${a.address}>` : a.address }))} />
          </Field>
          {templates.length > 0 && (
            <Field label={t('Template')}>
              <Select value="" placeholder={t('From template…')} onChange={(e) => applyTemplate(e.target.value)}
                options={templates.map((tpl) => ({ value: String(tpl.id), label: tpl.name }))} />
            </Field>
          )}
        </div>
        <Recipients values={values} set={set} showCc={showCc} setShowCc={setShowCc} />
        {(errors.to || errors.cc || errors.bcc) && <p className="text-xs text-red-600">{errors.to || errors.cc || errors.bcc}</p>}
        <Field label={t('Subject')} required error={errors.subject}>
          <Input value={values.subject} onChange={(e) => set('subject', e.target.value)} />
        </Field>
        <Field label={t('Message')} required error={errors.body}
          hint={hasSignature ? t('Your signature is added automatically.') : t('Add an email signature in Settings.')}>
          <Textarea rows={10} value={values.body} onChange={(e) => set('body', e.target.value)} />
        </Field>
        <FilePicker files={files} setFiles={setFiles} />
        {errors.attachments && <p className="text-xs text-red-600">{errors.attachments}</p>}
      </form>
    </Modal>
  );
}

const TEMPLATE_FIELDS = [
  { name: 'name', label: 'Template name', required: true, span: 2 },
  { name: 'subject', label: 'Subject', span: 2 },
  { name: 'body', label: 'Message', type: 'textarea', rows: 6, span: 2, required: true },
];

function TemplatesManager({ open, onClose, templates }) {
  const { t } = useI18n();
  const toast = useToast();
  const { user, can } = useAuth();
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const del = useSave((id) => api.del(`/email/templates/${id}/`), ['/email/templates']);
  const canWrite = user?.role && user.role !== 'CONTRIBUTOR';
  return (
    <>
      <Modal open={open && !editing} onClose={onClose} title={t('Email templates')} size="lg"
        footer={canWrite && <Button icon={Plus} onClick={() => setEditing({})}>{t('New template')}</Button>}>
        {templates.length === 0 ? <p className="text-sm text-ink-500">{t('No templates yet')}</p> : (
          <ul className="divide-y divide-ink-100 dark:divide-ink-800">
            {templates.map((tpl) => (
              <li key={tpl.id} className="flex items-start gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-ink-900 dark:text-white">{tpl.name}</p>
                  <p className="truncate text-sm text-ink-500">{tpl.subject || tpl.body}</p>
                </div>
                {canWrite && <IconButton icon={Pencil} label={t('Edit')} onClick={() => setEditing(tpl)} />}
                {can('ceo') && <IconButton icon={Trash2} label={t('Delete')} onClick={() => setDeleting(tpl)} />}
              </li>
            ))}
          </ul>
        )}
      </Modal>
      <FormModal open={Boolean(editing)} onClose={() => setEditing(null)} title={editing?.id ? t('Edit template') : t('New template')}
        path="/email/templates/" invalidate={['/email/templates']} initial={editing?.id ? editing : undefined} fields={TEMPLATE_FIELDS} />
      <ConfirmDialog open={Boolean(deleting)} title={t('Delete template')} message={deleting?.name} loading={del.isPending}
        onClose={() => setDeleting(null)}
        onConfirm={async () => { await del.mutateAsync(deleting.id); toast(t('Deleted')); setDeleting(null); }} />
    </>
  );
}

// Sender HTML is untrusted: no allow-scripts (plus a CSP that forbids scripts), links open in a new tab.
// allow-same-origin without allow-scripts only lets us measure the height; nothing in the frame can execute.
function HtmlBody({ html }) {
  const ref = useRef(null);
  const [height, setHeight] = useState(200);
  const doc = useMemo(() => '<!doctype html><html><head><meta charset="utf-8">'
    + '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src https: data:; style-src \'unsafe-inline\'; font-src https: data:">'
    + '<base target="_blank"><style>html,body{overflow:hidden}body{margin:0;font:14px/1.5 system-ui,sans-serif;color:#1f2937;word-wrap:break-word}img{max-width:100%;height:auto}</style>'
    + `</head><body>${html}</body></html>`, [html]);
  const fit = () => {
    const d = ref.current?.contentDocument;
    if (!d?.documentElement) return;
    setHeight(Math.min(Math.max(d.documentElement.scrollHeight, 60), 4000));
    [...d.images].forEach((img) => { if (!img.complete) img.addEventListener('load', fit, { once: true }); });
  };
  return (
    <iframe ref={ref} title="message" srcDoc={doc} onLoad={fit} style={{ height }}
      sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox"
      className="w-full rounded-lg bg-white" />
  );
}

function MessageCard({ m, expanded, onToggle, onAction }) {
  const { t } = useI18n();
  const toast = useToast();
  const out = m.direction === 'OUT';
  const who = out ? (m.sent_by?.name ? `${m.sent_by.name} <${m.from_address}>` : m.from_address)
    : (m.from_name ? `${m.from_name} <${m.from_address}>` : m.from_address);
  const save = (a) => download(a.url, undefined, a.filename).catch(() => toast(t('Download failed'), 'red'));
  return (
    <article className={cx('rounded-xl border border-ink-100 dark:border-ink-800', out && 'bg-brand/5')}>
      <button type="button" onClick={onToggle} className="flex w-full items-start justify-between gap-3 p-4 text-start">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-ink-900 dark:text-white">{who}</p>
          {expanded ? (
            <p className="mt-0.5 text-xs text-ink-500">
              {t('to')} {m.to_addresses.join(', ')}
              {m.cc_addresses?.length > 0 && <> · cc {m.cc_addresses.join(', ')}</>}
              {m.bcc_addresses?.length > 0 && <> · bcc {m.bcc_addresses.join(', ')}</>}
            </p>
          ) : <p className="truncate text-xs text-ink-500">{m.body.slice(0, 140)}</p>}
        </div>
        <span className="shrink-0 text-xs text-ink-400" title={dateTime(m.created_at)}>{relative(m.created_at)}</span>
      </button>
      {expanded && (
        <div className="space-y-4 px-4 pb-4">
          {m.body_html && !m.body ? <HtmlBody html={m.body_html} />
            : <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-ink-700 dark:text-ink-200">{m.body}</p>}
          {m.body_html && m.body && (
            <details className="text-xs text-ink-500"><summary className="cursor-pointer">{t('Show formatted version')}</summary>
              <div className="mt-2"><HtmlBody html={m.body_html} /></div></details>
          )}
          {m.attachments?.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {m.attachments.map((a) => (
                <button key={a.id} type="button" onClick={() => save(a)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-ink-200 px-3 py-1.5 text-xs hover:bg-ink-50 dark:border-ink-700 dark:hover:bg-ink-800">
                  <Paperclip size={14} /> {a.filename} <span className="text-ink-400">{fileSize(a.size)}</span>
                </button>
              ))}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" icon={Reply} onClick={() => onAction('reply', m)}>{t('Reply')}</Button>
            {!out && (m.to_addresses.length + m.cc_addresses.length > 1) && (
              <Button size="sm" variant="secondary" icon={ReplyAll} onClick={() => onAction('replyAll', m)}>{t('Reply all')}</Button>
            )}
            <Button size="sm" variant="secondary" icon={Forward} onClick={() => onAction('forward', m)}>{t('Forward')}</Button>
          </div>
        </div>
      )}
    </article>
  );
}

function Composer({ thread, mode, message, onDone }) {
  const { t } = useI18n();
  const toast = useToast();
  const [values, setValues] = useState({ to: '', cc: '', bcc: '', body: '' });
  const [files, setFiles] = useState([]);
  const [showCc, setShowCc] = useState(false);
  const set = (k, v) => setValues((s) => ({ ...s, [k]: v }));
  const forward = mode === 'forward';
  const send = useSave((fd) => api.post(`/email/threads/${thread.id}/${forward ? 'forward' : 'reply'}/`, fd), INVALIDATE);

  const submit = async (e) => {
    e.preventDefault();
    const payload = forward
      ? { to: values.to, cc: values.cc, bcc: values.bcc, body: values.body, message: message?.id }
      : { body: values.body, cc: values.cc, bcc: values.bcc, reply_all: mode === 'replyAll' };
    try {
      await send.mutateAsync(formData(payload, files));
      toast(t('Sent'));
      onDone();
    } catch { /* shown below */ }
  };
  const title = { reply: t('Reply'), replyAll: t('Reply all'), forward: t('Forward') }[mode];
  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl border border-brand/30 p-4">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold">{title}{!forward && message && <span className="font-normal text-ink-500"> · {message.from_name || message.from_address}</span>}</p>
        <IconButton icon={X} label={t('Discard')} onClick={onDone} />
      </div>
      <ErrorBox error={send.error} />
      {forward ? <Recipients values={values} set={set} showCc={showCc} setShowCc={setShowCc} /> : (
        !showCc ? <Button type="button" size="sm" variant="ghost" onClick={() => setShowCc(true)}>{t('Add Cc/Bcc')}</Button> : (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Cc"><Input value={values.cc} onChange={(e) => set('cc', e.target.value)} /></Field>
            <Field label="Bcc"><Input value={values.bcc} onChange={(e) => set('bcc', e.target.value)} /></Field>
          </div>
        )
      )}
      <Textarea rows={6} autoFocus value={values.body} placeholder={forward ? t('Add a note (optional)…') : t('Write a reply…')}
        onChange={(e) => set('body', e.target.value)} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <FilePicker files={files} setFiles={setFiles} />
        <Button type="submit" icon={Send} loading={send.isPending} disabled={forward ? !values.to.trim() : !values.body.trim()}>{t('Send')}</Button>
      </div>
    </form>
  );
}

function ThreadView({ id, box, onClose }) {
  const { t } = useI18n();
  const toast = useToast();
  const { data: thread, isLoading, error } = useItem(`/email/threads/${id}/`);
  const { data: messages } = useItem(`/email/threads/${id}/messages/`);
  const [open, setOpen] = useState({});
  const [composer, setComposer] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const flags = useSave((body) => api.post(`/email/threads/${id}/flags/`, body), INVALIDATE);
  const destroy = useSave(() => api.del(`/email/threads/${id}/delete-forever/`), INVALIDATE);
  const bottom = useRef(null);
  const qc = useQueryClient();

  useEffect(() => { setComposer(null); setOpen({}); }, [id]);
  // Loading the messages marks the conversation read on the server: refresh the list and the unread counts.
  useEffect(() => {
    if (messages && thread && !thread.is_read) {
      qc.invalidateQueries({ predicate: (q) => typeof q.queryKey[0] === 'string' && q.queryKey[0].startsWith('/email/threads') });
    }
  }, [messages]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (composer) bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [composer]);

  if (isLoading) return <Loading />;
  if (error) return error.status === 404 ? <Empty title={t('Conversation not found')} /> : <ErrorBox error={error} />;
  const lastId = messages?.[messages.length - 1]?.id;
  const isOpen = (m) => open[m.id] ?? m.id === lastId;
  const move = async (folder, note) => { await flags.mutateAsync({ folder }); toast(t(note)); onClose(); };

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-1 border-b border-ink-100 px-3 py-2 dark:border-ink-800">
        <IconButton icon={ArrowLeft} label={t('Back')} onClick={onClose} className="lg:hidden" />
        {thread.folder === 'INBOX' && <IconButton icon={Archive} label={t('Archive')} onClick={() => move('ARCHIVE', 'Archived')} />}
        {thread.folder !== 'INBOX' && <IconButton icon={ArchiveRestore} label={t('Move to inbox')} onClick={() => move('INBOX', 'Moved to inbox')} />}
        {thread.folder !== 'TRASH'
          ? <IconButton icon={Trash2} label={t('Move to trash')} onClick={() => move('TRASH', 'Moved to trash')} />
          : <Button size="sm" variant="danger" onClick={() => setConfirmDelete(true)}>{t('Delete forever')}</Button>}
        <IconButton icon={MailIcon} label={t('Mark as unread')} onClick={async () => { await flags.mutateAsync({ is_read: false }); onClose(); }} />
        <IconButton icon={Star} label={thread.is_starred ? t('Unstar') : t('Star')}
          className={thread.is_starred ? 'text-amber' : ''} onClick={() => flags.mutate({ is_starred: !thread.is_starred })} />
        <span className="ms-auto hidden text-xs text-ink-400 sm:inline">{box !== 'inbox' && t(BOXES.find((b) => b.key === box)?.label || '')}</span>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        <div>
          <h2 className="font-display text-xl font-bold text-ink-900 dark:text-white">{thread.subject || t('(no subject)')}</h2>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
            <Badge tone="violet">{thread.address_label}</Badge>
            {thread.contact && <Link to={`/contacts/${thread.contact}`} className="text-brand hover:underline">{thread.contact_name}</Link>}
            {thread.account && <Link to={`/accounts/${thread.account}`} className="text-brand hover:underline">{thread.account_name}</Link>}
          </div>
        </div>
        {!messages ? <Loading /> : messages.map((m) => (
          <MessageCard key={m.id} m={m} expanded={isOpen(m)}
            onToggle={() => setOpen((s) => ({ ...s, [m.id]: !isOpen(m) }))}
            onAction={(mode, msg) => setComposer({ mode, message: msg })} />
        ))}
        {composer ? <Composer thread={thread} mode={composer.mode} message={composer.message} onDone={() => setComposer(null)} /> : messages?.length > 0 && (
          <div className="flex gap-2 pt-2">
            <Button variant="secondary" icon={Reply} onClick={() => setComposer({ mode: 'reply', message: messages[messages.length - 1] })}>{t('Reply')}</Button>
            <Button variant="secondary" icon={Forward} onClick={() => setComposer({ mode: 'forward', message: messages[messages.length - 1] })}>{t('Forward')}</Button>
          </div>
        )}
        <div ref={bottom} />
      </div>
      <ConfirmDialog open={confirmDelete} title={t('Delete forever')} loading={destroy.isPending}
        message={t('This conversation and its attachments will be deleted for good. This cannot be undone.')}
        onClose={() => setConfirmDelete(false)}
        onConfirm={async () => { await destroy.mutateAsync(); setConfirmDelete(false); toast(t('Deleted')); onClose(); }} />
    </div>
  );
}

function ThreadRow({ r, selected, onSelect, active, onOpen, onStar }) {
  const { t } = useI18n();
  return (
    <li className={cx('group flex cursor-pointer items-start gap-3 px-3 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/60',
      active && 'bg-brand/5 dark:bg-brand/10', !r.is_read && 'bg-white dark:bg-ink-900')} onClick={onOpen}>
      <input type="checkbox" className="mt-1 h-4 w-4 accent-brand" checked={selected} aria-label={t('Select')}
        onClick={(e) => e.stopPropagation()} onChange={(e) => onSelect(e.target.checked)} />
      <button type="button" aria-label={r.is_starred ? t('Unstar') : t('Star')} className="mt-0.5"
        onClick={(e) => { e.stopPropagation(); onStar(); }}>
        <Star size={16} className={r.is_starred ? 'fill-amber text-amber' : 'text-ink-300 group-hover:text-ink-400'} />
      </button>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <p className={cx('truncate text-sm', r.is_read ? 'text-ink-600 dark:text-ink-300' : 'font-bold text-ink-900 dark:text-white')}>
            {(r.participants || []).map((p) => (p === 'me' ? t('me') : p)).join(', ') || r.address_label}
            {r.message_count > 1 && <span className="ms-1 font-normal text-ink-400">{r.message_count}</span>}
          </p>
          <span className={cx('shrink-0 text-xs', r.is_read ? 'text-ink-400' : 'font-semibold text-brand')}>{relative(r.last_message_at)}</span>
        </div>
        <p className={cx('truncate text-sm', r.is_read ? 'text-ink-700 dark:text-ink-200' : 'font-semibold text-ink-900 dark:text-white')}>
          {r.subject || t('(no subject)')}
          {r.has_attachments && <Paperclip size={12} className="ms-1 inline text-ink-400" />}
        </p>
        <p className="truncate text-xs text-ink-500">{r.last_message?.body}</p>
      </div>
    </li>
  );
}

export default function Mail() {
  const { t } = useI18n();
  const toast = useToast();
  const navigate = useNavigate();
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const box = params.get('box') || 'inbox';
  const mailbox = params.get('address') || '';
  const [search, setSearch] = useState('');
  const q = useDebounced(search, 300);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState([]);
  const [composeOpen, setComposeOpen] = useState(false);
  const [templatesOpen, setTemplatesOpen] = useState(false);

  const listParams = { box, page, ...(q ? { search: q } : {}), ...(mailbox ? { address: mailbox } : {}) };
  const list = useList('/email/threads/', listParams, { refetchInterval: REFRESH_MS });
  const counts = useItem('/email/threads/counts/', { refetchInterval: REFRESH_MS }).data || {};
  const addresses = useList('/email/addresses/').data || [];
  const templates = useList('/email/templates/').data || [];
  const bulk = useSave((body) => api.post('/email/threads/bulk/', body), INVALIDATE);
  const star = useSave(({ tid, value }) => api.post(`/email/threads/${tid}/flags/`, { is_starred: value }), INVALIDATE);

  useEffect(() => { setPage(1); setSelected([]); }, [box, mailbox, q]);
  const rows = list.data?.results || [];
  const go = (next) => { const p = new URLSearchParams(params); Object.entries(next).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k))); setParams(p); };
  const openThread = (tid) => navigate(`/inbox/${tid}?${params.toString()}`);
  const closeThread = () => navigate(`/inbox?${params.toString()}`);
  const applyBulk = async (change, note) => {
    await bulk.mutateAsync({ ids: selected, ...change });
    setSelected([]);
    toast(t(note));
  };

  if (!addresses.length && !list.isLoading && !list.data?.count) {
    return (
      <Empty title={t('No mailbox yet')} icon={MailIcon}>
        <p className="mt-2 text-sm text-ink-500">{t('Ask the CEO to create an address for you or your team (for example sales@bizloop.consulting).')}</p>
      </Empty>
    );
  }

  return (
    <div className={cx('flex min-h-[520px] overflow-hidden rounded-2xl border border-ink-100 bg-ink-50/40 dark:border-ink-800 dark:bg-ink-950',
      IS_MAIL_HOST ? 'h-[calc(100vh-4.5rem)] sm:h-[calc(100vh-5.5rem)]' : 'h-[calc(100vh-9rem)]')}>
      {/* Folders */}
      <aside className={cx('w-48 shrink-0 flex-col xl:w-56 gap-1 border-e border-ink-100 p-3 dark:border-ink-800', 'hidden md:flex')}>
        <Button icon={Pencil} className="mb-3 w-full" onClick={() => setComposeOpen(true)}>{t('Compose')}</Button>
        {BOXES.map((b) => {
          const n = b.count ? counts[b.count] : (b.key === 'unread' ? counts.unread : undefined);
          return (
            <button key={b.key} type="button" onClick={() => { go({ box: b.key }); if (id) closeThread(); }}
              className={cx('flex items-center gap-3 rounded-lg px-3 py-2 text-sm',
                box === b.key ? 'bg-brand/10 font-semibold text-brand dark:bg-brand/20 dark:text-violet-300' : 'text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800')}>
              <b.icon size={16} /> <span className="flex-1 text-start">{t(b.label)}</span>
              {n > 0 && <span className="text-xs font-semibold">{n}</span>}
            </button>
          );
        })}
        {addresses.length > 1 && (
          <Field label={t('Mailbox')} className="mt-4">
            <Select value={mailbox} placeholder={t('All mailboxes')} onChange={(e) => go({ address: e.target.value })}
              options={addresses.map((a) => ({ value: String(a.id), label: a.address }))} />
          </Field>
        )}
        <Button variant="ghost" size="sm" icon={FileText} className="mt-auto" onClick={() => setTemplatesOpen(true)}>{t('Templates')}</Button>
      </aside>

      {/* List */}
      <section className={cx('flex w-full min-w-0 flex-col border-e border-ink-100 dark:border-ink-800 lg:w-72 lg:shrink-0 xl:w-96', id && 'hidden lg:flex')}>
        <div className="flex items-center gap-2 border-b border-ink-100 p-3 dark:border-ink-800">
          <div className="relative flex-1">
            <Search size={16} className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-ink-400" />
            <Input className="w-full ps-9" value={search} placeholder={t('Search mail')} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <IconButton icon={RefreshCw} label={t('Refresh')} onClick={() => list.refetch()} />
          <IconButton icon={Pencil} label={t('Compose')} className="md:hidden" onClick={() => setComposeOpen(true)} />
        </div>
        <div className="flex gap-1 overflow-x-auto border-b border-ink-100 px-2 py-1.5 md:hidden dark:border-ink-800">
          {BOXES.map((b) => (
            <button key={b.key} type="button" onClick={() => go({ box: b.key })}
              className={cx('shrink-0 rounded-full px-3 py-1 text-xs', box === b.key ? 'bg-brand text-white' : 'text-ink-600 dark:text-ink-300')}>
              {t(b.label)}{b.key === 'inbox' && counts.unread > 0 ? ` (${counts.unread})` : ''}
            </button>
          ))}
        </div>
        {selected.length > 0 && (
          <div className="flex flex-wrap items-center gap-1 border-b border-ink-100 bg-brand/5 px-3 py-1.5 text-xs dark:border-ink-800">
            <span className="me-2 font-semibold">{selected.length} {t('selected')}</span>
            <IconButton icon={MailOpen} label={t('Mark as read')} onClick={() => applyBulk({ is_read: true }, 'Updated')} />
            <IconButton icon={MailIcon} label={t('Mark as unread')} onClick={() => applyBulk({ is_read: false }, 'Updated')} />
            <IconButton icon={Star} label={t('Star')} onClick={() => applyBulk({ is_starred: true }, 'Updated')} />
            {box !== 'archive' && box !== 'trash' && <IconButton icon={Archive} label={t('Archive')} onClick={() => applyBulk({ folder: 'ARCHIVE' }, 'Archived')} />}
            {box !== 'inbox' && <IconButton icon={ArchiveRestore} label={t('Move to inbox')} onClick={() => applyBulk({ folder: 'INBOX' }, 'Moved to inbox')} />}
            {box !== 'trash' && <IconButton icon={Trash2} label={t('Move to trash')} onClick={() => applyBulk({ folder: 'TRASH' }, 'Moved to trash')} />}
            <IconButton icon={X} label={t('Clear selection')} className="ms-auto" onClick={() => setSelected([])} />
          </div>
        )}
        <div className="flex-1 overflow-y-auto">
          {list.isLoading ? <Loading /> : list.error ? <div className="p-4"><ErrorBox error={list.error} /></div> : rows.length === 0 ? (
            <Empty title={q ? t('No conversations match your search') : t('Nothing here')} icon={InboxIcon} />
          ) : (
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {rows.map((r) => (
                <ThreadRow key={r.id} r={r} active={String(r.id) === id} selected={selected.includes(r.id)}
                  onSelect={(on) => setSelected((s) => (on ? [...s, r.id] : s.filter((x) => x !== r.id)))}
                  onOpen={() => openThread(r.id)} onStar={() => star.mutate({ tid: r.id, value: !r.is_starred })} />
              ))}
            </ul>
          )}
        </div>
        <Pagination page={page} count={list.data?.count} onChange={setPage} />
      </section>

      {/* Reading pane */}
      <section className={cx('min-w-0 flex-1 bg-white dark:bg-ink-900', !id && 'hidden lg:block')}>
        {id ? <ThreadView id={id} box={box} onClose={closeThread} /> : (
          <div className="flex h-full items-center justify-center p-8 text-center text-sm text-ink-400">
            <div><MailIcon size={40} className="mx-auto mb-3 text-ink-200 dark:text-ink-700" />{t('Select a conversation to read it.')}</div>
          </div>
        )}
      </section>

      <ComposeModal open={composeOpen} onClose={() => setComposeOpen(false)} addresses={addresses} templates={templates}
        defaultAddress={mailbox} />
      <TemplatesManager open={templatesOpen} onClose={() => setTemplatesOpen(false)} templates={templates} />
    </div>
  );
}
