/**
 * Electricity network.
 *
 *   regional 230 kV ──▶ grid supply point (230/110 kV)
 *        ──110 kV transmission (along major roads)──▶ 3 primary substations (110/33 kV)
 *        ──33 kV sub-transmission──▶ 8 distribution substations (33/11 kV)
 *        ──feeder link──▶ 11 kV distribution network (beside every non-expressway road,
 *                          overhead lines; underground cables in the CBD, commercial and
 *                          healthcare districts) ──▶ distribution transformers (11/0.415 kV)
 *   Solar park ──33 kV──▶ industrial distribution substation.
 *   11 kV lines run 5–10 m to the right of the road centreline (the water mains are on the left).
 */
import { add, dist, mul, pointAlong, pointPolyline, polylineLength, offsetPolyline, sub, unit, leftNormal, type P } from './geo';
import { FIXED_SITES, districtAt } from './layout';
import { lineFeature, pad, pointFeature, polygonFeature, r0, r1, type OutFeature } from './features';
import { COST_PREFER_MAJOR, RoadGraph } from './graph';
import type { Way } from './noding';
import type { RoadCategory, RoadNetwork } from './roads';
import { ringArea, type SitePlanner } from './sites';
import { adjacency, buildNetwork, corridorWays, type UtilData } from './utility';
import type { Consumer } from './places';
import type { Rng } from './rng';

const OFFSETS: Record<RoadCategory, number | null> = {
  national_highway: null, major_arterial: -10, secondary: -7, residential: -5, service: -6, local_street: -6,
};
const UNDERGROUND_DISTRICTS = new Set(['DIST-CBD', 'DIST-COM', 'DIST-HLT']);

export interface ElectricityResult {
  lines: OutFeature[];
  nodes: OutFeature[];
  facilities: OutFeature[];
  connections: OutFeature[];
}

interface LineSpec {
  id: string;
  pts: P[];
  from: string;
  to: string;
  props: Record<string, unknown>;
}

