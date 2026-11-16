import { useEffect, useMemo, useState } from 'react';
import { api, ApiError } from '../../lib/api';
import { fromInputDateTime, toInputDate, toInputDateTime } from '../../lib/format';
import { useSave } from '../../lib/hooks';
import { useI18n } from '../../lib/i18n';
import { Button, cx, ErrorBox, Field, Input, Modal, Select, Textarea, useToast } from './index';
import RemoteSelect from './RemoteSelect';

/*
 Field config: { name, label, type, options, required, span, hint, placeholder, show(values), disabled }
 Types: text email tel url number money percent date datetime textarea select checkbox file
*/
function initialValues(fields, initial) {
  const v = {};
  fields.forEach((f) => {
    let val = initial?.[f.name];
    if (val === undefined || val === null) val = f.default ?? (f.type === 'checkbox' ? false : '');
    if (f.type === 'date') val = toInputDate(val);
    if (f.type === 'datetime') val = toInputDateTime(val);
    if (f.type === 'file') val = null;
    if (f.type === 'multiselect') val = Array.isArray(val) ? val.map(String) : [];
    v[f.name] = val;
  });
  return v;
}

export function serialize(fields, values, { editing = false } = {}) {
  const out = {};
  let hasFile = false;
  fields.forEach((f) => {
    if (f.readOnly) return;
    let v = values[f.name];
    if (f.show && !f.show(values)) return;
    if (f.type === 'file') {
      if (v) { out[f.name] = v; hasFile = true; }
      return;
    }
    if (f.type === 'datetime') v = fromInputDateTime(v);
    if (f.type === 'multiselect') v = (v || []).map(Number);
    if (['select', 'remote', 'date', 'datetime', 'number', 'money', 'percent'].includes(f.type) && v === '') v = null;
    // On create, leave out empty optional values so the server applies its defaults (e.g. owner = me).
    if (!editing && (v === null || v === '')) return;
    if ((f.type === 'select' || f.type === 'remote') && v !== null && f.numeric !== false && /^\d+$/.test(String(v))) v = Number(v);
    out[f.name] = v;
  });
  return { data: out, hasFile };
}

export function FormFields({ fields, values, setValue, errors = {} }) {
  const { t } = useI18n();
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      {fields.filter((f) => !f.show || f.show(values)).map((f, i) => {
        const common = {
          id: `f-${f.name}`, name: f.name, required: f.required, disabled: f.disabled || f.readOnly,
          placeholder: f.placeholder ? t(f.placeholder) : undefined,
        };
        let control;
        const val = values[f.name];
        switch (f.type) {
          case 'textarea':
            control = <Textarea {...common} rows={f.rows || 3} value={val} onChange={(e) => setValue(f.name, e.target.value)} />;
            break;
          case 'select':
            control = <Select {...common} options={f.options || []} placeholder={f.placeholder} value={val ?? ''} onChange={(e) => setValue(f.name, e.target.value)} />;
            break;
          case 'multiselect':
            control = (
              <select {...common} multiple value={val} onChange={(e) => setValue(f.name, [...e.target.selectedOptions].map((o) => o.value))}
                className="h-28 w-full rounded-lg border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 px-2 py-1 text-sm">
                {(f.options || []).map((o) => <option key={o.value} value={String(o.value)}>{o.label}</option>)}
              </select>
            );
            break;
          case 'remote':
            control = <RemoteSelect id={common.id} disabled={common.disabled} path={f.path} params={f.params} value={val}
              labelOf={f.labelOf} initialLabel={f.initialLabel?.(values)} placeholder={common.placeholder}
              onChange={(v) => setValue(f.name, v)} />;
            break;
          case 'checkbox':
            control = (
              <span className="flex h-10 items-center gap-2">
                <input type="checkbox" {...common} checked={Boolean(val)} onChange={(e) => setValue(f.name, e.target.checked)}
                  className="h-4 w-4 rounded border-ink-300 text-brand focus:ring-brand" />
                <span className="text-sm text-ink-600 dark:text-ink-300">{t(f.checkLabel || f.label)}</span>
              </span>
            );
            break;
          case 'file':
            control = <input type="file" {...common} accept={f.accept} onChange={(e) => setValue(f.name, e.target.files?.[0] || null)}
              className="block w-full text-sm text-ink-600 file:me-3 file:rounded-lg file:border-0 file:bg-brand/10 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-brand" />;
            break;
          case 'money':
          case 'number':
          case 'percent':
            control = (
              <div className="relative">
                <Input {...common} type="number" inputMode="decimal" step={f.step || (f.type === 'number' ? '1' : '0.01')} min={f.min ?? 0}
                  max={f.max} value={val} onChange={(e) => setValue(f.name, e.target.value)} className={f.type !== 'number' ? 'pe-10' : ''} />
                {f.type !== 'number' && <span className="pointer-events-none absolute inset-y-0 end-3 flex items-center text-xs font-semibold text-ink-400">{f.type === 'money' ? 'DA' : '%'}</span>}
              </div>
            );
            break;
          default:
            control = <Input {...common} type={f.type === 'datetime' ? 'datetime-local' : f.type || 'text'} value={val ?? ''}
              onChange={(e) => setValue(f.name, e.target.value)} />;
        }
        return (
          <Field key={`${f.name}-${i}`} label={f.type === 'checkbox' ? undefined : t(f.label)} required={f.required} hint={f.hint && t(f.hint)}
            error={errors[f.name]} className={cx(f.span === 2 && 'sm:col-span-2')}>
            {control}
          </Field>
        );
      })}
    </div>
  );
}

