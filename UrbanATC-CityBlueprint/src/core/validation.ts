/**
 * Dataset validator. Pure TypeScript + Turf.js, used by:
 *   - `npm run validate` (scripts/validate.ts), which writes reports/validation-report.{json,md};
 *   - the browser, which validates the loaded dataset and every imported file before use.
 *
 * Nothing is silently ignored: every problem becomes an issue with a code, the check it belongs
 * to, the layer and the feature ID.
 */
import { booleanPointInPolygon, point, pointToLineDistance, polygonToLine } from '@turf/turf';
import type { Feature, FeatureCollection, LineString, MultiLineString, Polygon, Position } from 'geojson';
import type { DataDictionary, FeatureTypeDefinition, LayerMetadataFile, PropertyDefinition } from './types';

export type IssueCode =
  | 'invalid_geojson'
  | 'invalid_geometry'
  | 'missing_id'
  | 'duplicate_id'
  | 'unknown_feature_type'
  | 'wrong_layer'
  | 'missing_property'
  | 'invalid_property'
  | 'not_simulated'
  | 'broken_reference'
  | 'asymmetric_reference'
  | 'topology_mismatch'
  | 'out_of_boundary'
  | 'crs_mismatch'
  | 'duplicate_feature'
  | 'disconnected_network';

export type CheckId =
  | 'geojson_valid'
  | 'unique_ids'
  | 'within_boundary'
  | 'required_properties'
  | 'references'
  | 'road_topology'
  | 'water_network'
  | 'electricity_network'
  | 'crs'
  | 'no_duplicates'
  | 'provenance'
  | 'connectivity';

export const CHECKS: { id: CheckId; title: string }[] = [
  { id: 'geojson_valid', title: 'Every GeoJSON file and geometry is valid' },
  { id: 'unique_ids', title: 'Every feature has a unique ID' },
  { id: 'within_boundary', title: 'Every feature lies within the city boundary' },
  { id: 'required_properties', title: 'Every feature has its required properties with valid values' },
  { id: 'references', title: 'Every reference points to an existing feature of the right type' },
  { id: 'road_topology', title: 'Road segments connect to their junctions' },
  { id: 'water_network', title: 'Water pipeline connections are valid' },
  { id: 'electricity_network', title: 'Electricity network connections are valid' },
  { id: 'crs', title: 'All layers use the same coordinate reference system (EPSG:4326)' },
  { id: 'no_duplicates', title: 'No unintended duplicate features' },
  { id: 'provenance', title: 'Every generated feature is labelled data_source: simulated' },
  { id: 'connectivity', title: 'Road, water and electricity networks are each one connected network' },
];

export interface ValidationIssue {
  severity: 'error' | 'warning';
  code: IssueCode;
  check: CheckId;
  layerId: string;
  featureId?: string;
  message: string;
}

export interface LayerSummary {
  layerId: string;
  file: string;
  featureCount: number;
  invalidFeatures: number;
  missingProperties: number;
  brokenReferences: number;
  duplicateIds: number;
  outOfBoundary: number;
  duplicateFeatures: number;
  topologyErrors: number;
  errors: number;
  warnings: number;
}

export interface CheckResult {
  id: CheckId;
  title: string;
  passed: boolean;
  errors: number;
  warnings: number;
}

export interface ValidationReport {
  datasetId: string;
  datasetVersion: string;
  validatedAt: string;
  crs: string;
  passed: boolean;
  totals: { layers: number; features: number; errors: number; warnings: number };
  checks: CheckResult[];
  layers: LayerSummary[];
  issues: ValidationIssue[];
}

export interface DatasetLayerInput {
  id: string;
  file: string;
  /** The parsed file contents (validated here, so typed as unknown). */
  data: unknown;
}

export interface ValidateOptions {
  dictionary: DataDictionary;
  layerMetadata?: LayerMetadataFile;
  /** Only report issues for features of these layers; the rest still serve as reference targets. */
  onlyLayers?: string[];
  /** Require data_source "simulated" on every feature (true for the generated dataset). */
  requireSimulated?: boolean;
  /** Unknown feature types are errors unless this is set (imports may add their own types). */
  allowUnknownFeatureTypes?: boolean;
  /** Distance outside the boundary still accepted, for floating-point rounding. */
  boundaryToleranceM?: number;
  /** Fixed timestamp for reproducible reports. */
  now?: string;
}

