import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import Layout from './components/layout/Layout';
import MailLayout from './components/layout/MailLayout';
import { Empty, Loading } from './components/ui';
import { useAuth } from './lib/auth';
import { IS_MAIL_HOST } from './lib/host';
import FirstPassword from './pages/FirstPassword';
import Login from './pages/Login';

// Route-level code splitting keeps the first load small (constitution VIII).
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Accounts = lazy(() => import('./pages/crm/Accounts'));
const AccountDetail = lazy(() => import('./pages/crm/AccountDetail'));
const Contacts = lazy(() => import('./pages/crm/Contacts'));
const ContactDetail = lazy(() => import('./pages/crm/ContactDetail'));
const Activities = lazy(() => import('./pages/crm/Activities'));
const ActivityDetail = lazy(() => import('./pages/crm/ActivityDetail'));
const Leads = lazy(() => import('./pages/sales/Leads'));
const LeadDetail = lazy(() => import('./pages/sales/LeadDetail'));
const Deals = lazy(() => import('./pages/sales/Deals'));
const DealDetail = lazy(() => import('./pages/sales/DealDetail'));
const Campaigns = lazy(() => import('./pages/sales/Campaigns'));
const Services = lazy(() => import('./pages/sales/Services'));
const Documents = lazy(() => import('./pages/sales/Documents'));
const DocumentDetail = lazy(() => import('./pages/sales/DocumentDetail'));
const Mail = lazy(() => import('./pages/email/Mail'));
const Writer = lazy(() => import('./pages/email/Writer'));
const MailSettings = lazy(() => import('./pages/email/MailSettings'));
const Projects = lazy(() => import('./pages/delivery/Projects'));
const ProjectDetail = lazy(() => import('./pages/delivery/ProjectDetail'));
const Tasks = lazy(() => import('./pages/delivery/Tasks'));
const TaskDetail = lazy(() => import('./pages/delivery/TaskDetail'));
const FinanceOverview = lazy(() => import('./pages/finance/Overview'));
const Transactions = lazy(() => import('./pages/finance/Transactions'));
const MoneyAccounts = lazy(() => import('./pages/finance/MoneyAccounts'));
const Commissions = lazy(() => import('./pages/finance/Commissions'));
const Recurring = lazy(() => import('./pages/finance/Recurring'));
const Reports = lazy(() => import('./pages/finance/Reports'));
const Team = lazy(() => import('./pages/admin/Team'));
const AuditLog = lazy(() => import('./pages/admin/AuditLog'));
const Settings = lazy(() => import('./pages/admin/Settings'));
const Profile = lazy(() => import('./pages/admin/Profile'));

function RequireAuth({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="flex min-h-screen items-center justify-center"><Loading /></div>;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  // Someone else chose this password (new account or reset): nothing else answers until it is replaced.
  if (user.profile?.must_change_password) return <FirstPassword />;
  return children;
}

function Gate({ perm, children }) {
  const { can } = useAuth();
  return can(perm) ? children : <Empty title="You don't have access to this page." />;
}

function MailApp() {
  return (
    <BrowserRouter>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<RequireAuth><MailLayout /></RequireAuth>}>
            <Route index element={<Navigate to="/inbox" replace />} />
            <Route path="inbox" element={<Mail />} />
            <Route path="inbox/:id" element={<Mail />} />
            <Route path="write" element={<Writer />} />
            <Route path="write/:id" element={<Writer />} />
            <Route path="settings" element={<MailSettings />} />
            <Route path="*" element={<Navigate to="/inbox" replace />} />
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}

if (IS_MAIL_HOST) document.title = 'Bizloop Mail';

export default function App() {
  if (IS_MAIL_HOST) return <MailApp />;
  return (
    <BrowserRouter>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<RequireAuth><Layout /></RequireAuth>}>
            <Route index element={<Dashboard />} />
            <Route path="accounts" element={<Accounts />} />
            <Route path="accounts/:id" element={<AccountDetail />} />
            <Route path="contacts" element={<Contacts />} />
            <Route path="contacts/:id" element={<ContactDetail />} />
            <Route path="activities" element={<Activities />} />
            <Route path="activities/:id" element={<ActivityDetail />} />
            <Route path="leads" element={<Gate perm="sales"><Leads /></Gate>} />
            <Route path="leads/:id" element={<Gate perm="sales"><LeadDetail /></Gate>} />
            <Route path="deals" element={<Gate perm="sales"><Deals /></Gate>} />
            <Route path="deals/:id" element={<Gate perm="sales"><DealDetail /></Gate>} />
            <Route path="campaigns" element={<Gate perm="sales"><Campaigns /></Gate>} />
            <Route path="services" element={<Services />} />
            <Route path="inbox" element={<Mail />} />
            <Route path="inbox/:id" element={<Mail />} />
            <Route path="write" element={<Writer />} />
            <Route path="write/:id" element={<Writer />} />
            <Route path="quotes" element={<Gate perm="billing"><Documents kind="quotes" /></Gate>} />
            <Route path="quotes/:id" element={<Gate perm="billing"><DocumentDetail kind="quotes" /></Gate>} />
            <Route path="invoices" element={<Gate perm="billing"><Documents kind="invoices" /></Gate>} />
            <Route path="invoices/:id" element={<Gate perm="billing"><DocumentDetail kind="invoices" /></Gate>} />
            <Route path="projects" element={<Projects />} />
            <Route path="projects/:id" element={<ProjectDetail />} />
            <Route path="tasks" element={<Tasks />} />
            <Route path="tasks/:id" element={<TaskDetail />} />
            <Route path="finance" element={<Gate perm="finance"><FinanceOverview /></Gate>} />
            <Route path="finance/transactions" element={<Gate perm="finance"><Transactions /></Gate>} />
            <Route path="finance/accounts" element={<Gate perm="finance"><MoneyAccounts /></Gate>} />
            <Route path="finance/commissions" element={<Gate perm="finance"><Commissions /></Gate>} />
            <Route path="finance/recurring" element={<Gate perm="finance"><Recurring /></Gate>} />
            <Route path="finance/reports" element={<Gate perm="finance"><Reports /></Gate>} />
            <Route path="team" element={<Team />} />
            <Route path="audit-log" element={<Gate perm="audit"><AuditLog /></Gate>} />
            <Route path="settings" element={<Settings />} />
            <Route path="profile" element={<Profile />} />
            <Route path="*" element={<Empty title="Page not found" />} />
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
