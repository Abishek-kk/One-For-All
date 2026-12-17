/**
 * DEMO DATA: invented records for the offline preview of the console. Nothing here comes from
 * the Urban ATC server, and it is used only in a demo session (`mode: 'demo'`), which every page
 * labels as such. Live sessions never read this file.
 */
import type {
  DepartmentRef,
  Incident,
  IncidentStatus,
  PlannedWork,
  PlannedWorkStatus,
  PrioritisationRun,
  Severity,
  UrbanStateOverview,
} from '@/api/types';
import type { AdminUser } from '@/auth/types';

export const demoAdmin: AdminUser = {
  id: 'demo-admin',
  fullName: 'Demo Administrator',
  email: 'demo.admin@example.invalid',
  employeeId: 'DEMO-0001',
  role: 'CENTRAL_ADMIN',
  roleName: 'Central Administrator',
  department: null,
  scope: 'CITY',
  permissions: [
    'profile:read',
    'department_records:read',
    'submission:review',
    'report:verify',
    'action_plan:review',
    'action_plan:decide',
    'task:assign',
    'department_operations:monitor',
    'city_operations:read',
    'cross_department:review',
    'department:administer',
    'user:manage',
    'city_approval:manage',
  ],
};

const DEPARTMENTS: Record<DepartmentRef['code'], DepartmentRef> = {
  WATER: { id: 'demo-dept-water', code: 'WATER', name: 'Water Management' },
  ROADS_TRAFFIC: { id: 'demo-dept-roads', code: 'ROADS_TRAFFIC', name: 'Roads & Traffic' },
  ELECTRICITY: { id: 'demo-dept-power', code: 'ELECTRICITY', name: 'Electricity' },
  WASTE_MANAGEMENT: { id: 'demo-dept-waste', code: 'WASTE_MANAGEMENT', name: 'Waste Management' },
};

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3_600_000).toISOString();

type IncidentRow = [string, string, DepartmentRef['code'], IncidentStatus, Severity, number, string];

const INCIDENT_ROWS: IncidentRow[] = [
  ['Main line burst near bus terminus', 'PIPELINE_LEAKAGE', 'WATER', 'REPORTED', 'CRITICAL', 0.4, 'Anna Salai, near Central bus terminus'],
  ['Signal failure at four-way junction', 'TRAFFIC_SIGNAL_FAULT', 'ROADS_TRAFFIC', 'UNDER_REVIEW', 'HIGH', 1.2, 'Poonamallee High Rd / EVR Salai'],
  ['Transformer sparking after rain', 'ELECTRICAL_INFRASTRUCTURE_DAMAGE', 'ELECTRICITY', 'IN_PROGRESS', 'CRITICAL', 2.5, 'Egmore, Pantheon Road'],
  ['Overflowing bins outside market', 'WASTE_OVERFLOW', 'WASTE_MANAGEMENT', 'VERIFIED', 'MEDIUM', 3.1, 'Kothawal Chavadi market'],
  ['Pothole cluster on arterial road', 'ROAD_DAMAGE', 'ROADS_TRAFFIC', 'PLAN_PENDING', 'HIGH', 5.6, 'Periyar EVR High Rd, westbound'],
  ['Low pressure across residential block', 'WATER_SUPPLY_DISRUPTION', 'WATER', 'ANALYZING', 'MEDIUM', 7.9, 'Chintadripet, Block C'],
  ['Streetlights out along footpath', 'STREETLIGHT_FAULT', 'ELECTRICITY', 'REPORTED', 'LOW', 9.4, 'Marina service road'],
  ['Drain blocked, water on carriageway', 'DRAINAGE_BLOCKAGE', 'WATER', 'APPROVED', 'HIGH', 13, 'Royapettah High Rd'],
  ['Missed collection, two streets', 'COLLECTION_DISRUPTION', 'WASTE_MANAGEMENT', 'RESOLVED', 'LOW', 20, 'Triplicane, Ward 114'],
  ['Duplicate report of signal fault', 'TRAFFIC_SIGNAL_FAULT', 'ROADS_TRAFFIC', 'REJECTED', 'MEDIUM', 26, 'Poonamallee High Rd'],
  ['Cable exposed after excavation', 'ELECTRICAL_INFRASTRUCTURE_DAMAGE', 'ELECTRICITY', 'UNDER_REVIEW', 'HIGH', 30, 'Mount Road service lane'],
  ['Discoloured tap water reported', 'WATER_QUALITY_ISSUE', 'WATER', 'CLOSED', 'MEDIUM', 50, 'Park Town, Wall Tax Rd'],
];

export const demoIncidents: Incident[] = INCIDENT_ROWS.map(([title, type, dept, status, severity, age, place], index) => ({
  id: `demo-incident-${index + 1}`,
  incident_number: `INC-DEMO-${String(1042 - index).padStart(4, '0')}`,
  title,
  incident_type: type,
  department: DEPARTMENTS[dept],
  status,
  severity,
  priority: severity === 'CRITICAL' ? 'URGENT' : severity,
  location_description: place,
  reported_at: hoursAgo(age),
  updated_at: hoursAgo(age / 2),
}));