const GEOMETRY_TYPES = new Set(['Point', 'LineString', 'MultiLineString', 'Polygon', 'MultiPolygon']);
const ACCEPTED_CRS = ['urn:ogc:def:crs:OGC:1.3:CRS84', 'urn:ogc:def:crs:EPSG::4326', 'EPSG:4326'];
const NODE_MATCH_TOLERANCE_M = 0.5;

const CODE_TO_CHECK: Record<IssueCode, CheckId> = {
  invalid_geojson: 'geojson_valid',
  invalid_geometry: 'geojson_valid',
  missing_id: 'unique_ids',
  duplicate_id: 'unique_ids',
  unknown_feature_type: 'required_properties',
  wrong_layer: 'required_properties',
  missing_property: 'required_properties',
  invalid_property: 'required_properties',
  not_simulated: 'provenance',
  broken_reference: 'references',
  asymmetric_reference: 'references',
  topology_mismatch: 'road_topology', // replaced per feature type, see topologyCheck()
  out_of_boundary: 'within_boundary',
  crs_mismatch: 'crs',
  duplicate_feature: 'no_duplicates',
  disconnected_network: 'connectivity',
};

type AnyFeature = Feature & { properties: Record<string, unknown> };

interface IndexedFeature {
  feature: AnyFeature;
  layerId: string;
  featureType: string;
}

/** All positions of a geometry, flattened. */
export function geometryPositions(geometry: Feature['geometry']): Position[] {
  if (!geometry) return [];
  switch (geometry.type) {
    case 'Point':
      return [geometry.coordinates];
    case 'MultiPoint':
    case 'LineString':
      return geometry.coordinates;
    case 'MultiLineString':
    case 'Polygon':
      return geometry.coordinates.flat();
    case 'MultiPolygon':
      return geometry.coordinates.flat(2);
    case 'GeometryCollection':
      return geometry.geometries.flatMap(geometryPositions);
  }
}

function isPosition(p: unknown): p is Position {
  return (
    Array.isArray(p) &&
    (p.length === 2 || p.length === 3) &&
    p.every((n) => typeof n === 'number' && Number.isFinite(n)) &&
    p[0] >= -180 && p[0] <= 180 && p[1] >= -90 && p[1] <= 90
  );
}

function samePosition(a: Position, b: Position): boolean {
  return a[0] === b[0] && a[1] === b[1];
}

/** Returns a description of what is wrong with the geometry, or null when it is valid. */
export function geometryProblem(geometry: unknown): string | null {
  if (!geometry || typeof geometry !== 'object') return 'missing geometry';
  const g = geometry as { type?: unknown; coordinates?: unknown };
  if (typeof g.type !== 'string' || !GEOMETRY_TYPES.has(g.type)) return `unsupported geometry type ${String(g.type)}`;
  const c = g.coordinates;
  const line = (l: unknown): string | null => {
    if (!Array.isArray(l) || l.length < 2) return 'a line needs at least 2 positions';
    if (!l.every(isPosition)) return 'a line has a non-WGS84 or non-numeric position';
    return null;
  };
  const ring = (r: unknown): string | null => {
    if (!Array.isArray(r) || r.length < 4) return 'a polygon ring needs at least 4 positions';
    if (!r.every(isPosition)) return 'a ring has a non-WGS84 or non-numeric position';
    if (!samePosition(r[0], r[r.length - 1])) return 'a polygon ring is not closed';
    return null;
  };
  const polygon = (p: unknown): string | null => {
    if (!Array.isArray(p) || p.length === 0) return 'a polygon needs at least one ring';
    for (const r of p) {
      const problem = ring(r);
      if (problem) return problem;
    }
    return null;
  };
  switch (g.type) {
    case 'Point':
      return isPosition(c) ? null : 'point position is not a valid WGS84 longitude/latitude';
    case 'LineString':
      return line(c);
    case 'MultiLineString':
      if (!Array.isArray(c) || c.length === 0) return 'empty MultiLineString';
      for (const l of c) {
        const problem = line(l);
        if (problem) return problem;
      }
      return null;
    case 'Polygon':
      return polygon(c);
    case 'MultiPolygon':
      if (!Array.isArray(c) || c.length === 0) return 'empty MultiPolygon';
      for (const p of c) {
        const problem = polygon(p);
        if (problem) return problem;
      }
      return null;
  }
  return null;
}

