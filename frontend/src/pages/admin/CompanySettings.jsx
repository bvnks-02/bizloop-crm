import { Upload } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Button, Card, CardHeader, ErrorBox, Field, Input, Select, Textarea, useToast } from '../../components/ui';
import { api, request } from '../../lib/api';
import { useItem, useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';

// Company identity and document defaults (audit F8-01). Read by PDFs and new quotes/invoices; CEO only.
const GROUPS = [
  ['Identity', [
    ['legal_name', 'Legal name'], ['trade_name', 'Trade name'], ['legal_form', 'Legal form'],
    ['capital', 'Share capital'], ['address', 'Address', 'textarea'], ['phone', 'Phone'], ['email', 'Email'],
    ['website', 'Website'],
  ]],
  ['Legal identifiers', [['nif', 'NIF'], ['nis', 'NIS'], ['rc', 'RC'], ['ai', "Article d'imposition"]]],
  ['Payment details', [['bank_name', 'Bank'], ['rib', 'RIB'], ['ccp', 'CCP']]],
  ['Documents', [
    ['default_tax_rate', 'Default tax %', 'decimal'], ['tax_exemption_text', 'Text when no tax applies'],
    ['payment_terms_days', 'Payment terms (days)', 'int'], ['quote_validity_days', 'Quote validity (days)', 'int'],
    ['document_language', 'Document language', 'language'], ['invoice_prefix', 'Invoice prefix'],
    ['quote_prefix', 'Quote prefix'], ['credit_note_prefix', 'Credit note prefix'],
    ['legal_footer', 'Legal footer', 'textarea'],
  ]],
];
const DOC_LANGUAGES = [{ value: 'fr', label: 'Français' }, { value: 'ar', label: 'العربية' }, { value: 'en', label: 'English' }];

function useLogo(url) {
  const [src, setSrc] = useState(null);
  useEffect(() => {
    if (!url) { setSrc(null); return undefined; }
    let objectUrl;
    let live = true;
    request(url.replace(/^\/api/, ''), { raw: true }).then((r) => r.blob()).then((b) => {
      if (!live) return;
      objectUrl = URL.createObjectURL(b);
      setSrc(objectUrl);
    }).catch(() => setSrc(null));
    return () => { live = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [url]);
  return src;
}

export default function CompanySettings() {
  const { t } = useI18n();
  const toast = useToast();
  const { data } = useItem('/company/');
  const [form, setForm] = useState(null);
  useEffect(() => { if (data) setForm(data); }, [data]);
  const changed = () => Object.fromEntries(Object.entries(form).filter(([k, v]) => k !== 'logo_url' && v !== data[k]));
  const save = useSave(() => api.patch('/company/', changed()), ['/company/']);
  const upload = useSave((file) => { const fd = new FormData(); fd.append('logo', file); return api.patch('/company/', fd); }, ['/company/']);
  const logo = useLogo(data?.logo_url);
  if (!form) return null;

  const input = ([name, label, type]) => {
    const common = { value: form[name] ?? '', onChange: (e) => setForm({ ...form, [name]: e.target.value }) };
    let control;
    if (type === 'textarea') control = <Textarea rows={3} {...common} />;
    else if (type === 'language') control = <Select options={DOC_LANGUAGES} placeholder={false} {...common} />;
    else if (type === 'decimal' || type === 'int') control = <Input type="number" inputMode="decimal" min={0} step={type === 'int' ? 1 : 0.01} {...common} />;
    else control = <Input {...common} dir={['nif', 'nis', 'rc', 'ai', 'rib', 'ccp', 'email', 'website', 'phone'].includes(name) ? 'ltr' : undefined} />;
    return <Field key={name} label={t(label)} className={type === 'textarea' ? 'sm:col-span-2' : ''}>{control}</Field>;
  };

  return (
    <Card>
      <CardHeader title={t('Company')} />
      <form className="space-y-6 p-5" onSubmit={(e) => { e.preventDefault(); save.mutateAsync().then(() => toast(t('Saved'))).catch(() => {}); }}>
        <ErrorBox error={save.error || upload.error} />
        <p className="text-sm text-ink-500 dark:text-ink-400">{t('Printed on every quote and invoice. Confirm the legal mentions with your accountant.')}</p>
        <div className="flex items-center gap-4">
          <div className="flex h-16 w-32 items-center justify-center rounded-lg border border-ink-200 dark:border-ink-700 bg-white">
            {logo ? <img src={logo} alt={t('Logo')} className="max-h-14 max-w-28 object-contain" /> : <span className="text-xs text-ink-400">{t('No logo')}</span>}
          </div>
          <label className="cursor-pointer">
            <input type="file" accept="image/png,image/jpeg" className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutateAsync(f).then(() => toast(t('Saved'))).catch(() => {}); e.target.value = ''; }} />
            <span className="inline-flex h-10 items-center gap-2 rounded-lg border border-ink-200 dark:border-ink-700 px-3 text-sm font-medium"><Upload className="h-4 w-4" />{t('Upload logo')}</span>
          </label>
          <span className="text-xs text-ink-400">{t('PNG or JPEG, under 1 MB')}</span>
        </div>
        {GROUPS.map(([title, fields]) => (
          <fieldset key={title} className="space-y-3">
            <legend className="text-sm font-semibold text-ink-900 dark:text-white">{t(title)}</legend>
            <div className="grid gap-4 sm:grid-cols-2">{fields.map(input)}</div>
          </fieldset>
        ))}
        <Button type="submit" loading={save.isPending}>{t('Save')}</Button>
      </form>
    </Card>
  );
}
