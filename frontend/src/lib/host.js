// mail.bizloop.consulting (and mail.localhost in development) serves the standalone webmail instead of the CRM.
export const IS_MAIL_HOST = typeof window !== 'undefined' && window.location.hostname.startsWith('mail.');

export const PRODUCT = IS_MAIL_HOST ? 'Mail' : 'CRM';
