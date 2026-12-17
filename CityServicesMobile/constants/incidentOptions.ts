import type { ColorToken } from '@/constants/colors';
import type {
  CoordinationRequirement,
  DurationOption,
  IncidentSituation,
  ReportType,
  Severity,
} from '@/types/reports';

export const reportTypeOptions: Record<ReportType, { label: string; description: string }> = {
  planned: { label: 'Planned Work', description: 'Scheduled maintenance or works' },
  incident: { label: 'Unexpected Incident', description: 'Faults, damage or disruptions' },
};

interface ToneAppearance {
  label: string;
  color: ColorToken;
  subtleColor: ColorToken;
}

export const severityAppearance: Record<Severity, ToneAppearance> = {
  critical: { label: 'Critical', color: 'error', subtleColor: 'errorSubtle' },
  high: { label: 'High', color: 'warning', subtleColor: 'warningSubtle' },
  medium: { label: 'Medium', color: 'primary', subtleColor: 'primarySubtle' },
  low: { label: 'Low', color: 'textSecondary', subtleColor: 'surfaceMuted' },
};

/**
 * Unexpected incidents use an emergency severity scale.
 * Planned work uses an operational priority, so "Critical" is not offered.
 */
export const severityScale: Record<
  ReportType,
  { fieldLabel: string; options: Severity[]; descriptions: Partial<Record<Severity, string>> }
> = {
  incident: {
    fieldLabel: 'Severity',
    options: ['critical', 'high', 'medium', 'low'],
    descriptions: {
      critical: 'Immediate risk to public safety or a major service outage.',
      high: 'Significant disruption affecting many residents.',
      medium: 'Limited disruption that needs attention soon.',
      low: 'Minor issue with little immediate impact.',
    },
  },
  planned: {
    fieldLabel: 'Operational Priority',
    options: ['high', 'medium', 'low'],
    descriptions: {
      high: 'Time-sensitive work that affects service availability.',
      medium: 'Routine work within a scheduled window.',
      low: 'Flexible work that can be scheduled as convenient.',
    },
  },
};

export const situationOptions: { value: IncidentSituation; label: string; color: ColorToken }[] = [
  { value: 'escalating', label: 'Getting worse', color: 'error' },
  { value: 'ongoing', label: 'Ongoing, stable', color: 'warning' },
  { value: 'contained', label: 'Contained', color: 'primary' },
  { value: 'resolved', label: 'Resolved', color: 'success' },
];

export const durationOptions: { value: DurationOption; label: string }[] = [
  { value: 'under_1h', label: 'Under 1 hour' },
  { value: '1_4h', label: '1–4 hours' },
  { value: '4_8h', label: '4–8 hours' },
  { value: 'about_1d', label: 'About 1 day' },
  { value: 'multi_day', label: 'More than 1 day' },
];

export const requirementOptions: { value: CoordinationRequirement; label: string }[] = [
  { value: 'road_closure', label: 'Road or lane closure' },
  { value: 'traffic_diversion', label: 'Traffic diversion' },
  { value: 'power_shutdown', label: 'Power shutdown' },
  { value: 'water_interruption', label: 'Water supply interruption' },
  { value: 'waste_collection_change', label: 'Waste collection change' },
  { value: 'heavy_machinery', label: 'Heavy machinery on site' },
];

/** Start times offered for planned work (24-hour clock). */
export const startTimeSlots = ['06:00', '09:00', '12:00', '15:00', '18:00', '21:00', '23:00'];

/** How many days ahead planned work can be scheduled from the app. */
export const PLANNING_HORIZON_DAYS = 14;

export const INCIDENT_TITLE_MAX_LENGTH = 100;
export const INCIDENT_DESCRIPTION_MAX_LENGTH = 1000;
