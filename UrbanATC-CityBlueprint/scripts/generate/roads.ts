/**
 * Road network: named roads (ways) → noded into road segments and junctions → traffic
 * infrastructure (signals, roundabouts, bridges, flyovers, underpasses, works, monitoring).
 */
import {
  dist, lerp, pointAlong, pointPolyline, polylineLength, slicePolyline, type P,
} from './geo';
import { BOUNDARY, CELLS, CITY, GRID_X, GRID_Y, RAIL_Y, RING, districtAt, riverY } from './layout';
import { lineFeature, pad, pointFeature, r1, type OutFeature } from './features';
import { nodeWays, type Way } from './noding';
import type { Rng } from './rng';

export type RoadCategory = 'national_highway' | 'major_arterial' | 'secondary' | 'residential' | 'service' | 'local_street';

interface RoadData {
  roadId: string;
  name: string;
  category: RoadCategory;
}

export const ROAD_SPECS: Record<RoadCategory, { width: number; lanes: number; speed: number; surface: string }> = {
  national_highway: { width: 30, lanes: 6, speed: 80, surface: 'concrete' },
  major_arterial: { width: 24, lanes: 4, speed: 60, surface: 'asphalt' },
  secondary: { width: 16, lanes: 2, speed: 50, surface: 'asphalt' },
  residential: { width: 9, lanes: 2, speed: 30, surface: 'asphalt' },
  service: { width: 10, lanes: 2, speed: 40, surface: 'concrete' },
  local_street: { width: 12, lanes: 2, speed: 40, surface: 'paver_block' },
};

export interface RoadSegment {
  id: string;
  roadId: string;
  name: string;
  category: RoadCategory;
  pts: P[];
  from: string;
  to: string;
  length: number;
  status: string;
  structureIds: string[];
}

export interface Junction {
  id: string;
  p: P;
  segmentIds: string[];
  control: string;
  type: string;
}

export interface RoadNetwork {
  segments: RoadSegment[];
  junctions: Junction[];
  segmentById: Map<string, RoadSegment>;
  junctionById: Map<string, Junction>;
  /** Named road polylines before noding, by road ID. */
  roads: Map<string, { name: string; category: RoadCategory; pts: P[] }>;
}

/* Named roads ------------------------------------------------------------------------------ */

const MAJOR_NAMES = {
  ring: 'Outer Ring Road',
  h1: 'Coastal Expressway (NH-S1)',
  h2: 'Northern Expressway (NH-S2)',
  avenue: 'Central Avenue',
  x: { 1800: 'Banyan Road', 3000: 'Lakeview Avenue', 4200: 'Market Road', 5400: 'Civic Centre Avenue', 6600: 'Station Road', 7800: 'Harbour Road', 9000: 'Hospital Road' } as Record<number, string>,
  y: { 3000: 'Canal Road', 4200: 'Riverside Boulevard', 5400: 'Commerce Street', 6600: 'University Road', 7800: 'College Road' } as Record<number, string>,
};

const STREET_WORDS = [
  'Neem', 'Mango', 'Jasmine', 'Lotus', 'Tamarind', 'Coconut', 'Champak', 'Marigold', 'Hibiscus', 'Sandal',
  'Cedar', 'Teak', 'Bamboo', 'Peacock', 'Sparrow', 'Kingfisher', 'Heron', 'Pearl', 'Coral', 'Amber',
  'Saffron', 'Indigo', 'Silver', 'Golden', 'Rainbow', 'Sunrise', 'Moonlight', 'Harvest', 'Orchard', 'Meadow',
  'Lantern', 'Temple', 'Fort', 'Bazaar', 'Gateway', 'Garden', 'Fountain', 'Tower', 'Bridge', 'Ferry',
  'Weaver', 'Potter', 'Spice', 'Silk', 'Cotton', 'Lily', 'Rose', 'Iris', 'Olive', 'Willow',
  'Palm', 'Cypress', 'Laurel', 'Magnolia', 'Orchid', 'Gulmohar', 'Ashoka', 'Kadamba', 'Pipal', 'Vakula',
];

