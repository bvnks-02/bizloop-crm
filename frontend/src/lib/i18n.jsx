import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { setFormatLocale } from './format';
import { AR_EXTRA, FR_EXTRA } from './i18n.extra';
import { AR_AUDIT, FR_AUDIT } from './i18n.audit';

// English strings are the keys. Missing translations fall back to English.
const FR = {
  Dashboard: 'Tableau de bord', Accounts: 'Comptes', Contacts: 'Contacts', Activities: 'Activités', Leads: 'Prospects',
  Deals: 'Affaires', Pipeline: 'Pipeline', Quotes: 'Devis', Invoices: 'Factures', Payments: 'Paiements',
  Services: 'Services', Campaigns: 'Campagnes', Projects: 'Projets', Tasks: 'Tâches', Finance: 'Finance',
  Transactions: 'Transactions', 'Money accounts': 'Comptes financiers', Commissions: 'Commissions',
  Reports: 'Rapports', 'Recurring & budgets': 'Récurrents & budgets', Team: 'Équipe', 'Audit log': "Journal d'audit",
  Settings: 'Paramètres', Profile: 'Profil', Search: 'Rechercher', 'Sign out': 'Se déconnecter', 'Sign in': 'Se connecter',
  Sales: 'Ventes', Delivery: 'Livraison', Admin: 'Administration', Overview: "Vue d'ensemble",
  New: 'Nouveau', Save: 'Enregistrer', Cancel: 'Annuler', Edit: 'Modifier', Delete: 'Supprimer', Close: 'Fermer',
  Create: 'Créer', Back: 'Retour', Export: 'Exporter', Import: 'Importer', Filters: 'Filtres', All: 'Tous',
  Name: 'Nom', Email: 'E-mail', Phone: 'Téléphone', Address: 'Adresse', City: 'Ville', Website: 'Site web',
  Description: 'Description', Notes: 'Notes', Status: 'Statut', Type: 'Type', Date: 'Date', Owner: 'Responsable',
  Industry: 'Secteur', Branch: 'Branche', Value: 'Valeur', Amount: 'Montant', Total: 'Total', Category: 'Catégorie',
  Priority: 'Priorité', Progress: 'Avancement', 'Due date': "Date d'échéance", Assignee: 'Assigné à',
  Reviewer: 'Relecteur', Blocker: 'Blocage', Source: 'Source', Company: 'Entreprise', Stage: 'Étape',
  Active: 'Actif', Inactive: 'Inactif', Yes: 'Oui', No: 'Non', 'Loading…': 'Chargement…', 'No results': 'Aucun résultat',
  'Nothing here yet': 'Rien pour le moment', Previous: 'Précédent', Next: 'Suivant', Account: 'Compte', Contact: 'Contact',
  Password: 'Mot de passe', 'Username or email': "Nom d'utilisateur ou e-mail", 'Welcome back': 'Bon retour',
  'Forgot password?': 'Mot de passe oublié ?', Language: 'Langue', 'Dark mode': 'Mode sombre',
  Notifications: 'Notifications', 'Mark all read': 'Tout marquer comme lu', Capital: 'Capital', Expenses: 'Dépenses',
  Income: 'Revenus', Expense: 'Dépense', Balance: 'Solde', Runway: 'Autonomie', 'Speak': 'Parler',
  'Voice input': 'Saisie vocale', 'Review and save': 'Vérifier et enregistrer', 'My tasks': 'Mes tâches',
  'New account': 'Nouveau compte', 'New contact': 'Nouveau contact', 'New activity': 'Nouvelle activité',
  'New lead': 'Nouveau prospect', 'New deal': 'Nouvelle affaire', 'New task': 'Nouvelle tâche', 'New project': 'Nouveau projet',
  Won: 'Gagnée', Lost: 'Perdue', Draft: 'Brouillon', Paid: 'Payée', Overdue: 'En retard', Blocked: 'Bloquée',
  'To Do': 'À faire', 'In Progress': 'En cours', Review: 'Revue', Done: 'Terminée', Backlog: 'Backlog',
  Urgent: 'Urgente', High: 'Haute', Normal: 'Normale', Call: 'Appel', Meeting: 'Réunion', Note: 'Note',
  'Follow-up': 'Relance', Convert: 'Convertir', Board: 'Tableau', List: 'Liste',
  'New inquiry': 'Nouvelle demande', Contacted: 'Contacté', 'Brief received': 'Brief reçu', 'Quote sent': 'Devis envoyé',
  Negotiation: 'Négociation', Qualified: 'Qualifié', Converted: 'Converti', Disqualified: 'Disqualifié', Planned: 'Planifié',
  'On hold': 'En pause', Delivered: 'Livré', Cancelled: 'Annulé', Issued: 'Émise', 'Partially paid': 'Partiellement payée',
  Void: 'Annulée', Sent: 'Envoyé', Accepted: 'Accepté', Rejected: 'Refusé', Pending: 'En attente', Approved: 'Approuvée',
  'due today': "à rendre aujourd'hui", overdue: 'en retard', planned: 'planifiés', late: 'en retard', 'open deals': 'affaires ouvertes',
  deals: 'affaires', 'win rate': 'taux de réussite', 'this month': 'ce mois-ci',
  'Sign in to your Bizloop workspace.': 'Connectez-vous à votre espace Bizloop.', 'Good morning': 'Bonjour', 'Good afternoon': 'Bon après-midi',
  'Good evening': 'Bonsoir', "Here's what needs your attention today.": "Voici ce qui demande votre attention aujourd'hui.",
  'My open tasks': 'Mes tâches ouvertes', 'Active projects': 'Projets actifs', 'Pipeline value': 'Valeur du pipeline',
  'Won this month': 'Gagné ce mois-ci', 'Income this month': 'Revenus du mois', 'Expenses this month': 'Dépenses du mois',
  'Follow-ups this week': 'Relances de la semaine', 'View all': 'Tout voir', 'Add activity': 'Ajouter une activité',
  'Activity timeline': 'Historique des activités', 'Mine': 'Les miennes', 'New quote': 'Nouveau devis',
  'New invoice': 'Nouvelle facture', 'New expense': 'Nouvelle dépense', 'New campaign': 'Nouvelle campagne', 'New service': 'Nouveau service',
  'Record payment': 'Enregistrer un paiement', 'Convert to invoice': 'Convertir en facture', 'Convert to deal': 'Convertir en affaire',
  'Issue invoice': 'Émettre la facture', 'Mark as sent': 'Marquer comme envoyé', 'Balance due': 'Reste à payer', 'Subtotal': 'Sous-total',
  Discount: 'Remise', Tax: 'Taxe', Client: 'Client', 'Issue date': "Date d'émission", 'Valid until': "Valable jusqu'au",
  'Company capital': 'Capital de la société', Receivable: 'Créances', 'Monthly burn': 'Dépense mensuelle nette', months: 'mois',
  'Profit & loss': 'Compte de résultat', 'Cash flow': 'Trésorerie', Spending: 'Dépenses', Branches: 'Branches',
  'Acquisition cost': "Coût d'acquisition", Transfer: 'Virement', 'New entry': 'Nouvelle écriture', Deadline: 'Échéance',
  'Confirm & save': 'Confirmer et enregistrer', Discard: 'Annuler', 'Tap and speak in English': 'Touchez et parlez en anglais',
  'Type instead': 'Saisir au clavier', 'Speak instead': 'Parler', Examples: 'Exemples', Saved: 'Enregistré', Deleted: 'Supprimé',
  'Connect Telegram': 'Connecter Telegram', 'Change password': 'Changer le mot de passe', Preferences: 'Préférences',
  'Add member': 'Ajouter un membre', Role: 'Rôle', 'Last activity': 'Dernière activité', Created: 'Créé le', Contribution: 'Contribution',
  'Accountable owner': 'Responsable', 'Delivery checklist': 'Checklist de livraison', 'Project economics': 'Rentabilité du projet',
  Margin: 'Marge', 'Update progress': "Mettre à jour l'avancement", Comments: 'Commentaires', Personal: 'Personnel',
  'Edit profile': 'Modifier le profil', 'Open deals': 'Affaires ouvertes', 'Interested in': 'Intéressé par', Campaign: 'Campagne',
};

