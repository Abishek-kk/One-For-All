/**
 * Important places and facilities: education, healthcare, commercial, public and transport,
 * plus public parking areas (written to the traffic layer).
 */
import { dist, pointAlong, pointPolyline, polylineLength, rectCenter, type P, type Rect } from './geo';
import { CITY, DISTRICTS, FIXED_SITES, RAIL_Y, districtAt, riverCorridorParcels, type Block, type District } from './layout';
import { lineFeature, pad, pointFeature, polygonFeature, r0, r1, type OutFeature, type Props } from './features';
import { ROAD_SPECS, type RoadNetwork } from './roads';
import { ringArea, type SitePlanner } from './sites';
import type { Rng } from './rng';

const D = Object.fromEntries(DISTRICTS.map((d) => [d.code, d])) as Record<string, District>;

export interface PlacesResult {
  educational: OutFeature[];
  healthcare: OutFeature[];
  commercial: OutFeature[];
  public: OutFeature[];
  transport: OutFeature[];
  parking: OutFeature[];
  railwayPts: P[];
  railwayId: string;
  /** Facilities that receive water and electricity service connections. */
  consumers: Consumer[];
}

export interface Consumer {
  id: string;
  featureType: string;
  name: string;
  p: P;
  ring?: P[];
  category: 'healthcare' | 'institutional' | 'commercial' | 'industrial' | 'public' | 'water_utility';
  loadKw: number;
  ht: boolean;
}

export class FacilityWriter {
  private readonly names = new Set<string>();

  constructor(readonly planner: SitePlanner, readonly rng: Rng) {}

  uniqueName(name: string): string {
    let n = name;
    let k = 2;
    while (this.names.has(n)) n = `${name} ${k++}`;
    this.names.add(n);
    return n;
  }

  /** A facility feature with access road, address and status. */
  make(geom: P | P[], props: { id: string; feature_type: string; name: string; category: string } & Record<string, unknown>, status = 'operational'): OutFeature {
    const isPolygon = Array.isArray(geom[0]);
    const centre = isPolygon ? this.planner.sites.find((s) => s.id === props.id)?.p ?? (geom as P[])[0] : (geom as P);
    const district = districtAt(centre);
    const access = this.planner.access(geom, district.locality);
    const full: Props = {
      ...props,
      name: this.uniqueName(props.name),
      district_id: district.id,
      address: access.address,
      access_road_segment_id: access.segment.id,
      access_road_name: access.segment.name,
      access_distance_m: r1(access.distance),
      status,
      ...(isPolygon ? { area_m2: r0(ringArea(geom as P[])) } : {}),
    };
    return isPolygon ? polygonFeature([geom as P[]], full) : pointFeature(geom as P, full);
  }
}

const blockOf = (planner: SitePlanner, key: string): Block => {
  const b = planner.blocks.find((x) => x.cell.key === key);
  if (!b) throw new Error(`no block for cell ${key}`);
  return b;
};

