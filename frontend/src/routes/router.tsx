import { createBrowserRouter, type RouteObject, Navigate } from 'react-router'
import { LandingPage } from '@/pages/landing'
import { AppLayout } from '@/layouts/app-layout'
import { NewWorkspacePage } from '@/pages/app/new-workspace'
import { RequireWorkspace } from '@/pages/app/no-workspace'
import { TeamPage } from '@/pages/app/team'
import { AcceptInvitePage } from '@/pages/auth/accept-invite'
import { ForgotPasswordPage } from '@/pages/auth/forgot-password'
import { LoginPage } from '@/pages/auth/login'
import { RegisterPage } from '@/pages/auth/register'
import { ResetPasswordPage } from '@/pages/auth/reset-password'
import { VerifyEmailPage } from '@/pages/auth/verify-email'
import { NotFoundPage } from '@/pages/not-found'
import { OnboardingPage } from '@/pages/onboarding'
import { AuditSettingsPage } from '@/pages/settings/audit'
import { NotificationSettingsPage } from '@/pages/settings/notifications'
import { ProfileSettingsPage } from '@/pages/settings/profile'
import { SettingsLayout } from '@/pages/settings/settings-layout'
import { WorkspaceSettingsPage } from '@/pages/settings/workspace'
import { RedirectIfAuthed, RequireAuth, RequireNotOnboarded, RequireOnboarded, RequireSuperAdmin } from './guards'


