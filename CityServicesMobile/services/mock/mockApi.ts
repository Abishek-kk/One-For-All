/**
 * On-device mock of the Urban ATC backend. Applies the same access rules the
 * real server must enforce: technicians only see their own assignments and
 * their department's share of coordinated plans.
 */
import { ApiError } from '@/services/apiError';
import type { UrbanAtcApi } from '@/services/api';
import type { DashboardSummary } from '@/types/dashboard';
import type { EvidenceRecord, ReportEvidence } from '@/types/evidence';
import type { HistoryEvent } from '@/types/history';
import type { ActionPlan, PlanStatus, TechnicianPlanView } from '@/types/plans';
import type { ServerIncident } from '@/types/intelligence';
import type { IncidentInput, IncidentSubmission, Submission } from '@/types/reports';
import type { Task, TaskUpdate } from '@/types/tasks';
import type { Technician } from '@/types/technician';
import type { VerificationRequest, VerificationStatus } from '@/types/verification';

import { useMockDatabase, whenDatabaseReady } from './mockDatabase';
import { simulatedRecentItem, simulatedView } from './simulatedIntelligence';
import { sampleTechnicians } from './seed';

const BASE_LATENCY_MS = 300;
const SIGN_IN_LATENCY_MS = 900;
const SUBMIT_LATENCY_MS = 1200;

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Waits for persisted demo data, then simulates network latency. */
async function ready(latency = BASE_LATENCY_MS) {
  await whenDatabaseReady();
  await sleep(latency + Math.random() * 200);
}