function majorWays(): Way<RoadData>[] {
  const ways: Way<RoadData>[] = [];
  const x0 = GRID_X[0];
  const x1 = GRID_X[GRID_X.length - 1];
  const y0 = GRID_Y[0];
  const y1 = GRID_Y[GRID_Y.length - 1];
  const w = (id: string, name: string, category: RoadCategory, pts: P[]) =>
    ways.push({ id, pts, data: { roadId: id, name, category } });

  // Outer Ring Road: starts and ends at its crossing with the Coastal Expressway (a junction).
  const start: P = [x0, 1800];
  const r = RING; // CCW from (1200,600)
  w('RW-ORR', MAJOR_NAMES.ring, 'major_arterial', [start, r[6], r[5], r[4], r[3], r[2], r[1], r[0], r[7], start]);
  // Expressways reach 10 m inside the city boundary (they continue to the region beyond).
  w('RW-NH-S1', MAJOR_NAMES.h1, 'national_highway', [[10, 1800], [CITY.width - 10, 1800]]);
  w('RW-NH-S2', MAJOR_NAMES.h2, 'national_highway', [[10_200, 10], [10_200, CITY.height - 10]]);
  for (const x of [3000, 5400, 7800]) w(`RW-A-X${x}`, MAJOR_NAMES.x[x], 'major_arterial', [[x, y0], [x, y1]]);
  for (const y of [4200, 6600]) w(`RW-A-Y${y}`, MAJOR_NAMES.y[y], 'major_arterial', [[x0, y], [x1, y]]);
  for (const x of [1800, 4200, 6600, 9000]) {
    // Secondary north-south roads stop at the river; only major roads have bridges.
    w(`RW-S-X${x}S`, `${MAJOR_NAMES.x[x]} South`, 'secondary', [[x, y0], [x, 3000]]);
    w(`RW-S-X${x}N`, MAJOR_NAMES.x[x], 'secondary', [[x, 4200], [x, y1]]);
  }
  for (const y of [3000, 5400, 7800]) w(`RW-S-Y${y}`, MAJOR_NAMES.y[y], 'secondary', [[x0, y], [x1, y]]);
  w('RW-AVE', MAJOR_NAMES.avenue, 'major_arterial', [[6600, 5400], [9600, 9000]]);
  return ways;
}

function localWays(): Way<RoadData>[] {
  const onHighway = (p: P) => p[0] === 10_200 || p[1] === 1800;
  type Line = { a: P; b: P; dir: 'v' | 'h'; category: RoadCategory };
  const lines: Line[] = [];
  for (const cell of CELLS) {
    const [x0, y0, x1, y1] = cell.rect;
    const t = cell.district.type;
    const category: RoadCategory =
      t === 'residential' ? 'residential' : t === 'industrial' || t === 'public_infrastructure' ? 'service' : 'local_street';
    for (const o of cell.pattern.vertical) lines.push({ a: [x0 + o, y0], b: [x0 + o, y1], dir: 'v', category });
    for (const o of cell.pattern.horizontal) lines.push({ a: [x0, y0 + o], b: [x1, y0 + o], dir: 'h', category });
  }
  // Local streets never join an expressway.
  const kept = lines.filter((l) => !onHighway(l.a) && !onHighway(l.b));
  // Streets of the same category that continue straight across a major road become one street.
  const groups = new Map<string, Line[]>();
  for (const l of kept) {
    const key = `${l.dir}|${l.dir === 'v' ? l.a[0] : l.a[1]}|${l.category}`;
    groups.set(key, [...(groups.get(key) ?? []), l]);
  }
  const merged: Line[] = [];
  for (const list of groups.values()) {
    const axis = list[0].dir === 'v' ? 1 : 0;
    list.sort((p, q) => p.a[axis] - q.a[axis]);
    let cur = { ...list[0] };
    for (const l of list.slice(1)) {
      if (Math.abs(l.a[axis] - cur.b[axis]) < 1e-6) cur.b = l.b;
      else {
        merged.push(cur);
        cur = { ...l };
      }
    }
    merged.push(cur);
  }
  // Stable order: south to north, west to east.
  merged.sort((p, q) => p.a[1] - q.a[1] || p.a[0] - q.a[0] || (p.dir < q.dir ? -1 : 1));
  return merged.map((l, i) => {
    const base = STREET_WORDS[i % STREET_WORDS.length];
    const lap = Math.floor(i / STREET_WORDS.length);
    const suffix =
      l.category === 'service' ? 'Industrial Lane' : l.category === 'residential' ? (l.dir === 'v' ? 'Street' : 'Cross Road') : l.dir === 'v' ? 'Street' : 'Lane';
    const id = `RW-L-${pad(i + 1, 3)}`;
    return { id, pts: [l.a, l.b], data: { roadId: id, name: `${base} ${suffix}${lap > 0 ? ` ${lap + 1}` : ''}`, category: l.category } };
  });
}

