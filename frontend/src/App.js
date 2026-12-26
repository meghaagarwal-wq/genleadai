/**
 * App.js — iter108 NUCLEAR CONSOLIDATION
 *
 * The ONLY surfaces that exist after this commit:
 *   - /app/*            — client dashboard (every workspace, single AppLayout)
 *   - /admin/*          — super-admin panel (master_admin only)
 *   - /login /signup /onboarding /invite
 *   - /aria/* /privacy /terms /dpa     — public marketing / legal
 *   - /pt/* and any legacy /dashboard, /leads, etc.  → redirect to /app/...
 *
 * Layout files:
 *   - components/AppLayout.js      — THE ONE client layout
 *   - admin/AdminLayout.js         — admin panel
 *   - public/PublicLayout.js       — public marketing
 *   (DELETED: components/Layout.js, pietential/PtLayout.js)
 */
import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { PlanProvider } from './context/PlanContext';
import { WorkspaceProvider } from './context/WorkspaceContext';
import { ThemeProvider } from './context/ThemeContext';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'sonner';

// Public & auth
import Login from './pages/Login';
import Signup from './pages/Signup';
import AriaGateway from './pages/landing/AriaGateway';
import InviteAccept from './pages/InviteAccept';
import { Privacy, Terms, DPA } from './pages/legal/Legal';
import AriaHome from './public/pages/AriaHome';
import DemoDashboard from './public/pages/DemoDashboard';
import LeadFeedSEO from './public/pages/LeadFeedSEO';
import SalesReportsSEO from './public/pages/SalesReportsSEO';
import UseFounders from './public/pages/use-cases/Founders';
import UseStartups from './public/pages/use-cases/Startups';
import UseAgencies from './public/pages/use-cases/Agencies';
import UseConsultants from './public/pages/use-cases/Consultants';
import UseSalesTeams from './public/pages/use-cases/SalesTeams';
import CompareAriaVsCrm from './public/pages/compare/AriaVsCrm';
import CompareAriaVsSpreadsheets from './public/pages/compare/AriaVsSpreadsheets';
import CompareAiVsCrm from './public/pages/compare/AISalesAssistantVsCrm';
import OnboardingWizard from './pages/OnboardingWizard';
import OnboardingWizardV3 from './pages/OnboardingWizardV3';
import InteractiveDemo from './pages/InteractiveDemo';
import DemoSandbox from './pages/DemoSandbox';
import Apply from './pages/Apply';
import ApplyThankYou from './pages/ApplyThankYou';

// Admin
import AdminLayout from './admin/AdminLayout';

// Client app shell + pages (the unified /app/* tree)
import AppLayout from './components/AppLayout';
import CommandCenter from './workspace/pages/CommandCenter';
import { DashboardRouter, B2CDashboard, B2BFounderDashboard, B2BSalesDashboard } from './workspace/pages/Dashboards';
import UniversalDemoDashboard from './workspace/pages/UniversalDemoDashboard';
import AriaSsotDemo from './workspace/pages/AriaSsotDemo';
import AriaDemoPulse from './pages/landing/AriaDemoPulse';
import LeadFeed from './workspace/pages/LeadFeed';
import LeadDetail from './workspace/pages/LeadDetail';
import Lead360 from './workspace/pages/Lead360';
import VoiceTraining from './workspace/pages/VoiceTraining';
import IntelligenceFeed from './workspace/pages/IntelligenceFeed';
import Reports from './workspace/pages/Reports';
import Integrations from './workspace/pages/Integrations';
import Automation from './workspace/pages/Automation';
import CallBooking from './workspace/pages/CallBooking';
import AutomationLogs from './workspace/pages/AutomationLogs';
import Campaigns from './workspace/pages/Campaigns';
import Accounts from './workspace/pages/Accounts';
import TouchpointMap from './workspace/pages/TouchpointMap';
import FounderDashboard, { FounderLanding } from './workspace/pages/founder/FounderDashboard';
import Tasks from './workspace/pages/Tasks';
import Team from './workspace/pages/Team';
import Settings from './workspace/pages/Settings';
import { Saleshandy, Lemlist } from './workspace/pages/PlatformActivity';
import AISetupAssistant from './pages/AISetupAssistant';
import TrainAriaV2 from './pages/TrainAriaV2';
import Conversations from './pages/Conversations';
import Approvals from './pages/Approvals';
import Notifications from './pages/Notifications';
import ICPManager from './pages/ICPManager';
import { BillingSuccess, BillingCancel } from './pages/BillingReturn';
import NotFound from './pages/NotFound';

