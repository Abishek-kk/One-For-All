import type { AssetCategory, PlaceCategory } from '@/api/aiTypes';
import type { Severity } from '@/api/types';

/** Infrastructure layer colours, grouped by department so related layers read together. */
export const CATEGORY_STYLE: Record<AssetCategory, { color: string; label: string }> = {
  WATER_PIPELINE: { color: '#1d6fd1', label: 'Water pipelines' },
  WATER_ASSET: { color: '#0e4f9e', label: 'Water assets' },
  DRAINAGE: { color: '#0b8a8a', label: 'Drainage' },
  ROAD: { color: '#6b7280', label: 'Roads and routes' },
  ELECTRICITY_LINE: { color: '#c98a00', label: 'Electricity lines' },
  ELECTRICITY_ASSET: { color: '#9a6a00', label: 'Electricity assets' },
  WASTE_ROUTE: { color: '#2f8f3a', label: 'Waste routes' },
  WASTE_FACILITY: { color: '#1f6b29', label: 'Waste facilities' },
};

export const SEVERITY_COLOR: Record<Severity, string> = {
  CRITICAL: '#b91c1c',
  HIGH: '#ea580c',
  MEDIUM: '#2563eb',
  LOW: '#64748b',
};

export const PLACE_STYLE: Record<PlaceCategory, { color: string; label: string }> = {
  HOSPITAL: { color: '#db2777', label: 'Hospitals' },
  SCHOOL: { color: '#7c3aed', label: 'Schools' },
  COLLEGE: { color: '#6d28d9', label: 'Colleges' },
  PARK: { color: '#15803d', label: 'Parks' },
  HOTEL: { color: '#78716c', label: 'Hotels' },
  PUBLIC_FACILITY: { color: '#0f766e', label: 'Public facilities' },
};

export const PLANNED_WORK_COLOR = '#7c2d12';