/* Junction control rules ---------------------------------------------------------------------- */

const ROUNDABOUTS: P[] = [[5400, 6600], [3000, 6600], [7800, 4200], [6600, 5400]];

function nearBoundary(p: P): boolean {
  for (let i = 0; i < BOUNDARY.length; i++) {
    const a = BOUNDARY[i];
    const b = BOUNDARY[(i + 1) % BOUNDARY.length];
    if (pointPolyline(p, [a, b]).d < 50) return true;
  }
  return false;
}

function classify(p: P, cats: RoadCategory[]): { control: string; type: string } {
  const deg = cats.length;
  const legs = deg >= 5 ? 'multi_leg' : deg === 4 ? 'crossroads' : 't_junction';
  if (deg === 1) return nearBoundary(p) ? { control: 'none', type: 'city_gateway' } : { control: 'none', type: 'dead_end' };
  const count = (c: RoadCategory) => cats.filter((x) => x === c).length;
  const hw = count('national_highway');
  const major = count('major_arterial');
  const secondary = count('secondary');
  if (hw > 0) {
    if (major > 0 || hw >= 4) return { control: 'grade_separated', type: 'interchange' };
    return { control: 'traffic_signal', type: legs };
  }
  if (ROUNDABOUTS.some((r) => dist(r, p) < 1)) return { control: 'roundabout', type: legs };
  // Major road meets a secondary or another major road (3+ major legs): signalised.
  if (major > 0 && (secondary > 0 || major >= 3)) return { control: 'traffic_signal', type: legs };
  // Two secondary roads meet.
  if (secondary >= 3) return { control: 'traffic_signal', type: legs };
  // Local streets joining a bigger road give way.
  return { control: 'priority_give_way', type: legs };
}

/* Build ----------------------------------------------------------------------------------- */

export function buildRoads(rng: Rng): RoadNetwork {
  const ways = [...majorWays(), ...localWays()];
  const net = nodeWays(ways);

  const junctionIds = net.nodes.map((_, i) => i);
  // Number junctions west→east, south→north for readable IDs.
  junctionIds.sort((a, b) => net.nodes[a][1] - net.nodes[b][1] || net.nodes[a][0] - net.nodes[b][0]);
  const jid = new Map<number, string>();
  junctionIds.forEach((n, k) => jid.set(n, `JN-${pad(k + 1, 4)}`));

  const segments: RoadSegment[] = net.edges.map((e, k) => {
    const status =
      e.way.data.category === 'national_highway'
        ? rng.weighted([['open', 96], ['under_maintenance', 4]] as const)
        : rng.weighted([['open', 91], ['under_maintenance', 4], ['under_construction', 4], ['closed', 1]] as const);
    return {
      id: `RD-${pad(k + 1, 4)}`,
      roadId: e.way.data.roadId,
      name: e.way.data.name,
      category: e.way.data.category,
      pts: e.pts,
      from: jid.get(e.a)!,
      to: jid.get(e.b)!,
      length: polylineLength(e.pts),
      status,
      structureIds: [],
    };
  });

  const segsAt = new Map<string, RoadSegment[]>();
  for (const s of segments) {
    segsAt.set(s.from, [...(segsAt.get(s.from) ?? []), s]);
    segsAt.set(s.to, [...(segsAt.get(s.to) ?? []), s]);
  }
  const junctions: Junction[] = junctionIds
    .filter((n) => segsAt.has(jid.get(n)!))
    .map((n) => {
      const id = jid.get(n)!;
      const p = net.nodes[n];
      const segs = segsAt.get(id)!;
      // A segment that starts and ends here (a loop) counts twice.
      const cats = segs.flatMap((s) => (s.from === id && s.to === id ? [s.category, s.category] : [s.category]));
      return { id, p, segmentIds: segs.map((s) => s.id), ...classify(p, cats) };
    });

  const roads = new Map<string, { name: string; category: RoadCategory; pts: P[] }>();
  for (const w of ways) roads.set(w.id, { name: w.data.name, category: w.data.category, pts: w.pts });

  return {
    segments,
    junctions,
    segmentById: new Map(segments.map((s) => [s.id, s])),
    junctionById: new Map(junctions.map((j) => [j.id, j])),
    roads,
  };
}