export const routes: RouteObject[] = [
  { path: '/', element: <LandingPage /> },
  {
    element: <RedirectIfAuthed />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/forgot-password', element: <ForgotPasswordPage /> },
      { path: '/reset-password', element: <ResetPasswordPage /> },
    ],
  },
  { path: '/verify-email', element: <VerifyEmailPage /> },
  { path: '/invite/:token', element: <AcceptInvitePage /> },
  {
    element: <RequireAuth />,
    children: [
      { element: <RequireNotOnboarded />, children: [{ path: '/onboarding', element: <OnboardingPage /> }] },
      {
        element: <RequireOnboarded />,
        children: [
          {
            path: '/app',
            element: <AppLayout />,
            children: [
              {
                element: <RequireWorkspace />,
                children: [
                  // Work pages are code-split: the board, charts and drag-and-drop
                  // code load only when someone opens them.
                  { index: true, lazy: () => import('@/pages/app/dashboard').then((m) => ({ Component: m.HomePage })) },
                  { path: 'projects', lazy: () => import('@/pages/app/projects').then((m) => ({ Component: m.ProjectsPage })) },
                  { path: 'projects/:projectId', lazy: () => import('@/pages/app/project-detail').then((m) => ({ Component: m.ProjectDetailPage })) },
                  { path: 'tasks', lazy: () => import('@/pages/app/tasks').then((m) => ({ Component: m.TasksPage })) },
                  { path: 'clients', lazy: () => import('@/pages/app/clients').then((m) => ({ Component: m.ClientsPage })) },
                  { path: 'clients/:clientId', lazy: () => import('@/pages/app/clients').then((m) => ({ Component: m.ClientDetailPage })) },
                  { path: 'team', element: <TeamPage /> },
                  { path: 'ai', lazy: () => import('@/pages/app/ai-assistant').then((m) => ({ Component: m.AssistantPage })) },
                  { path: 'ai/requirements', lazy: () => import('@/pages/app/ai-requirements').then((m) => ({ Component: m.RequirementsPage })) },
                  { path: 'ai/requirements/:requirementId', lazy: () => import('@/pages/app/ai-requirements').then((m) => ({ Component: m.RequirementsPage })) },
                  { path: 'ai/planner', lazy: () => import('@/pages/app/ai-planner').then((m) => ({ Component: m.PlannerPage })) },
                  { path: 'ai/planner/:planId', lazy: () => import('@/pages/app/ai-planner').then((m) => ({ Component: m.PlannerPage })) },
                  { path: 'ai/communication', lazy: () => import('@/pages/app/ai-communication').then((m) => ({ Component: m.CommunicationPage })) },
                  { path: 'ai/usage', lazy: () => import('@/pages/app/ai-usage').then((m) => ({ Component: m.AIUsagePage })) },
                  { path: 'planner', element: <Navigate to="/app/ai/planner" replace /> },
                  { path: 'workflows', lazy: () => import('@/pages/app/workflows').then((m) => ({ Component: m.WorkflowsPage })) },
                  { path: 'workflows/approvals', lazy: () => import('@/pages/app/workflow-approvals').then((m) => ({ Component: m.WorkflowApprovalsPage })) },
                  { path: 'workflows/:workflowId', lazy: () => import('@/pages/app/workflow-builder').then((m) => ({ Component: m.WorkflowBuilderPage })) },
                  { path: 'bugs', lazy: () => import('@/pages/app/bugs').then((m) => ({ Component: m.BugsPage })) },
                  { path: 'invoices', lazy: () => import('@/pages/app/invoices').then((m) => ({ Component: m.InvoicesPage })) },
                  { path: 'invoices/:invoiceId', lazy: () => import('@/pages/app/invoices').then((m) => ({ Component: m.InvoiceDetailPage })) },
                  { path: 'proposals', lazy: () => import('@/pages/app/proposals').then((m) => ({ Component: m.ProposalsPage })) },
                  { path: 'proposals/:proposalId', lazy: () => import('@/pages/app/proposals').then((m) => ({ Component: m.ProposalDetailPage })) },
                  // Links in client emails and notifications use /app/portal/...; same pages, client view.
                  { path: 'portal/invoices/:invoiceId', lazy: () => import('@/pages/app/invoices').then((m) => ({ Component: m.InvoiceDetailPage })) },
                  { path: 'portal/proposals/:proposalId', lazy: () => import('@/pages/app/proposals').then((m) => ({ Component: m.ProposalDetailPage })) },
                  { path: 'analytics', lazy: () => import('@/pages/app/analytics').then((m) => ({ Component: m.AnalyticsPage })) },
                  { path: 'messages', lazy: () => import('@/pages/app/messages').then((m) => ({ Component: m.MessagesPage })) },
                  { path: 'messages/:threadId', lazy: () => import('@/pages/app/messages').then((m) => ({ Component: m.MessagesPage })) },
                  { path: 'integrations', lazy: () => import('@/pages/app/integrations').then((m) => ({ Component: m.IntegrationsPage })) },
                  { path: 'billing', lazy: () => import('@/pages/app/billing').then((m) => ({ Component: m.BillingPage })) },
                ],
              },
              { path: 'workspaces/new', element: <NewWorkspacePage /> },
              {
                path: 'settings',
                element: <SettingsLayout />,
                children: [
                  { index: true, element: <Navigate to="profile" replace /> },
                  { path: 'profile', element: <ProfileSettingsPage /> },
                  {
                    element: <RequireWorkspace />,
                    children: [
                      { path: 'workspace', element: <WorkspaceSettingsPage /> },
                      { path: 'audit', element: <AuditSettingsPage /> },
                      { path: 'notifications', element: <NotificationSettingsPage /> },
                    ],
                  },
                ],
              },
              {
                element: <RequireSuperAdmin />,
                children: [
                  {
                    path: 'admin',
                    // The admin area is code-split: most users never load it.
                    lazy: () => import('@/pages/admin/admin-layout').then((m) => ({ Component: m.AdminLayout })),
                    children: [
                      { index: true, lazy: () => import('@/pages/admin/overview').then((m) => ({ Component: m.AdminOverviewPage })) },
                      { path: 'users', lazy: () => import('@/pages/admin/users').then((m) => ({ Component: m.AdminUsersPage })) },
                      { path: 'organizations', lazy: () => import('@/pages/admin/organizations').then((m) => ({ Component: m.AdminOrganizationsPage })) },
                      { path: 'audit', lazy: () => import('@/pages/admin/audit').then((m) => ({ Component: m.AdminAuditPage })) },
                    ],
                  },
                ],
              },
              { path: '*', element: <NotFoundPage /> },
            ],
          },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]

export const router = createBrowserRouter(routes)
