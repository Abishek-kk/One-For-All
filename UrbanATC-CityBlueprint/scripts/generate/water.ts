/**
 * Water supply network.
 *
 *   river ──raw water main──▶ treatment plant ──treated water main──▶ trunk mains (major roads)
 *        ──▶ secondary mains (secondary roads) ──▶ distribution mains (local streets)
 *   Storage tanks connect to the nearest main; each tank defines a pressure zone.
 *   Pipes run 4–9 m to the left of the road centreline (east of north-bound roads).
 */
import { add, dist, mul, pointAlong, pointPolyline, polylineLength, sub, unit, type P } from './geo';
import { FIXED_SITES, RIVER_HALF_WIDTH, districtAt, riverY } from './layout';
import { lineFeature, pad, pointFeature, polygonFeature, r0, r1, type OutFeature } from './features';
import type { Way } from './noding';
import type { RoadCategory, RoadNetwork } from './roads';
import type { SitePlanner } from './sites';
import { ringArea } from './sites';
import { adjacency, buildNetwork, corridorWays, type UtilData } from './utility';
import type { Consumer } from './places';
import type { Rng } from './rng';

const OFFSETS: Record<RoadCategory, number | null> = {
  national_highway: null, major_arterial: 9, secondary: 6, residential: 4, service: 5, local_street: 4,
};
const KIND: Record<RoadCategory, string> = {
  national_highway: 'none', major_arterial: 'trunk_main', secondary: 'secondary_main',
  residential: 'distribution_main', service: 'distribution_main', local_street: 'distribution_main',
};

const WTP_RECT = FIXED_SITES['WAT-WTP-01'];

export interface WaterResult {
  pipelines: OutFeature[];
  nodes: OutFeature[];
  facilities: OutFeature[];
  connections: OutFeature[];
  /** Water facilities that need electricity. */
  consumers: Consumer[];
}

