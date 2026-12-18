import { lazy, Suspense, type ReactNode } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';

import type { Permission } from '@/api/types';
import { RequireAuth } from '@/auth/RequireAuth';
import { AppShell } from '@/components/layout/AppShell';
import { RequirePermission, ServerOnly } from '@/components/ui/Page';
import { NAV_ITEMS } from '@/navigation';
import { SkeletonRows } from '@/components/ui/States';
import { DashboardPage } from '@/pages/DashboardPage';
import { LoginPage } from '@/pages/LoginPage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { PlaceholderPage } from '@/pages/PlaceholderPage';

// Phase 2 pages load on first visit, so sign-in and the dashboard stay light (the map pulls in Leaflet).
const AuditLogsPage = lazy(() => import('@/pages/AuditLogsPage').then((m) => ({ default: m.AuditLogsPage })));
const CoordinationPage = lazy(() => import('@/pages/CoordinationPage').then((m) => ({ default: m.CoordinationPage })));
const IncidentDetailPage = lazy(() => import('@/pages/IncidentDetailPage').then((m) => ({ default: m.IncidentDetailPage })));
const InfrastructureMapPage = lazy(() => import('@/pages/InfrastructureMapPage').then((m) => ({ default: m.InfrastructureMapPage })));
const PlannedWorkDetailPage = lazy(() => import('@/pages/PlannedWorkDetailPage').then((m) => ({ default: m.PlannedWorkDetailPage })));
const PlanDetailPage = lazy(() => import('@/pages/PlanDetailPage').then((m) => ({ default: m.PlanDetailPage })));
const PriorityPage = lazy(() => import('@/pages/PriorityPage').then((m) => ({ default: m.PriorityPage })));
const RecommendationsPage = lazy(() => import('@/pages/RecommendationsPage').then((m) => ({ default: m.RecommendationsPage })));
const RecordsPage = lazy(() => import('@/pages/RecordsPage').then((m) => ({ default: m.RecordsPage })));
const SettingsPage = lazy(() => import('@/pages/SettingsPage').then((m) => ({ default: m.SettingsPage })));
const TasksPage = lazy(() => import('@/pages/TasksPage').then((m) => ({ default: m.TasksPage })));

/** Phase 2 pages read live server data only, within the permission the server checks for them. */
function Live({ permission, children }: { permission?: Permission; children: ReactNode }) {
  const page = (
    <ServerOnly>
      <Suspense fallback={<SkeletonRows rows={8} />}>{children}</Suspense>
    </ServerOnly>
  );
  return permission ? <RequirePermission permission={permission}>{page}</RequirePermission> : page;
}

const PAGES: Record<string, ReactNode> = {
  '/records': <Live permission="department_records:read"><RecordsPage /></Live>,
  '/records/incidents/:incidentId': <Live permission="department_records:read"><IncidentDetailPage /></Live>,
  '/records/planned-works/:workId': <Live permission="department_records:read"><PlannedWorkDetailPage /></Live>,
  '/ai-priority': <Live permission="submission:review"><PriorityPage /></Live>,
  '/ai-recommendations': <Live permission="action_plan:review"><RecommendationsPage /></Live>,
  '/ai-recommendations/:planId': <Live permission="action_plan:review"><PlanDetailPage /></Live>,
  '/coordination': <Live permission="submission:review"><CoordinationPage /></Live>,
  '/tasks': <Live permission="task:assign"><TasksPage /></Live>,
  // The City Blueprint map also works in the demo preview (blueprint layers only, no records).
  '/map': <Suspense fallback={<SkeletonRows rows={8} />}><InfrastructureMapPage /></Suspense>,
  '/audit-logs': <Live permission="submission:review"><AuditLogsPage /></Live>,
  '/settings': <Live><SettingsPage /></Live>,
};

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          {Object.entries(PAGES).map(([path, element]) => (
            <Route key={path} path={path} element={element} />
          ))}
          {NAV_ITEMS.filter((item) => item.path !== '/dashboard' && !(item.path in PAGES)).map((item) => (
            <Route key={item.path} path={item.path} element={<PlaceholderPage item={item} />} />
          ))}
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