export function useFormState(fields, initial) {
  const [values, setValues] = useState(() => initialValues(fields, initial));
  const key = useMemo(() => JSON.stringify(initial || {}), [initial]);
  useEffect(() => { setValues(initialValues(fields, initial)); }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const setValue = (name, v) => setValues((s) => ({ ...s, [name]: v }));
  return [values, setValue, setValues];
}

/*
 Generic create/edit modal.
 path: collection URL (POST) — when `initial.id` exists PATCH `${path}${id}/` is used.
*/
export function FormModal({ open, onClose, title, fields, initial, path, invalidate = [], onSaved, transform, size = 'md', submitLabel }) {
  const { t } = useI18n();
  const toast = useToast();
  const [values, setValue] = useFormState(fields, initial);
  const [errors, setErrors] = useState({});
  const editing = Boolean(initial?.id);
  const save = useSave(async () => {
    let { data, hasFile } = serialize(fields, values, { editing });
    if (editing && !transform) {
      // Send only what this person changed, so saving never overwrites someone else's edit of another field (audit F1-08).
      const before = serialize(fields, initialValues(fields, initial), { editing }).data;
      data = Object.fromEntries(Object.entries(data).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(before[k])));
      if (!hasFile && Object.keys(data).length === 0) return initial;
    }
    if (transform) data = transform(data, values);
    let body = data;
    if (hasFile) {
      body = new FormData();
      Object.entries(data).forEach(([k, v]) => { if (v !== null && v !== undefined) body.append(k, v); });
    }
    return editing ? api.patch(`${path}${initial.id}/`, body) : api.post(path, body);
  }, [path, ...invalidate, '/dashboard', '/search']);

  useEffect(() => { if (open) setErrors({}); }, [open]);

  const submit = async (e) => {
    e.preventDefault();
    setErrors({});
    try {
      const saved = await save.mutateAsync();
      toast(t('Saved'));
      onSaved?.(saved);
      onClose();
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fieldErrors());
    }
  };

  const nonField = save.error && (!Object.keys(errors).some((k) => fields.find((f) => f.name === k)) ? save.error : null);
  return (
    <Modal open={open} onClose={onClose} title={title} size={size}
      footer={<><Button variant="secondary" onClick={onClose}>{t('Cancel')}</Button>
        <Button type="submit" form="entity-form" loading={save.isPending}>{t(submitLabel || (editing ? 'Save' : 'Create'))}</Button></>}>
      <form id="entity-form" onSubmit={submit} className="space-y-4" noValidate>
        <ErrorBox error={nonField} />
        <FormFields fields={fields} values={values} setValue={setValue} errors={errors} />
      </form>
    </Modal>
  );
}