/** Nearest road segment to a point, optionally filtered. */
export function nearestSegment(net: RoadNetwork, p: P, accept: (s: RoadSegment) => boolean = () => true) {
  let best: { seg: RoadSegment; d: number; foot: P; along: number } | null = null;
  for (const s of net.segments) {
    if (!accept(s)) continue;
    const r = pointPolyline(p, s.pts);
    if (!best || r.d < best.d) best = { seg: s, d: r.d, foot: r.foot, along: r.along };
  }
  return best!;
}

/** Segment that passes through point p (within tolerance). */
function segmentThrough(net: RoadNetwork, p: P, roadId?: string): RoadSegment | undefined {
  return net.segments.find((s) => (!roadId || s.roadId === roadId) && pointPolyline(p, s.pts).d < 0.5);
}

/* Features -------------------------------------------------------------------------------- */

export function roadSegmentFeatures(net: RoadNetwork): OutFeature[] {
  return net.segments.map((s) => {
    const spec = ROAD_SPECS[s.category];
    const mid = pointAlong(s.pts, s.length / 2).p;
    return lineFeature(s.pts, {
      id: s.id,
      feature_type: 'road_segment',
      name: s.name,
      district_id: districtAt(mid).id,
      road_id: s.roadId,
      category: s.category,
      width_m: spec.width,
      lanes: spec.lanes,
      speed_limit_kmh: spec.speed,
      surface: spec.surface,
      one_way: false,
      status: s.status,
      from_junction_id: s.from,
      to_junction_id: s.to,
      length_m: r1(s.length),
      structure_ids: s.structureIds,
    });
  });
}

export function junctionFeatures(net: RoadNetwork): OutFeature[] {
  return net.junctions.map((j) => {
    const names = [...new Set(j.segmentIds.map((id) => net.segmentById.get(id)!.name))];
    return pointFeature(j.p, {
      id: j.id,
      feature_type: 'road_junction',
      name: names.length > 1 ? `${names[0]} / ${names[1]}` : `${names[0]} (${j.type.replace('_', ' ')})`,
      district_id: districtAt(j.p).id,
      junction_type: j.type,
      control_type: j.control,
      leg_count: j.segmentIds.length,
      connected_segment_ids: j.segmentIds,
      connected_road_names: names,
    });
  });
}

export interface TrafficContext {
  riverId: string;
  railwayId: string;
}