function typeProblem(def: PropertyDefinition, value: unknown): string | null {
  switch (def.type) {
    case 'string':
      if (typeof value !== 'string' || value.length === 0) return 'must be a non-empty string';
      if (def.enum && !def.enum.includes(value)) return `"${value}" is not one of ${def.enum.join(', ')}`;
      return null;
    case 'number':
      return typeof value === 'number' && Number.isFinite(value) ? null : 'must be a number';
    case 'integer':
      return Number.isInteger(value) ? null : 'must be an integer';
    case 'boolean':
      return typeof value === 'boolean' ? null : 'must be true or false';
    case 'string[]':
      return Array.isArray(value) && value.every((v) => typeof v === 'string') ? null : 'must be a list of strings';
    case 'date':
      return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) ? null : 'must be a date YYYY-MM-DD';
    case 'object':
      return value && typeof value === 'object' && !Array.isArray(value) ? null : 'must be an object';
  }
}

function distanceM(a: Position, b: Position): number {
  const lat = ((a[1] + b[1]) / 2) * (Math.PI / 180);
  const dx = (a[0] - b[0]) * 111_320 * Math.cos(lat);
  const dy = (a[1] - b[1]) * 110_574;
  return Math.hypot(dx, dy);
}

function topologyCheck(featureType: string): CheckId {
  if (featureType === 'road_segment') return 'road_topology';
  if (featureType === 'water_pipeline') return 'water_network';
  if (featureType === 'power_line') return 'electricity_network';
  return 'references';
}

