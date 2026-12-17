/**
 * PROTOTYPE SIMULATION of Urban ATC incident intelligence, for demos without the server.
 *
 * Runs on the device from the incident report alone, with simplified copies of the server's
 * deterministic rules (backend/app/intelligence: classification, cascade rules, risk points,
 * confidence). There is no Gemini call, no GIS search and no real infrastructure: affected
 * assets are generic simulated placeholders. Every result is marked `simulated: true` and the
 * app labels it "Simulated" everywhere it is shown.
 */
import { codeForDepartment } from '@/constants/intelligence';
import { findCategoryLabel } from '@/constants/categories';
import type {
  AffectedDepartment,
  CascadeImpact,
  ConfidenceLevel,
  ImpactStatus,
  IncidentAnalysis,
  IncidentAnalysisView,
  RecentAnalysisItem,
  RiskLevel,
  ServerDepartmentCode,
} from '@/types/intelligence';
import type { IncidentSubmission } from '@/types/reports';

/** The simulated analysis "runs" for this long after submission, to show the pending state. */
export const SIMULATED_ANALYSIS_MS = 6_000;
export const SIMULATION_MODEL = 'PROTOTYPE_SIMULATION';

const CATEGORY: Record<string, string> = {
  'water-pipeline-leakage': 'PIPELINE_LEAKAGE',
  'water-supply-disruption': 'WATER_SUPPLY_DISRUPTION',
  'water-drainage-issue': 'DRAINAGE_BLOCKAGE',
  'water-contamination': 'WATER_QUALITY_ISSUE',
  'roads-damage': 'ROAD_DAMAGE',
  'roads-blockage': 'TRAFFIC_DISRUPTION',
  'roads-traffic-disruption': 'TRAFFIC_DISRUPTION',
  'roads-signal-fault': 'TRAFFIC_SIGNAL_FAULT',
  'power-outage': 'POWER_DISRUPTION',
  'power-cable-issue': 'ELECTRICAL_INFRASTRUCTURE_DAMAGE',
  'power-transformer-issue': 'ELECTRICAL_INFRASTRUCTURE_DAMAGE',
  'power-streetlight-fault': 'STREETLIGHT_FAULT',
  'waste-garbage-overflow': 'WASTE_OVERFLOW',
  'waste-collection-delay': 'COLLECTION_DISRUPTION',
  'waste-accumulation': 'WASTE_OVERFLOW',
  'waste-route-blockage': 'COLLECTION_DISRUPTION',
};

interface Rule {
  id: string;
  from: ServerDepartmentCode;
  to: ServerDepartmentCode;
  asset: string;
  assetCategory: string;
  distance: number;
  /** Words in the report that make the knock-on effect plausible. */
  condition: string[];
  consequence: string;
  check: string;
}

