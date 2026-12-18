/**
 * The Urban ATC server behind the app's API gateway (services/api.ts): sign-in, incident
 * reports and incident intelligence. Everything else still uses on-device demo data.
 */
import { codeForDepartment, departmentForCode, isServerDepartment } from '@/constants/intelligence';
import { ApiError } from '@/services/apiError';
import type { UrbanAtcApi } from '@/services/api';
import type { LoginCredentials, LoginResult, ServerRole } from '@/types/auth';
import type { ReportEvidence } from '@/types/evidence';
import type {
  IncidentAnalysis,
  IncidentAnalysisView,
  RecentAnalysisItem,
  ServerIncident,
} from '@/types/intelligence';
import type { IncidentInput } from '@/types/reports';

import { serverRequest } from './client';
import { AuthRejectedError, signInWithPassword } from './serverAuth';
import { serverTasks } from './serverTasks';

/** A Gemini call plus the spatial analysis can take a while. */
const ANALYSIS_TIMEOUT_MS = 60_000;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const NOT_RECORDED = 'Not recorded';

interface UserProfile {
  id: string;
  employee_id: string;
  full_name: string;
  email: string;
  phone_number: string | null;
  role: { code: ServerRole; name: string };
  department: { id: string; code: string; name: string } | null;
}

async function signIn({ employeeId, password }: LoginCredentials): Promise<LoginResult> {
  let credentials;
  try {
    credentials = await signInWithPassword(employeeId.trim(), password);
  } catch (error) {
    if (error instanceof AuthRejectedError) return { ok: false, message: error.message };
    throw error;
  }
  let profile: UserProfile;
  try {
    profile = await serverRequest<UserProfile>('/users/me', { token: credentials.idToken });
  } catch (error) {
    // e.g. 403 account_not_provisioned: the server's message says what to do.
    if (error instanceof ApiError && error.code !== 'network') {
      return { ok: false, message: error.message };
    }
    throw error;
  }
  const department = profile.department?.code;
  if (!isServerDepartment(department)) {
    return {
      ok: false,
      message: 'This app is for department staff. Central administrators use the city console.',
    };
  }
  return {
    ok: true,
    technician: {
      employeeId: profile.employee_id,
      name: profile.full_name,
      department: departmentForCode[department],
      designation: profile.role.name,
      zone: NOT_RECORDED,
      phone: profile.phone_number ?? NOT_RECORDED,
      email: profile.email,
      supervisor: NOT_RECORDED,
    },
    server: {
      userId: profile.id,
      role: profile.role.code,
      roleName: profile.role.name,
      credentials,
    },
  };
}

/** POST /incidents. The server analyses the incident automatically once it is saved. Photos
 * are not sent: the server has no photo upload yet (only references to stored files). */
export function submitIncident(input: IncidentInput, evidence: ReportEvidence) {
  const location = evidence.location;
  if (!location) {
    throw new ApiError('invalid_state', 'Select the incident location on the city map.');
  }
  return serverRequest<ServerIncident>('/incidents', {
    method: 'POST',
    body: {
      title: input.title,
      description: input.description,
      department: codeForDepartment[input.department],
      // water-pipeline-leakage -> WATER_PIPELINE_LEAKAGE (the server's incident type codes)
      incident_type: input.categoryId.toUpperCase().replace(/-/g, '_'),
      severity: input.severity,
      situation: input.situation,
      latitude: location.latitude,
      longitude: location.longitude,
      location_accuracy_m: location.accuracy ?? undefined,
      location_description: location.address?.slice(0, 255) || undefined,
      // The asset the worker linked on the city map; the server checks it is near the point.
      selected_feature_id: location.city?.linkedFeature?.id,
    },
  });
}

function incidentPath(incidentId: string): string {
  if (!UUID.test(incidentId)) {
    throw new ApiError('not_found', 'This incident is not on the Urban ATC server.');
  }
  return `/intelligence/incidents/${incidentId}`;
}

export const serverIntelligence: UrbanAtcApi['intelligence'] = {
  async getIncidentAnalysis(incidentId) {
    return serverRequest<IncidentAnalysisView>(`${incidentPath(incidentId)}/analysis`);
  },
  async requestAnalysis(incidentId) {
    return serverRequest<IncidentAnalysis>(`${incidentPath(incidentId)}/analyze`, {
      method: 'POST',
      timeoutMs: ANALYSIS_TIMEOUT_MS,
    });
  },
  async listRecent(limit) {
    const body = await serverRequest<{ items: RecentAnalysisItem[] }>(
      '/intelligence/analyses/recent',
      { query: { limit } },
    );
    return body.items;
  },
};

/**
 * The demo gateway with sign-in, incident submission and intelligence on the server. A
 * submitted incident is also kept in the on-device report list (under the server's incident
 * number) so My Reports and History show it and link to its analysis.
 */
export function withServer(
  demo: UrbanAtcApi,
  keepReport: (
    ...args: [...Parameters<UrbanAtcApi['reports']['submitIncident']>, ServerIncident]
  ) => ReturnType<UrbanAtcApi['reports']['submitIncident']>,
): UrbanAtcApi {
  return {
    ...demo,
    auth: { signIn },
    dashboard: {
      ...demo.dashboard,
      // Task counts come from the server, so they match the Tasks tab; the rest is demo data.
      async getSummary(technician) {
        const [summary, tasks] = await Promise.all([
          demo.dashboard.getSummary(technician),
          serverTasks.list(technician),
        ]);
        const counts = { pending: 0, approved: 0, in_progress: 0, completed: 0 };
        tasks.forEach((task) => {
          counts[task.status] += 1;
        });
        return { ...summary, counts };
      },
    },
    reports: {
      ...demo.reports,
      async submitIncident(technician, input, evidence) {
        const incident = await submitIncident(input, evidence);
        return keepReport(technician, input, evidence, incident);
      },
    },
    intelligence: serverIntelligence,
    tasks: serverTasks,
  };
}
