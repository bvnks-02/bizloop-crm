import {
  ACTIVITY_TYPES, BRANCHES, COMMISSION_BASES, DEAL_STAGES, FREQUENCIES, INDUSTRIES,
  LEAD_SOURCES, LEAD_STATUSES, MONEY_ACCOUNT_KINDS, PRIORITIES, PROJECT_STATUSES, TASK_STATUSES,
} from './choices';
import { useAuth } from './auth';
import { nameOption, useOptions, userOption } from './hooks';

const contactLabel = (c) => c.full_name || c.email || `#${c.id}`;
const lookup = (r) => ({ value: r.id, label: r.status });

// Field configurations for every create/edit form, with live option lists.
export function useForms() {
  const { can } = useAuth();
  const users = useOptions('/users/mini/', userOption);
  const services = useOptions('/services/', (s) => ({ value: s.id, label: s.name }), { is_active: true });
  const sources = useOptions('/contact-sources/', lookup);
  const contactStatuses = useOptions('/contact-statuses/', lookup);
  const activityStatuses = useOptions('/activity-statuses/', lookup);

  return {
    account: [
      { name: 'name', label: 'Name', required: true, span: 2 },
      { name: 'email', label: 'Email', type: 'email' },
      { name: 'phone', label: 'Phone', type: 'tel' },
      { name: 'industry', label: 'Industry', type: 'select', options: INDUSTRIES, numeric: false },
      { name: 'website', label: 'Website', type: 'url', placeholder: 'https://' },
      { name: 'address', label: 'Address' },
      { name: 'city', label: 'City' },
      { name: 'owner', label: 'Owner', type: 'select', options: users },
      { name: 'isActive', label: 'Active', type: 'checkbox', default: true },
      { name: 'description', label: 'Description', type: 'textarea', span: 2 },
      // Billing identity printed on quotes and invoices (audit B3-01); sales and finance only.
      { name: 'legal_name', label: 'Legal name', span: 2, hint: 'If different from the name', show: () => can('sales') },
      { name: 'nif', label: 'NIF', show: () => can('sales') },
      { name: 'nis', label: 'NIS', show: () => can('sales') },
      { name: 'rc', label: 'RC', show: () => can('sales') },
      { name: 'ai', label: "Article d'imposition", show: () => can('sales') },
      { name: 'billing_address', label: 'Billing address', type: 'textarea', rows: 2, span: 2, hint: 'Leave empty to use the address', show: () => can('sales') },
    ],
    contact: [
      { name: 'first_name', label: 'First name' },
      { name: 'last_name', label: 'Last name' },
      { name: 'job_title', label: 'Role / Job title' },
      { name: 'account', label: 'Account', type: 'remote', path: '/accounts/', initialLabel: (v) => v.account_name },
      { name: 'email', label: 'Email', type: 'email' },
      { name: 'phone', label: 'Phone', type: 'tel' },
      { name: 'whatsapp', label: 'WhatsApp', type: 'tel' },
      { name: 'instagram', label: 'Instagram' },
      { name: 'source', label: 'Source', type: 'select', options: sources },
      { name: 'status', label: 'Status', type: 'select', options: contactStatuses },
      { name: 'owner', label: 'Owner', type: 'select', options: users },
      { name: 'isActive', label: 'Active', type: 'checkbox', default: true },
      { name: 'address', label: 'Address', type: 'textarea', rows: 2, span: 2 },
      { name: 'description', label: 'Notes', type: 'textarea', span: 2 },
    ],
    activity: [
      { name: 'type', label: 'Type', type: 'select', options: ACTIVITY_TYPES, default: 'CALL', numeric: false, placeholder: false },
      { name: 'occurred_at', label: 'Date', type: 'datetime' },
      { name: 'title', label: 'Title', span: 2 },
      { name: 'description', label: 'Description', type: 'textarea', span: 2, required: true, placeholder: 'What happened?' },
      { name: 'contact', label: 'Contact', type: 'remote', path: '/contacts/', labelOf: contactLabel, initialLabel: (v) => v.contact_name },
      { name: 'account', label: 'Account', type: 'remote', path: '/accounts/', initialLabel: (v) => v.account_name },
      { name: 'status', label: 'Outcome', type: 'select', options: activityStatuses },
      { name: 'duration_minutes', label: 'Duration (min)', type: 'number' },
      { name: 'due_at', label: 'Follow-up reminder', type: 'datetime', hint: 'You will be reminded at this time' },
      { name: 'is_done', label: 'Follow-up done', type: 'checkbox' },
    ],
    lead: [
      { name: 'name', label: 'Name', required: true },
      { name: 'company', label: 'Company' },
      { name: 'phone', label: 'Phone', type: 'tel' },
      { name: 'email', label: 'Email', type: 'email' },
      { name: 'handle', label: 'Social handle', placeholder: '@business' },
      { name: 'source', label: 'Source', type: 'select', options: LEAD_SOURCES, default: 'INSTAGRAM', numeric: false, placeholder: false },
      { name: 'campaign', label: 'Campaign', type: 'remote', path: '/campaigns/', initialLabel: (v) => v.campaign_name },
      { name: 'interest', label: 'Interested in', type: 'select', options: services },
      { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'ENGINEERING', numeric: false, placeholder: false },
      { name: 'status', label: 'Status', type: 'select', options: LEAD_STATUSES, default: 'NEW', numeric: false, placeholder: false },
      { name: 'owner', label: 'Owner', type: 'select', options: users },
      { name: 'next_follow_up', label: 'Next follow-up', type: 'datetime' },
      { name: 'disqualify_reason', label: 'Disqualify reason', show: (v) => v.status === 'DISQUALIFIED', span: 2 },
      { name: 'notes', label: 'Notes', type: 'textarea', span: 2 },
    ],
    deal: [
      { name: 'title', label: 'Title', required: true, span: 2 },
      { name: 'account', label: 'Account', type: 'remote', path: '/accounts/', initialLabel: (v) => v.account_name },
      { name: 'contact', label: 'Contact', type: 'remote', path: '/contacts/', labelOf: contactLabel, initialLabel: (v) => v.contact_name },
      { name: 'value', label: 'Value', type: 'money', required: true },
      { name: 'expected_close', label: 'Expected close', type: 'date' },
      { name: 'stage', label: 'Stage', type: 'select', options: DEAL_STAGES, default: 'NEW', numeric: false, placeholder: false },
      { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'ENGINEERING', numeric: false, placeholder: false },
      { name: 'source', label: 'Source', type: 'select', options: LEAD_SOURCES, numeric: false },
      { name: 'campaign', label: 'Campaign', type: 'remote', path: '/campaigns/', initialLabel: (v) => v.campaign_name },
      { name: 'owner', label: 'Owner', type: 'select', options: users },
      { name: 'lost_reason', label: 'Lost reason', show: (v) => v.stage === 'LOST', required: true },
      { name: 'notes', label: 'Notes', type: 'textarea', span: 2 },
    ],
    service: [
      { name: 'name', label: 'Name', required: true, span: 2 },
      { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'ENGINEERING', numeric: false, placeholder: false },
      { name: 'unit_price', label: 'Unit price', type: 'money', required: true },
      { name: 'unit', label: 'Unit', default: 'unit' },
      { name: 'is_active', label: 'Active', type: 'checkbox', default: true },
      { name: 'description', label: 'Description', type: 'textarea', span: 2 },
    ],
    campaign: [
      { name: 'name', label: 'Name', required: true },
      { name: 'channel', label: 'Channel', type: 'select', options: LEAD_SOURCES, default: 'INSTAGRAM', numeric: false, placeholder: false },
      { name: 'start_date', label: 'Start', type: 'date' },
      { name: 'end_date', label: 'End', type: 'date' },
      { name: 'is_active', label: 'Active', type: 'checkbox', default: true },
      { name: 'description', label: 'Description', type: 'textarea', span: 2 },
    ],
    project: [
      { name: 'name', label: 'Name', required: true, span: 2 },
      { name: 'account', label: 'Account', type: 'remote', path: '/accounts/', initialLabel: (v) => v.account_name },
      { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'ENGINEERING', numeric: false, placeholder: false },
      { name: 'owner', label: 'Accountable owner', type: 'select', options: users },
      { name: 'status', label: 'Status', type: 'select', options: PROJECT_STATUSES, default: 'PLANNED', numeric: false, placeholder: false },
      { name: 'start_date', label: 'Start', type: 'date' },
      { name: 'due_date', label: 'Due date', type: 'date' },
      { name: 'budget', label: 'Budget', type: 'money', show: () => can('sales') },
      { name: 'members', label: 'Team members', type: 'multiselect', options: users, hint: 'Ctrl/Cmd-click to pick several' },
      { name: 'description', label: 'Description', type: 'textarea', span: 2 },
      { name: 'postmortem', label: 'Internal post-mortem', type: 'textarea', span: 2, hint: 'What happened, root cause, what changes', show: () => can('sales') },
    ],
    task: [
      { name: 'title', label: 'Title', required: true, span: 2 },
      { name: 'project', label: 'Project', type: 'remote', path: '/projects/', initialLabel: (v) => v.project_name },
      { name: 'assignee', label: 'Assignee', type: 'select', options: users },
      { name: 'priority', label: 'Priority', type: 'select', options: PRIORITIES, default: 'NORMAL', numeric: false, placeholder: false },
      { name: 'status', label: 'Status', type: 'select', options: TASK_STATUSES, default: 'TODO', numeric: false, placeholder: false },
      { name: 'due_at', label: 'Deadline', type: 'datetime' },
      { name: 'reviewer', label: 'Reviewer', type: 'select', options: users },
      { name: 'progress', label: 'Progress', type: 'percent', max: 100, step: '5' },
      { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'GENERAL', numeric: false, placeholder: false },
      { name: 'blocker', label: 'Blocker', type: 'textarea', rows: 2, span: 2, show: (v) => v.status === 'BLOCKED', required: true },
      { name: 'description', label: 'Description / requirements', type: 'textarea', span: 2 },
      { name: 'links', label: 'Files & links', type: 'textarea', rows: 2, span: 2, hint: 'One per line' },
    ],
    moneyAccount: [
      { name: 'name', label: 'Name', required: true },
      { name: 'kind', label: 'Type', type: 'select', options: MONEY_ACCOUNT_KINDS, default: 'CASH', numeric: false, placeholder: false },
      { name: 'opening_balance', label: 'Opening balance', type: 'money', min: undefined, show: () => can('approve_payouts') },
      { name: 'is_active', label: 'Active', type: 'checkbox', default: true },
      { name: 'notes', label: 'Notes', span: 2 },
    ],
    recurring: (categories, accounts) => [
      { name: 'name', label: 'Name', required: true, span: 2 },
      { name: 'amount', label: 'Amount', type: 'money', required: true },
      { name: 'frequency', label: 'Frequency', type: 'select', options: FREQUENCIES, default: 'MONTHLY', numeric: false, placeholder: false },
      { name: 'category', label: 'Category', type: 'select', options: categories, required: true },
      { name: 'money_account', label: 'Paid from', type: 'select', options: accounts, required: true },
      { name: 'next_date', label: 'Next date', type: 'date', required: true },
      { name: 'branch', label: 'Branch', type: 'select', options: BRANCHES, default: 'GENERAL', numeric: false, placeholder: false },
      { name: 'is_active', label: 'Active', type: 'checkbox', default: true },
    ],
    commission: [
      { name: 'project', label: 'Project', type: 'remote', path: '/projects/', required: true, initialLabel: (v) => v.project_name },
      { name: 'contributor', label: 'Contributor', type: 'select', options: users, required: true },
      { name: 'role_description', label: 'Contribution', placeholder: 'e.g. Frontend developer', span: 2 },
      { name: 'basis', label: 'Basis', type: 'select', options: COMMISSION_BASES, default: 'PERCENT_REVENUE', numeric: false, placeholder: false },
      { name: 'rate', label: 'Rate', type: 'percent', max: 100, show: (v) => v.basis !== 'FIXED' },
      { name: 'fixed_amount', label: 'Fixed amount', type: 'money', show: (v) => v.basis === 'FIXED' },
      { name: 'notes', label: 'Notes', span: 2 },
    ],
    users,
    services,
  };
}

export { nameOption };
