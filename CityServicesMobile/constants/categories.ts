/**
 * TEMPORARY frontend category lists per department.
 * Update here (or replace with server data) without touching the UI.
 */
import type { Department } from '@/types/department';
import type { ReportCategory, ReportType } from '@/types/reports';

export const incidentCategories: Record<Department, ReportCategory[]> = {
  // Existing IDs are kept (stored reports and the server's classifier use them); labels
  // follow the department-specific reporting list.
  'Water Management': [
    { id: 'water-pipeline-leakage', label: 'Water Pipeline Leakage' },
    { id: 'water-pipeline-burst', label: 'Pipeline Burst' },
    { id: 'water-supply-disruption', label: 'Water Supply Interruption' },
    { id: 'water-low-pressure', label: 'Low Water Pressure' },
    { id: 'water-drainage-issue', label: 'Drainage Overflow' },
    { id: 'water-contamination', label: 'Water Contamination Report' },
  ],
  'Roads & Traffic': [
    { id: 'roads-damage', label: 'Road Damage' },
    { id: 'roads-pothole', label: 'Potholes' },
    { id: 'roads-blockage', label: 'Road Blockage' },
    { id: 'roads-traffic-disruption', label: 'Traffic Congestion' },
    { id: 'roads-signal-fault', label: 'Damaged Traffic Signals' },
    { id: 'roads-construction-issue', label: 'Road Construction Issues' },
  ],
  Electricity: [
    { id: 'power-outage', label: 'Power Outage' },
    { id: 'power-cable-issue', label: 'Damaged Electrical Cables' },
    { id: 'power-transformer-issue', label: 'Transformer Failure' },
    { id: 'power-exposed-wires', label: 'Exposed Electrical Wires' },
    { id: 'power-streetlight-fault', label: 'Streetlight Failure' },
  ],
  'Waste Management': [
    { id: 'waste-garbage-overflow', label: 'Overflowing Garbage Bins' },
    { id: 'waste-collection-delay', label: 'Missed Waste Collection' },
    { id: 'waste-illegal-dumping', label: 'Illegal Waste Dumping' },
    { id: 'waste-route-blockage', label: 'Blocked Waste Collection Routes' },
    { id: 'waste-accumulation', label: 'Waste Accumulation' },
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
