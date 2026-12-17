import type { Department } from './department';

export type InformationState = 'verified' | 'unverified' | 'unavailable';

export interface AnalysisSource {
  name: string;
  /** ISO 8601. */
  timestamp: string;
  state: InformationState;
}

export interface ImpactAnalysis {
  id: string;
  incidentId: string;
  incidentTitle: string;
  /** Always true until a real analysis service exists. */
  isSample: true;
  summary: string;
  confidence: { level: 'low' | 'medium' | 'high'; score: number; note: string };
  sources: AnalysisSource[];
  affectedDepartments: { department: Department; reason: string }[];
  nearbyInfrastructure: { name: string; distance: string; state: InformationState }[];
  cascadingImpacts: { description: string; likelihood: 'possible' | 'likely' }[];
  safetyConcerns: string[];
  unknowns: { description: string; kind: 'unknown' | 'conflicting' }[];
  nextSteps: string[];
  /** ISO 8601. */
  generatedAt: string;
}
