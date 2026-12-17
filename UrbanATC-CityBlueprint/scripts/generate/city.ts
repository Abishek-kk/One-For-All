/** Master city map layers: boundary, districts, land use and water bodies. */
import { closeRing, ellipse, insetConvex, polylineLength, rectCenter, signedArea, openRing, type P } from './geo';
import {
  BOUNDARY, CITY, DISTRICTS, RING, RIVER_HALF_WIDTH, districtAt, riverCentreline, riverCorridorParcels, riverY, type Block,
} from './layout';
import { lineFeature, pad, polygonFeature, r0, r1, type OutFeature } from './features';
import type { Rng } from './rng';

export const RIVER_ID = 'HYD-RIV-01';
export const LAKE_ID = 'HYD-LAK-01';
export const LAKE_CENTRE: P = [2400, 8400];

const area = (ring: P[]) => Math.abs(signedArea(openRing(ring)));

export function lakeRing(): P[] {
  return ellipse(LAKE_CENTRE, 330, 240, 40, (i) => 1 + 0.06 * Math.sin(i * 1.7) + 0.04 * Math.cos(i * 0.9));
}

export interface Drain {
  id: string;
  name: string;
  pts: P[];
  outfall: string;
  lined: boolean;
  width: number;
}

/** Open stormwater channels draining to the river. */
export function drainageChannels(): Drain[] {
  const north = (x: number) => riverY(x) + RIVER_HALF_WIDTH - 2;
  const south = (x: number) => riverY(x) - RIVER_HALF_WIDTH + 2;
  return [
    { id: 'HYD-DRN-01', name: 'Lake Park outflow channel', pts: [[2400, LAKE_CENTRE[1] - 236], [2550, 7900], [2550, north(2550)]], outfall: RIVER_ID, lined: true, width: 6 },
    { id: 'HYD-DRN-02', name: 'Kendra storm drain', pts: [[6000, 6560], [6000, north(6000)]], outfall: RIVER_ID, lined: true, width: 4 },
    { id: 'HYD-DRN-03', name: 'Southfield industrial drain', pts: [[8100, 650], [8100, south(8100)]], outfall: RIVER_ID, lined: false, width: 8 },
  ];
}

export function boundaryFeature(): OutFeature {
  const ring = closeRing(BOUNDARY);
  return polygonFeature([ring], {
    id: CITY.id, feature_type: 'city_boundary', name: `${CITY.name} (simulated city)`, district_id: CITY.id,
    city_code: CITY.code, area_km2: Math.round(area(ring) / 1e4) / 100, perimeter_km: r1(polylineLength(ring) / 1000),
    population_simulated: CITY.population,
  });
}

export function districtFeatures(): OutFeature[] {
  return DISTRICTS.map((d) =>
    polygonFeature([d.polygon], {
      id: d.id, feature_type: 'district', name: d.name, district_id: d.id, district_code: d.code,
      district_type: d.type, locality_name: d.locality, area_km2: Math.round(area(d.polygon) / 1e4) / 100,
      population_simulated: d.population, description: d.description,
    }),
  );
}

const DEFAULT_USE: Record<string, [string, number][]> = {
  residential: [['residential_high_density', 4], ['residential_low_density', 5], ['mixed_use', 1]],
  central_business: [['central_business', 7], ['mixed_use', 2], ['commercial', 1]],
  commercial: [['commercial', 8], ['mixed_use', 2]],
  educational: [['institutional', 5], ['residential_low_density', 4], ['mixed_use', 1]],
  healthcare: [['healthcare', 4], ['residential_low_density', 4], ['mixed_use', 2]],
  industrial: [['industrial', 1]],
  public_infrastructure: [['public_utility', 5], ['government', 2], ['industrial', 3]],
};

const SPECIAL_USE: Record<string, string> = {
  '0-0': 'open_land', '2-0': 'public_utility', '7-0': 'public_utility', '8-0': 'public_utility', '1-1': 'public_utility',
  '0-6': 'public_utility',
};

export function landUseFeatures(blocks: Block[], rng: Rng): OutFeature[] {
  const out: OutFeature[] = [];
  let n = 0;
  const add = (ring: P[], cls: string, ref: string, hole?: P[]) => {
    n += 1;
    const a = area(ring) - (hole ? area(hole) : 0);
    out.push(polygonFeature(hole ? [ring, hole] : [ring], {
      id: `LU-${pad(n, 4)}`, feature_type: 'land_use_parcel',
      name: `${cls.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())} parcel ${ref}`,
      district_id: districtAt(hole ? ring[0] : rectCenterOf(ring)).id, land_use_class: cls, area_m2: r0(a), block_ref: ref,
    }));
  };
  for (const b of blocks) {
    const cls = b.landUse || SPECIAL_USE[b.cell.key] || rng.weighted(DEFAULT_USE[b.district.type] as [string, number][]);
    b.landUse = cls;
    add(b.polygon, cls, b.id.slice(1));
  }
  for (const parcel of riverCorridorParcels()) {
    add(parcel.ring, 'riverfront_green', `${parcel.key}-${parcel.side}`);
  }
  // Green belt between the Outer Ring Road and the city boundary.
  add(closeRing(insetConvex(BOUNDARY, 5)), 'open_land', 'green-belt', closeRing(insetConvex(RING, -25)));
  return out;
}

function rectCenterOf(ring: P[]): P {
  const xs = ring.map((p) => p[0]);
  const ys = ring.map((p) => p[1]);
  return rectCenter([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]);
}

export function waterBodyFeatures(ponds: { id: string; name: string; ring: P[] }[]): OutFeature[] {
  const centre = riverCentreline();
  // South bank west → east, then north bank east → west: a counter-clockwise ring.
  const southBank = centre.map(([x, y]): P => [x, y - RIVER_HALF_WIDTH]);
  const northBank = centre.map(([x, y]): P => [x, y + RIVER_HALF_WIDTH]).reverse();
  const out: OutFeature[] = [
    polygonFeature([closeRing([...southBank, ...northBank])], {
      id: RIVER_ID, feature_type: 'river', name: 'Vellaru River', district_id: CITY.id,
      width_m: RIVER_HALF_WIDTH * 2, length_km: r1(polylineLength(centre) / 1000), flow_direction: 'West to east, into the Bay of Bengal',
    }),
  ];
  const lake = lakeRing();
  out.push(polygonFeature([lake], {
    id: LAKE_ID, feature_type: 'lake', name: 'Vasanth Nagar Lake', district_id: districtAt(LAKE_CENTRE).id,
    area_m2: r0(area(lake)), max_depth_m: 6.5, use: 'Recreation, groundwater recharge and flood storage',
  }));
  for (const p of ponds) {
    out.push(polygonFeature([p.ring], {
      id: p.id, feature_type: 'retention_pond', name: p.name, district_id: districtAt(rectCenterOf(p.ring)).id,
      area_m2: r0(area(p.ring)), capacity_m3: r0(area(p.ring) * 2.5),
    }));
  }
  for (const d of drainageChannels()) {
    out.push(lineFeature(d.pts, {
      id: d.id, feature_type: 'drainage_channel', name: d.name, district_id: districtAt(d.pts[Math.floor(d.pts.length / 2)]).id,
      channel_type: d.lined ? 'lined' : 'unlined', width_m: d.width, length_m: r1(polylineLength(d.pts)), outfall_feature_id: d.outfall,
    }));
  }
  return out;
}