/** Simplified copies of the server's cross-department rules (cascade.RULES). */
const RULES: Rule[] = [
  {
    id: 'WATER_TO_ROAD_SURFACE',
    from: 'WATER',
    to: 'ROADS_TRAFFIC',
    asset: 'Nearby road segment',
    assetCategory: 'ROAD',
    distance: 24,
    condition: ['road', 'flood', 'overflow', 'burst', 'leak', 'water on'],
    consequence: 'Water may damage the road surface and slow traffic.',
    check: 'Confirm on site whether water is reaching the carriageway.',
  },
  {
    id: 'WATER_TO_ELECTRICAL_EXPOSURE',
    from: 'WATER',
    to: 'ELECTRICITY',
    asset: 'Distribution transformer',
    assetCategory: 'TRANSFORMER',
    distance: 41,
    condition: ['transformer', 'electric', 'cable', 'pole', 'flood', 'spark'],
    consequence: 'Water near electrical equipment may cause faults or a safety hazard.',
    check: 'Ask Electricity to inspect the transformer for water ingress.',
  },
  {
    id: 'ROADWORK_TO_WATER_NETWORK',
    from: 'ROADS_TRAFFIC',
    to: 'WATER',
    asset: 'Water main under the road',
    assetCategory: 'PIPELINE',
    distance: 8,
    condition: ['dig', 'excavat', 'pothole', 'collapse', 'crack', 'sink'],
    consequence: 'Damage or digging may reach the water main below the road.',
    check: 'Check the water network map before any excavation.',
  },
  {
    id: 'ROADWORK_TO_POWER_CABLES',
    from: 'ROADS_TRAFFIC',
    to: 'ELECTRICITY',
    asset: 'Underground power cable',
    assetCategory: 'CABLE',
    distance: 12,
    condition: ['dig', 'excavat', 'collapse', 'cable', 'sink'],
    consequence: 'Underground cables may be exposed or cut.',
    check: 'Ask Electricity to confirm cable routes at the site.',
  },
  {
    id: 'POWER_TO_WATER_EQUIPMENT',
    from: 'ELECTRICITY',
    to: 'WATER',
    asset: 'Water pumping station',
    assetCategory: 'PUMPING_STATION',
    distance: 180,
    condition: ['outage', 'power', 'no electricity', 'trip', 'blackout', 'transformer'],
    consequence: 'A pumping station without power may reduce water supply.',
    check: 'Ask Water Management whether the pumping station has backup power.',
  },
  {
    id: 'POWER_TO_TRAFFIC_SIGNALS',
    from: 'ELECTRICITY',
    to: 'ROADS_TRAFFIC',
    asset: 'Traffic signal junction',
    assetCategory: 'TRAFFIC_SIGNAL',
    distance: 95,
    condition: ['outage', 'power', 'signal', 'blackout', 'junction'],
    consequence: 'Traffic signals without power may cause congestion at the junction.',
    check: 'Ask Roads & Traffic to check the signals and deploy traffic staff if needed.',
  },
  {
    id: 'WASTE_TO_DRAINAGE',
    from: 'WASTE_MANAGEMENT',
    to: 'WATER',
    asset: 'Storm water drain',
    assetCategory: 'DRAIN',
    distance: 15,
    condition: ['drain', 'block', 'overflow', 'rain', 'clog'],
    consequence: 'Waste may block drains and cause local flooding in rain.',
    check: 'Inspect the nearby drain inlet for blockage.',
  },
];

const EMERGENCY_WORDS = [
  'fire',
  'injur',
  'collapse',
  'explosion',
  'electrocut',
  'live wire',
  'gas',
];
const SEVERITY_POINTS: Record<string, number> = { critical: 3, high: 2, medium: 1, low: 0 };
const SITUATION_POINTS: Record<string, number> = { escalating: 2, ongoing: 1 };

const NEARBY_PLACE: Record<ServerDepartmentCode, { name: string; category: string }> = {
  WATER: { name: 'Government school', category: 'SCHOOL' },
  ROADS_TRAFFIC: { name: 'Bus terminus', category: 'TRANSPORT_HUB' },
  ELECTRICITY: { name: 'General hospital', category: 'HOSPITAL' },
  WASTE_MANAGEMENT: { name: 'Market', category: 'MARKET' },
};

const mentions = (text: string, words: string[]) => words.filter((w) => text.includes(w));

function entity(id: string, name: string, category: string): NonNullable<CascadeImpact['entity']> {
  return {
    entity_id: id,
    entity_type:
      category === 'SCHOOL' || category === 'HOSPITAL' ? 'PLACE' : 'INFRASTRUCTURE_ASSET',
    reference: id,
    name: `${name} (simulated)`,
    category,
    data_source: 'SIMULATED',
    verification_status: 'UNVERIFIED',
    reliability_status: 'SIMULATED',
    simulated: true,
  };
}

