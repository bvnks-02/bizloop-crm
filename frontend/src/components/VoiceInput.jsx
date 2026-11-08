import { Keyboard, Mic, Square } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { api, ApiError } from '../lib/api';
import { useAuth } from '../lib/auth';
import { CATEGORY_KINDS, TASK_STATUSES } from '../lib/choices';
import { useForms } from '../lib/forms';
import { useOptions, useSave } from '../lib/hooks';
import { useI18n } from '../lib/i18n';
import { Badge, Button, ErrorBox, IconButton, Modal, Textarea, useToast } from './ui';
import { FormFields, serialize, useFormState } from './ui/Form';

const MAX_SECONDS = 60;

function useRecorder() {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const rec = useRef(null);
  const chunks = useRef([]);
  const timer = useRef(null);
  const resolver = useRef(null);

  const stop = () => {
    clearInterval(timer.current);
    if (rec.current && rec.current.state !== 'inactive') rec.current.stop();
  };

  const start = async () => {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true } });
    const type = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find((t) => window.MediaRecorder?.isTypeSupported?.(t));
    const r = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : undefined);
    chunks.current = [];
    r.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
    const done = new Promise((resolve) => { resolver.current = resolve; });
    r.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      setRecording(false);
      resolver.current(new Blob(chunks.current, { type: r.mimeType || 'audio/webm' }));
    };
    rec.current = r;
    r.start();
    setRecording(true);
    setSeconds(0);
    timer.current = setInterval(() => setSeconds((s) => {
      if (s + 1 >= MAX_SECONDS) stop();
      return s + 1;
    }), 1000);
    return done;
  };

  useEffect(() => () => stop(), []);
  return { recording, seconds, start, stop };
}

const INTENT_LABEL = { expense: 'Expense', income: 'Income', lead: 'New lead', activity: 'Activity', task: 'New task', task_update: 'Task update' };

function DraftEditor({ result, onDone }) {
  const { t } = useI18n();
  const toast = useToast();
  const forms = useForms();
  const categories = useOptions('/finance/categories/', (c) => ({ value: c.id, label: c.name, kind: c.kind }));
  const accounts = useOptions('/finance/accounts/', (a) => ({ value: a.id, label: a.name }));
  const myTasks = useOptions('/tasks/', (x) => ({ value: x.id, label: x.title }), { mine: 1, status__in: 'BACKLOG,TODO,IN_PROGRESS,REVIEW,BLOCKED' });
  const intent = result.intent;

  const config = {
    expense: {
      path: '/finance/transactions/', model: 'finance.transaction', fields: [
        { name: 'kind', label: 'Type', type: 'select', options: CATEGORY_KINDS, numeric: false, placeholder: false },
        { name: 'amount', label: 'Amount', type: 'money', required: true },
        { name: 'date', label: 'Date', type: 'date', required: true },
        { name: 'money_account', label: 'Account', type: 'select', options: accounts, required: true },
        { name: 'category', label: 'Category', type: 'select', options: categories.filter((c) => c.kind === (result.fields.kind || 'EXPENSE')) },
        { name: 'project', label: 'Project', type: 'remote', path: '/projects/', initialLabel: () => result.matches.project?.label },
        { name: 'description', label: 'Description', span: 2 },
      ],
    },
    lead: { path: '/leads/', model: 'sales.lead', fields: forms.lead },
    activity: { path: '/activities/', model: 'crmapp.activity', fields: forms.activity.map((f) => (f.name === 'contact' ? { ...f, initialLabel: () => result.matches.contact?.label } : f)) },
    task: { path: '/tasks/', model: 'delivery.task', fields: forms.task },
    task_update: {
      model: 'delivery.task', fields: [
        { name: 'task', label: 'Task', type: 'select', options: myTasks, required: true, span: 2 },
        { name: 'status', label: 'Status', type: 'select', options: TASK_STATUSES, numeric: false },
        { name: 'progress', label: 'Progress', type: 'percent', max: 100 },
        { name: 'blocker', label: 'Blocker', type: 'textarea', rows: 2, span: 2, show: (v) => v.status === 'BLOCKED' },
      ],
    },
  };
  config.income = config.expense;
  const cfg = config[intent];
  const [values, setValue] = useFormState(cfg?.fields || [], result.fields);
  const [errors, setErrors] = useState({});

  const save = useSave(async () => {
    const { data } = serialize(cfg.fields, values);
    let saved;
    if (intent === 'task_update') {
      const { task, ...rest } = data;
      Object.keys(rest).forEach((k) => (rest[k] === null || rest[k] === '') && delete rest[k]);
      saved = await api.patch(`/tasks/${task}/`, rest);
    } else {
      saved = await api.post(cfg.path, data);
    }
    await api.post(`/voice/${result.id}/confirm/`, { model: cfg.model, object_id: String(saved.id) }).catch(() => {});
    return saved;
  }, ['/finance', '/leads', '/activities', '/tasks', '/dashboard']);

  if (!cfg) {
    return (
      <div className="space-y-3">
        {result.warnings?.map((w) => <ErrorBox key={w} error={{ message: w }} />)}
        <p className="text-sm text-ink-600 dark:text-ink-300">{t("I couldn't tell what to create. Try starting with “I paid…”, “New lead…”, “Called…”, or “New task…”.")}</p>
        <Button variant="secondary" onClick={() => onDone(null)}>{t('Try again')}</Button>
      </div>
    );
  }

  const submit = async (e) => {
    e.preventDefault();
    setErrors({});
    try {
      await save.mutateAsync();
      toast(t('Saved'));
      onDone(true);
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fieldErrors());
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="flex items-center gap-2">
        <Badge tone="violet">{t(INTENT_LABEL[intent] || intent)}</Badge>
        <span className="text-xs text-ink-400">{result.engine === 'llm' ? t('AI draft') : t('Quick draft')}</span>
      </div>
      {result.warnings?.map((w) => <ErrorBox key={w} error={{ message: w }} />)}
      <ErrorBox error={save.error && !Object.keys(errors).length ? save.error : null} />
      <FormFields fields={cfg.fields} values={values} setValue={setValue} errors={errors} />
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={() => onDone(null)}>{t('Discard')}</Button>
        <Button type="submit" loading={save.isPending}>{t('Confirm & save')}</Button>
      </div>
    </form>
  );
}

