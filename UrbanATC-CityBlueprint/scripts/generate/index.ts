/**
 * Generate the complete simulated city dataset into `data/`.
 *
 *   npm run generate
 *
 * Deterministic: the same seed always yields byte-identical files.
 */
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { Geometry } from 'geojson';
import { DATA_DICTIONARY } from '../../src/core/dataDictionary';
import { DATASET_ID, DATASET_VERSION, LAYER_DEFINITIONS } from '../../src/core/layerRegistry';
import type { CityMetadata, LayerMetadata, LayerMetadataFile } from '../../src/core/types';
import { ANCHOR, ellipse, insetRect, rectCenter, toLonLat, type P } from './geo';
import { CITY, DISTRICTS, FIXED_SITES, RAIL_Y, buildBlocks } from './layout';
import { Rng } from './rng';
import { buildRoads, junctionFeatures, roadSegmentFeatures, trafficFeatures } from './roads';
import { SitePlanner } from './sites';
import { buildPlaces, FacilityWriter } from './places';
import { buildWater } from './water';
import { buildElectricity } from './electricity';
import { buildWaste } from './waste';
import {
  RIVER_ID, boundaryFeature, districtFeatures, drainageChannels, landUseFeatures, waterBodyFeatures,
} from './city';
import type { OutFeature } from './features';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const DATA = join(ROOT, 'data');
const GENERATED_ON = '2026-12-18';
const GENERATOR = 'urbanatc-city-generator';