function analyse(report: IncidentSubmission): IncidentAnalysis {
  const primary = codeForDepartment[report.department];
  const category = CATEGORY[report.categoryId] ?? 'UNKNOWN';
  const categoryLabel = findCategoryLabel(report.department, report.categoryId);
  const text = `${report.title} ${report.description}`.toLowerCase();
  const hasGps = report.evidence?.latitude != null;
  const number = report.id;
  const impacts: CascadeImpact[] = [];

  // Direct: a simulated place near the incident.
  const place = NEARBY_PLACE[primary];
  impacts.push({
    impact_id: '',
    order: 1,
    status: 'UNVERIFIED',
    confidence_level: 'LOW',
    source: 'GIS',
    rule_id: null,
    department: primary,
    entity: entity(`SIM-PLACE-${primary}`, place.name, place.category),
    relationship: 'NEAR',
    basis: 'SIMULATED',
    distance_meters: 320,
    path: [number, `SIM-PLACE-${primary}`],
    evidence: ['Simulated place within 500 m of the reported location.'],
    explanation: `${place.name} is near the incident; access or services there may be affected.`,
    verification_action: null,
  });

  // Knock-on: cross-department rules for the primary department.
  for (const rule of RULES.filter((r) => r.from === primary)) {
    const found = mentions(text, rule.condition);
    const status: ImpactStatus = found.length ? 'UNVERIFIED' : 'UNKNOWN';
    const ref = `SIM-${rule.to}-${rule.assetCategory}`;
    impacts.push({
      impact_id: '',
      order: 2,
      status,
      confidence_level: found.length ? 'LOW' : 'INSUFFICIENT_DATA',
      source: 'RULE',
      rule_id: rule.id,
      department: rule.to,
      entity: entity(ref, rule.asset, rule.assetCategory),
      relationship: null,
      basis: 'SIMULATED',
      distance_meters: rule.distance,
      path: [number, ref],
      evidence: [
        `Simulated ${rule.asset.toLowerCase()} about ${rule.distance} m away.`,
        found.length
          ? `The report mentions: ${found.join(', ')}.`
          : 'The report does not mention the condition this depends on.',
      ],
      explanation: rule.consequence,
      verification_action: rule.check,
    });
  }
  impacts.forEach((impact, index) => {
    impact.impact_id = `I${String(index + 1).padStart(3, '0')}`;
  });

  const affected: AffectedDepartment[] = [];
  for (const impact of impacts) {
    if (!impact.department || impact.department === primary) continue;
    const entry = affected.find((a) => a.department === impact.department);
    if (entry) entry.impact_ids.push(impact.impact_id);
    else
      affected.push({
        department: impact.department,
        status: impact.status,
        impact_ids: [impact.impact_id],
        sources: [impact.source],
      });
  }

  // Risk: the server's point rules.
  const breakdown: { rule: string; points: number; detail: string }[] = [];
  const add = (rule: string, points: number, detail: string) => {
    if (points) breakdown.push({ rule, points, detail });
  };
  add('severity', SEVERITY_POINTS[report.severity] ?? 0, `Reported severity ${report.severity}.`);
  const others = affected.filter((a) => a.status !== 'UNKNOWN').map((a) => a.department);
  add(
    'other_departments',
    Math.min(others.length, 3),
    `Other departments possibly affected: ${others.join(', ')}.`,
  );
  if (place.category === 'HOSPITAL') add('critical_facilities', 2, `Nearby: ${place.name}.`);
  if (place.category === 'SCHOOL') add('critical_facilities', 1, `Nearby: ${place.name}.`);
  add(
    'time_sensitivity',
    SITUATION_POINTS[report.situation] ?? 0,
    `Situation reported as ${report.situation}.`,
  );
  const emergency = mentions(text, EMERGENCY_WORDS);
  add('emergency_words', emergency.length ? 3 : 0, `The report mentions: ${emergency.join(', ')}.`);
  const points = breakdown.reduce((sum, p) => sum + p.points, 0);
  let level: RiskLevel =
    points >= 8 ? 'CRITICAL' : points >= 5 ? 'HIGH' : points >= 3 ? 'MEDIUM' : 'LOW';
  const floors: string[] = [];
  if (
    (report.severity === 'critical' || emergency.length) &&
    (level === 'LOW' || level === 'MEDIUM')
  ) {
    level = 'HIGH';
    floors.push('Raised to HIGH: critical severity or emergency words in the report.');
  }
  const review = level === 'CRITICAL' || report.severity === 'critical' || emergency.length > 0;

  // Confidence: heuristic; capped at LOW because every asset is simulated.
  const completeness =
    (report.description.length >= 40 ? 0.4 : 0.2) +
    (report.photoCount > 0 ? 0.3 : 0) +
    (hasGps ? 0.3 : 0);
  const score =
    Math.round(
      (0.25 * completeness + 0.2 * 0.3 + 0.2 * 0.2 + 0.15 * 0.3 + 0.1 * 1 + 0.1 * 0.3) * 100,
    ) / 100;
  const confidence: ConfidenceLevel = hasGps ? 'LOW' : 'INSUFFICIENT_DATA';
  const provisional = true;

  const missing = [
    ...(report.photoCount ? [] : ['Photos of the incident']),
    ...(hasGps ? [] : ['GPS location of the incident']),
    'On-site verification of the incident',
    'Official records for assets shown only as SIMULATED data',
    ...impacts
      .filter((i) => i.status === 'UNKNOWN')
      .map((i) => `[${i.impact_id}] Unknown: ${i.explanation}`),
  ];

  const actions: IncidentAnalysis['recommended_verification_actions'] = [];
  if (review)
    actions.push({
      action: 'Escalate for immediate human review by the duty officer.',
      source: 'RULE',
      impact_id: null,
      reason: `${level} risk from ${points} rule point(s).`,
      evidence: breakdown.map((p) => p.detail),
    });
  actions.push({
    action: 'Verify the incident on site (location, extent, photos).',
    source: 'RULE',
    impact_id: null,
    reason: 'The incident report is UNVERIFIED, not verified.',
    evidence: ['Field report from a technician; not yet verified by a supervisor.'],
  });
  for (const impact of impacts) {
    if (impact.verification_action)
      actions.push({
        action: impact.verification_action,
        source: 'RULE',
        impact_id: impact.impact_id,
        reason: `${impact.status} impact: ${impact.explanation}`,
        evidence: impact.evidence,
      });
  }

  const consequences = impacts.filter((i) => i.status !== 'UNKNOWN').map((i) => i.explanation);
  const counts = (s: ImpactStatus) => impacts.filter((i) => i.status === s).length;
  const explanation =
    `Category ${category} (from the reported category). ${impacts.length} possible impact(s): ` +
    `${counts('CONFIRMED')} confirmed, ${counts('POTENTIAL')} potential, ${counts('UNVERIFIED')} unverified, ` +
    `${counts('UNKNOWN')} unknown. ${level} risk from ${points} rule point(s). ` +
    `Confidence ${confidence} (heuristic score ${score}, not a probability).`;
  const at = new Date(new Date(report.submittedAt).getTime() + SIMULATED_ANALYSIS_MS).toISOString();
  const byStatus = (s: ImpactStatus) => impacts.filter((i) => i.status === s);

  return {
    analysis_id: `SIM-${report.id}`,
    incident_id: report.id,
    incident_number: report.id,
    analyzed_at: at,
    detected_category: category,
    category_source: category === 'UNKNOWN' ? 'NONE' : 'INCIDENT_TYPE',
    classification: {
      category,
      department: primary,
      source: 'INCIDENT_TYPE',
      matched_keywords: [],
      explanation: `Reported category "${categoryLabel}".`,
      notes: [],
    },
    primary_department: primary,
    affected_departments: affected,
    confirmed_impacts: byStatus('CONFIRMED'),
    potential_impacts: byStatus('POTENTIAL'),
    unverified_impacts: byStatus('UNVERIFIED'),
    unknown_impacts: byStatus('UNKNOWN'),
    risk_level: level,
    risk: {
      level,
      points,
      breakdown,
      floors_applied: floors,
      emergency_indicators: emergency,
      provisional,
      requires_immediate_human_review: review,
      explanation:
        `${level} risk from ${points} rule point(s): ${breakdown.map((p) => p.detail).join('; ')}` +
        ' Provisional: evidence is weak, so the level must be confirmed.',
      note: 'Simulated advisory assessment for the prototype. No operational decision is taken.',
    },
    confidence_level: confidence,
    heuristic_confidence_score: score,
    confidence: {
      level: confidence,
      heuristic_score: score,
      score_label: 'Prototype heuristic score',
      factors: {},
      reasons: [
        'Every nearby asset is SIMULATED data, so confidence is capped at LOW.',
        hasGps ? 'GPS location attached.' : 'No GPS location attached.',
        report.photoCount ? `${report.photoCount} photo(s) attached (not analysed).` : 'No photos.',
      ],
    },
    requires_immediate_human_review: review,
    evidence: [
      {
        type: 'INCIDENT_REPORT',
        source: 'FIELD_REPORT',
        detail: `Reported severity ${report.severity}; reliability UNVERIFIED (field report).`,
      },
      ...impacts
        .filter((i) => i.status !== 'UNKNOWN')
        .map((i) => ({
          type: i.source,
          source: 'SIMULATED',
          detail: `[${i.impact_id}] ${i.evidence.join(' ')}`,
        })),
    ],
    missing_information: missing.map((item) => ({ item, source: 'RULE' as const })),
    recommended_verification_actions: actions,
    explanation,
    ai_interpretation: {
      status: 'SIMULATED',
      label:
        'Simulated interpretation for the prototype, built from the report text by fixed templates. ' +
        'Not generated by Gemini and not verified.',
      model_name: SIMULATION_MODEL,
      reused_from_analysis_id: null,
      error: null,
      result: {
        detected_problem: `${categoryLabel} reported in ${report.department}: ${report.title}.`,
        primary_department: primary,
        incident_category: category,
        possible_affected_departments: others,
        keywords: mentions(
          text,
          RULES.flatMap((r) => r.condition),
        ).slice(0, 6),
        mentioned_affected_services: [],
        potential_consequences: consequences,
        missing_information: [],
        clarification_questions: [],
      },
      notes: [],
    },
    analysis_status: 'COMPLETED',
    model_name: SIMULATION_MODEL,
    requested_by: null,
    created_at: at,
    review: { status: 'PENDING_REVIEW', reviewed_at: null, reviewed_category: null, notes: null },
  };
}