const AR = {
  Dashboard: 'لوحة القيادة', Accounts: 'الحسابات', Contacts: 'جهات الاتصال', Activities: 'الأنشطة', Leads: 'العملاء المحتملون',
  Deals: 'الصفقات', Pipeline: 'مسار المبيعات', Quotes: 'عروض الأسعار', Invoices: 'الفواتير', Payments: 'المدفوعات',
  Services: 'الخدمات', Campaigns: 'الحملات', Projects: 'المشاريع', Tasks: 'المهام', Finance: 'المالية',
  Transactions: 'المعاملات', 'Money accounts': 'الحسابات المالية', Commissions: 'العمولات', Reports: 'التقارير',
  'Recurring & budgets': 'المتكررة والميزانيات', Team: 'الفريق', 'Audit log': 'سجل التدقيق', Settings: 'الإعدادات',
  Profile: 'الملف الشخصي', Search: 'بحث', 'Sign out': 'تسجيل الخروج', 'Sign in': 'تسجيل الدخول', Sales: 'المبيعات',
  Delivery: 'التنفيذ', Admin: 'الإدارة', Overview: 'نظرة عامة', New: 'جديد', Save: 'حفظ', Cancel: 'إلغاء',
  Edit: 'تعديل', Delete: 'حذف', Close: 'إغلاق', Create: 'إنشاء', Back: 'رجوع', Export: 'تصدير', Import: 'استيراد',
  Filters: 'تصفية', All: 'الكل', Name: 'الاسم', Email: 'البريد الإلكتروني', Phone: 'الهاتف', Address: 'العنوان',
  City: 'المدينة', Website: 'الموقع', Description: 'الوصف', Notes: 'ملاحظات', Status: 'الحالة', Type: 'النوع',
  Date: 'التاريخ', Owner: 'المسؤول', Industry: 'القطاع', Branch: 'الفرع', Value: 'القيمة', Amount: 'المبلغ',
  Total: 'المجموع', Category: 'الفئة', Priority: 'الأولوية', Progress: 'التقدم', 'Due date': 'تاريخ الاستحقاق',
  Assignee: 'المكلّف', Reviewer: 'المراجع', Blocker: 'العائق', Source: 'المصدر', Company: 'الشركة', Stage: 'المرحلة',
  Active: 'نشط', Inactive: 'غير نشط', Yes: 'نعم', No: 'لا', 'Loading…': 'جارٍ التحميل…', 'No results': 'لا نتائج',
  'Nothing here yet': 'لا شيء بعد', Previous: 'السابق', Next: 'التالي', Account: 'الحساب', Contact: 'جهة الاتصال',
  Password: 'كلمة المرور', 'Username or email': 'اسم المستخدم أو البريد', 'Welcome back': 'مرحبًا بعودتك',
  'Forgot password?': 'نسيت كلمة المرور؟', Language: 'اللغة', 'Dark mode': 'الوضع الداكن', Notifications: 'الإشعارات',
  'Mark all read': 'تعليم الكل كمقروء', Capital: 'رأس المال', Expenses: 'المصاريف', Income: 'المداخيل',
  Expense: 'مصروف', Balance: 'الرصيد', Runway: 'مدة الصمود', Speak: 'تحدث', 'Voice input': 'الإدخال الصوتي',
  'Review and save': 'راجع واحفظ', 'My tasks': 'مهامي', 'New account': 'حساب جديد', 'New contact': 'جهة اتصال جديدة',
  'New activity': 'نشاط جديد', 'New lead': 'عميل محتمل جديد', 'New deal': 'صفقة جديدة', 'New task': 'مهمة جديدة',
  'New project': 'مشروع جديد', Won: 'رابحة', Lost: 'خاسرة', Draft: 'مسودة', Paid: 'مدفوعة', Overdue: 'متأخرة',
  Blocked: 'معلقة', 'To Do': 'للقيام', 'In Progress': 'قيد التنفيذ', Review: 'مراجعة', Done: 'منجزة', Backlog: 'قائمة الانتظار',
  Urgent: 'عاجلة', High: 'مرتفعة', Normal: 'عادية', Call: 'مكالمة', Meeting: 'اجتماع', Note: 'ملاحظة',
  'Follow-up': 'متابعة', Convert: 'تحويل', Board: 'لوحة', List: 'قائمة',
  'New inquiry': 'طلب جديد', Contacted: 'تم التواصل', 'Brief received': 'تم استلام الملخص', 'Quote sent': 'تم إرسال العرض',
  Negotiation: 'تفاوض', Qualified: 'مؤهل', Converted: 'تم التحويل', Disqualified: 'مستبعد', Planned: 'مخطط',
  'On hold': 'متوقف', Delivered: 'تم التسليم', Cancelled: 'ملغى', Issued: 'صادرة', 'Partially paid': 'مدفوعة جزئيًا',
  Void: 'ملغاة', Sent: 'مرسل', Accepted: 'مقبول', Rejected: 'مرفوض', Pending: 'قيد الانتظار', Approved: 'معتمدة',
  'due today': 'مستحقة اليوم', overdue: 'متأخرة', planned: 'مخطط', late: 'متأخر', 'open deals': 'صفقة مفتوحة',
  deals: 'صفقات', 'win rate': 'نسبة الفوز', 'this month': 'هذا الشهر',
  'Sign in to your Bizloop workspace.': 'سجّل الدخول إلى مساحة Bizloop.', 'Good morning': 'صباح الخير', 'Good afternoon': 'مساء الخير',
  'Good evening': 'مساء الخير', "Here's what needs your attention today.": 'إليك ما يحتاج انتباهك اليوم.',
  'My open tasks': 'مهامي المفتوحة', 'Active projects': 'المشاريع النشطة', 'Pipeline value': 'قيمة المسار',
  'Won this month': 'المكسوب هذا الشهر', 'Income this month': 'مداخيل الشهر', 'Expenses this month': 'مصاريف الشهر',
  'Follow-ups this week': 'متابعات هذا الأسبوع', 'View all': 'عرض الكل', 'Add activity': 'إضافة نشاط',
  'Activity timeline': 'سجل الأنشطة', Mine: 'مهامي', 'New quote': 'عرض سعر جديد', 'New invoice': 'فاتورة جديدة',
  'New expense': 'مصروف جديد', 'New campaign': 'حملة جديدة', 'New service': 'خدمة جديدة', 'Record payment': 'تسجيل دفعة',
  'Convert to invoice': 'تحويل إلى فاتورة', 'Convert to deal': 'تحويل إلى صفقة', 'Issue invoice': 'إصدار الفاتورة',
  'Mark as sent': 'تعليم كمرسل', 'Balance due': 'المبلغ المتبقي', Subtotal: 'المجموع الفرعي', Discount: 'الخصم', Tax: 'الضريبة',
  Client: 'العميل', 'Issue date': 'تاريخ الإصدار', 'Valid until': 'صالح حتى', 'Company capital': 'رأس مال الشركة',
  Receivable: 'المستحقات', 'Monthly burn': 'الصرف الشهري', months: 'أشهر', 'Profit & loss': 'الأرباح والخسائر',
  'Cash flow': 'التدفق النقدي', Spending: 'الإنفاق', Branches: 'الفروع', 'Acquisition cost': 'تكلفة الاستقطاب', Transfer: 'تحويل',
  'New entry': 'قيد جديد', Deadline: 'الموعد النهائي', 'Confirm & save': 'تأكيد وحفظ', Discard: 'تجاهل',
  'Tap and speak in English': 'اضغط وتحدث بالإنجليزية', 'Type instead': 'اكتب بدلاً من ذلك', 'Speak instead': 'تحدث بدلاً من ذلك',
  Examples: 'أمثلة', Saved: 'تم الحفظ', Deleted: 'تم الحذف', 'Connect Telegram': 'ربط تيليغرام', 'Change password': 'تغيير كلمة المرور',
  Preferences: 'التفضيلات', 'Add member': 'إضافة عضو', Role: 'الدور', 'Last activity': 'آخر نشاط', Created: 'تاريخ الإنشاء',
  'Accountable owner': 'المسؤول', 'Delivery checklist': 'قائمة التسليم', 'Project economics': 'ربحية المشروع', Margin: 'الهامش',
  'Update progress': 'تحديث التقدم', Comments: 'التعليقات', Personal: 'شخصي', 'Edit profile': 'تعديل الملف',
  'Open deals': 'الصفقات المفتوحة', 'Interested in': 'مهتم بـ', Campaign: 'الحملة',
};

const DICTS = { en: {}, fr: { ...FR_EXTRA, ...FR, ...FR_AUDIT }, ar: { ...AR_EXTRA, ...AR, ...AR_AUDIT } };
const KEY = 'bizloop.lang';
const I18nContext = createContext(null);

function initialLang() {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved && DICTS[saved]) return saved;
  } catch { /* ignore */ }
  const nav = (navigator.language || 'en').slice(0, 2);
  return DICTS[nav] ? nav : 'en';
}

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(initialLang);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    setFormatLocale(lang);
  }, [lang]);

  const setLang = useCallback((l) => {
    if (!DICTS[l]) return;
    try { localStorage.setItem(KEY, l); } catch { /* ignore */ }
    setLangState(l);
  }, []);

  const t = useCallback((s) => (s && DICTS[lang][s]) || s, [lang]);
  const value = useMemo(() => ({ lang, setLang, t, dir: lang === 'ar' ? 'rtl' : 'ltr' }), [lang, setLang, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  return useContext(I18nContext);
}
