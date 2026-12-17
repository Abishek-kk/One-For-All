/**
 * Waste management: collection points along streets, transfer stations, processing, recycling
 * and the landfill, and vehicle routes that follow the road network.
 *
 *   bins / community points ──collection routes──▶ transfer stations ──haul routes──▶
 *   processing facility ──residue──▶ landfill
 */
import { dist, pointAlong, pointInPolygon, pointPolyline, type P } from './geo';
import { FIXED_SITES, districtAt } from './layout';
import { lineFeature, pad, pointFeature, r1, type OutFeature } from './features';
import { COST_NO_HIGHWAY, COST_PREFER_MAJOR, RoadGraph } from './graph';
import { ROAD_SPECS, type RoadNetwork, type RoadSegment } from './roads';
import type { SitePlanner } from './sites';
import type { FacilityWriter } from './places';
import type { Rng } from './rng';

export interface WasteResult {
  points: OutFeature[];
  facilities: OutFeature[];
  routes: OutFeature[];
}

interface Stop {
  id: string;
  type: 'waste_bin' | 'community_collection_point';
  p: P;
  segment: RoadSegment;
  props: Record<string, unknown>;
  routeId?: string;
}

const BIN_CATEGORIES = new Set(['secondary', 'residential', 'local_street', 'service']);
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function buildWaste(roads: RoadNetwork, planner: SitePlanner, rng: Rng, w: FacilityWriter): WasteResult {
  const graph = new RoadGraph(roads);
  const facilities: OutFeature[] = [];

  /* Facilities --------------------------------------------------------------------------------- */
  const stations: { id: string; name: string; ring: P[]; p: P }[] = [];
  const addStation = (id: string, name: string, ring: P[]) => stations.push({ id, name, ring, p: planner.sites.find((s) => s.id === id)!.p });
  addStation('WST-TS-01', 'Lakeside North Transfer Station', planner.explicitPolygon('WST-TS-01', FIXED_SITES['WST-TS-01']));
  {
    const b = planner.blockNear([4800, 900], (x) => x.district.id === 'DIST-PUB');
    addStation('WST-TS-02', 'Nagarseva Transfer Station', planner.polygonInBlock(b, 'WST-TS-02', 15));
    b.landUse = 'public_utility';
  }
  {
    const b = planner.blockNear([8800, 900], (x) => x.district.id === 'DIST-IND');
    addStation('WST-TS-03', 'Southfield East Transfer Station', planner.polygonInBlock(b, 'WST-TS-03', 15));
    b.landUse = 'public_utility';
  }
  stations.forEach((s, k) => {
    facilities.push(w.make(s.ring, {
      id: s.id, feature_type: 'waste_transfer_station', name: s.name, category: 'Waste transfer station',
      capacity_tpd: [350, 420, 380][k],
    }));
  });
  const procBlock = planner.blockNear([7200, 900], (x) => x.district.id === 'DIST-IND');
  const procRing = planner.polygonInBlock(procBlock, 'WST-PRC-01', 15);
  procBlock.landUse = 'public_utility';
  facilities.push(w.make(procRing, {
    id: 'WST-PRC-01', feature_type: 'waste_processing_facility', name: 'Navapura Integrated Waste Processing Plant', category: 'Waste processing',
    process_type: 'Windrow composting, material recovery facility, refuse-derived fuel', capacity_tpd: 900,
  }));
  const recBlock = planner.blockNear([6000, 2100], (x) => x.district.id === 'DIST-IND');
  const recRing = planner.polygonInBlock(recBlock, 'WST-RCY-01', 20);
  recBlock.landUse = 'industrial';
  facilities.push(w.make(recRing, {
    id: 'WST-RCY-01', feature_type: 'recycling_centre', name: 'Southfield Recycling Centre', category: 'Recycling centre',
    materials: ['paper', 'plastics', 'metals', 'glass', 'e-waste'], capacity_tpd: 120,
  }));
  const recP = planner.point('WST-RCY-02', 'DIST-COM');
  facilities.push(w.make(recP, {
    id: 'WST-RCY-02', feature_type: 'recycling_centre', name: 'Harbourgate Dry Waste Collection Centre', category: 'Recycling centre',
    materials: ['paper', 'plastics', 'cardboard'], capacity_tpd: 15,
  }));
  const landfillRing = planner.explicitPolygon('WST-LDF-01', FIXED_SITES['WST-LDF-01']);
  facilities.push(w.make(landfillRing, {
    id: 'WST-LDF-01', feature_type: 'landfill', name: 'Southfield Engineered Landfill', category: 'Landfill',
    total_capacity_tonnes: 4_800_000, remaining_capacity_pct: 38, lined: true,
  }));

  /* Collection points ------------------------------------------------------------------------- */
  const stops: Stop[] = [];
  const blocked = (p: P) => planner.sites.some((s) => s.ring && (pointInPolygon(p, s.ring) || pointPolyline(p, s.ring).d < 4));
  let nb = 0;
  for (const s of roads.segments) {
    if (!BIN_CATEGORIES.has(s.category) || s.structureIds.length > 0 || s.length < 160) continue;
    const off = ROAD_SPECS[s.category].width / 2 + 3;
    for (let d = 70; d < s.length - 60; d += 300) {
      const { p: c, dir } = pointAlong(s.pts, d);
      if (c[1] > 3000 && c[1] < 4200) continue;
      const p: P = [c[0] - dir[1] * off, c[1] + dir[0] * off];
      if (blocked(p)) continue;
      nb += 1;
      const district = districtAt(p);
      const busy = district.type === 'central_business' || district.type === 'commercial';
      stops.push({
        id: `WST-BIN-${pad(nb, 4)}`, type: 'waste_bin', p, segment: s,
        props: {
          name: `Bin ${nb} on ${s.name}`,
          bin_type: busy ? rng.weighted([['smart_bin', 4], ['twin_bin_wet_dry', 6]] as const) : rng.weighted([['litter_bin', 5], ['twin_bin_wet_dry', 5]] as const),
          capacity_l: busy ? 240 : rng.pick([120, 240]),
          collection_frequency: busy ? 'twice daily' : 'daily',
          status: rng.weighted([['in_service', 92], ['damaged', 3], ['overflow_reported', 5]] as const),
        },
      });
    }
  }
  const ccpPlan: [string, number][] = [['DIST-RES', 12], ['DIST-CBD', 5], ['DIST-COM', 5], ['DIST-EDU', 3], ['DIST-HLT', 3], ['DIST-IND', 2]];
  let nc = 0;
  for (const [did, count] of ccpPlan) {
    for (let k = 0; k < count; k++) {
      nc += 1;
      const id = `WST-CCP-${pad(nc, 3)}`;
      const p = planner.point(id, did, { minSpacing: 150 });
      const acc = planner.access(p, districtAt(p).locality);
      stops.push({
        id, type: 'community_collection_point', p, segment: acc.segment,
        props: {
          name: `${districtAt(p).locality} Community Collection Point ${nc}`,
          capacity_m3: rng.pick([4.5, 6, 9]), container_count: rng.int(2, 5),
          waste_streams: ['wet', 'dry', ...(rng.chance(0.4) ? ['sanitary'] : [])],
          status: rng.weighted([['in_service', 9], ['overflow_reported', 1]] as const),
        },
      });
    }
  }

  /* Routes ----------------------------------------------------------------------------------- */
  const routes: OutFeature[] = [];
  const junctionOfSite = (ring: P[], p: P) => {
    const acc = planner.access(ring, districtAt(p).locality).segment;
    const a = roads.junctionById.get(acc.from)!;
    const b = roads.junctionById.get(acc.to)!;
    return dist(a.p, p) <= dist(b.p, p) ? a.id : b.id;
  };
  const stationJunction = new Map(stations.map((s) => [s.id, junctionOfSite(s.ring, s.p)]));
  let nr = 0;

  const routeFeature = (waypoints: string[], props: Record<string, unknown>, cost = COST_NO_HIGHWAY) => {
    const junctions: string[] = [waypoints[0]];
    const segs: RoadSegment[] = [];
    for (let i = 1; i < waypoints.length; i++) {
      if (waypoints[i] === junctions[junctions.length - 1]) continue;
      const path = graph.shortest(junctions[junctions.length - 1], waypoints[i], cost);
      junctions.push(...path.junctions.slice(1));
      segs.push(...path.segments);
    }
    const pts = graph.polyline(junctions, segs);
    const length = segs.reduce((s, x) => s + x.length, 0);
    const mid = pointAlong(pts, length / 2).p;
    const segIds = [...new Set(segs.map((s) => s.id))];
    const districts = [...new Set(segs.map((s) => districtAt(pointAlong(s.pts, s.length / 2).p).id))];
    nr += 1;
    const id = `WST-RTE-${pad(nr, 3)}`;
    routes.push(lineFeature(pts, {
      id, name: String(props.name), feature_type: 'waste_collection_route', district_id: districtAt(mid).id,
      ...props, road_segment_ids: segIds, district_ids: districts, length_km: r1(length / 1000), status: 'active',
    }));
    return id;
  };

  // Assign stops to the nearest transfer station, then cut each station's stops into routes of
  // up to 40 stops by sweeping around the station.
  const byStation = new Map<string, Stop[]>(stations.map((s) => [s.id, []]));
  for (const stop of stops) {
    const st = stations.reduce((b, s) => (dist(s.p, stop.p) < dist(b.p, stop.p) ? s : b));
    byStation.get(st.id)!.push(stop);
  }
  for (const st of stations) {
    const list = byStation.get(st.id)!;
    list.sort((a, b) => Math.atan2(a.p[1] - st.p[1], a.p[0] - st.p[0]) - Math.atan2(b.p[1] - st.p[1], b.p[0] - st.p[0]));
    for (let k = 0; k < list.length; k += 40) {
      const chunk = list.slice(k, k + 40);
      // Visit in nearest-neighbour order from the station.
      const ordered: Stop[] = [];
      let cur = st.p;
      const left = chunk.slice();
      while (left.length) {
        let bi = 0;
        left.forEach((s, i) => {
          if (dist(s.p, cur) < dist(left[bi].p, cur)) bi = i;
        });
        const [next] = left.splice(bi, 1);
        ordered.push(next);
        cur = next.p;
      }
      const home = stationJunction.get(st.id)!;
      const waypoints = [home];
      for (const s of ordered) waypoints.push(s.segment.from, s.segment.to); // drive along the stop's street
      waypoints.push(home);
      const busy = ordered.filter((s) => {
        const t = districtAt(s.p).type;
        return t === 'central_business' || t === 'commercial';
      }).length > ordered.length / 2;
      const id = routeFeature(waypoints, {
        name: `${st.name.replace(' Transfer Station', '')} collection route ${k / 40 + 1}`,
        route_type: 'primary_collection', vehicle_type: busy ? 'Compactor truck (14 m³)' : 'Tipper (6 m³)',
        schedule_days: busy ? DAYS : DAYS.slice(0, 6), start_time: busy ? '22:00' : rng.pick(['06:00', '06:30', '07:00']),
        shift: busy ? 'night' : 'morning', start_facility_id: st.id, end_facility_id: st.id,
        served_point_ids: ordered.map((s) => s.id), stop_count: ordered.length,
      });
      ordered.forEach((s) => (s.routeId = id));
    }
  }
  // Transfer haul: each station → processing plant; processing residue → landfill.
  const procJ = junctionOfSite(procRing, planner.sites.find((s) => s.id === 'WST-PRC-01')!.p);
  const landfillJ = junctionOfSite(landfillRing, planner.sites.find((s) => s.id === 'WST-LDF-01')!.p);
  for (const st of stations) {
    routeFeature([stationJunction.get(st.id)!, procJ], {
      name: `Haul route ${st.name.replace(' Transfer Station', '')} → processing plant`, route_type: 'transfer_haul',
      vehicle_type: 'Hook-loader with 20 m³ container', schedule_days: DAYS, start_time: '11:00', shift: 'afternoon',
      start_facility_id: st.id, end_facility_id: 'WST-PRC-01', served_point_ids: [], stop_count: 0,
    }, COST_PREFER_MAJOR);
  }
  routeFeature([procJ, landfillJ], {
    name: 'Residue haul route processing plant → landfill', route_type: 'transfer_haul', vehicle_type: 'Tipper truck (16 t)',
    schedule_days: DAYS.slice(0, 6), start_time: '15:00', shift: 'afternoon', start_facility_id: 'WST-PRC-01', end_facility_id: 'WST-LDF-01',
    served_point_ids: [], stop_count: 0,
  }, COST_PREFER_MAJOR);

  const points = stops.map((s) => {
    const { name, ...rest } = s.props;
    return pointFeature(s.p, {
      id: s.id, feature_type: s.type, name: String(name), district_id: districtAt(s.p).id,
      ...rest, road_segment_id: s.segment.id, collection_route_id: s.routeId!,
    });
  });
  return { points, facilities, routes };
}
