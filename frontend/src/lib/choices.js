// Enum values mirror the backend TextChoices. Labels are English source strings passed through t().
const opts = (pairs) => pairs.map(([value, label]) => ({ value, label }));

export const ROLES = opts([['CEO', 'CEO'], ['COO', 'COO'], ['HR', 'HR'], ['CTO', 'CTO'], ['CMO', 'CMO'],
  ['HEAD_AI', 'Head of AI Products'], ['SALES', 'Sales'], ['CONTRIBUTOR', 'Contributor']]);
export const BRANCHES = opts([['ENGINEERING', 'Engineering & Software'], ['MEDIA', 'Media & Marketing'],
  ['AI', 'AI Agents & SaaS'], ['GENERAL', 'General']]);
export const INDUSTRIES = ['FINANCE', 'HEALTHCARE', 'INSURANCE', 'LEGAL', 'MANUFACTURING', 'PUBLISHING', 'REAL ESTATE',
  'SOFTWARE', 'TECHNOLOGY', 'RETAIL', 'FOOD & RESTAURANTS', 'EDUCATION', 'HOSPITALITY & TRAVEL', 'LOGISTICS',
  'GOVERNMENT & NGO', 'OTHER'].map((v) => ({ value: v, label: v.charAt(0) + v.slice(1).toLowerCase() }));
export const ACTIVITY_TYPES = opts([['CALL', 'Call'], ['EMAIL', 'Email'], ['MEETING', 'Meeting'], ['NOTE', 'Note'],
  ['WHATSAPP', 'WhatsApp'], ['FOLLOW_UP', 'Follow-up']]);
export const LEAD_SOURCES = opts([['INSTAGRAM', 'Instagram'], ['TIKTOK', 'TikTok'], ['WHATSAPP', 'WhatsApp'],
  ['FACEBOOK', 'Facebook'], ['LANDING_PAGE', 'Landing page form'], ['REFERRAL', 'Referral'], ['LINKEDIN', 'LinkedIn'],
  ['EVENT', 'Event'], ['OTHER', 'Other']]);
export const LEAD_STATUSES = opts([['NEW', 'New'], ['CONTACTED', 'Contacted'], ['QUALIFIED', 'Qualified'],
  ['CONVERTED', 'Converted'], ['DISQUALIFIED', 'Disqualified']]);
export const DEAL_STAGES = opts([['NEW', 'New inquiry'], ['CONTACTED', 'Contacted'], ['BRIEF', 'Brief received'],
  ['QUOTE_SENT', 'Quote sent'], ['NEGOTIATION', 'Negotiation'], ['WON', 'Won'], ['LOST', 'Lost']]);
export const QUOTE_STATUSES = opts([['DRAFT', 'Draft'], ['SENT', 'Sent'], ['ACCEPTED', 'Accepted'],
  ['REJECTED', 'Rejected'], ['EXPIRED', 'Expired']]);
export const INVOICE_STATUSES = opts([['DRAFT', 'Draft'], ['ISSUED', 'Issued'], ['PARTIAL', 'Partially paid'],
  ['PAID', 'Paid'], ['CREDITED', 'Credited'], ['VOID', 'Void']]);
export const PAYMENT_METHODS = opts([['CASH', 'Cash'], ['BANK_TRANSFER', 'Bank transfer'], ['CCP', 'CCP / BaridiMob'],
  ['CHEQUE', 'Cheque'], ['CARD', 'Card'], ['OTHER', 'Other']]);
export const PROJECT_STATUSES = opts([['PLANNED', 'Planned'], ['ACTIVE', 'Active'], ['ON_HOLD', 'On hold'],
  ['DELIVERED', 'Delivered'], ['CANCELLED', 'Cancelled']]);
export const TASK_STATUSES = opts([['BACKLOG', 'Backlog'], ['TODO', 'To Do'], ['IN_PROGRESS', 'In Progress'],
  ['REVIEW', 'Review'], ['BLOCKED', 'Blocked'], ['DONE', 'Done']]);
export const PRIORITIES = opts([['URGENT', 'Urgent'], ['HIGH', 'High'], ['NORMAL', 'Normal']]);
export const MONEY_ACCOUNT_KINDS = opts([['BANK', 'Bank account'], ['CCP', 'CCP / BaridiMob'], ['CASH', 'Cash'],
  ['WALLET', 'Partner wallet'], ['OTHER', 'Other']]);
export const TX_KINDS = opts([['INCOME', 'Income'], ['EXPENSE', 'Expense'], ['CAPITAL_IN', 'Capital contribution'],
  ['CAPITAL_OUT', 'Capital withdrawal'], ['TRANSFER_IN', 'Transfer in'], ['TRANSFER_OUT', 'Transfer out']]);
export const CATEGORY_KINDS = opts([['INCOME', 'Income'], ['EXPENSE', 'Expense']]);
export const FREQUENCIES = opts([['WEEKLY', 'Weekly'], ['MONTHLY', 'Monthly'], ['YEARLY', 'Yearly']]);
export const COMMISSION_BASES = opts([['PERCENT_REVENUE', '% of project revenue'],
  ['PERCENT_MARGIN', '% of project margin'], ['FIXED', 'Fixed amount']]);
export const COMMISSION_STATUSES = opts([['PENDING', 'Pending'], ['APPROVED', 'Approved'], ['PAID', 'Paid'],
  ['CANCELLED', 'Cancelled']]);
export const LANGUAGES = opts([['en', 'English'], ['fr', 'Français'], ['ar', 'العربية']]);

export function labelOf(list, value) {
  return list.find((o) => o.value === value)?.label ?? value ?? '—';
}

export const STATUS_TONE = {
  NEW: 'violet', CONTACTED: 'blue', QUALIFIED: 'blue', CONVERTED: 'green', DISQUALIFIED: 'gray',
  BRIEF: 'blue', QUOTE_SENT: 'amber', NEGOTIATION: 'amber', WON: 'green', LOST: 'red',
  DRAFT: 'gray', SENT: 'blue', ACCEPTED: 'green', REJECTED: 'red', EXPIRED: 'gray',
  ISSUED: 'blue', PARTIAL: 'amber', PAID: 'green', CREDITED: 'violet', VOID: 'gray',
  PLANNED: 'gray', ACTIVE: 'violet', ON_HOLD: 'amber', DELIVERED: 'green', CANCELLED: 'gray',
  BACKLOG: 'gray', TODO: 'blue', IN_PROGRESS: 'violet', REVIEW: 'amber', BLOCKED: 'red', DONE: 'green',
  URGENT: 'red', HIGH: 'amber', NORMAL: 'green',
  PENDING: 'amber', APPROVED: 'blue',
  INCOME: 'green', EXPENSE: 'red', CAPITAL_IN: 'violet', CAPITAL_OUT: 'amber', TRANSFER_IN: 'blue', TRANSFER_OUT: 'blue',
};