import ErrorBoundary from './components/ErrorBoundary';
import api from './config/api';
import './App.css';

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } },
});

function ProtectedRoute({ children, requireOnboarded = true, requireRole = null }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  const [gateState, setGateState] = React.useState({ checked: false, completed: true, tenantId: null });

  React.useEffect(() => {
    if (!user) { setGateState({ checked: true, completed: true, tenantId: null }); return; }
    let alive = true;
    api.get('/api/onboarding/status')
      .then((r) => {
        if (!alive) return;
        const t = r.data?.tenant;
        try {
          const stored = JSON.parse(localStorage.getItem('active_tenant') || 'null');
          const merged = { ...(stored || {}), id: t?.id, name: t?.name, onboarding_completed: !!r.data?.completed };
          if (merged.id) localStorage.setItem('active_tenant', JSON.stringify(merged));
        } catch (e) { /* ignore */ }
        setGateState({ checked: true, completed: !!r.data?.completed, tenantId: t?.id || null });
      })
      .catch(() => setGateState({ checked: true, completed: true, tenantId: null }));
    return () => { alive = false; };
  }, [user]);

  if (requireRole && user && user.role !== requireRole) return <Navigate to="/app" replace />;
  if (loading || (user && !gateState.checked)) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#0A0A0A]">
        <div className="text-[#A3A3A3]">Loading…</div>
      </div>
    );
  }
  if (!user) {
    if (location.pathname === '/' || location.pathname === '') return <AriaGateway />;
    return <Navigate to="/login" replace />;
  }
  if (requireOnboarded && !gateState.completed) return <Navigate to="/onboarding" replace />;
  return children;
}

function ImpersonationBanner() {
  const [info, setInfo] = React.useState(null);
  React.useEffect(() => {
    try { const raw = localStorage.getItem('impersonating'); if (raw) setInfo(JSON.parse(raw)); } catch (e) { /* ignore */ }
  }, []);
  if (!info) return null;
  const stop = () => {
    localStorage.removeItem('impersonating');
    localStorage.removeItem('X-Tenant-Id');
    window.location.href = '/admin/workspaces';
  };
  return (
    <div className="fixed top-0 inset-x-0 z-[100] bg-amber-500 text-amber-950 px-4 py-2 flex items-center justify-between text-sm shadow-md" data-testid="impersonation-banner">
      <div><strong>Admin view:</strong> impersonating <strong>{info.workspace_name}</strong> ({info.mode})</div>
      <button data-testid="stop-impersonation-btn" onClick={stop} className="px-3 py-1 bg-amber-900 hover:bg-amber-800 text-white rounded text-xs font-semibold">
        Stop & return to admin
      </button>
    </div>
  );
}

/**
 * Preserves the trailing path when redirecting a legacy URL to its /app/*
 * equivalent. Used for /pt/* and a few legacy single-page paths.
 */