function isPending(report: IncidentSubmission, now: number) {
  return now - new Date(report.submittedAt).getTime() < SIMULATED_ANALYSIS_MS;
}

export function simulatedView(report: IncidentSubmission, now = Date.now()): IncidentAnalysisView {
  const pending = isPending(report, now);
  return {
    incident: {
      id: report.id,
      incident_number: report.id,
      title: report.title,
      description: report.description,
      incident_type: report.categoryId,
      department: {
        id: codeForDepartment[report.department],
        code: codeForDepartment[report.department],
        name: report.department,
      },
      status: 'REPORTED',
      severity: report.severity,
      situation: report.situation,
      location_description: report.evidence?.address ?? null,
      latitude: report.evidence?.latitude ?? 0,
      longitude: report.evidence?.longitude ?? 0,
      reported_at: report.submittedAt,
      updated_at: report.submittedAt,
    },
    state: pending ? 'PENDING' : 'COMPLETED',
    message: pending
      ? 'Simulating the Urban ATC analysis of this incident…'
      : 'Simulated analysis complete (prototype demo, not from the Urban ATC server).',
    analysis: pending ? null : analyse(report),
    last_event_at: report.submittedAt,
    can_request_analysis: false,
    poll_after_seconds: pending ? 2 : null,
    simulated: true,
  };
}

export function simulatedRecentItem(
  report: IncidentSubmission,
  now = Date.now(),
): RecentAnalysisItem {
  const view = simulatedView(report, now);
  const analysis = view.analysis;
  return {
    incident_id: report.id,
    incident_number: report.id,
    title: report.title,
    department: codeForDepartment[report.department],
    incident_status: 'REPORTED',
    state: analysis ? 'COMPLETED' : 'PENDING',
    analysis_id: analysis?.analysis_id ?? null,
    analysis_status: analysis ? 'COMPLETED' : null,
    ai_status: analysis ? 'SIMULATED' : null,
    review_status: analysis ? 'PENDING_REVIEW' : null,
    risk_level: analysis?.risk_level ?? null,
    confidence_level: analysis?.confidence_level ?? null,
    requires_immediate_human_review: analysis?.requires_immediate_human_review ?? null,
    affected_departments: analysis
      ? [
          analysis.primary_department,
          ...analysis.affected_departments
            .filter((d) => d.status !== 'UNKNOWN')
            .map((d) => d.department),
        ]
      : [],
    updated_at: analysis?.created_at ?? report.submittedAt,
    simulated: true,
  };
}