function main() {
  const t0 = Date.now();
  const rng = new Rng(CITY.seed);

  // 1. Roads (the skeleton everything else follows).
  const roads = buildRoads(rng.fork('roads'));

  // 2. Blocks between the roads; Central Avenue, the railway and drains split blocks.
  const drains = drainageChannels();
  const rail: P[] = [[10, RAIL_Y], [CITY.width - 10, RAIL_Y]];
  const blocks = buildBlocks([roads.roads.get('RW-AVE')!.pts, rail, ...drains.map((d) => d.pts)]);
  const planner = new SitePlanner(blocks, roads, rng.fork('sites'), [rail, ...drains.map((d) => d.pts)]);

  // 3. Reserve designed sites first, then stormwater ponds.
  for (const [id, rect] of Object.entries(FIXED_SITES)) planner.explicitPolygon(id, rect);
  const ponds = [
    { id: 'HYD-PND-01', name: 'Vasanth Nagar Retention Pond', target: [2300, 6200] as P, district: 'DIST-RES' },
    { id: 'HYD-PND-02', name: 'Southfield Retention Pond', target: [8600, 2100] as P, district: 'DIST-IND' },
  ].map((p) => {
    const block = planner.blockNear(p.target, (b) => b.district.id === p.district);
    const r = insetRect(block.rect, 25);
    const ring = ellipse(rectCenter(r), (r[2] - r[0]) / 2, (r[3] - r[1]) / 2, 28);
    planner.addSite(p.id, ring);
    block.occupiedBy = p.id;
    block.landUse = 'park_recreation';
    return { id: p.id, name: p.name, ring };
  });

  // 4. Facilities and important places.
  const writer = new FacilityWriter(planner, rng.fork('names'));
  const places = buildPlaces(planner, roads, rng.fork('places'), writer);

  // 5. Utility networks.
  const water = buildWater(roads, planner, rng.fork('water'), places.consumers, RIVER_ID);
  const electricity = buildElectricity(roads, planner, rng.fork('electricity'), [...places.consumers, ...water.consumers]);
  const waste = buildWaste(roads, planner, rng.fork('waste'), writer);

  // 6. Traffic infrastructure (also records structure IDs on road segments, so it runs before
  //    the road segments are written).
  const traffic = [...trafficFeatures(roads, rng.fork('traffic'), { riverId: RIVER_ID, railwayId: places.railwayId }), ...places.parking];

  // 7. Master map layers.
  const layers: Record<string, OutFeature[]> = {
    'city-boundary': [boundaryFeature()],
    districts: districtFeatures(),
    'land-use': landUseFeatures(blocks, rng.fork('land-use')),
    'water-bodies': waterBodyFeatures(ponds),
    'road-segments': roadSegmentFeatures(roads),
    junctions: junctionFeatures(roads),
    'traffic-infrastructure': traffic,
    'water-pipelines': water.pipelines,
    'water-network-nodes': water.nodes,
    'water-facilities': water.facilities,
    'water-connections': water.connections,
    'power-lines': electricity.lines,
    'electricity-network-nodes': electricity.nodes,
    'electricity-facilities': electricity.facilities,
    'electricity-connections': electricity.connections,
    'waste-collection-points': waste.points,
    'waste-facilities': waste.facilities,
    'waste-routes': waste.routes,
    'educational-institutions': places.educational,
    'healthcare-facilities': places.healthcare,
    'commercial-facilities': places.commercial,
    'public-facilities': places.public,
    'transport-facilities': places.transport,
  };

  // 8. Write layers and metadata.
  const layerMeta: LayerMetadata[] = [];
  for (const def of LAYER_DEFINITIONS) {
    const features = layers[def.id];
    if (!features) throw new Error(`layer ${def.id} was not generated`);
    writeCollection(join(DATA, def.file), def.id, features);
    const counts: Record<string, number> = {};
    for (const f of features) counts[f.properties.feature_type] = (counts[f.properties.feature_type] ?? 0) + 1;
    layerMeta.push({
      ...def, crs: 'EPSG:4326', data_source: 'simulated', feature_count: features.length,
      feature_type_counts: counts, bbox: bbox(features.map((f) => f.geometry)),
    });
  }
  const layerFile: LayerMetadataFile = { dataset_id: DATASET_ID, dataset_version: DATASET_VERSION, crs: 'EPSG:4326', layers: layerMeta };
  writeJson(join(DATA, 'metadata', 'layer-metadata.json'), layerFile);
  writeJson(join(DATA, 'metadata', 'data-dictionary.json'), DATA_DICTIONARY);

  const cityBox = bbox([layers['city-boundary'][0].geometry]);
  const total = layerMeta.reduce((n, l) => n + l.feature_count, 0);
  const meta: CityMetadata = {
    dataset_id: DATASET_ID,
    dataset_version: DATASET_VERSION,
    city_name: CITY.name,
    city_code: CITY.code,
    description:
      'A complete simulated city with roads, water, electricity and waste infrastructure, important places and land use, all on one geographic reference.',
    simulated: true,
    disclaimer:
      'Every feature in this dataset is simulated. It does not represent any real city, real underground infrastructure or real facilities. Do not use it for real-world planning, excavation or emergency response.',
    crs: { name: 'EPSG:4326', description: 'WGS 84 geographic coordinates', axis_order: 'longitude, latitude' },
    anchor: {
      description: 'South-west corner of the city. The city is placed over open sea in the Bay of Bengal so it cannot be confused with real infrastructure.',
      south_west_lon: ANCHOR.lon,
      south_west_lat: ANCHOR.lat,
    },
    extent_m: { width: CITY.width, height: CITY.height, area_km2: layers['city-boundary'][0].properties.area_km2 as number },
    bbox: cityBox,
    center: toLonLat([CITY.width / 2, CITY.height / 2]),
    generator: { name: GENERATOR, version: DATASET_VERSION, seed: CITY.seed, generated_on: GENERATED_ON },
    districts: DISTRICTS.map((d) => ({ id: d.id, name: d.name, district_type: d.type })),
    layer_count: layerMeta.length,
    total_feature_count: total,
    provenance: `Generated by ${GENERATOR} ${DATASET_VERSION} (seed ${CITY.seed}). All features carry data_source: "simulated".`,
  };
  writeJson(join(DATA, 'metadata', 'city-metadata.json'), meta);

  // Summary.
  console.log(`Generated ${CITY.name}: ${total} features in ${layerMeta.length} layers (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
  for (const l of layerMeta) {
    const types = Object.entries(l.feature_type_counts).map(([k, v]) => `${k} ${v}`).join(', ');
    console.log(`  ${l.file.padEnd(48)} ${String(l.feature_count).padStart(5)}  ${types}`);
  }
}

function bbox(geoms: Geometry[]): [number, number, number, number] {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  const visit = (c: unknown): void => {
    if (typeof (c as number[])[0] === 'number') {
      const [x, y] = c as number[];
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x);
      maxY = Math.max(maxY, y);
    } else (c as unknown[]).forEach(visit);
  };
  for (const g of geoms) if ('coordinates' in g) visit(g.coordinates);
  return [minX, minY, maxX, maxY];
}

/** FeatureCollection with one feature per line: readable, and small diffs between versions. */
function writeCollection(path: string, name: string, features: OutFeature[]) {
  mkdirSync(dirname(path), { recursive: true });
  const body = features.map((f) => JSON.stringify(f)).join(',\n');
  writeFileSync(path, `{"type":"FeatureCollection","name":"${name}","features":[\n${body}\n]}\n`, 'utf8');
}

function writeJson(path: string, value: unknown) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, `${JSON.stringify(value, null, 2)}\n`, 'utf8');
}

main();