/** Signals, roundabouts, bridges, flyovers, underpasses, road works and monitoring points. */
export function trafficFeatures(net: RoadNetwork, rng: Rng, ctx: TrafficContext): OutFeature[] {
  const out: OutFeature[] = [];
  const name = (j: Junction) => {
    const names = [...new Set(j.segmentIds.map((id) => net.segmentById.get(id)!.name))];
    return names.slice(0, 2).join(' / ');
  };
  let n = 0;
  for (const j of net.junctions.filter((x) => x.control === 'traffic_signal')) {
    n += 1;
    out.push(pointFeature(j.p, {
      id: `TSG-${pad(n, 3)}`, feature_type: 'traffic_signal', name: `Signal at ${name(j)}`, district_id: districtAt(j.p).id,
      junction_id: j.id,
      signal_type: rng.weighted([['fixed_time', 5], ['actuated', 3], ['adaptive', 2]] as const),
      phase_count: j.segmentIds.length >= 4 ? 4 : 3,
      pedestrian_crossing: true,
      status: rng.weighted([['operational', 94], ['faulty', 3], ['under_maintenance', 3]] as const),
    }));
  }
  n = 0;
  for (const j of net.junctions.filter((x) => x.control === 'roundabout')) {
    n += 1;
    out.push(pointFeature(j.p, {
      id: `TRB-${pad(n, 2)}`, feature_type: 'roundabout', name: `${['Civic', 'Lakeview', 'Harbour', 'Avenue'][n - 1] ?? 'City'} Circle`,
      district_id: districtAt(j.p).id, junction_id: j.id, diameter_m: j.segmentIds.length >= 5 ? 70 : 55,
      circulating_lanes: 2, status: 'operational',
    }));
  }

  // Bridges over the river (every north-south major road) and the expressway over the railway.
  const addStructure = (segs: RoadSegment[], sid: string) => segs.forEach((s) => s.structureIds.push(sid));
  n = 0;
  const riverCrossings: { x: number; roadId: string }[] = [
    { x: GRID_X[0], roadId: 'RW-ORR' }, { x: 3000, roadId: 'RW-A-X3000' }, { x: 5400, roadId: 'RW-A-X5400' },
    { x: 7800, roadId: 'RW-A-X7800' }, { x: 10_200, roadId: 'RW-NH-S2' }, { x: GRID_X[GRID_X.length - 1], roadId: 'RW-ORR' },
  ];
  const bridgeNames = ['West Ring Bridge', 'Lakeview Bridge', 'Civic Bridge', 'Harbour Bridge', 'Expressway River Bridge', 'East Ring Bridge'];
  riverCrossings.forEach(({ x, roadId }, k) => {
    const y = riverY(x);
    const seg = segmentThrough(net, [x, y], roadId);
    if (!seg) throw new Error(`no road segment for bridge at x=${x}`);
    n += 1;
    const id = `TBR-${pad(n, 2)}`;
    addStructure([seg], id);
    const highway = seg.category === 'national_highway';
    out.push(lineFeature([[x, y - 85], [x, y + 85]], {
      id, feature_type: 'bridge', name: bridgeNames[k], district_id: districtAt([x, y]).id,
      road_segment_ids: [seg.id], crosses_feature_id: ctx.riverId, length_m: 170,
      deck_width_m: ROAD_SPECS[seg.category].width + 3,
      structure_type: highway ? 'box_girder' : rng.pick(['beam', 'box_girder', 'arch'] as const),
      year_built: rng.int(1978, 2016), load_rating_tonnes: highway ? 70 : 40,
      last_inspection: `2026-${pad(rng.int(1, 11), 2)}-${pad(rng.int(1, 28), 2)}`,
      status: k === 2 ? 'under_maintenance' : 'operational',
    }));
  });
  {
    const seg = segmentThrough(net, [10_200, RAIL_Y], 'RW-NH-S2')!;
    n += 1;
    const id = `TBR-${pad(n, 2)}`;
    addStructure([seg], id);
    out.push(lineFeature([[10_200, RAIL_Y - 60], [10_200, RAIL_Y + 60]], {
      id, feature_type: 'bridge', name: 'Expressway Rail Overbridge', district_id: districtAt([10_200, RAIL_Y]).id,
      road_segment_ids: [seg.id], crosses_feature_id: ctx.railwayId, length_m: 120, deck_width_m: 33,
      structure_type: 'box_girder', year_built: 2009, load_rating_tonnes: 70, last_inspection: '2026-08-14', status: 'operational',
    }));
  }

  // Flyovers: expressways pass over major roads at interchanges.
  n = 0;
  for (const j of net.junctions.filter((x) => x.type === 'interchange')) {
    const hwSegs = j.segmentIds.map((id) => net.segmentById.get(id)!).filter((s) => s.category === 'national_highway');
    const carrier = hwSegs.find((s) => s.roadId === 'RW-NH-S1') ? 'RW-NH-S1' : hwSegs[0].roadId;
    const road = net.roads.get(carrier)!;
    const at = pointPolyline(j.p, road.pts).along;
    const total = polylineLength(road.pts);
    const pts = slicePolyline(road.pts, Math.max(0, at - 220), Math.min(total, at + 220));
    const segs = hwSegs.filter((s) => s.roadId === carrier);
    n += 1;
    const id = `TFO-${pad(n, 2)}`;
    addStructure(segs, id);
    out.push(lineFeature(pts, {
      id, feature_type: 'flyover', name: `${name(j)} Flyover`, district_id: districtAt(j.p).id,
      junction_id: j.id, road_segment_ids: segs.map((s) => s.id), length_m: r1(polylineLength(pts)), lanes: 6,
      year_built: rng.int(2004, 2021), status: 'operational',
    }));
  }

  // Underpasses: north-south roads under the railway.
  n = 0;
  for (const s of net.segments) {
    if (s.roadId === 'RW-NH-S2') continue; // carried over the railway on a bridge instead
    const a = s.pts[0];
    const b = s.pts[s.pts.length - 1];
    if (Math.abs(a[0] - b[0]) > 1e-6) continue; // north-south segments only
    if (!((a[1] - RAIL_Y) * (b[1] - RAIL_Y) < 0)) continue;
    const x = a[0];
    n += 1;
    const id = `TUP-${pad(n, 2)}`;
    addStructure([s], id);
    out.push(lineFeature([[x, RAIL_Y - 45], [x, RAIL_Y + 45]], {
      id, feature_type: 'underpass', name: `${s.name} Rail Underpass`, district_id: districtAt([x, RAIL_Y]).id,
      road_segment_ids: [s.id], crosses_feature_id: ctx.railwayId, length_m: 90,
      clearance_m: s.category === 'major_arterial' ? 5.5 : 4.5, flood_pump: true,
      status: rng.weighted([['operational', 9], ['under_maintenance', 1]] as const),
    }));
  }

  // Road works on segments under construction (in progress) and a few planned works.
  n = 0;
  const workTypes = ['resurfacing', 'widening', 'drainage_works', 'utility_works', 'junction_improvement'] as const;
  const depts = ['roads_traffic', 'water', 'electricity', 'waste'] as const;
  for (const s of net.segments) {
    const planned = s.status === 'open' && s.category !== 'national_highway' && rng.chance(0.012);
    if (s.status !== 'under_construction' && !planned) continue;
    const mid = pointAlong(s.pts, s.length / 2).p;
    const work = rng.pick(workTypes);
    const startMonth = rng.int(9, 12);
    n += 1;
    out.push(pointFeature(mid, {
      id: `TRC-${pad(n, 3)}`, feature_type: 'road_construction', name: `${s.name}: ${work.replace('_', ' ')}`,
      district_id: districtAt(mid).id, road_segment_id: s.id, work_type: work,
      executing_department: work === 'utility_works' ? rng.pick(depts.slice(1)) : rng.weighted([['roads_traffic', 7], ['water', 2], ['electricity', 1]] as const),
      start_date: planned ? `2027-01-${pad(rng.int(5, 25), 2)}` : `2026-${pad(startMonth, 2)}-${pad(rng.int(1, 28), 2)}`,
      expected_end_date: `2027-${pad(rng.int(2, 6), 2)}-${pad(rng.int(1, 28), 2)}`,
      lane_closure: planned ? 'none' : rng.weighted([['partial', 7], ['full', 3]] as const),
      status: planned ? 'planned' : 'in_progress',
    }));
  }

  // Monitoring: cameras at every roundabout and interchange, counters and speed cameras on
  // major roads.
  n = 0;
  const monitor = (p: P, seg: RoadSegment, type: string, label: string) => {
    n += 1;
    out.push(pointFeature(p, {
      id: `TMP-${pad(n, 3)}`, feature_type: 'traffic_monitoring_point', name: `${label} — ${seg.name}`,
      district_id: districtAt(p).id, monitor_type: type, road_segment_id: seg.id,
      status: rng.weighted([['operational', 95], ['faulty', 5]] as const),
    }));
  };
  for (const j of net.junctions.filter((x) => x.control === 'roundabout' || x.type === 'interchange')) {
    const seg = net.segmentById.get(j.segmentIds[0])!;
    const { p } = pointAlong(seg.from === j.id ? seg.pts : seg.pts.slice().reverse(), 30);
    monitor(p, seg, 'cctv_camera', 'Junction camera');
  }
  net.segments
    .filter((s) => (s.category === 'major_arterial' || s.category === 'national_highway') && s.length > 400)
    .forEach((s, k) => {
      if (k % 3 !== 0) return;
      const p = pointAlong(s.pts, s.length * 0.4).p;
      monitor(p, s, s.category === 'national_highway' ? 'speed_camera' : 'vehicle_counter', s.category === 'national_highway' ? 'Speed camera' : 'Traffic counter');
    });

  return out;
}

/** Midpoint helper used by other layers. */
export const segmentMidpoint = (s: RoadSegment): P => pointAlong(s.pts, s.length / 2).p;
export const segmentDirection = (s: RoadSegment): P => {
  const a = s.pts[0];
  const b = s.pts[s.pts.length - 1];
  const d = dist(a, b);
  return d === 0 ? [1, 0] : [(b[0] - a[0]) / d, (b[1] - a[1]) / d];
};
export { lerp };