export function buildElectricity(roads: RoadNetwork, planner: SitePlanner, rng: Rng, consumers: Consumer[]): ElectricityResult {
  const graph = new RoadGraph(roads);
  const lines: LineSpec[] = [];
  const facilities: OutFeature[] = [];
  const nodeFeatures: OutFeature[] = [];
  const facilityPoint = new Map<string, P>();

  /* Supply facilities and substations -------------------------------------------------------- */
  const gspRing = planner.explicitPolygon('ELE-GSP-01', FIXED_SITES['ELE-GSP-01']);
  const solarRing = planner.explicitPolygon('ELE-SOL-01', FIXED_SITES['ELE-SOL-01']);
  const gspOut: P = [3500, 1400];
  const gspIn: P = [3500, 800];
  const solarOut: P = [9080, 1200];

  const primaries: { id: string; name: string; p: P }[] = (
    [['ELE-SSP-01', 'Vasanth Nagar 110/33 kV Substation', 'DIST-RES', [3400, 4700]],
      ['ELE-SSP-02', 'Kendra 110/33 kV Substation', 'DIST-CBD', [5000, 6200]],
      ['ELE-SSP-03', 'Harbourgate 110/33 kV Substation', 'DIST-COM', [9500, 6200]]] as const
  ).map(([id, name, did, target]) => {
    const block = planner.blockNear([...target] as P, (b) => b.district.id === did);
    return { id, name, p: planner.point(id, did, { block }) };
  });
  const distribution: { id: string; name: string; p: P; primary: string }[] = (
    [['ELE-SSD-01', 'DIST-RES', [1600, 5600]], ['ELE-SSD-02', 'DIST-RES', [2600, 8000]],
      ['ELE-SSD-03', 'DIST-CBD', [6900, 4600]], ['ELE-SSD-04', 'DIST-COM', [10_800, 5200]],
      ['ELE-SSD-05', 'DIST-EDU', [6200, 7400]], ['ELE-SSD-06', 'DIST-HLT', [9500, 8400]],
      ['ELE-SSD-07', 'DIST-IND', [7000, 1000]], ['ELE-SSD-08', 'DIST-PUB', [1500, 1000]]] as const
  ).map(([id, did, target]) => {
    const block = planner.blockNear([...target] as P, (b) => b.district.id === did);
    const p = planner.point(id, did, { block });
    const primary = primaries.reduce((best, x) => (dist(x.p, p) < dist(best.p, p) ? x : best)).id;
    return { id, name: `${districtAt(p).locality} 33/11 kV Substation ${id.slice(-2)}`, p, primary };
  });
  facilityPoint.set('ELE-GSP-01', gspOut);
  primaries.forEach((s) => facilityPoint.set(s.id, s.p));
  distribution.forEach((s) => facilityPoint.set(s.id, s.p));

  /* Lines routed along roads ---------------------------------------------------------------- */
  let ln = 0;
  const nextLine = () => `EL-${pad(++ln, 4)}`;
  const routed = (a: P, b: P, offset: number): P[] => {
    const ja = graph.nearestJunction(a, (s) => s.category !== 'residential');
    const jb = graph.nearestJunction(b, (s) => s.category !== 'residential');
    const path = graph.shortest(ja, jb, COST_PREFER_MAJOR);
    const middle = path.pts.length >= 2 ? offsetPolyline(simplify(path.pts), offset) : [];
    return [a, ...middle, b];
  };
  const hvProps = (kv: number, overhead: boolean, feeder: string, source: string) => ({
    line_type: kv >= 110 ? 'transmission_line' : 'sub_transmission_line',
    voltage_kv: kv,
    voltage_category: kv >= 220 ? 'extra_high_voltage' : 'high_voltage',
    construction: overhead ? 'overhead' : 'underground',
    conductor: kv >= 110 ? 'ACSR Zebra, twin bundle' : overhead ? 'ACSR Panther' : 'XLPE 1C × 630 mm² Cu',
    circuit_count: kv >= 110 ? 2 : 1,
    status: 'energised',
    source_substation_id: source,
    feeder_id: feeder,
  });

  // Regional supply into the grid supply point.
  const tie: P = [3500, 10];
  nodeFeatures.push(pointFeature(tie, {
    id: 'EN-0000', feature_type: 'electricity_network_node', name: 'Regional grid tie point (city boundary)', district_id: districtAt(tie).id,
    node_type: 'end', voltage_kv: 230, connected_line_ids: [], normally_open_point: false, feeder_ids: ['REGIONAL-230KV'],
  }));
  lines.push({ id: nextLine(), pts: [tie, gspIn], from: 'EN-0000', to: 'ELE-GSP-01', props: { ...hvProps(230, true, 'REGIONAL-230KV', 'ELE-GSP-01'), name: '230 kV regional supply line' } });

  primaries.forEach((s, k) => {
    lines.push({
      id: nextLine(), pts: routed(gspOut, s.p, -16 - 4 * k), from: 'ELE-GSP-01', to: s.id,
      props: { ...hvProps(110, true, `TX-110-${k + 1}`, 'ELE-GSP-01'), name: `110 kV line Grid Supply Point – ${s.name.split(' 110')[0]}` },
    });
  });
  distribution.forEach((s, k) => {
    const primary = primaries.find((x) => x.id === s.primary)!;
    const pts = routed(primary.p, s.p, -13 - 2 * (k % 3));
    const mid = pointAlong(pts, polylineLength(pts) / 2).p;
    lines.push({
      id: nextLine(), pts, from: primary.id, to: s.id,
      props: { ...hvProps(33, !UNDERGROUND_DISTRICTS.has(districtAt(mid).id), `ST-33-${k + 1}`, primary.id), name: `33 kV line ${primary.name.split(' 110')[0]} – ${s.name.split(' 33')[0]}` },
    });
  });
  {
    const ind = distribution.find((s) => s.id === 'ELE-SSD-07')!;
    lines.push({
      id: nextLine(), pts: routed(solarOut, ind.p, -12), from: 'ELE-SOL-01', to: ind.id,
      props: { ...hvProps(33, true, 'SOLAR-33', 'ELE-SOL-01'), name: '33 kV solar evacuation line' },
    });
  }

  /* 11 kV network --------------------------------------------------------------------------- */
  const ways: Way<UtilData>[] = corridorWays(roads, (c) => OFFSETS[c], () => 'distribution');
  const corridor = ways.slice();
  for (const s of distribution) {
    let best = { foot: s.p, d: Infinity };
    for (const w of corridor) {
      const r = pointPolyline(s.p, w.pts);
      if (r.d < best.d) best = { foot: r.foot, d: r.d };
    }
    ways.push({ id: `U-${s.id}`, pts: [s.p, add(best.foot, mul(unit(sub(best.foot, s.p)), 3))], data: { kind: 'feeder_link' } });
  }
  const net = buildNetwork(ways, distribution.map((s) => s.p));
  const { atNode } = adjacency(net);
  const subAtNode = new Map<number, string>(net.protectedNodes.map((n, i) => [n, distribution[i].id]));

  // Feeders: multi-source shortest paths from each substation over the 11 kV network.
  const best = new Map<number, { d: number; sub: string; feeder: string }>();
  const queue: { d: number; n: number; sub: string; feeder: string }[] = [];
  for (const [n, sub] of subAtNode) {
    best.set(n, { d: 0, sub, feeder: `${sub}-BUS` });
    queue.push({ d: 0, n, sub, feeder: `${sub}-BUS` });
  }
  while (queue.length) {
    queue.sort((a, b) => a.d - b.d);
    const cur = queue.shift()!;
    if (cur.d > best.get(cur.n)!.d) continue;
    (atNode.get(cur.n) ?? []).forEach((ei, order) => {
      const e = net.edges[ei];
      const v = e.a === cur.n ? e.b : e.a;
      if (subAtNode.has(v)) return;
      const d = cur.d + polylineLength(e.pts);
      // Leaving the feeder link's far end starts a numbered feeder.
      const feeder = cur.feeder.endsWith('-BUS') && e.way.data.kind !== 'feeder_link' ? `${cur.sub}-F${order + 1}` : cur.feeder;
      if (d < (best.get(v)?.d ?? Infinity)) {
        best.set(v, { d, sub: cur.sub, feeder });
        queue.push({ d, n: v, sub: cur.sub, feeder });
      }
    });
  }

  const nodeIds = new Map<number, string>();
  let nn = 0;
  const order = net.nodes.map((_, i) => i).sort((a, b) => net.nodes[a][1] - net.nodes[b][1] || net.nodes[a][0] - net.nodes[b][0]);
  for (const i of order) nodeIds.set(i, subAtNode.get(i) ?? `EN-${pad(++nn, 4)}`);
  const edgeIds = net.edges.map(() => nextLine());
  const edgeFeeder = net.edges.map((e) => {
    const a = best.get(e.a);
    const b = best.get(e.b);
    const near = !a ? b : !b ? a : a.d <= b.d ? a : b;
    return e.way.data.kind === 'feeder_link' ? { sub: near!.sub, feeder: `${near!.sub}-BUS` } : { sub: near!.sub, feeder: near!.feeder };
  });

  net.edges.forEach((e, i) => {
    const length = polylineLength(e.pts);
    const mid = pointAlong(e.pts, length / 2).p;
    const link = e.way.data.kind === 'feeder_link';
    const underground = link || UNDERGROUND_DISTRICTS.has(districtAt(mid).id);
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
    lines.push({
      id: edgeIds[i], pts: e.pts, from: nodeIds.get(e.a)!, to: nodeIds.get(e.b)!,
      props: {
        name: link ? `11 kV feeder link from ${edgeFeeder[i].sub}` : `11 kV ${underground ? 'cable' : 'line'}, ${road}`,
        line_type: link ? 'feeder_link' : underground ? 'underground_cable' : 'distribution_line',
        voltage_kv: 11, voltage_category: 'medium_voltage',
        construction: underground ? 'underground' : 'overhead',
        conductor: underground ? 'XLPE 3C × 300 mm² Al' : 'ACSR Dog 100 mm²',
        circuit_count: 1,
        status: rng.weighted([['energised', 95], ['under_maintenance', 3], ['de_energised', 2]] as const),
        source_substation_id: edgeFeeder[i].sub,
        feeder_id: edgeFeeder[i].feeder,
        ...(along ? { along_road_segment_id: along } : {}),
      },
    });
  });

  for (const i of order) {
    if (subAtNode.has(i) || !atNode.has(i)) continue;
    const list = atNode.get(i)!;
    const feeders = [...new Set(list.map((k) => edgeFeeder[k].feeder))];
    const p = net.nodes[i];
    const id = nodeIds.get(i)!;
    nodeFeatures.push(pointFeature(p, {
      id, feature_type: 'electricity_network_node',
      name: `${feeders.length > 1 ? 'Normally-open point' : '11 kV node'} ${id}`,
      district_id: districtAt(p).id,
      node_type: list.length >= 3 ? 'junction' : list.length === 2 ? 'connection' : 'end',
      voltage_kv: 11, connected_line_ids: [], normally_open_point: feeders.length > 1, feeder_ids: feeders,
    }));
  }

  /* Connectivity lists (computed once from line ends) ------------------------------------------ */
  const linesAt = new Map<string, string[]>();
  for (const l of lines) {
    linesAt.set(l.from, [...(linesAt.get(l.from) ?? []), l.id]);
    if (l.to !== l.from) linesAt.set(l.to, [...(linesAt.get(l.to) ?? []), l.id]);
  }
  for (const f of nodeFeatures) f.properties.connected_line_ids = linesAt.get(f.properties.id) ?? [];

  const lineFeatures = lines.map((l) => {
    const length = polylineLength(l.pts);
    const mid = pointAlong(l.pts, length / 2).p;
    const connected = [...new Set([...(linesAt.get(l.from) ?? []), ...(linesAt.get(l.to) ?? [])])].filter((x) => x !== l.id);
    const { name, ...rest } = l.props;
    return lineFeature(l.pts, {
      id: l.id, feature_type: 'power_line', name: String(name), district_id: districtAt(mid).id,
      ...rest, from_node_id: l.from, to_node_id: l.to, connected_line_ids: connected, length_m: r1(length),
    });
  });

  /* Facilities ------------------------------------------------------------------------------ */
  facilities.push(polygonFeature([gspRing], {
    id: 'ELE-GSP-01', feature_type: 'power_supply_facility', name: 'Navapura 230/110 kV Grid Supply Point', district_id: districtAt(gspOut).id,
    facility_type: 'grid_supply_point', capacity_mw: 600, voltage_levels: '230 kV / 110 kV',
    connected_line_ids: linesAt.get('ELE-GSP-01') ?? [], area_m2: r0(ringArea(gspRing)), status: 'operational',
  }));
  facilities.push(polygonFeature([solarRing], {
    id: 'ELE-SOL-01', feature_type: 'power_supply_facility', name: 'Southfield Solar Park', district_id: districtAt(solarOut).id,
    facility_type: 'solar_power_plant', capacity_mw: 45, voltage_levels: '33 kV',
    connected_line_ids: linesAt.get('ELE-SOL-01') ?? [], area_m2: r0(ringArea(solarRing)), status: 'operational',
  }));
  for (const s of primaries) {
    facilities.push(pointFeature(s.p, {
      id: s.id, feature_type: 'substation', name: s.name, district_id: districtAt(s.p).id,
      substation_type: 'primary_substation', voltage_ratio: '110/33 kV', capacity_mva: rng.pick([100, 126, 160]),
      upstream_facility_id: 'ELE-GSP-01', connected_line_ids: linesAt.get(s.id) ?? [], status: 'operational',
    }));
  }
  for (const s of distribution) {
    facilities.push(pointFeature(s.p, {
      id: s.id, feature_type: 'substation', name: s.name, district_id: districtAt(s.p).id,
      substation_type: 'distribution_substation', voltage_ratio: '33/11 kV', capacity_mva: rng.pick([16, 20, 25, 31.5]),
      upstream_facility_id: s.primary, connected_line_ids: linesAt.get(s.id) ?? [], status: 'operational',
    }));
  }

  // Distribution transformers on 11 kV sections longer than 150 m (not on river crossings).
  const transformers: { id: string; p: P; line: string; sub: string; dir: P }[] = [];
  net.edges.forEach((e, i) => {
    if (e.way.data.kind === 'feeder_link') return;
    const length = polylineLength(e.pts);
    if (length < 150) return;
    const { p, dir } = pointAlong(e.pts, length / 2);
    if (p[1] > 3000 && p[1] < 4200 && Math.abs(dir[0]) < 0.5) return;
    const id = `ELE-TRF-${pad(transformers.length + 1, 4)}`;
    transformers.push({ id, p, line: edgeIds[i], sub: edgeFeeder[i].sub, dir });
    const district = districtAt(p);
    const underground = UNDERGROUND_DISTRICTS.has(district.id);
    const kva = district.type === 'industrial' ? rng.pick([630, 1000]) : district.type === 'residential' ? rng.pick([250, 400, 500]) : rng.pick([400, 500, 630]);
    facilities.push(pointFeature(p, {
      id, feature_type: 'transformer', name: `Distribution transformer ${id.slice(-4)} (${district.locality})`, district_id: district.id,
      capacity_kva: kva, voltage_ratio: '11/0.415 kV', mounting: underground ? 'plinth_mounted' : 'pole_mounted',
      connected_line_ids: [edgeIds[i]], substation_id: edgeFeeder[i].sub, install_year: rng.int(1990, 2024),
      status: rng.weighted([['operational', 95], ['faulty', 2], ['under_maintenance', 3]] as const),
    }));
  });
  // Feeder pillars beside every eighth transformer, on the side away from the road.
  transformers.forEach((t, k) => {
    if (k % 8 !== 0) return;
    const p = add(t.p, mul(leftNormal(t.dir), -9));
    facilities.push(pointFeature(p, {
      id: `ELE-FDP-${pad(k / 8 + 1, 3)}`, feature_type: 'electricity_distribution_point', name: `LT feeder pillar near ${t.id}`,
      district_id: districtAt(p).id, point_type: districtAt(p).type === 'central_business' ? 'ring_main_unit' : 'feeder_pillar',
      transformer_id: t.id, outgoing_circuits: rng.int(4, 8), status: 'operational',
    }));
  });

  /* Service connections ------------------------------------------------------------------------ */
  const connections: OutFeature[] = [];
  const mvEdges = net.edges.map((e, i) => ({ e, i })).filter(({ e }) => e.way.data.kind !== 'feeder_link');
  let nc = 0;
  for (const c of consumers) {
    let start: P;
    let ref: { line_id?: string; transformer_id?: string };
    let sub: string;
    if (c.ht) {
      let bestEdge = { i: -1, foot: c.p as P, d: Infinity };
      for (const { e, i } of mvEdges) {
        const r = pointPolyline(c.p, e.pts);
        if (r.d < bestEdge.d) bestEdge = { i, foot: r.foot, d: r.d };
      }
      start = bestEdge.foot;
      ref = { line_id: edgeIds[bestEdge.i] };
      sub = edgeFeeder[bestEdge.i].sub;
    } else {
      const t = transformers.reduce((b, x) => (dist(x.p, c.p) < dist(b.p, c.p) ? x : b));
      start = t.p;
      ref = { transformer_id: t.id };
      sub = t.sub;
    }
    const end = c.ring ? pointPolyline(start, c.ring).foot : c.p;
    if (dist(start, end) < 1) continue;
    nc += 1;
    connections.push(lineFeature([start, end], {
      id: `ELE-CON-${pad(nc, 4)}`, feature_type: 'electricity_service_connection', name: `Power supply to ${c.name}`,
      district_id: districtAt(end).id, facility_id: c.id, supply_type: c.ht ? 'ht_11kv' : 'lt_415v', ...ref, substation_id: sub,
      sanctioned_load_kw: c.loadKw, backup_power: c.category === 'healthcare' || c.category === 'water_utility' || c.featureType === 'railway_station',
      status: 'active',
    }));
  }

  return { lines: lineFeatures, nodes: nodeFeatures, facilities, connections };
}

/** Drop vertices that lie on a straight line between their neighbours. */
function simplify(pts: P[]): P[] {
  const out: P[] = [pts[0]];
  for (let i = 1; i < pts.length - 1; i++) {
    const a = out[out.length - 1];
    const b = pts[i];
    const c = pts[i + 1];
    const cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    if (Math.abs(cross) > 1e-6 * dist(a, c)) out.push(b);
  }
  out.push(pts[pts.length - 1]);
  return out;
}