export default function VoiceInput() {
  const { t } = useI18n();
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState('voice');
  const [text, setText] = useState('');
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const { recording, seconds, start, stop } = useRecorder();
  const canRecord = typeof window !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && !!window.MediaRecorder;

  const send = async (body) => {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.post('/voice/', body));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const toggle = async () => {
    if (recording) { stop(); return; }
    setError(null);
    try {
      const blob = await start();
      if (blob.size < 1200) { setError({ message: t('Recording was too short.') }); return; }
      const fd = new FormData();
      fd.append('audio', blob, 'note.webm');
      await send(fd);
    } catch (e) {
      setError({ message: e?.name === 'NotAllowedError' ? t('Microphone permission was denied.') : (e.message || String(e)) });
    }
  };

  const close = () => { stop(); setOpen(false); setResult(null); setText(''); setError(null); };
  const examples = [
    can('finance') && 'I paid 3,000 dinars for hosting from the cash box',
    'New lead from Instagram, Karim from Oran Pizza wants a landing page, 0550 12 34 56',
    'Called Sarah about the quote, follow up tomorrow',
    'Landing page for Apex is 80 percent done',
  ].filter(Boolean);

  return (
    <>
      <IconButton icon={Mic} label={t('Voice input')} onClick={() => setOpen(true)} className="text-brand" />
      <Modal open={open} onClose={close} title={t('Voice input')} size="lg">
        {result ? (
          <div className="space-y-4">
            <div className="rounded-lg bg-ink-50 dark:bg-ink-800 px-3 py-2 text-sm italic text-ink-600 dark:text-ink-300">“{result.transcript}”</div>
            <DraftEditor result={result} onDone={(ok) => (ok ? close() : setResult(null))} />
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex justify-end">
              <Button size="sm" variant="ghost" icon={mode === 'voice' ? Keyboard : Mic} onClick={() => setMode(mode === 'voice' ? 'text' : 'voice')}>
                {mode === 'voice' ? t('Type instead') : t('Speak instead')}
              </Button>
            </div>
            {mode === 'voice' && canRecord ? (
              <div className="flex flex-col items-center gap-4 py-4">
                <button type="button" onClick={toggle} disabled={busy}
                  className={`flex h-24 w-24 items-center justify-center rounded-full text-white shadow-xl transition-all ${recording ? 'bg-red-600 animate-pulse' : 'bg-brand hover:scale-105'} disabled:opacity-60`}
                  aria-label={recording ? t('Stop recording') : t('Start recording')}>
                  {recording ? <Square size={30} /> : <Mic size={36} />}
                </button>
                <p className="text-sm text-ink-500">
                  {busy ? t('Understanding…') : recording ? `${t('Listening…')} ${seconds}s / ${MAX_SECONDS}s` : t('Tap and speak in English')}
                </p>
              </div>
            ) : (
              <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) send({ text }); }} className="space-y-3">
                <Textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={t('Describe what happened…')} />
                <div className="flex justify-end"><Button type="submit" loading={busy}>{t('Continue')}</Button></div>
              </form>
            )}
            <ErrorBox error={error} />
            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-400">{t('Examples')}</p>
              <ul className="space-y-1.5 text-sm text-ink-600 dark:text-ink-300">
                {examples.map((e) => <li key={e}>• {e}</li>)}
              </ul>
              <p className="mt-3 text-xs text-ink-400">{t('Nothing is saved until you review and confirm the form.')}</p>
            </div>
          </div>
        )}
      </Modal>
    </>
  );
}