type WorkRow = [string, string, DepartmentRef['code'], PlannedWorkStatus, number, string];

const WORK_ROWS: WorkRow[] = [
  ['Valve replacement on trunk main', 'VALVE_REPLACEMENT', 'WATER', 'PENDING', 1.5, 'Anna Salai, chainage 2.4 km'],
  ['Resurfacing, two lanes closed', 'RESURFACING', 'ROADS_TRAFFIC', 'UNDER_REVIEW', 4, 'EVR Salai, Kilpauk stretch'],
  ['Feeder cable upgrade', 'CABLE_UPGRADE', 'ELECTRICITY', 'IN_PROGRESS', 18, 'Egmore substation feeder 3'],
  ['Bin relocation for footpath works', 'BIN_RELOCATION', 'WASTE_MANAGEMENT', 'APPROVED', 22, 'Pantheon Road'],
  ['Night excavation for pipe laying', 'PIPE_LAYING', 'WATER', 'MODIFICATION_REQUESTED', 28, 'Royapettah High Rd'],
  ['Signal controller replacement', 'SIGNAL_REPLACEMENT', 'ROADS_TRAFFIC', 'REJECTED', 40, 'Poonamallee High Rd junction'],
  ['Streetlight pole replacement', 'POLE_REPLACEMENT', 'ELECTRICITY', 'COMPLETED', 70, 'Marina service road'],
];

export const demoPlannedWorks: PlannedWork[] = WORK_ROWS.map(([title, type, dept, status, age, place], index) => ({
  id: `demo-work-${index + 1}`,
  work_number: `PW-DEMO-${String(318 - index).padStart(4, '0')}`,
  title,
  work_type: type,
  department: DEPARTMENTS[dept],
  status,
  location_description: place,
  planned_start: hoursAgo(-24 + age / 4),
  planned_end: hoursAgo(-36 + age / 4),
  created_at: hoursAgo(age),
  updated_at: hoursAgo(age / 2),
}));

const ACTIVE_INCIDENT = new Set<IncidentStatus>(['REPORTED', 'UNDER_REVIEW', 'VERIFIED', 'ANALYZING', 'PLAN_PENDING', 'APPROVED', 'IN_PROGRESS']);
const ACTIVE_WORK = new Set<PlannedWorkStatus>(['PENDING', 'UNDER_REVIEW', 'MODIFICATION_REQUESTED', 'APPROVED', 'IN_PROGRESS']);

function countBy<T extends string>(values: T[]): Partial<Record<T, number>> {
  const counts: Partial<Record<T, number>> = {};
  values.forEach((value) => {
    counts[value] = (counts[value] ?? 0) + 1;
  });
  return counts;
}

export function demoOverview(): UrbanStateOverview {
  return {
    generated_at: new Date().toISOString(),
    scope: 'CITY',
    incidents: {
      total: demoIncidents.length,
      active: demoIncidents.filter((i) => ACTIVE_INCIDENT.has(i.status)).length,
      by_status: countBy(demoIncidents.map((i) => i.status)),
    },
    planned_work: {
      total: demoPlannedWorks.length,
      active: demoPlannedWorks.filter((w) => ACTIVE_WORK.has(w.status)).length,
      by_status: countBy(demoPlannedWorks.map((w) => w.status)),
    },
    infrastructure: { total: 0, simulated: 0 },
    departments: Object.values(DEPARTMENTS).map((department) => {
      const incidents = demoIncidents.filter((i) => i.department.code === department.code);
      const works = demoPlannedWorks.filter((w) => w.department.code === department.code);
      return {
        department,
        incidents: { total: incidents.length, active: incidents.filter((i) => ACTIVE_INCIDENT.has(i.status)).length },
        planned_work: { total: works.length, active: works.filter((w) => ACTIVE_WORK.has(w.status)).length },
        infrastructure_assets: 0,
      };
    }),
    notes: ['Demo preview: invented records, not from the Urban ATC server.'],
  };
}

export function demoPrioritisation(): PrioritisationRun {
  const open = demoIncidents
    .filter((i) => ACTIVE_INCIDENT.has(i.status) && (i.severity === 'CRITICAL' || i.severity === 'HIGH'))
    .sort((a, b) => (a.severity === b.severity ? 0 : a.severity === 'CRITICAL' ? -1 : 1));
  const items = open.map((incident, index) => ({
    rank: index + 1,
    incident: {
      incident_id: incident.id,
      incident_number: incident.incident_number,
      title: incident.title,
      department: incident.department.code,
      status: incident.status,
      severity: incident.severity,
      reported_at: incident.reported_at,
    },
    priority_level: incident.severity === 'CRITICAL' ? ('CRITICAL' as const) : ('HIGH' as const),
    score: Math.max(30, 88 - index * 9),
    needs_assessment: index === 3,
    ranking_reason: 'Demo ranking: ordered by severity only.',
  }));
  return {
    run_id: 'demo-run',
    generated_at: hoursAgo(0.5),
    incident_count: items.length,
    level_counts: countBy(items.map((item) => item.priority_level)),
    items,
    total: items.length,
  };
}