export function validateDataset(layers: DatasetLayerInput[], options: ValidateOptions): ValidationReport {
  const {
    dictionary,
    layerMetadata,
    onlyLayers,
    requireSimulated = true,
    allowUnknownFeatureTypes = false,
    boundaryToleranceM = 0.5,
  } = options;
  const issues: ValidationIssue[] = [];
  const focus = onlyLayers ? new Set(onlyLayers) : null;
  const inFocus = (layerId: string) => !focus || focus.has(layerId);

  const add = (issue: Omit<ValidationIssue, 'check'> & { check?: CheckId }) => {
    if (!inFocus(issue.layerId)) return;
    issues.push({ ...issue, check: issue.check ?? CODE_TO_CHECK[issue.code] });
  };

  const types = new Map<string, FeatureTypeDefinition>(dictionary.feature_types.map((t) => [t.feature_type, t]));
  const summaries = new Map<string, LayerSummary>();
  const index = new Map<string, IndexedFeature>();
  const all: IndexedFeature[] = [];

  /* 1. Structure, IDs, geometry ---------------------------------------------------------- */
  for (const layer of layers) {
    const summary: LayerSummary = {
      layerId: layer.id, file: layer.file, featureCount: 0, invalidFeatures: 0, missingProperties: 0,
      brokenReferences: 0, duplicateIds: 0, outOfBoundary: 0, duplicateFeatures: 0, topologyErrors: 0,
      errors: 0, warnings: 0,
    };
    summaries.set(layer.id, summary);
    const fc = layer.data as Partial<FeatureCollection> & { crs?: { properties?: { name?: string } } };
    if (!fc || typeof fc !== 'object' || fc.type !== 'FeatureCollection' || !Array.isArray(fc.features)) {
      add({ severity: 'error', code: 'invalid_geojson', layerId: layer.id, message: `${layer.file} is not a GeoJSON FeatureCollection` });
      continue;
    }
    if (fc.crs) {
      const name = fc.crs.properties?.name;
      if (!name || !ACCEPTED_CRS.includes(name)) {
        add({ severity: 'error', code: 'crs_mismatch', layerId: layer.id, message: `${layer.file} declares CRS ${name ?? 'unknown'}; only WGS84 (EPSG:4326) is allowed` });
      }
    }
    summary.featureCount = fc.features.length;
    fc.features.forEach((raw, i) => {
      const f = raw as Partial<AnyFeature>;
      if (!f || f.type !== 'Feature' || !f.properties || typeof f.properties !== 'object') {
        add({ severity: 'error', code: 'invalid_geojson', layerId: layer.id, message: `feature #${i} is not a GeoJSON Feature with properties` });
        return;
      }
      const id = f.properties.id;
      if (typeof id !== 'string' || id.length === 0) {
        add({ severity: 'error', code: 'missing_id', layerId: layer.id, message: `feature #${i} has no id` });
        return;
      }
      if (f.id !== undefined && f.id !== id) {
        add({ severity: 'warning', code: 'invalid_property', layerId: layer.id, featureId: id, message: `top-level id "${String(f.id)}" differs from properties.id` });
      }
      const problem = geometryProblem(f.geometry);
      if (problem) {
        add({ severity: 'error', code: 'invalid_geometry', layerId: layer.id, featureId: id, message: problem });
        return;
      }
      const featureType = typeof f.properties.feature_type === 'string' ? f.properties.feature_type : '';
      const entry: IndexedFeature = { feature: f as AnyFeature, layerId: layer.id, featureType };
      const existing = index.get(id);
      if (existing) {
        add({ severity: 'error', code: 'duplicate_id', layerId: layer.id, featureId: id, message: `id ${id} is also used in layer ${existing.layerId}` });
      } else {
        index.set(id, entry);
      }
      all.push(entry);
    });
  }

  /* 2. CRS declared in the layer metadata -------------------------------------------------- */
  if (layerMetadata) {
    if (layerMetadata.crs !== 'EPSG:4326') {
      add({ severity: 'error', code: 'crs_mismatch', layerId: 'metadata', message: `dataset CRS is ${layerMetadata.crs}` });
    }
    for (const m of layerMetadata.layers) {
      if (m.crs !== 'EPSG:4326') add({ severity: 'error', code: 'crs_mismatch', layerId: m.id, message: `layer metadata declares CRS ${m.crs}` });
    }
  }

  /* 3. Properties ---------------------------------------------------------------------------- */
  for (const { feature, layerId, featureType } of all) {
    const props = feature.properties;
    const id = String(props.id);
    const def = types.get(featureType);
    if (!def) {
      add({
        severity: allowUnknownFeatureTypes ? 'warning' : 'error', code: 'unknown_feature_type', layerId, featureId: id,
        message: featureType ? `feature type "${featureType}" is not in the data dictionary` : 'feature_type is missing',
      });
    } else {
      if (!layerId.startsWith('imported:') && def.layer !== layerId) {
        add({ severity: 'error', code: 'wrong_layer', layerId, featureId: id, message: `${featureType} belongs in layer ${def.layer}` });
      }
      if (!def.geometry.includes(feature.geometry.type as never)) {
        add({ severity: 'error', code: 'invalid_geometry', layerId, featureId: id, message: `${featureType} must be ${def.geometry.join(' or ')}, not ${feature.geometry.type}` });
      }
    }
    const defs = [...dictionary.common_properties, ...(def?.properties ?? [])];
    for (const p of defs) {
      const value = props[p.name];
      if (value === undefined || value === null) {
        if (p.required) add({ severity: 'error', code: 'missing_property', layerId, featureId: id, message: `missing required property ${p.name}` });
        continue;
      }
      const problem = typeProblem(p, value);
      if (problem) add({ severity: 'error', code: 'invalid_property', layerId, featureId: id, message: `${p.name} ${problem}` });
    }
    if (requireSimulated && props.data_source !== 'simulated' && !layerId.startsWith('imported:')) {
      add({ severity: 'error', code: 'not_simulated', layerId, featureId: id, message: `data_source is "${String(props.data_source)}"; generated features must be "simulated"` });
    }
  }

  /* 4. References and symmetric references --------------------------------------------------- */
  const refDefs = (featureType: string) =>
    [...dictionary.common_properties, ...(types.get(featureType)?.properties ?? [])].filter((p) => p.references);
  for (const { feature, layerId, featureType } of all) {
    const props = feature.properties;
    const id = String(props.id);
    for (const p of refDefs(featureType)) {
      const raw = props[p.name];
      if (raw === undefined || raw === null) continue;
      const values = Array.isArray(raw) ? raw : [raw];
      for (const v of values) {
        if (typeof v !== 'string') continue;
        const target = index.get(v);
        if (!target) {
          add({ severity: 'error', code: 'broken_reference', layerId, featureId: id, message: `${p.name} → ${v} does not exist` });
          continue;
        }
        if (p.references !== '*' && !p.references!.includes(target.featureType)) {
          add({ severity: 'error', code: 'broken_reference', layerId, featureId: id, message: `${p.name} → ${v} is a ${target.featureType}, expected ${(p.references as string[]).join(' / ')}` });
          continue;
        }
        if (p.symmetric) {
          const back = target.feature.properties[p.name];
          if (!Array.isArray(back) || !back.includes(id)) {
            add({ severity: 'error', code: 'asymmetric_reference', layerId, featureId: id, message: `${p.name} lists ${v}, but ${v} does not list ${id}` });
          }
        }
      }
    }
  }

  /* 5. Network topology: line ends sit on their nodes, nodes list their lines --------------- */
  for (const def of dictionary.feature_types) {
    const rule = def.topology;
    if (!rule) continue;
    const check = topologyCheck(def.feature_type);
    const lines = all.filter((e) => e.featureType === def.feature_type);
    const startRef = def.properties.find((p) => p.name === rule.startField);
    const nodeTypes = new Set(Array.isArray(startRef?.references) ? startRef.references : []);
    for (const { feature, layerId } of lines) {
      const id = String(feature.properties.id);
      const coords = geometryPositions(feature.geometry);
      if (coords.length < 2) continue;
      const ends: [string, Position][] = [
        [rule.startField, coords[0]],
        [rule.endField, coords[coords.length - 1]],
      ];
      for (const [field, pos] of ends) {
        const nodeId = feature.properties[field];
        if (typeof nodeId !== 'string') continue;
        const node = index.get(nodeId);
        if (!node) continue; // reported as broken_reference
        const g = node.feature.geometry;
        let ok: boolean;
        if (g.type === 'Point') {
          ok = distanceM(g.coordinates, pos) <= NODE_MATCH_TOLERANCE_M;
        } else if (g.type === 'Polygon') {
          const poly = g as Polygon;
          ok =
            booleanPointInPolygon(pos, poly) ||
            pointToLineDistance(pos, polygonToLine(poly) as any, { units: 'meters' }) <= NODE_MATCH_TOLERANCE_M;
        } else {
          ok = false;
        }
        if (!ok) {
          add({ severity: 'error', code: 'topology_mismatch', check, layerId, featureId: id, message: `${field} ${nodeId} is not at the line's ${field === rule.startField ? 'first' : 'last'} vertex` });
        }
        if (rule.nodeListField) {
          const list = node.feature.properties[rule.nodeListField];
          if (Array.isArray(list) && !list.includes(id)) {
            add({ severity: 'error', code: 'topology_mismatch', check, layerId, featureId: id, message: `node ${nodeId} does not list ${id} in ${rule.nodeListField}` });
          }
        }
      }
    }
    // Reverse direction: each line a node lists must start or end at that node.
    if (rule.nodeListField) {
      for (const { feature, layerId, featureType } of all) {
        if (!nodeTypes.has(featureType)) continue;
        const list = feature.properties[rule.nodeListField];
        if (!Array.isArray(list)) continue;
        const nodeId = String(feature.properties.id);
        for (const lineId of list) {
          const line = index.get(String(lineId));
          if (!line || line.featureType !== def.feature_type) continue;
          const p = line.feature.properties;
          if (p[rule.startField] !== nodeId && p[rule.endField] !== nodeId) {
            add({ severity: 'error', code: 'topology_mismatch', check, layerId, featureId: nodeId, message: `lists ${lineId}, which neither starts nor ends here` });
          }
        }
      }
    }
  }

  /* 5b. Each network forms one connected graph ------------------------------------------- */
  for (const def of dictionary.feature_types) {
    const rule = def.topology;
    if (!rule) continue;
    const lines = all.filter((e) => e.featureType === def.feature_type);
    if (lines.length === 0) continue;
    const parent = new Map<string, string>();
    const find = (x: string): string => {
      let r = x;
      while (parent.get(r) !== r) r = parent.get(r)!;
      parent.set(x, r);
      return r;
    };
    const touch = (x: string) => {
      if (!parent.has(x)) parent.set(x, x);
    };
    for (const { feature } of lines) {
      const a = feature.properties[rule.startField];
      const b = feature.properties[rule.endField];
      if (typeof a !== 'string' || typeof b !== 'string') continue;
      touch(a);
      touch(b);
      parent.set(find(a), find(b));
    }
    const sizes = new Map<string, number>();
    for (const k of parent.keys()) sizes.set(find(k), (sizes.get(find(k)) ?? 0) + 1);
    if (sizes.size > 1) {
      const sorted = [...sizes.values()].sort((x, y) => y - x);
      add({
        severity: 'warning', code: 'disconnected_network', layerId: def.layer,
        message: `${def.label} network has ${sizes.size} separate parts (node counts ${sorted.slice(0, 5).join(', ')}${sorted.length > 5 ? ', …' : ''})`,
      });
    }
  }

  /* 6. Inside the city boundary -------------------------------------------------------------- */
  const boundary = all.find((e) => e.featureType === 'city_boundary');
  if (!boundary) {
    add({ severity: 'error', code: 'out_of_boundary', layerId: 'city-boundary', message: 'no city_boundary feature found; containment cannot be checked' });
  } else {
    const poly = boundary.feature.geometry as Polygon;
    const outline = polygonToLine(poly) as Feature<LineString | MultiLineString>;
    for (const { feature, layerId, featureType } of all) {
      if (featureType === 'city_boundary' || !inFocus(layerId)) continue;
      let outside = 0;
      let worst = 0;
      for (const pos of geometryPositions(feature.geometry)) {
        if (booleanPointInPolygon(pos, poly)) continue;
        const d = pointToLineDistance(point(pos), outline as any, { units: 'meters' });
        if (d > boundaryToleranceM) {
          outside += 1;
          worst = Math.max(worst, d);
        }
      }
      if (outside > 0) {
        add({ severity: 'error', code: 'out_of_boundary', layerId, featureId: String(feature.properties.id), message: `${outside} vertex(es) outside the city boundary (up to ${worst.toFixed(1)} m)` });
      }
    }
  }

  /* 7. Duplicate features (same type and identical geometry) ------------------------------- */
  const seen = new Map<string, string>();
  for (const { feature, layerId, featureType } of all) {
    const key = `${featureType}|${JSON.stringify('coordinates' in feature.geometry ? feature.geometry.coordinates : feature.geometry)}`;
    const id = String(feature.properties.id);
    const first = seen.get(key);
    if (first) {
      add({ severity: 'error', code: 'duplicate_feature', layerId, featureId: id, message: `same type and geometry as ${first}` });
    } else {
      seen.set(key, id);
    }
  }

  /* Summaries -------------------------------------------------------------------------------- */
  const byFeature = new Map<string, Set<string>>();
  for (const issue of issues) {
    const s = summaries.get(issue.layerId);
    if (!s) continue;
    if (issue.severity === 'error') s.errors += 1;
    else s.warnings += 1;
    if (issue.featureId && (issue.code === 'invalid_geometry' || issue.code === 'invalid_geojson' || issue.severity === 'error')) {
      const set = byFeature.get(issue.layerId) ?? new Set<string>();
      set.add(issue.featureId);
      byFeature.set(issue.layerId, set);
    }
    if (issue.code === 'missing_property') s.missingProperties += 1;
    if (issue.code === 'broken_reference' || issue.code === 'asymmetric_reference') s.brokenReferences += 1;
    if (issue.code === 'duplicate_id' || issue.code === 'missing_id') s.duplicateIds += 1;
    if (issue.code === 'out_of_boundary') s.outOfBoundary += 1;
    if (issue.code === 'duplicate_feature') s.duplicateFeatures += 1;
    if (issue.code === 'topology_mismatch') s.topologyErrors += 1;
  }
  for (const [layerId, set] of byFeature) summaries.get(layerId)!.invalidFeatures = set.size;

  const checks: CheckResult[] = CHECKS.map((c) => {
    const mine = issues.filter((i) => i.check === c.id);
    const errors = mine.filter((i) => i.severity === 'error').length;
    return { id: c.id, title: c.title, passed: errors === 0, errors, warnings: mine.length - errors };
  });
  const errors = issues.filter((i) => i.severity === 'error').length;
  const reportLayers = [...summaries.values()].filter((s) => inFocus(s.layerId));

  return {
    datasetId: dictionary.dataset_id,
    datasetVersion: dictionary.dataset_version,
    validatedAt: options.now ?? new Date().toISOString(),
    crs: 'EPSG:4326',
    passed: errors === 0,
    totals: {
      layers: reportLayers.length,
      features: reportLayers.reduce((n, s) => n + s.featureCount, 0),
      errors,
      warnings: issues.length - errors,
    },
    checks,
    layers: reportLayers,
    issues,
  };
}

