/**
 * Zod schemas for every form. React Hook Form validates with these through
 * zodResolver, so field rules and messages live in one place.
 */
import { z } from 'zod';

import {
  INCIDENT_DESCRIPTION_MAX_LENGTH,
  INCIDENT_TITLE_MAX_LENGTH,
} from '@/constants/incidentOptions';
import { isServerConfigured } from '@/services/server/config';

const departmentValues = [
  'Water Management',
  'Roads & Traffic',
  'Electricity',
  'Waste Management',
] as const;

const requiredText = (message: string, max: number) =>
  z
    .string({ error: message })
    .trim()
    .min(1, message)
    .max(max, `Keep this under ${max} characters.`);

const department = z.enum(departmentValues, { error: 'Select a department.' });
const categoryId = z.string({ error: 'Select a category.' }).min(1, 'Select a category.');
const title = requiredText('Enter a short title.', INCIDENT_TITLE_MAX_LENGTH);
const description = requiredText('Describe the work or issue.', INCIDENT_DESCRIPTION_MAX_LENGTH);

// ----------------------------------------------------------------- Login

const employeeId = z
  .string()
  .trim()
  .min(1, 'Enter your Employee ID.')
  .regex(/^[A-Za-z]{2}-\d{5}$/, 'Use the format shown on your ID card, e.g. WM-10482.');

/** Connected to the Urban ATC server, staff sign in to Firebase with their work email. */
const workEmail = z
  .string()
  .trim()
  .min(1, 'Enter your work email.')
  .regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, 'Enter a valid work email, e.g. name@city.gov.in.');

export const loginSchema = z.object({
  employeeId: isServerConfigured ? workEmail : employeeId,
  password: z
    .string()
    .min(1, 'Enter your password.')
    .min(6, 'Password must be at least 6 characters.'),
  rememberMe: z.boolean(),
});
export type LoginFormValues = z.infer<typeof loginSchema>;

// ---------------------------------------------------------- Planned work

export const plannedWorkSchema = z.object({
  department,
  categoryId,
  title,
  description,
  plannedStart: z
    .string({ error: 'Choose a planned start.' })
    .min(1, 'Choose a planned start.')
    .refine(
      (value) => new Date(value).getTime() > Date.now(),
      'Choose a start time later than now.',
    ),
  expectedDuration: z.enum(['under_1h', '1_4h', '4_8h', 'about_1d', 'multi_day'], {
    error: 'Select the expected duration.',
  }),
  locationDescription: requiredText('Describe where the work will happen.', 200),
  requirements: z.array(
    z.enum([
      'road_closure',
      'traffic_diversion',
      'power_shutdown',
      'water_interruption',
      'waste_collection_change',
      'heavy_machinery',
    ]),
  ),
  additionalNotes: z.string().trim().max(500, 'Keep this under 500 characters.'),
});
export type PlannedWorkFormInput = z.input<typeof plannedWorkSchema>;
export type PlannedWorkFormValues = z.output<typeof plannedWorkSchema>;

// -------------------------------------------------------------- Incident

export const incidentSchema = z.object({
  department,
  categoryId,
  title,
  description: requiredText(
    'Describe what happened and its impact.',
    INCIDENT_DESCRIPTION_MAX_LENGTH,
  ),
  severity: z.enum(['critical', 'high', 'medium', 'low'], { error: 'Select a severity.' }),
  situation: z.enum(['escalating', 'ongoing', 'contained', 'resolved'], {
    error: 'Select the current situation.',
  }),
});
export type IncidentFormInput = z.input<typeof incidentSchema>;
export type IncidentFormValues = z.output<typeof incidentSchema>;

// ---------------------------------------------------------- Verification

export const verificationResponseSchema = z
  .object({
    outcome: z.enum(['confirmed', 'different', 'unavailable'], { error: 'Choose what you found.' }),
    observation: z.string().trim().max(300, 'Keep this under 300 characters.'),
    description: requiredText('Add a short description of what you checked.', 1000),
  })
  .refine((values) => values.outcome !== 'different' || values.observation.length > 0, {
    path: ['observation'],
    message: 'Describe what you actually observed.',
  });
export type VerificationFormInput = z.input<typeof verificationResponseSchema>;
export type VerificationFormValues = z.output<typeof verificationResponseSchema>;

// ------------------------------------------------------------ Task update

export const taskUpdateModes = ['progress', 'obstacle', 'assistance', 'completed'] as const;
export type TaskUpdateMode = (typeof taskUpdateModes)[number];

export const taskUpdateSchema = z
  .object({
    mode: z.enum(taskUpdateModes),
    progress: z.number().int().min(0).max(100).nullable(),
    detail: z.string().nullable(),
    note: requiredText('Add a short description.', 1000),
  })
  .refine((v) => v.mode !== 'progress' || v.progress !== null, {
    path: ['progress'],
    message: 'Select how far the work has progressed.',
  })
  .refine((v) => (v.mode !== 'obstacle' && v.mode !== 'assistance') || Boolean(v.detail), {
    path: ['detail'],
    message: 'Select an option.',
  });
export type TaskUpdateFormInput = z.input<typeof taskUpdateSchema>;
export type TaskUpdateFormValues = z.output<typeof taskUpdateSchema>;