const db = () => useMockDatabase.getState();
const nowIso = () => new Date().toISOString();
const createId = (prefix: string) =>
  `${prefix}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

function generateReportId(prefix: 'INC' | 'PLN', now = new Date()): string {
  const pad = (value: number) => String(value).padStart(2, '0');
  const date = `${String(now.getFullYear()).slice(-2)}${pad(now.getMonth() + 1)}${pad(now.getDate())}`;
  return `${prefix}-${date}-${Math.floor(1000 + Math.random() * 9000)}`;
}

function addHistory(event: Omit<HistoryEvent, 'id' | 'at'>) {
  useMockDatabase.setState((state) => ({
    history: [{ ...event, id: createId('H'), at: nowIso() }, ...state.history],
  }));
}

const byDateDesc =
  <T>(pick: (item: T) => string) =>
  (a: T, b: T) =>
    pick(b).localeCompare(pick(a));

// ---------------------------------------------------------------- Tasks

const taskStatusOrder: Record<Task['status'], number> = {
  in_progress: 0,
  approved: 1,
  pending: 2,
  completed: 3,
};

function findOwnTask(technician: Technician, taskId: string): Task {
  const task = db().tasks.find((item) => item.id === taskId);
  // Report "not found" rather than "forbidden" so other assignments are not disclosed.
  if (!task || task.assigneeId !== technician.employeeId) {
    throw new ApiError('not_found', 'This task is not assigned to you.');
  }
  return task;
}

function saveTask(updated: Task): Task {
  useMockDatabase.setState((state) => ({
    tasks: state.tasks.map((task) => (task.id === updated.id ? updated : task)),
  }));
  return updated;
}

// ---------------------------------------------------------------- Plans

const planStatusOrder: Record<PlanStatus, number> = {
  under_execution: 0,
  modified: 1,
  awaiting_approval: 2,
  approved: 3,
  completed: 4,
  rejected: 5,
};

function findVisiblePlan(technician: Technician, planId: string): ActionPlan {
  const plan = db().plans.find((item) => item.id === planId);
  if (!plan || !plan.departments.includes(technician.department)) {
    throw new ApiError('not_found', 'This plan is not available to your department.');
  }
  return plan;
}

/** Redacts other departments' instructions; see TechnicianPlanView. */
function toPlanView(plan: ActionPlan, technician: Technician): TechnicianPlanView {
  const { actions, sequence, ...rest } = plan;
  const own = technician.department;
  return {
    ...rest,
    ownActions: actions.filter((action) => action.department === own),
    sequence: sequence.map((step) => ({
      order: step.order,
      department: step.department,
      title: step.department === own ? step.title : null,
      startsAt: step.startsAt,
      endsAt: step.endsAt,
      isOwnDepartment: step.department === own,
    })),
    acknowledged: (db().acknowledgements[plan.id] ?? []).includes(technician.employeeId),
    relatedTaskIds: db()
      .tasks.filter((task) => task.planId === plan.id && task.assigneeId === technician.employeeId)
      .map((task) => task.id),
  };
}

// --------------------------------------------------------- Verification

const priorityOrder = { high: 0, medium: 1, low: 2 } as const;

function sortVerifications(a: VerificationRequest, b: VerificationRequest) {
  const pendingA = a.status === 'pending' ? 0 : 1;
  const pendingB = b.status === 'pending' ? 0 : 1;
  return (
    pendingA - pendingB ||
    priorityOrder[a.priority] - priorityOrder[b.priority] ||
    b.requestedAt.localeCompare(a.requestedAt)
  );
}

function findVisibleVerification(technician: Technician, requestId: string): VerificationRequest {
  const request = db().verifications.find((item) => item.id === requestId);
  if (!request || request.department !== technician.department) {
    throw new ApiError('not_found', 'This verification request is not available to you.');
  }
  return request;
}

// -------------------------------------------------------------- Reports

/** TEMPORARY: photos are not uploaded; the "URLs" are local file URIs. */
function toEvidenceRecord(
  reportId: string,
  technician: Technician,
  department: string,
  evidence: ReportEvidence | null,
): EvidenceRecord | null {
  if (!evidence) return null;
  const imageUrls = evidence.photos.map((photo) => photo.uri);
  return {
    reportId,
    department,
    workerId: technician.employeeId,
    imageUrls,
    latitude: evidence.location?.latitude ?? null,
    longitude: evidence.location?.longitude ?? null,
    address: evidence.location?.address ?? null,
    capturedAt: evidence.location?.capturedAt ?? null,
    photos: evidence.photos.map((photo) => ({ url: photo.uri, capturedAt: photo.capturedAt })),
  };
}

function incidentSubmission(
  technician: Technician,
  input: IncidentInput,
  evidence: ReportEvidence,
  id: string,
  serverIncidentId: string | null = null,
): IncidentSubmission {
  return {
    ...input,
    type: 'incident',
    id,
    serverIncidentId,
    technicianId: technician.employeeId,
    submittedAt: nowIso(),
    status: 'submitted',
    statusNote: null,
    evidence: toEvidenceRecord(id, technician, input.department, evidence),
    photoCount: evidence.photos.length,
  };
}

/** Keep a report the Urban ATC server accepted in the on-device list, under the server's
 * incident number, so My Reports and History can open its analysis. */
export async function keepServerIncident(
  technician: Technician,
  input: IncidentInput,
  evidence: ReportEvidence,
  incident: ServerIncident,
): Promise<Submission> {
  await whenDatabaseReady();
  return saveSubmission(
    incidentSubmission(technician, input, evidence, incident.incident_number, incident.id),
  );
}

function findIncident(incidentId: string): IncidentSubmission {
  const report = db().submissions.find((s) => s.id === incidentId);
  if (!report || report.type !== 'incident') {
    throw new ApiError('not_found', 'This incident was not found on this device.');
  }
  return report;
}

function saveSubmission(submission: Submission) {
  useMockDatabase.setState((state) => ({ submissions: [submission, ...state.submissions] }));
  addHistory({
    technicianId: submission.technicianId,
    kind: 'report_submitted',
    title: `${submission.type === 'planned' ? 'Planned work' : 'Incident'} reported: ${submission.id}`,
    description: submission.title,
    link: { kind: 'history' },
  });
  return submission;
}

// ------------------------------------------------------------------ API

export const mockApi: UrbanAtcApi = {
  auth: {
    async signIn({ employeeId, password }) {
      await ready(SIGN_IN_LATENCY_MS);
      const id = employeeId.trim().toUpperCase();
      const technician = sampleTechnicians.find((tech) => tech.employeeId === id);
      // Demo rule: any sample account with a password of 6+ characters.
      if (!technician || password.length < 6) {
        return { ok: false, message: 'Employee ID or password is incorrect.' };
      }
      return { ok: true, technician };
    },
  },

  dashboard: {
    async getSummary(technician): Promise<DashboardSummary> {
      await ready();
      const state = db();
      const tasks = state.tasks.filter((task) => task.assigneeId === technician.employeeId);
      const counts = { pending: 0, approved: 0, in_progress: 0, completed: 0 };
      tasks.forEach((task) => {
        counts[task.status] += 1;
      });

      const visiblePlanIds = new Set(
        state.plans
          .filter((plan) => plan.departments.includes(technician.department))
          .map((p) => p.id),
      );
      const alerts = state.alerts.filter(
        (alert) => alert.link?.kind !== 'plan' || visiblePlanIds.has(alert.link.id),
      );

      const pending = state.verifications
        .filter((v) => v.department === technician.department && v.status === 'pending')
        .sort(sortVerifications);

      return {
        counts,
        alerts,
        pendingVerifications: pending.slice(0, 2),
        pendingVerificationCount: pending.length,
        recentActivity: state.history
          .filter((event) => event.technicianId === technician.employeeId)
          .sort(byDateDesc((event) => event.at))
          .slice(0, 4),
        unreadNotifications: state.notifications.filter(
          (n) => n.recipientId === technician.employeeId && !n.read,
        ).length,
      };
    },
  },

  tasks: {
    async list(technician) {
      await ready();
      return db()
        .tasks.filter((task) => task.assigneeId === technician.employeeId)
        .sort(
          (a, b) =>
            taskStatusOrder[a.status] - taskStatusOrder[b.status] || a.dueAt.localeCompare(b.dueAt),
        );
    },

    async get(technician, taskId) {
      await ready();
      return findOwnTask(technician, taskId);
    },

    async start(technician, taskId) {
      await ready();
      const task = findOwnTask(technician, taskId);
      if (task.status !== 'approved') {
        throw new ApiError(
          'invalid_state',
          task.status === 'pending'
            ? 'This task is awaiting plan approval and cannot be started yet.'
            : 'This task has already been started.',
        );
      }
      const update: TaskUpdate = {
        id: createId('U'),
        type: 'started',
        note: 'Work started on site.',
        progress: 0,
        detail: null,
        photoUris: [],
        createdAt: nowIso(),
      };
      addHistory({
        technicianId: technician.employeeId,
        kind: 'task_started',
        title: `Started: ${task.title}`,
        description: task.location.label,
        link: { kind: 'task', id: task.id },
      });
      return saveTask({ ...task, status: 'in_progress', updates: [...task.updates, update] });
    },

    async addUpdate(technician, taskId, input) {
      await ready(SUBMIT_LATENCY_MS);
      const task = findOwnTask(technician, taskId);
      if (task.status !== 'in_progress') {
        throw new ApiError('invalid_state', 'Start the task before posting updates.');
      }

      const update: TaskUpdate = { ...input, id: createId('U'), createdAt: nowIso() };
      let next: Task = { ...task, updates: [...task.updates, update] };
      const historyBase = {
        technicianId: technician.employeeId,
        link: { kind: 'task', id: task.id } as const,
      };

      switch (input.type) {
        case 'progress':
          next = { ...next, progress: input.progress ?? task.progress, openObstacle: false };
          addHistory({
            ...historyBase,
            kind: 'progress_updated',
            title: `Progress ${next.progress}%: ${task.title}`,
            description: input.note,
          });
          break;
        case 'obstacle':
          next = { ...next, openObstacle: true };
          addHistory({
            ...historyBase,
            kind: 'obstacle_reported',
            title: `Obstacle: ${task.title}`,
            description: input.detail ?? input.note,
          });
          break;
        case 'assistance':
          next = { ...next, assistanceRequested: true };
          addHistory({
            ...historyBase,
            kind: 'assistance_requested',
            title: `Assistance requested: ${task.title}`,
            description: input.detail ?? input.note,
          });
          break;
        case 'completed':
          next = {
            ...next,
            status: 'completed',
            progress: 100,
            openObstacle: false,
            assistanceRequested: false,
          };
          addHistory({
            ...historyBase,
            kind: 'task_completed',
            title: `Completed: ${task.title}`,
            description: input.note,
          });
          break;
      }
      return saveTask(next);
    },
  },

  verification: {
    async list(technician) {
      await ready();
      return db()
        .verifications.filter((v) => v.department === technician.department)
        .sort(sortVerifications);
    },

    async get(technician, requestId) {
      await ready();
      return findVisibleVerification(technician, requestId);
    },

    async respond(technician, requestId, input) {
      await ready(SUBMIT_LATENCY_MS);
      const request = findVisibleVerification(technician, requestId);
      if (request.status !== 'pending') {
        throw new ApiError(
          'invalid_state',
          'A response has already been recorded for this request.',
        );
      }
      const statusFor: Record<typeof input.outcome, VerificationStatus> = {
        confirmed: 'verified',
        different: 'different',
        unavailable: 'unavailable',
      };
      const updated: VerificationRequest = {
        ...request,
        status: statusFor[input.outcome],
        response: { ...input, respondedBy: technician.employeeId, respondedAt: nowIso() },
      };
      useMockDatabase.setState((state) => ({
        verifications: state.verifications.map((v) => (v.id === requestId ? updated : v)),
      }));
      addHistory({
        technicianId: technician.employeeId,
        kind: 'verification_submitted',
        title: `Verification ${request.id} submitted`,
        description: request.infoToVerify,
        link: { kind: 'verification', id: request.id },
      });
      return updated;
    },
  },

  plans: {
    async list(technician) {
      await ready();
      return db()
        .plans.filter((plan) => plan.departments.includes(technician.department))
        .sort((a, b) => planStatusOrder[a.status] - planStatusOrder[b.status])
        .map((plan) => toPlanView(plan, technician));
    },

    async get(technician, planId) {
      await ready();
      return toPlanView(findVisiblePlan(technician, planId), technician);
    },

    async acknowledge(technician, planId) {
      await ready();
      const plan = findVisiblePlan(technician, planId);
      if (!['approved', 'under_execution', 'modified'].includes(plan.status)) {
        throw new ApiError('invalid_state', 'Only active plans can be acknowledged.');
      }
      useMockDatabase.setState((state) => {
        const current = state.acknowledgements[planId] ?? [];
        return current.includes(technician.employeeId)
          ? state
          : {
              acknowledgements: {
                ...state.acknowledgements,
                [planId]: [...current, technician.employeeId],
              },
            };
      });
      addHistory({
        technicianId: technician.employeeId,
        kind: 'plan_acknowledged',
        title: `Instructions acknowledged: ${plan.id}`,
        description: plan.title,
        link: { kind: 'plan', id: plan.id },
      });
      return toPlanView(plan, technician);
    },
  },

  // AI analysis only ever comes from the Urban ATC server; the demo never invents one.
  // Demo mode: a clearly labelled PROTOTYPE SIMULATION computed on the device
  // (services/mock/simulatedIntelligence.ts). Real analysis needs the Urban ATC server.
  intelligence: {
    async getIncidentAnalysis(incidentId) {
      await ready();
      return simulatedView(findIncident(incidentId));
    },
    async requestAnalysis(incidentId) {
      await ready();
      const analysis = simulatedView(findIncident(incidentId), Date.now() + 60_000).analysis;
      if (!analysis) throw new ApiError('invalid_state', 'The simulation could not run.');
      return analysis;
    },
    async listRecent(limit) {
      await ready();
      return db()
        .submissions.filter((s): s is IncidentSubmission => s.type === 'incident')
        .sort(byDateDesc((s) => s.submittedAt))
        .slice(0, limit)
        .map((report) => simulatedRecentItem(report));
    },
  },

  notifications: {
    async list(technician) {
      await ready();
      return db()
        .notifications.filter((n) => n.recipientId === technician.employeeId)
        .sort(byDateDesc((n) => n.createdAt));
    },

    async markRead(technician, notificationId) {
      await ready(0);
      useMockDatabase.setState((state) => ({
        notifications: state.notifications.map((n) =>
          n.id === notificationId && n.recipientId === technician.employeeId
            ? { ...n, read: true }
            : n,
        ),
      }));
    },

    async markAllRead(technician) {
      await ready(0);
      useMockDatabase.setState((state) => ({
        notifications: state.notifications.map((n) =>
          n.recipientId === technician.employeeId ? { ...n, read: true } : n,
        ),
      }));
    },
  },

  history: {
    async list(technician) {
      await ready();
      return db()
        .history.filter((event) => event.technicianId === technician.employeeId)
        .sort(byDateDesc((event) => event.at));
    },
  },

  reports: {
    async list(technician) {
      await ready();
      return db()
        .submissions.filter((s) => s.technicianId === technician.employeeId)
        .sort(byDateDesc((s) => s.submittedAt));
    },

    async submitPlannedWork(technician, input, evidence) {
      await ready(SUBMIT_LATENCY_MS);
      const id = generateReportId('PLN');
      return saveSubmission({
        ...input,
        type: 'planned',
        id,
        technicianId: technician.employeeId,
        submittedAt: nowIso(),
        status: 'submitted',
        statusNote: null,
        evidence: toEvidenceRecord(id, technician, input.department, evidence),
        photoCount: evidence?.photos.length ?? 0,
      });
    },

    async submitIncident(technician, input, evidence) {
      await ready(SUBMIT_LATENCY_MS);
      if (!evidence.location) {
        throw new ApiError('invalid_state', 'A GPS location is required for incident reports.');
      }
      return saveSubmission(
        incidentSubmission(technician, input, evidence, generateReportId('INC')),
      );
    },
  },

  demo: {
    async reset() {
      await whenDatabaseReady();
      db().reset();
    },
  },
};