/** Markdown rendering of a report, used for reports/validation-report.md. */
export function reportToMarkdown(report: ValidationReport, maxIssues = 200): string {
  const lines: string[] = [];
  lines.push(`# Validation report — ${report.datasetId} ${report.datasetVersion}`, '');
  lines.push(`Validated: ${report.validatedAt}  `);
  lines.push(`Coordinate reference system: ${report.crs}  `);
  lines.push(`Result: **${report.passed ? 'PASSED' : 'FAILED'}** — ${report.totals.features} features in ${report.totals.layers} layers, ${report.totals.errors} errors, ${report.totals.warnings} warnings`, '');
  lines.push('## Checks', '', '| # | Check | Result | Errors | Warnings |', '| - | ----- | ------ | -----: | -------: |');
  report.checks.forEach((c, i) => lines.push(`| ${i + 1} | ${c.title} | ${c.passed ? 'pass' : '**FAIL**'} | ${c.errors} | ${c.warnings} |`));
  lines.push('', '## Layers', '');
  lines.push('| Layer | File | Features | Invalid features | Missing properties | Broken references | Duplicate IDs | Out of boundary | Duplicate features | Topology errors |');
  lines.push('| ----- | ---- | -------: | ---------------: | -----------------: | ----------------: | ------------: | --------------: | -----------------: | --------------: |');
  for (const s of report.layers) {
    lines.push(`| ${s.layerId} | ${s.file} | ${s.featureCount} | ${s.invalidFeatures} | ${s.missingProperties} | ${s.brokenReferences} | ${s.duplicateIds} | ${s.outOfBoundary} | ${s.duplicateFeatures} | ${s.topologyErrors} |`);
  }
  lines.push('', '## Issues', '');
  if (report.issues.length === 0) {
    lines.push('None.');
  } else {
    lines.push('| Severity | Check | Layer | Feature | Problem |', '| -------- | ----- | ----- | ------- | ------- |');
    for (const i of report.issues.slice(0, maxIssues)) {
      lines.push(`| ${i.severity} | ${i.check} | ${i.layerId} | ${i.featureId ?? ''} | ${i.message.replace(/\|/g, '\\|')} |`);
    }
    if (report.issues.length > maxIssues) lines.push('', `… and ${report.issues.length - maxIssues} more (see validation-report.json).`);
  }
  lines.push('');
  return lines.join('\n');
}
