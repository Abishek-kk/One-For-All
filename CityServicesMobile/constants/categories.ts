/**
 * TEMPORARY frontend category lists per department.
 * Update here (or replace with server data) without touching the UI.
 */
import type { Department } from '@/types/department';
import type { ReportCategory, ReportType } from '@/types/reports';

export const incidentCategories: Record<Department, ReportCategory[]> = {
  'Water Management': [
    { id: 'water-pipeline-leakage', label: 'Pipeline Leakage' },
    { id: 'water-supply-disruption', label: 'Water Supply Disruption' },
    { id: 'water-drainage-issue', label: 'Drainage Issue' },
    { id: 'water-contamination', label: 'Water Quality Concern' },
  ],
  'Roads & Traffic': [
    { id: 'roads-damage', label: 'Road Damage' },
    { id: 'roads-blockage', label: 'Road Blockage' },
    { id: 'roads-traffic-disruption', label: 'Traffic Disruption' },
    { id: 'roads-signal-fault', label: 'Traffic Signal Fault' },
  ],
  Electricity: [
    { id: 'power-outage', label: 'Power Outage' },
    { id: 'power-cable-issue', label: 'Electrical Cable Issue' },
    { id: 'power-transformer-issue', label: 'Transformer Issue' },
    { id: 'power-streetlight-fault', label: 'Streetlight Fault' },
  ],
  'Waste Management': [
    { id: 'waste-garbage-overflow', label: 'Garbage Overflow' },
    { id: 'waste-collection-delay', label: 'Collection Delay' },
    { id: 'waste-accumulation', label: 'Waste Accumulation' },
    { id: 'waste-route-blockage', label: 'Collection Route Blockage' },
  ],
};

export const plannedWorkCategories: Record<Department, ReportCategory[]> = {
  'Water Management': [
    { id: 'water-pipeline-maintenance', label: 'Pipeline Maintenance' },
    { id: 'water-valve-replacement', label: 'Valve Replacement' },
    { id: 'water-new-connection', label: 'New Connection' },
    { id: 'water-network-inspection', label: 'Network Inspection' },
  ],
  'Roads & Traffic': [
    { id: 'roads-excavation', label: 'Road Excavation' },
    { id: 'roads-resurfacing', label: 'Resurfacing' },
    { id: 'roads-marking', label: 'Road Marking' },
    { id: 'roads-signal-maintenance', label: 'Signal Maintenance' },
  ],
  Electricity: [
    { id: 'power-maintenance', label: 'Maintenance Work' },
    { id: 'power-cable-laying', label: 'Cable Laying' },
    { id: 'power-transformer-upgrade', label: 'Transformer Upgrade' },
    { id: 'power-streetlight-maintenance', label: 'Streetlight Maintenance' },
  ],
  'Waste Management': [
    { id: 'waste-route-change', label: 'Collection Route Change' },
    { id: 'waste-bin-installation', label: 'Bin Installation' },
    { id: 'waste-bulk-clearance', label: 'Bulk Waste Clearance' },
    { id: 'waste-drain-desilting', label: 'Drain Desilting' },
  ],
};

export const categoriesFor = (type: ReportType, department: Department): ReportCategory[] =>
  (type === 'planned' ? plannedWorkCategories : incidentCategories)[department];

export function findCategoryLabel(department: Department, categoryId: string): string {
  const all = [...incidentCategories[department], ...plannedWorkCategories[department]];
  return all.find((category) => category.id === categoryId)?.label ?? categoryId;
}
