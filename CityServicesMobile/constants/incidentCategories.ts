/**
 * TEMPORARY frontend category list per department.
 * Update here (or replace with server data) without touching the UI.
 */
import type { Department } from '@/types/department';
import type { IncidentCategory } from '@/types/incident';

export const incidentCategories: Record<Department, IncidentCategory[]> = {
  'Water Management': [
    { id: 'water-pipeline-leakage', label: 'Pipeline Leakage' },
    { id: 'water-supply-disruption', label: 'Water Supply Disruption' },
    { id: 'water-drainage-issue', label: 'Drainage Issue' },
    { id: 'water-pipeline-maintenance', label: 'Pipeline Maintenance' },
  ],
  'Roads & Traffic': [
    { id: 'roads-damage', label: 'Road Damage' },
    { id: 'roads-excavation', label: 'Road Excavation' },
    { id: 'roads-blockage', label: 'Road Blockage' },
    { id: 'roads-traffic-disruption', label: 'Traffic Disruption' },
  ],
  Electricity: [
    { id: 'power-outage', label: 'Power Outage' },
    { id: 'power-cable-issue', label: 'Electrical Cable Issue' },
    { id: 'power-transformer-issue', label: 'Transformer Issue' },
    { id: 'power-maintenance', label: 'Maintenance Work' },
  ],
  'Waste Management': [
    { id: 'waste-garbage-overflow', label: 'Garbage Overflow' },
    { id: 'waste-collection-delay', label: 'Collection Delay' },
    { id: 'waste-accumulation', label: 'Waste Accumulation' },
    { id: 'waste-route-blockage', label: 'Collection Route Blockage' },
  ],
};

export const findCategoryLabel = (department: Department, categoryId: string): string =>
  incidentCategories[department].find((category) => category.id === categoryId)?.label ??
  categoryId;
