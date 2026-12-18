/**
 * Field tasks from the Urban ATC server: GET /tasks (the signed-in worker's own), GET
 * /tasks/{id} with its timeline, and POST /tasks/{id}/updates for progress, obstacles,
 * assistance requests and completion. Tasks are created by administrators on the website from
 * approved action plans. Photos stay on the device (the server has no photo upload yet).
 */
import { departmentForCode, isServerDepartment } from '@/constants/intelligence';
import type { UrbanAtcApi } from '@/services/api';
import { ApiError } from '@/services/apiError';
import type { WorkStatus } from '@/types/dashboard';
import type { Severity } from '@/types/reports';
import type { Task, TaskUpdate, TaskUpdateInput, TaskUpdateType } from '@/types/tasks';

import { serverRequest } from './client';

type ServerTaskStatus = 'ASSIGNED' | 'ACCEPTED' | 'IN_PROGRESS' | 'BLOCKED' | 'COMPLETED' | 'CANCELLED';
type ServerUpdateType = 'PROGRESS' | 'OBSTACLE' | 'ASSISTANCE_REQUEST' | 'STATUS_CHANGE' | 'NOTE';

interface ServerTask {
  id: string;
  title: string;
  description: string;
  status: ServerTaskStatus;
  priority: 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT';
  progress: number;
  department: string;
  assignee: { id: string; full_name: string; employee_id: string };
  action_plan_id: string | null;
  plan_number: string | null;
  subject_reference: string | null;
  latitude: number | null;
  longitude: number | null;
  location_description: string | null;
  due_at: string | null;
  assigned_at: string;
}

interface ServerUpdate {
  id: string;
  update_type: ServerUpdateType;
  note: string;
  progress: number | null;
  detail: string | null;
  created_at: string;
}

const STATUS: Record<ServerTaskStatus, WorkStatus> = {
  // Assigned from an approved plan: ready to start.
  ASSIGNED: 'approved',
  ACCEPTED: 'approved',
  IN_PROGRESS: 'in_progress',
  BLOCKED: 'in_progress',
  COMPLETED: 'completed',
  CANCELLED: 'completed',
};
const PRIORITY: Record<ServerTask['priority'], Severity> = {
  URGENT: 'critical',
  HIGH: 'high',
  MEDIUM: 'medium',
  LOW: 'low',
};

function updateType(u: ServerUpdate): TaskUpdateType {
  if (u.update_type === 'OBSTACLE') return 'obstacle';
  if (u.update_type === 'ASSISTANCE_REQUEST') return 'assistance';
  if (u.update_type === 'STATUS_CHANGE') return 'started';
  if (u.progress === 100) return 'completed';
  return 'progress';
}

function toTask(t: ServerTask, updates: ServerUpdate[] = []): Task {
  // The server keeps the action, its instructions and what to verify in one description.
  const [summary, ...rest] = t.description.split('\n\n');
  const timeline: TaskUpdate[] = updates.map((u) => ({
    id: u.id,
    type: updateType(u),
    note: u.note,
    progress: u.progress,
    detail: u.detail,
    photoUris: [],
    createdAt: u.created_at,
  }));
  const place = t.location_description ?? t.subject_reference ?? 'Location on the city map';
  return {
    id: t.id,
    title: t.title,
    summary,
    department: isServerDepartment(t.department) ? departmentForCode[t.department] : 'Water Management',
    assigneeId: t.assignee.employee_id,
    status: STATUS[t.status],
    priority: PRIORITY[t.priority],
    location: {
      label: place,
      address: t.subject_reference ? `${t.subject_reference} · ${place}` : place,
      latitude: t.latitude,
      longitude: t.longitude,
    },
    instructions: rest.map((line) => line.trim()).filter(Boolean),
    dueAt: t.due_at ?? t.assigned_at,
    planId: t.action_plan_id,
    progress: t.progress,
    updates: timeline,
    openObstacle: t.status === 'BLOCKED',
    assistanceRequested: updates.some((u) => u.update_type === 'ASSISTANCE_REQUEST'),
    assignedAt: t.assigned_at,
  };
}

async function load(taskId: string): Promise<Task> {
  const [task, updates] = await Promise.all([
    serverRequest<ServerTask>(`/tasks/${encodeURIComponent(taskId)}`),
    serverRequest<ServerUpdate[]>(`/tasks/${encodeURIComponent(taskId)}/updates`),
  ]);
  if (task.status === 'CANCELLED') {
    throw new ApiError('not_found', 'This task is no longer available.');
  }
  return toTask(task, updates);
}

async function post(taskId: string, body: Record<string, unknown>): Promise<Task> {
  await serverRequest<ServerTask>(`/tasks/${encodeURIComponent(taskId)}/updates`, {
    method: 'POST',
    body,
  });
  return load(taskId);
}

export const serverTasks: UrbanAtcApi['tasks'] = {
  async list() {
    const page = await serverRequest<{ items: ServerTask[] }>('/tasks', {
      query: { mine: true, limit: 100 },
    });
    return page.items.filter((t) => t.status !== 'CANCELLED').map((t) => toTask(t));
  },

  get: (_technician, taskId) => load(taskId),

  async start(_technician, taskId) {
    return post(taskId, {
      update_type: 'STATUS_CHANGE',
      note: 'Work started on site.',
      status: 'IN_PROGRESS',
    });
  },

  async addUpdate(_technician, taskId, input: TaskUpdateInput) {
    const current = await serverRequest<ServerTask>(`/tasks/${encodeURIComponent(taskId)}`);
    const blocked = current.status === 'BLOCKED';
    switch (input.type) {
      case 'progress':
        return post(taskId, {
          update_type: 'PROGRESS',
          note: input.note,
          progress: input.progress ?? current.progress,
          // A progress update after an obstacle means work has resumed.
          ...(blocked ? { status: 'IN_PROGRESS' } : {}),
        });
      case 'obstacle':
        return post(taskId, {
          update_type: 'OBSTACLE',
          note: input.note,
          detail: input.detail,
          ...(blocked ? {} : { status: 'BLOCKED' }),
        });
      case 'assistance':
        return post(taskId, { update_type: 'ASSISTANCE_REQUEST', note: input.note, detail: input.detail });
      case 'completed':
        return post(taskId, {
          update_type: 'PROGRESS',
          note: input.note,
          progress: 100,
          status: 'COMPLETED',
        });
      default:
        throw new ApiError('invalid_state', 'Unknown update type.');
    }
  },
};