export function buildPlaces(planner: SitePlanner, roads: RoadNetwork, rng: Rng, w: FacilityWriter): PlacesResult {
  const consumers: Consumer[] = [];
  const consumer = (f: OutFeature, category: Consumer['category'], loadKw: number, ht = false) => {
    const g = f.geometry;
    const site = planner.sites.find((s) => s.id === f.properties.id)!;
    consumers.push({
      id: f.properties.id, featureType: f.properties.feature_type, name: f.properties.name,
      p: site.p, ring: g.type === 'Polygon' ? site.ring : undefined, category, loadKw, ht,
    });
    return f;
  };

  /* Educational ------------------------------------------------------------------------------ */
  const educational: OutFeature[] = [];
  const uni = [
    { key: '3-6', id: 'EDU-UNI-01', name: 'Navapura State University', type: 'state_university', students: 18_000, faculties: 9 },
    { key: '3-5', id: 'EDU-UNI-02', name: 'Navapura Institute of Technology', type: 'technical_university', students: 9_500, faculties: 6 },
  ];
  for (const u of uni) {
    const ring = planner.polygonInBlock(blockOf(planner, u.key), u.id, 30);
    blockOf(planner, u.key).landUse = 'institutional';
    educational.push(consumer(w.make(ring, {
      id: u.id, feature_type: 'university', name: u.name, category: 'University',
      university_type: u.type, student_capacity: u.students, faculty_count: u.faculties,
    }), 'institutional', 2500, true));
  }
  const colleges: { id: string; name: string; type: string; block: Block; uni: string; students: number }[] = [
    { id: 'EDU-COL-01', name: 'Vidya Vihar Arts and Science College', type: 'arts_and_science', block: blockOf(planner, '4-5'), uni: 'EDU-UNI-01', students: 4200 },
    { id: 'EDU-COL-02', name: 'Government College of Engineering', type: 'engineering', block: blockOf(planner, '4-6'), uni: 'EDU-UNI-02', students: 3800 },
    { id: 'EDU-COL-03', name: "Vasanth Nagar Women's College", type: 'womens_college', block: planner.blockNear([1500, 6000], (b) => b.district.id === 'DIST-RES'), uni: 'EDU-UNI-01', students: 2600 },
    { id: 'EDU-COL-04', name: 'Southfield Polytechnic College', type: 'polytechnic', block: planner.blockNear([6000, 1500], (b) => b.district.id === 'DIST-IND'), uni: 'EDU-UNI-02', students: 1900 },
  ];
  for (const c of colleges) {
    const ring = planner.polygonInBlock(c.block, c.id, c.block.cell.special ? 30 : 10);
    c.block.landUse = 'institutional';
    educational.push(consumer(w.make(ring, {
      id: c.id, feature_type: 'college', name: c.name, category: 'College',
      college_type: c.type, student_capacity: c.students, affiliated_university_id: c.uni,
    }), 'institutional', 600, true));
  }
  const schoolPlan: [string, number][] = [['RES', 12], ['EDU', 6], ['CBD', 2], ['COM', 3], ['HLT', 2], ['PUB', 2], ['IND', 3]];
  let n = 0;
  for (const [code, count] of schoolPlan) {
    for (let k = 0; k < count; k++) {
      n += 1;
      const id = `EDU-SCH-${pad(n, 3)}`;
      const p = planner.point(id, D[code].id, { minSpacing: 250 });
      const level = rng.weighted([['primary', 4], ['secondary', 3], ['higher_secondary', 3]] as const);
      const management = rng.weighted([['government', 5], ['aided', 2], ['private', 3]] as const);
      const road = planner.access(p, D[code].locality).segment.name.replace(/ (Street|Road|Lane|Cross Road|Avenue|Industrial Lane)( \d+)?$/, '');
      const levelName = { primary: 'Primary School', secondary: 'High School', higher_secondary: 'Higher Secondary School' }[level];
      const mgmt = { government: 'Government', aided: 'Aided', private: 'Public' }[management];
      educational.push(consumer(w.make(p, {
        id, feature_type: 'school', name: `${road} ${mgmt} ${levelName}`, category: 'School',
        school_level: level, management, student_capacity: level === 'primary' ? rng.int(4, 9) * 100 : rng.int(8, 22) * 100,
      }), 'institutional', 60));
    }
  }

  /* Healthcare ----------------------------------------------------------------------------- */
  const healthcare: OutFeature[] = [];
  const hospitals: { id: string; name: string; type: string; beds: number; trauma: boolean; ring: P[] }[] = [];
  {
    const b = blockOf(planner, '8-5');
    hospitals.push({ id: 'HLT-HOS-01', name: 'Navapura General Hospital', type: 'multi_speciality', beds: 750, trauma: true, ring: planner.polygonInBlock(b, 'HLT-HOS-01', 40) });
    b.landUse = 'healthcare';
    const b2 = blockOf(planner, '8-6');
    b2.occupiedBy = 'HLT-HOS-02';
    b2.landUse = 'healthcare';
    hospitals.push({ id: 'HLT-HOS-02', name: 'Arogya Medical College Hospital', type: 'medical_college_hospital', beds: 1100, trauma: true, ring: planner.explicitPolygon('HLT-HOS-02', FIXED_SITES['HLT-HOS-02']) });
    const b3 = planner.blockNear([6000, 4700], (x) => x.district.id === 'DIST-CBD');
    hospitals.push({ id: 'HLT-HOS-03', name: 'Kendra City Care Hospital', type: 'multi_speciality', beds: 320, trauma: false, ring: planner.polygonInBlock(b3, 'HLT-HOS-03', 10) });
    b3.landUse = 'healthcare';
    const b4 = planner.blockNear([1300, 7200], (x) => x.district.id === 'DIST-RES');
    hospitals.push({ id: 'HLT-HOS-04', name: 'Vasanth Nagar Community Hospital', type: 'community', beds: 150, trauma: false, ring: planner.polygonInBlock(b4, 'HLT-HOS-04', 10) });
    b4.landUse = 'healthcare';
    const b5 = planner.blockNear([8400, 1500], (x) => x.district.id === 'DIST-IND');
    hospitals.push({ id: 'HLT-HOS-05', name: "Southfield Industrial Workers' Hospital", type: 'industrial_workers', beds: 120, trauma: false, ring: planner.polygonInBlock(b5, 'HLT-HOS-05', 10) });
    b5.landUse = 'healthcare';
  }
  for (const h of hospitals) {
    healthcare.push(consumer(w.make(h.ring, {
      id: h.id, feature_type: 'hospital', name: h.name, category: 'Hospital',
      hospital_type: h.type, beds: h.beds, emergency_services: true, trauma_centre: h.trauma,
      ambulance_count: Math.max(2, Math.round(h.beds / 80)),
    }), 'healthcare', h.beds * 4, true));
  }
  const clinicPlan: [string, number][] = [['RES', 7], ['CBD', 3], ['COM', 3], ['HLT', 3], ['EDU', 2]];
  n = 0;
  for (const [code, count] of clinicPlan) {
    for (let k = 0; k < count; k++) {
      n += 1;
      const id = `HLT-CLN-${pad(n, 3)}`;
      const p = planner.point(id, D[code].id);
      const type = rng.weighted([['general_practice', 4], ['dental', 2], ['maternity', 1], ['diagnostic_centre', 2], ['paediatric', 1]] as const);
      const label = { general_practice: 'Family Clinic', dental: 'Dental Care', maternity: 'Maternity Home', diagnostic_centre: 'Diagnostics', paediatric: "Children's Clinic" }[type];
      healthcare.push(consumer(w.make(p, {
        id, feature_type: 'clinic', name: `${rng.pick(['Sri', 'New', 'City', 'Lotus', 'Care', 'Sunrise', 'Hope'])} ${D[code].locality} ${label}`,
        category: 'Clinic', clinic_type: type, operating_hours: type === 'diagnostic_centre' ? '07:00-21:00' : '09:00-20:00',
      }), 'healthcare', 25));
    }
  }
  n = 0;
  for (const d of DISTRICTS) {
    n += 1;
    const id = `HLT-PHC-${pad(n, 2)}`;
    const p = planner.point(id, d.id);
    healthcare.push(consumer(w.make(p, {
      id, feature_type: 'primary_health_centre', name: `${d.locality} Primary Health Centre`, category: 'Primary health centre',
      beds: rng.int(4, 12), catchment_population: Math.round(d.population / 1000) * 1000 / 2, operating_hours: '24 hours',
    }), 'healthcare', 40));
  }

  /* Commercial ----------------------------------------------------------------------------- */
  const commercial: OutFeature[] = [];
  const malls: [string, string, P][] = [
    ['COM-MAL-01', 'Kendra Central Mall', [6200, 4700]],
    ['COM-MAL-02', 'Riverside Galleria', [7200, 4500]],
    ['COM-MAL-03', 'Harbourgate Mall', [8600, 5000]],
    ['COM-MAL-04', 'Expressway Retail Park', [9600, 6000]],
  ];
  for (const [id, name, target] of malls) {
    const b = planner.blockNear(target, (x) => x.district.id === 'DIST-CBD' || x.district.id === 'DIST-COM');
    const ring = planner.polygonInBlock(b, id, 10);
    b.landUse = 'commercial';
    commercial.push(consumer(w.make(ring, {
      id, feature_type: 'shopping_mall', name, category: 'Shopping mall',
      floors: rng.int(3, 6), shop_count: rng.int(90, 240), parking_capacity: rng.int(4, 12) * 100,
    }), 'commercial', 1800, true));
  }
  const markets: [string, string, string, P, string][] = [
    ['COM-MKT-01', 'Vasanth Nagar Vegetable Market', 'vegetable', [2000, 5600], 'DIST-RES'],
    ['COM-MKT-02', 'Lakeside Fish Market', 'fish', [1500, 8200], 'DIST-RES'],
    ['COM-MKT-03', 'Harbourgate Wholesale Market', 'wholesale', [10_800, 4600], 'DIST-COM'],
    ['COM-MKT-04', 'Kendra Bazaar', 'general', [4800, 5000], 'DIST-CBD'],
    ['COM-MKT-05', 'Southfield Wholesale Grain Market', 'wholesale', [6400, 900], 'DIST-IND'],
  ];
  for (const [id, name, type, target, did] of markets) {
    const b = planner.blockNear(target, (x) => x.district.id === did);
    const ring = planner.polygonInBlock(b, id, 15);
    b.landUse = 'commercial';
    commercial.push(consumer(w.make(ring, {
      id, feature_type: 'market', name, category: 'Market', market_type: type, stall_count: rng.int(60, 400),
    }), 'commercial', 150));
  }
  const hotelPlan: [string, number][] = [['CBD', 6], ['COM', 5], ['HLT', 2], ['EDU', 1], ['IND', 1], ['RES', 1]];
  const hotelWords = ['Grand', 'Residency', 'Plaza', 'Comfort Inn', 'Riverside', 'Palace', 'Suites', 'Regency', 'Heritage', 'Bay View', 'Metro', 'Gateway'];
  n = 0;
  for (const [code, count] of hotelPlan) {
    for (let k = 0; k < count; k++) {
      n += 1;
      const id = `COM-HTL-${pad(n, 3)}`;
      const p = planner.point(id, D[code].id);
      const stars = code === 'CBD' ? rng.int(3, 5) : rng.int(2, 4);
      commercial.push(consumer(w.make(p, {
        id, feature_type: 'hotel', name: `Hotel ${D[code].locality} ${hotelWords[n % hotelWords.length]}`, category: 'Hotel',
        star_rating: stars, rooms: stars * rng.int(20, 45),
      }), 'commercial', stars * 60));
    }
  }
  const restaurantPlan: [string, number][] = [['CBD', 12], ['COM', 12], ['RES', 10], ['EDU', 5], ['HLT', 3], ['IND', 3]];
  const cuisines = ['South Indian', 'North Indian', 'Chettinad', 'Seafood', 'Chinese', 'Continental', 'Vegetarian', 'Street food', 'Bakery and cafe', 'Biryani'];
  const restWords = ['Annapoorna', 'Spice Route', 'Banana Leaf', 'Tiffin House', 'Coastal Kitchen', 'Saravana', 'Udupi Corner', 'Hotel Murugan', 'Dosa Plaza', 'The Curry Pot', 'Filter Coffee House', 'Harbour Grill'];
  n = 0;
  for (const [code, count] of restaurantPlan) {
    for (let k = 0; k < count; k++) {
      n += 1;
      const id = `COM-RST-${pad(n, 3)}`;
      const p = planner.point(id, D[code].id, { minSpacing: 30 });
      commercial.push(w.make(p, {
        id, feature_type: 'restaurant', name: `${restWords[n % restWords.length]} ${D[code].locality}`, category: 'Restaurant',
        cuisine: rng.pick(cuisines), seating_capacity: rng.int(3, 18) * 10,
      }));
    }
  }

  /* Public ------------------------------------------------------------------------------------ */
  const pub: OutFeature[] = [];
  const parks: { id: string; name: string; type: string; ring: P[]; amenities: string[] }[] = [];
  {
    const cp = blockOf(planner, '3-4');
    parks.push({ id: 'PUB-PRK-01', name: 'Central Park', type: 'city_park', ring: planner.polygonInBlock(cp, 'PUB-PRK-01', 15), amenities: ['walking_track', 'open_air_theatre', 'playground', 'public_toilets'] });
    cp.landUse = 'park_recreation';
    const lp = blockOf(planner, '1-6');
    parks.push({ id: 'PUB-PRK-02', name: 'Lake Park', type: 'lake_park', ring: planner.polygonInBlock(lp, 'PUB-PRK-02', 15), amenities: ['boating', 'walking_track', 'bird_watching'] });
    lp.landUse = 'park_recreation';
  }
  const hoods: [string, P][] = [['DIST-RES', [1000, 4800]], ['DIST-RES', [3600, 7400]], ['DIST-RES', [2400, 5000]], ['DIST-RES', [1200, 6200]], ['DIST-CBD', [7400, 6200]], ['DIST-COM', [11_000, 6200]], ['DIST-EDU', [7000, 7400]], ['DIST-HLT', [9400, 7200]]];
  hoods.forEach(([did, target], k) => {
    const id = `PUB-PRK-${pad(k + 3, 2)}`;
    const b = planner.blockNear(target, (x) => x.district.id === did);
    const name = `${b.district.locality} ${["Children's Park", 'Neighbourhood Park', 'Green Park', 'Jubilee Park', 'Rose Garden', 'Fountain Park', 'Campus Green', 'Healing Garden'][k]}`;
    parks.push({ id, name, type: 'neighbourhood_park', ring: planner.polygonInBlock(b, id, 8), amenities: ['playground', 'walking_track'] });
    b.landUse = 'park_recreation';
  });
  // Riverfront parks: the corridor parcels north of the river in the city centre.
  const riverfront = riverCorridorParcels().filter((x) => x.side === 'north' && ['3-2', '4-2', '5-2'].includes(x.key));
  riverfront.forEach((parcel, k) => {
    const id = `PUB-PRK-${pad(hoods.length + 3 + k, 2)}`;
    planner.addSite(id, parcel.ring);
    parks.push({ id, name: ['Kendra Riverfront West', 'Kendra Riverfront Promenade', 'Kendra Riverfront East'][k], type: 'riverfront_park', ring: parcel.ring, amenities: ['promenade', 'cycle_track', 'ghats'] });
  });
  for (const p of parks) {
    pub.push(w.make(p.ring, { id: p.id, feature_type: 'park', name: p.name, category: 'Park', park_type: p.type, amenities: p.amenities }));
  }

  const govPolys: [string, string, string, P][] = [
    ['PUB-GOV-01', 'Navapura City Hall', 'city_hall', [5000, 4700]],
    ['PUB-GOV-02', 'District Collectorate', 'district_collectorate', [5800, 6200]],
  ];
  for (const [id, name, type, target] of govPolys) {
    const b = planner.blockNear(target, (x) => x.district.id === 'DIST-CBD');
    const ring = planner.polygonInBlock(b, id, 20);
    b.landUse = 'government';
    pub.push(consumer(w.make(ring, { id, feature_type: 'government_office', name, category: 'Government office', office_type: type }), 'public', 400, true));
  }
  const govPoints: [string, string, string, string][] = [
    ['PUB-GOV-03', 'Water Supply and Sewerage Board — Head Office', 'water_department', 'DIST-PUB'],
    ['PUB-GOV-04', 'Electricity Distribution Corporation — City Office', 'electricity_department', 'DIST-PUB'],
    ['PUB-GOV-05', 'Roads and Traffic Department — Divisional Office', 'roads_department', 'DIST-PUB'],
    ['PUB-GOV-06', 'Solid Waste Management Department — Depot Office', 'waste_department', 'DIST-IND'],
    ['PUB-GOV-07', 'Vasanth Nagar Revenue Office', 'revenue_office', 'DIST-RES'],
    ['PUB-GOV-08', 'Navapura District Courts', 'courts', 'DIST-CBD'],
  ];
  for (const [id, name, type, did] of govPoints) {
    const p = planner.point(id, did);
    pub.push(consumer(w.make(p, { id, feature_type: 'government_office', name, category: 'Government office', office_type: type }), 'public', 80));
  }
  n = 0;
  for (const d of DISTRICTS) {
    n += 1;
    const id = `PUB-POL-${pad(n, 2)}`;
    const p = planner.point(id, d.id, { minSpacing: 200 });
    pub.push(consumer(w.make(p, {
      id, feature_type: 'police_station', name: `${d.locality} Police Station`, category: 'Police station',
      station_type: 'police_station', jurisdiction_district_id: d.id,
    }), 'public', 40));
  }
  {
    n += 1;
    const id = `PUB-POL-${pad(n, 2)}`;
    const p = planner.point(id, 'DIST-CBD', { minSpacing: 200 });
    pub.push(consumer(w.make(p, {
      id, feature_type: 'police_station', name: 'Navapura Traffic Police Station', category: 'Police station',
      station_type: 'traffic_police_station', jurisdiction_district_id: 'DIST-CBD',
    }), 'public', 40));
  }
  const fires: [string, string][] = [['CBD', 'Kendra'], ['RES', 'Vasanth Nagar'], ['IND', 'Southfield'], ['COM', 'Harbourgate'], ['EDU', 'Vidya Vihar']];
  fires.forEach(([code, loc], k) => {
    const id = `PUB-FIR-${pad(k + 1, 2)}`;
    const p = planner.point(id, D[code].id, { minSpacing: 200 });
    pub.push(consumer(w.make(p, {
      id, feature_type: 'fire_station', name: `${loc} Fire and Rescue Station`, category: 'Fire station',
      fire_engine_count: code === 'CBD' || code === 'IND' ? 6 : 4, response_radius_km: 3,
    }), 'public', 50));
  });
  {
    const st = blockOf(planner, '2-3');
    const ring = planner.polygonInBlock(st, 'PUB-BLD-01', 60);
    st.landUse = 'park_recreation';
    pub.push(consumer(w.make(ring, { id: 'PUB-BLD-01', feature_type: 'public_building', name: 'Navapura City Sports Stadium', category: 'Stadium', building_type: 'stadium' }), 'public', 900, true));
  }
  const buildings: [string, string, string][] = [
    ['Navapura Central Library', 'library', 'DIST-CBD'],
    ['Vidya Vihar Branch Library', 'library', 'DIST-EDU'],
    ['Navapura Head Post Office', 'post_office', 'DIST-CBD'],
    ['Vasanth Nagar Post Office', 'post_office', 'DIST-RES'],
    ['Harbourgate Post Office', 'post_office', 'DIST-COM'],
    ['Southfield Post Office', 'post_office', 'DIST-IND'],
    ['Vasanth Nagar Community Hall', 'community_hall', 'DIST-RES'],
    ['Lakeside Community Hall', 'community_hall', 'DIST-RES'],
    ['Kendra Town Hall', 'community_hall', 'DIST-CBD'],
    ['Arogya Nagar Community Hall', 'community_hall', 'DIST-HLT'],
    ['Nagarseva Community Hall', 'community_hall', 'DIST-PUB'],
  ];
  buildings.forEach(([name, type, did], k) => {
    const id = `PUB-BLD-${pad(k + 2, 2)}`;
    const p = planner.point(id, did);
    pub.push(consumer(w.make(p, {
      id, feature_type: 'public_building', name, category: type.replace('_', ' ').replace(/^./, (c) => c.toUpperCase()), building_type: type,
    }), 'public', 30));
  });

  /* Transport ---------------------------------------------------------------------------------- */
  const transport: OutFeature[] = [];
  const railwayId = 'TRN-RLY-01';
  const railwayPts: P[] = [[10, RAIL_Y], [CITY.width - 10, RAIL_Y]];
  const stations: [string, string, string, Rect, number][] = [
    ['TRN-RST-01', 'Navapura West Railway Station', 'NVW', FIXED_SITES['TRN-RST-01'], 3],
    ['TRN-RST-02', 'Navapura Central Railway Station', 'NVC', FIXED_SITES['TRN-RST-02'], 6],
    ['TRN-RST-03', 'Southfield Railway Station', 'SFD', FIXED_SITES['TRN-RST-03'], 3],
  ];
  for (const [id, name, code, rect, platforms] of stations) {
    const ring = planner.explicitPolygon(id, rect);
    transport.push(consumer(w.make(ring, {
      id, feature_type: 'railway_station', name, category: 'Railway station', station_code: code, platform_count: platforms,
      railway_line_id: railwayId, daily_footfall: platforms * rng.int(5, 9) * 1000,
    }), 'public', platforms * 120, true));
  }
  transport.unshift(lineFeature(railwayPts, {
    id: railwayId, feature_type: 'railway_line', name: 'Navapura Coastal Railway', district_id: CITY.id,
    track_count: 2, gauge: '1676 mm (broad gauge)', electrified: true, length_km: r1(polylineLength(railwayPts) / 1000),
    station_ids: stations.map((s) => s[0]),
  }));
  const busStations: [string, string, P, string, number][] = [
    ['TRN-BUS-01', 'Kendra Central Bus Terminal', [5000, 5600], 'DIST-CBD', 40],
    ['TRN-BUS-02', 'Vidya Vihar Bus Depot', [8000, 8400], 'DIST-EDU', 18],
    ['TRN-BUS-03', 'Southfield Bus Depot', [7000, 2200], 'DIST-IND', 16],
  ];
  for (const [id, name, target, did, bays] of busStations) {
    const b = planner.blockNear(target, (x) => x.district.id === did);
    const ring = planner.polygonInBlock(b, id, 10);
    b.landUse = 'transport';
    transport.push(consumer(w.make(ring, {
      id, feature_type: 'bus_station', name, category: 'Bus station', bay_count: bays, daily_departures: bays * rng.int(25, 40),
    }), 'public', bays * 8, true));
  }
  // Bus stops every ~900 m along major and secondary roads, beside the kerb.
  n = 0;
  for (const [roadId, road] of roads.roads) {
    if (road.category !== 'major_arterial' && road.category !== 'secondary') continue;
    const len = polylineLength(road.pts);
    let side = 1;
    for (let d = 220; d < len - 120; d += 900) {
      const { p: c, dir } = pointAlong(road.pts, d);
      if (c[1] > 2950 && c[1] < 4250 && Math.abs(dir[0]) < 0.5) continue; // river crossing
      if (Math.abs(c[1] - RAIL_Y) < 120 && Math.abs(dir[0]) < 0.5) continue; // rail underpass
      const nearJunction = roads.junctions.some((j) => dist(j.p, c) < 70);
      if (nearJunction) continue;
      const off = ROAD_SPECS[road.category].width / 2 + 6;
      const p: P = [c[0] - dir[1] * off * side, c[1] + dir[0] * off * side];
      side = -side;
      if (planner.sites.some((s) => s.ring && pointPolyline(p, s.ring).d < 6)) continue;
      const seg = roads.segments.find((s) => s.roadId === roadId && pointPolyline(c, s.pts).d < 0.5);
      if (!seg) continue;
      n += 1;
      const id = `TRN-BST-${pad(n, 3)}`;
      planner.sites.push({ id, p });
      transport.push(w.make(p, {
        id, feature_type: 'bus_stop', name: `${road.name} Stop ${n}`, category: 'Bus stop',
        shelter: rng.chance(0.7),
        route_numbers: rng.shuffle(['1', '1A', '5', '7', '12', '12B', '18', '21', '23C', '27', '30', '42', '45M', '51']).slice(0, rng.int(1, 4)).sort(),
      }));
    }
  }

  /* Parking areas (traffic layer) ---------------------------------------------------------------- */
  const parking: OutFeature[] = [];
  const lots: [string, P][] = [['DIST-CBD', [5600, 4600]], ['DIST-CBD', [6400, 5800]], ['DIST-CBD', [7200, 5000]], ['DIST-CBD', [4600, 6300]], ['DIST-COM', [8300, 4500]], ['DIST-COM', [9400, 5200]], ['DIST-COM', [11_000, 5000]], ['DIST-HLT', [9700, 7100]]];
  lots.forEach(([did, target], k) => {
    const id = `TPK-${pad(k + 1, 2)}`;
    const b = planner.blockNear(target, (x) => x.district.id === did);
    const multi = k % 2 === 0;
    const ring = planner.polygonInBlock(b, id, 12, multi ? { w: 140, h: 120 } : undefined);
    b.landUse = 'transport';
    const access = planner.access(ring, b.district.locality);
    const area = ringArea(ring);
    parking.push(polygonFeature([ring], {
      id, feature_type: 'parking_area', name: `${b.district.locality} ${multi ? 'Multi-level Car Park' : 'Public Parking'} ${k + 1}`,
      district_id: districtAt(rectCenter(b.rect)).id, parking_type: multi ? 'multi_level' : 'surface',
      capacity: multi ? r0((area / 25) * 4) : r0(area / 25), fee_required: true,
      access_road_segment_id: access.segment.id, area_m2: r0(area), status: 'operational',
    }));
  });

  return { educational, healthcare, commercial, public: pub, transport, parking, railwayPts, railwayId, consumers };
}