const PathRedirect = ({ from }) => {
  const loc = useLocation();
  const tail = (loc.pathname || '').replace(new RegExp('^' + from), '');
  const target = `/app${tail || ''}${loc.search || ''}`;
  return <Navigate to={target} replace />;
};

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ErrorBoundary>
        <AuthProvider>
          <PlanProvider>
            <WorkspaceProvider>
              <ThemeProvider>
              <Router>
                <ImpersonationBanner />
                <Routes>
                  {/* ── Public / auth ─────────────────────────────────── */}
                  <Route path="/login" element={<Login />} />
                  <Route path="/register" element={<Navigate to="/signup" replace />} />
                  <Route path="/signup" element={<Signup />} />
                  <Route path="/demo" element={<InteractiveDemo />} />
                  <Route path="/demo-sandbox" element={<DemoSandbox />} />
                  {/* Public universal sales demo dashboard — no auth required */}
                  <Route path="/aria-demo" element={<AriaSsotDemo />} />
                  <Route path="/aria-demo/personalised" element={<UniversalDemoDashboard />} />
                  <Route path="/aria-demo/pulse" element={<AriaDemoPulse />} />
                  <Route path="/apply" element={<Apply />} />
                  <Route path="/apply/thank-you" element={<ApplyThankYou />} />
                  <Route path="/invite/:token" element={<InviteAccept />} />
                  <Route path="/privacy" element={<Privacy />} />
                  <Route path="/terms" element={<Terms />} />
                  <Route path="/dpa" element={<DPA />} />

                  {/* Public ARIA marketing / SEO */}
                  <Route path="/aria" element={<AriaHome />} />
                  <Route path="/aria/demo-dashboard" element={<DemoDashboard />} />
                  <Route path="/aria/lead-feed" element={<LeadFeedSEO />} />
                  <Route path="/aria/sales-reports" element={<SalesReportsSEO />} />
                  <Route path="/aria/use-cases/founders" element={<UseFounders />} />
                  <Route path="/aria/use-cases/startups" element={<UseStartups />} />
                  <Route path="/aria/use-cases/agencies" element={<UseAgencies />} />
                  <Route path="/aria/use-cases/consultants" element={<UseConsultants />} />
                  <Route path="/aria/use-cases/sales-teams" element={<UseSalesTeams />} />
                  <Route path="/aria/compare/aria-vs-crm" element={<CompareAriaVsCrm />} />
                  <Route path="/aria/compare/aria-vs-spreadsheets" element={<CompareAriaVsSpreadsheets />} />
                  <Route path="/aria/compare/ai-sales-assistant-vs-crm" element={<CompareAiVsCrm />} />

                  {/* ── Admin panel ───────────────────────────────────── */}
                  <Route
                    path="/admin/*"
                    element={
                      <ProtectedRoute requireRole="master_admin">
                        <AdminLayout />
                      </ProtectedRoute>
                    }
                  />

                  {/* ── Onboarding ────────────────────────────────────── */}
                  <Route
                    path="/onboarding"
                    element={<ProtectedRoute requireOnboarded={false}><OnboardingWizard /></ProtectedRoute>}
                  />
                  <Route
                    path="/onboarding-v3"
                    element={<ProtectedRoute requireOnboarded={false}><OnboardingWizardV3 /></ProtectedRoute>}
                  />

                  {/* ── Legacy redirects (kept working, no UI) ────────── */}
                  <Route path="/pt" element={<Navigate to="/app" replace />} />
                  <Route path="/pt/*" element={<PathRedirect from="/pt" />} />
                  <Route path="/dashboard" element={<Navigate to="/app" replace />} />
                  <Route path="/dashboard-demo" element={<Navigate to="/app" replace />} />
                  <Route path="/leads" element={<Navigate to="/app/leads" replace />} />
                  <Route path="/leads/:id" element={<PathRedirect from="" />} />
                  <Route path="/pipeline" element={<Navigate to="/app/leads" replace />} />
                  <Route path="/conversations" element={<Navigate to="/app/conversations" replace />} />
                  <Route path="/icps" element={<Navigate to="/app/icps" replace />} />
                  <Route path="/integrations" element={<Navigate to="/app/integrations" replace />} />
                  <Route path="/reports" element={<Navigate to="/app/reports" replace />} />
                  <Route path="/settings" element={<Navigate to="/app/settings" replace />} />
                  <Route path="/aria-agent/*" element={<Navigate to="/app/instinct" replace />} />
                  <Route path="/contacts" element={<Navigate to="/app/automation" replace />} />
                  <Route path="/follow-ups" element={<Navigate to="/app" replace />} />
                  <Route path="/sleeping-leads" element={<Navigate to="/app/leads" replace />} />
                  <Route path="/your-5-today" element={<Navigate to="/app" replace />} />
                  <Route path="/audit-log" element={<Navigate to="/app/settings" replace />} />
                  <Route path="/troubleshooting" element={<Navigate to="/app/settings" replace />} />
                  <Route path="/limits" element={<Navigate to="/app/settings" replace />} />
                  <Route path="/billing" element={<Navigate to="/app/settings" replace />} />
                  <Route path="/billing/invoices" element={<Navigate to="/app/settings" replace />} />
                  <Route path="/billing/success" element={<BillingSuccess />} />
                  <Route path="/billing/cancel" element={<BillingCancel />} />
                  <Route path="/master-admin" element={<Navigate to="/admin" replace />} />
                  <Route path="/admin/feedback" element={<Navigate to="/admin" replace />} />
                  <Route path="/admin/failed-messages" element={<Navigate to="/admin/system" replace />} />
                  <Route path="/touchpoint-journey" element={<Navigate to="/app/touchpoints" replace />} />
                  <Route path="/outreach" element={<Navigate to="/app/campaigns" replace />} />
                  <Route path="/outreach/:campaignId" element={<Navigate to="/app/campaigns" replace />} />
                  <Route path="/sales-engagement" element={<Navigate to="/app/campaigns" replace />} />

                  {/* ── THE ONLY CLIENT DASHBOARD: /app/* ─────────────── */}
                  <Route
                    path="/app/*"
                    element={
                      <ProtectedRoute>
                        <AppLayout>
                          <Routes>
                            <Route path="/" element={<FounderLanding fallback={<DashboardRouter />} />} />
                            <Route path="/founder" element={<Navigate to="/app/founder/today" replace />} />
                            <Route path="/founder/:tab" element={<FounderDashboard />} />
                            <Route path="/demo" element={<UniversalDemoDashboard />} />
                            <Route path="/command-center-legacy" element={<CommandCenter />} />
                            <Route path="/dashboard/automation" element={<B2CDashboard />} />
                            <Route path="/dashboard/founder" element={<B2BFounderDashboard />} />
                            <Route path="/dashboard/sales" element={<B2BSalesDashboard />} />
                            <Route path="/sales-view" element={<B2BSalesDashboard />} />
                            <Route path="/instinct" element={<IntelligenceFeed />} />
                            <Route path="/intelligence" element={<Navigate to="/app/instinct" replace />} />
                            <Route path="/automation" element={<Automation />} />
                            <Route path="/automations" element={<Navigate to="/app/automation" replace />} />
                            <Route path="/leads" element={<LeadFeed />} />
                            <Route path="/leads/:id" element={<Lead360 />} />
                            <Route path="/voice-training" element={<VoiceTraining />} />
                            <Route path="/leads-legacy/:id" element={<LeadDetail />} />
                            <Route path="/conversations" element={<Conversations />} />
                            <Route path="/approvals" element={<Approvals />} />
                            <Route path="/settings/notifications" element={<Notifications />} />
                            <Route path="/icps" element={<ICPManager />} />
                            <Route path="/train-aria" element={<TrainAriaV2 />} />
                            <Route path="/ai-setup" element={<AISetupAssistant />} />
                            <Route path="/call-booking" element={<CallBooking />} />
                            <Route path="/integrations" element={<Integrations />} />
                            <Route path="/reports" element={<Reports />} />
                            <Route path="/settings" element={<Settings />} />
                            {/* Sub-routes kept reachable but absent from main nav */}
                            <Route path="/saleshandy" element={<Saleshandy />} />
                            <Route path="/lemlist" element={<Lemlist />} />
                            <Route path="/campaigns" element={<Campaigns />} />
                            <Route path="/accounts" element={<Accounts />} />
                            <Route path="/touchpoints" element={<TouchpointMap />} />
                            <Route path="/tasks" element={<Tasks />} />
                            <Route path="/logs" element={<AutomationLogs />} />
                            <Route path="/team" element={<Team />} />
                            <Route path="*" element={<NotFound />} />
                          </Routes>
                        </AppLayout>
                      </ProtectedRoute>
                    }
                  />

                  {/* Root: public marketing for guests, /app for users */}
                  <Route
                    path="/"
                    element={
                      <ProtectedRoute>
                        <Navigate to="/app" replace />
                      </ProtectedRoute>
                    }
                  />

                  <Route path="*" element={<NotFound />} />
                </Routes>
                <Toaster position="bottom-right" richColors closeButton toastOptions={{ style: { fontFamily: 'Plus Jakarta Sans, sans-serif' } }} />
              </Router>
              </ThemeProvider>
            </WorkspaceProvider>
          </PlanProvider>
        </AuthProvider>
      </ErrorBoundary>
    </QueryClientProvider>
  );
}

export default App;