export function buildWater(roads: RoadNetwork, planner: SitePlanner, rng: Rng, consumers: Consumer[], riverId: string): WaterResult {
  /* Facilities placed first ------------------------------------------------------------------ */
  const wtpRing = planner.explicitPolygon('WAT-WTP-01', WTP_RECT);
  const intakeP: P = [2400, riverY(2400) - RIVER_HALF_WIDTH + 8];
  const outletStart: P = [WTP_RECT[2], 2200];

  const tankPlan: [string, string, P][] = [
    ['WAT-TNK-01', 'DIST-RES', [1400, 5000]], ['WAT-TNK-02', 'DIST-RES', [3200, 8200]],
    ['WAT-TNK-03', 'DIST-CBD', [6000, 4600]], ['WAT-TNK-04', 'DIST-COM', [9800, 5000]],
    ['WAT-TNK-05', 'DIST-EDU', [6800, 8400]], ['WAT-TNK-06', 'DIST-HLT', [9700, 7600]],
    ['WAT-TNK-07', 'DIST-IND', [8400, 1000]], ['WAT-TNK-08', 'DIST-PUB', [4600, 1200]],
    ['WAT-TNK-09', 'DIST-RES', [1200, 7400]],
  ];
  const tanks = tankPlan.map(([id, did, target]) => {
    const block = planner.blockNear(target, (b) => b.district.id === did);
    return { id, p: planner.point(id, did, { block }), district: did };
  });

  /* Pipe ways ------------------------------------------------------------------------------- */
  const ways: Way<UtilData>[] = corridorWays(roads, (c) => OFFSETS[c], (c) => KIND[c]);
  const mains = ways.slice();
  ways.push({ id: 'U-OUTLET', pts: [outletStart, [3000 + 15, 2200]], data: { kind: 'treated_water_main' } });
  for (const t of tanks) {
    let best: { foot: P; d: number } = { foot: t.p, d: Infinity };
    for (const w of mains) {
      if (w.data.kind === 'distribution_main') continue; // tanks feed secondary or trunk mains
      const r = pointPolyline(t.p, w.pts);
      if (r.d < best.d) best = { foot: r.foot, d: r.d };
    }
    const dir = unit(sub(best.foot, t.p));
    ways.push({ id: `U-${t.id}`, pts: [t.p, add(best.foot, mul(dir, 3))], data: { kind: 'tank_connection' } });
  }
  const net = buildNetwork(ways, [outletStart, ...tanks.map((t) => t.p)]);
  const facilityNode = new Map<number, string>();
  facilityNode.set(net.protectedNodes[0], 'WAT-WTP-01');
  tanks.forEach((t, i) => facilityNode.set(net.protectedNodes[i + 1], t.id));

  /* Pipeline features ----------------------------------------------------------------------- */
  const { atNode, neighbours } = adjacency(net);
  const nodeId = new Map<number, string>();
  let nn = 0;
  // Number network nodes south→north, west→east.
  const order = net.nodes.map((_, i) => i).sort((a, b) => net.nodes[a][1] - net.nodes[b][1] || net.nodes[a][0] - net.nodes[b][0]);
  for (const i of order) {
    if (facilityNode.has(i)) nodeId.set(i, facilityNode.get(i)!);
    else if (atNode.has(i)) nodeId.set(i, `WN-${pad(++nn, 4)}`);
  }
  const pipeIds = net.edges.map((_, i) => `WP-${pad(i + 2, 4)}`); // WP-0001 is the raw water main
  const zoneOf = (p: P) => tanks.reduce((best, t) => (dist(t.p, p) < dist(best.p, p) ? t : best)).id;

  const spec = (kind: string) => {
    switch (kind) {
      case 'trunk_main': return { d: rng.pick([600, 700, 800]), m: rng.weighted([['ductile_iron', 5], ['mild_steel', 3], ['prestressed_concrete', 2]] as const) };
      case 'secondary_main': return { d: rng.pick([300, 350, 400]), m: rng.weighted([['ductile_iron', 6], ['hdpe', 4]] as const) };
      case 'tank_connection': return { d: 450, m: 'ductile_iron' };
      case 'treated_water_main': return { d: 1000, m: 'mild_steel' };
      default: return { d: rng.pick([100, 150, 200]), m: rng.weighted([['hdpe', 5], ['upvc', 3], ['cast_iron', 2]] as const) };
    }
  };

  const pipelines: OutFeature[] = [];
  const pipeMeta: { id: string; kind: string; pts: P[]; diameter: number }[] = [];
  net.edges.forEach((e, i) => {
    const kind = e.way.data.kind;
    const { d, m } = spec(kind);
    const length = polylineLength(e.pts);
    const mid = pointAlong(e.pts, length / 2).p;
    const xs = e.pts.map((p) => p[0]);
    const ys = e.pts.map((p) => p[1]);
    const crossesRiver = Math.max(...ys) > riverY(mid[0]) && Math.min(...ys) < riverY(mid[0]) && Math.max(...xs) - Math.min(...xs) < 30;
    let along: string | undefined;
    if (e.way.data.roadId) {
      let bd = Infinity;
      for (const s of roads.segments) {
        if (s.roadId !== e.way.data.roadId) continue;
        const r = pointPolyline(mid, s.pts).d;
        if (r < bd) {
          bd = r;
          along = s.id;
        }
      }
    }
    const road = e.way.data.roadId ? roads.roads.get(e.way.data.roadId)!.name : undefined;
    const label = kind.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
    const year = m === 'cast_iron' ? rng.int(1968, 1994) : rng.int(1995, 2023);
    pipelines.push(lineFeature(e.pts, {
      id: pipeIds[i], feature_type: 'water_pipeline',
      name: road ? `${label}, ${road}` : kind === 'tank_connection' ? `Tank connection to ${nodeId.get(e.a)?.startsWith('WAT-') ? nodeId.get(e.a) : nodeId.get(e.b)}` : 'Treated water main from treatment plant',
      district_id: districtAt(mid).id,
      pipeline_type: kind, diameter_mm: d, material: m,
      status: kind === 'distribution_main'
        ? rng.weighted([['operational', 92], ['under_maintenance', 3], ['leak_reported', 4], ['planned', 1]] as const)
        : rng.weighted([['operational', 95], ['under_maintenance', 3], ['leak_reported', 2]] as const),
      install_year: year,
      installation: crossesRiver ? 'bridge_attached' : 'buried',
      from_node_id: nodeId.get(e.a)!, to_node_id: nodeId.get(e.b)!,
      connected_pipeline_ids: neighbours[i].map((k) => pipeIds[k]),
      pressure_zone_id: zoneOf(mid),
      ...(along ? { along_road_segment_id: along } : {}),
      length_m: r1(length),
    }));
    pipeMeta.push({ id: pipeIds[i], kind, pts: e.pts, diameter: d });
  });

  // Raw water main: intake → treatment plant. Separate from the treated network (no junctions).
  const rawPts: P[] = [intakeP, [2400, WTP_RECT[3]]];
  pipelines.unshift(lineFeature(rawPts, {
    id: 'WP-0001', feature_type: 'water_pipeline', name: 'Raw water main from river intake', district_id: districtAt(rawPts[1]).id,
    pipeline_type: 'raw_water_main', diameter_mm: 1100, material: 'prestressed_concrete', status: 'operational', install_year: 1998,
    installation: 'buried', from_node_id: 'WAT-INT-01', to_node_id: 'WAT-WTP-01', connected_pipeline_ids: [],
    length_m: r1(polylineLength(rawPts)),
  }));

  /* Network nodes ----------------------------------------------------------------------------- */
  const nodes: OutFeature[] = [];
  for (const i of order) {
    const id = nodeId.get(i);
    if (!id || id.startsWith('WAT-')) continue;
    const list = atNode.get(i)!;
    const p = net.nodes[i];
    nodes.push(pointFeature(p, {
      id, feature_type: 'water_network_node',
      name: `Pipeline ${list.length >= 3 ? 'junction' : list.length === 2 ? 'connection' : 'end'} ${id}`,
      district_id: districtAt(p).id,
      node_type: list.length >= 3 ? 'junction' : list.length === 2 ? 'connection' : 'end',
      connected_pipeline_ids: list.map((k) => pipeIds[k]),
      pressure_zone_id: zoneOf(p),
    }));
  }

  /* Facilities --------------------------------------------------------------------------------- */
  const facilities: OutFeature[] = [];
  const pipesAt = (i: number) => (atNode.get(i) ?? []).map((k) => pipeIds[k]);
  facilities.push(polygonFeature([wtpRing], {
    id: 'WAT-WTP-01', feature_type: 'water_treatment_plant', name: 'Navapura Water Treatment Plant', district_id: districtAt(outletStart).id,
    capacity_mld: 420, treatment_process: 'Aeration, coagulation, clarification, rapid sand filtration, chlorination',
    raw_water_source_id: riverId, connected_pipeline_ids: ['WP-0001', ...pipesAt(net.protectedNodes[0])],
    area_m2: r0(ringArea(wtpRing)), status: 'operational',
  }));
  facilities.push(pointFeature(intakeP, {
    id: 'WAT-INT-01', feature_type: 'raw_water_intake', name: 'Vellaru River Raw Water Intake', district_id: districtAt(intakeP).id,
    source_feature_id: riverId, capacity_mld: 460, connected_pipeline_ids: ['WP-0001'], status: 'operational',
  }));
  tanks.forEach((t, k) => {
    const ground = k % 3 === 2;
    facilities.push(pointFeature(t.p, {
      id: t.id, feature_type: 'water_storage_tank',
      name: `${districtAt(t.p).locality} ${ground ? 'Ground Reservoir' : 'Overhead Tank'} ${k + 1}`,
      district_id: districtAt(t.p).id, tank_type: ground ? 'ground_reservoir' : 'overhead_tank',
      capacity_kl: ground ? rng.int(8, 15) * 1000 : rng.int(15, 30) * 100, staging_height_m: ground ? 0 : rng.int(18, 25),
      connected_pipeline_ids: pipesAt(net.protectedNodes[k + 1]), status: 'operational',
    }));
  });
  const waterConsumers: Consumer[] = [
    { id: 'WAT-WTP-01', featureType: 'water_treatment_plant', name: 'Navapura Water Treatment Plant', p: [2400, 2200], ring: wtpRing, category: 'water_utility', loadKw: 4200, ht: true },
  ];

  // Pumping stations at trunk-main junctions.
  const trunkJunctions = [...atNode.entries()]
    .filter(([i, list]) => !facilityNode.has(i) && list.length >= 3 && list.every((k) => net.edges[k].way.data.kind === 'trunk_main'));
  const pumpTargets: P[] = [[3000, 3000], [5400, 6600], [7800, 4200], [3000, 7800]];
  pumpTargets.forEach((target, k) => {
    const [i] = trunkJunctions.reduce((best, cur) => (dist(net.nodes[cur[0]], target) < dist(net.nodes[best[0]], target) ? cur : best));
    const p = net.nodes[i];
    const id = `WAT-PMP-0${k + 1}`;
    facilities.push(pointFeature(p, {
      id, feature_type: 'water_pumping_station', name: `${districtAt(p).locality} Booster Pumping Station`, district_id: districtAt(p).id,
      node_id: nodeId.get(i)!, connected_pipeline_ids: pipesAt(i), pump_count: rng.int(3, 5), capacity_mld: rng.int(60, 140), status: 'operational',
    }));
    waterConsumers.push({ id, featureType: 'water_pumping_station', name: id, p, category: 'water_utility', loadKw: rng.int(350, 800), ht: true });
  });

  // Valves.
  let nv = 0;
  for (const i of order) {
    const list = atNode.get(i);
    if (!list || list.length < 3 || facilityNode.has(i)) continue;
    const kinds = list.map((k) => net.edges[k].way.data.kind);
    const major = kinds.some((k) => k === 'trunk_main' || k === 'secondary_main');
    if (!major && i % 4 !== 0) continue;
    const zones = new Set(list.map((k) => zoneOf(pointAlong(net.edges[k].pts, polylineLength(net.edges[k].pts) / 2).p)));
    const boundary = zones.size > 1 && !kinds.includes('trunk_main');
    const diameter = Math.max(...list.map((k) => pipeMeta[k].diameter));
    const type = boundary ? 'zone_boundary_valve' : kinds.includes('trunk_main') && nv % 7 === 3 ? 'air_release_valve' : diameter >= 300 ? 'butterfly_valve' : 'sluice_valve';
    nv += 1;
    const p = net.nodes[i];
    facilities.push(pointFeature(p, {
      id: `WAT-VLV-${pad(nv, 4)}`, feature_type: 'water_valve', name: `${type.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())} at ${nodeId.get(i)}`,
      district_id: districtAt(p).id, valve_type: type, node_id: nodeId.get(i)!, connected_pipeline_ids: list.map((k) => pipeIds[k]),
      diameter_mm: diameter, normal_position: boundary ? 'closed' : 'open',
      status: rng.weighted([['operational', 95], ['faulty', 3], ['under_maintenance', 2]] as const),
    }));
  }

  // Public distribution points.
  const dpPlan: [string, number][] = [['DIST-RES', 5], ['DIST-IND', 3], ['DIST-PUB', 2], ['DIST-COM', 1], ['DIST-CBD', 1]];
  let nd = 0;
  const distributionPoints: Consumer[] = [];
  for (const [did, count] of dpPlan) {
    for (let k = 0; k < count; k++) {
      nd += 1;
      const id = `WAT-WDP-${pad(nd, 2)}`;
      const p = planner.point(id, did);
      const type = did === 'DIST-IND' && k === 0 ? 'tanker_filling_point' : rng.weighted([['public_standpost', 6], ['water_kiosk', 4]] as const);
      facilities.push(pointFeature(p, {
        id, feature_type: 'water_distribution_point', name: `${districtAt(p).locality} ${type.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())} ${nd}`,
        district_id: districtAt(p).id, point_type: type, daily_capacity_kl: type === 'tanker_filling_point' ? 400 : rng.int(5, 30), status: 'operational',
      }));
      distributionPoints.push({ id, featureType: 'water_distribution_point', name: id, p, category: 'public', loadKw: 0, ht: false });
    }
  }

  /* Supply connections ------------------------------------------------------------------------- */
  const connections: OutFeature[] = [];
  const servicePipes = pipeMeta.filter((m) => m.kind === 'distribution_main' || m.kind === 'secondary_main');
  let nc = 0;
  for (const c of [...consumers, ...distributionPoints]) {
    let best: { pipe: (typeof servicePipes)[number]; foot: P; d: number } | null = null;
    for (const m of servicePipes) {
      const r = pointPolyline(c.p, m.pts);
      if (!best || r.d < best.d) best = { pipe: m, foot: r.foot, d: r.d };
    }
    if (!best) continue;
    // End at the facility: its edge for campuses, the point itself otherwise.
    const end = c.ring ? pointPolyline(best.foot, c.ring).foot : c.p;
    if (dist(best.foot, end) < 1) continue;
    nc += 1;
    const size = c.category === 'healthcare' ? 100 : c.ht ? 80 : c.category === 'public' && c.featureType === 'water_distribution_point' ? 63 : 40;
    connections.push(lineFeature([best.foot, end], {
      id: `WAT-CON-${pad(nc, 4)}`, feature_type: 'water_supply_connection', name: `Water supply to ${c.name}`,
      district_id: districtAt(end).id, facility_id: c.id, pipeline_id: best.pipe.id, connection_size_mm: size,
      consumer_category: c.category === 'water_utility' ? 'public' : c.category, metered: c.featureType !== 'water_distribution_point',
      status: 'active',
    }));
  }

  return { pipelines, nodes, facilities, connections, consumers: waterConsumers };
}
