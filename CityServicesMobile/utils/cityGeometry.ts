/**
 * Plane geometry for the City Blueprint map: a local metric projection of the city, point-in-
 * polygon, distances, SVG path building and search. Pure functions, no React.
 *
 * The projection is equirectangular around the city centre (x east, y south, in metres). Over
 * a 12 km city its error is far below what a tap on a phone can resolve. The server makes the
 * authoritative boundary check when the report is submitted.
 */
import type { CityFeature, CityGeometry, NearbyFeature, Position } from '@/types/cityBlueprint';

const M_PER_DEG_LAT = 110_574;

export interface Projection {
  /** [lon, lat] -> [x, y] metres from the bbox's north-west corner, y pointing south. */
  toXY: (p: Position) => [number, number];
  toLonLat: (x: number, y: number) => Position;
  width: number;
  height: number;
}

export function makeProjection(bbox: [number, number, number, number]): Projection {
  const [minLon, minLat, maxLon, maxLat] = bbox;
  const lat0 = (minLat + maxLat) / 2;
  const kx = 111_320 * Math.cos((lat0 * Math.PI) / 180);
  return {
    toXY: ([lon, lat]) => [(lon - minLon) * kx, (maxLat - lat) * M_PER_DEG_LAT],
    toLonLat: (x, y) => [minLon + x / kx, maxLat - y / M_PER_DEG_LAT],
    width: (maxLon - minLon) * kx,
    height: (maxLat - minLat) * M_PER_DEG_LAT,
  };
}

// ------------------------------------------------------------------------ shapes

type XY = [number, number];

function polygons(g: CityGeometry): Position[][][] {
  if (g.type === 'Polygon') return [g.coordinates];
  if (g.type === 'MultiPolygon') return g.coordinates;
  return [];
}

function lines(g: CityGeometry): Position[][] {
  switch (g.type) {
    case 'LineString':
      return [g.coordinates];
    case 'MultiLineString':
      return g.coordinates;
    case 'Polygon':
      return g.coordinates;
    case 'MultiPolygon':
      return g.coordinates.flat();
    default:
      return [];
  }
}

function points(g: CityGeometry): Position[] {
  if (g.type === 'Point') return [g.coordinates];
  if (g.type === 'MultiPoint') return g.coordinates;
  return [];
}

function ringContains(ring: XY[], x: number, y: number): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

/** Point in (Multi)Polygon, holes respected. */
export function geometryContains(g: CityGeometry, p: Position, proj: Projection): boolean {
  const [x, y] = proj.toXY(p);
  return polygons(g).some((poly) => {
    const [outer, ...holes] = poly.map((ring) => ring.map(proj.toXY));
    return ringContains(outer, x, y) && !holes.some((hole) => ringContains(hole, x, y));
  });
}

function segmentDistance(px: number, py: number, a: XY, b: XY): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len2 = dx * dx + dy * dy;
  const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / len2));
  return Math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy));
}

/** Distance in metres from a point to a feature's geometry (0 inside a polygon). */
export function distanceTo(g: CityGeometry, p: Position, proj: Projection): number {
  const [x, y] = proj.toXY(p);
  if (polygons(g).length && geometryContains(g, p, proj)) return 0;
  let best = Infinity;
  for (const line of lines(g)) {
    const xy = line.map(proj.toXY);
    for (let i = 1; i < xy.length; i++)
      best = Math.min(best, segmentDistance(x, y, xy[i - 1], xy[i]));
  }
  for (const pt of points(g)) {
    const [qx, qy] = proj.toXY(pt);
    best = Math.min(best, Math.hypot(qx - x, qy - y));
  }
  return best;
}

export function nearestFeature(
  features: { feature: CityFeature; layerId: string }[],
  p: Position,
  proj: Projection,
  maxDistanceM: number,
): NearbyFeature | null {
  let best: NearbyFeature | null = null;
  for (const { feature, layerId } of features) {
    const d = distanceTo(feature.geometry, p, proj);
    if (d <= maxDistanceM && (best === null || d < best.distanceM)) {
      best = {
        id: feature.properties.id,
        name: feature.properties.name ?? feature.properties.id,
        featureType: feature.properties.feature_type,
        layerId,
        distanceM: Math.round(d * 10) / 10,
      };
    }
  }
  return best;
}

/** A point on or inside the feature, for centring the map and placing a search result. */
export function representativePoint(g: CityGeometry): Position {
  if (g.type === 'Point') return g.coordinates;
  const ring =
    g.type === 'Polygon'
      ? g.coordinates[0]
      : g.type === 'MultiPolygon'
        ? g.coordinates[0][0]
        : null;
  if (ring) {
    const n = ring.length - 1 || 1;
    let lon = 0;
    let lat = 0;
    for (let i = 0; i < n; i++) {
      lon += ring[i][0];
      lat += ring[i][1];
    }
    return [lon / n, lat / n];
  }
  const line = lines(g)[0] ?? points(g);
  if (line.length === 2) return [(line[0][0] + line[1][0]) / 2, (line[0][1] + line[1][1]) / 2];
  return line[Math.floor(line.length / 2)];
}

// ---------------------------------------------------------------------- SVG paths

const r1 = (n: number) => Math.round(n * 10) / 10;

/** Lines and polygon outlines as one SVG path (metres). */
export function linePath(features: CityFeature[], proj: Projection): string {
  const parts: string[] = [];
  for (const f of features) {
    for (const line of lines(f.geometry)) {
      line.forEach((pt, i) => {
        const [x, y] = proj.toXY(pt);
        parts.push(`${i === 0 ? 'M' : 'L'}${r1(x)} ${r1(y)}`);
      });
    }
  }
  return parts.join('');
}

/** Polygon fills as one SVG path (use fillRule="evenodd" so holes stay open). */
export function areaPath(features: CityFeature[], proj: Projection): string {
  const parts: string[] = [];
  for (const f of features) {
    for (const poly of polygons(f.geometry)) {
      for (const ring of poly) {
        ring.forEach((pt, i) => {
          const [x, y] = proj.toXY(pt);
          parts.push(`${i === 0 ? 'M' : 'L'}${r1(x)} ${r1(y)}`);
        });
        parts.push('Z');
      }
    }
  }
  return parts.join('');
}

/** Point features as circles of `radiusM` metres, one SVG path. */
export function pointPath(features: CityFeature[], proj: Projection, radiusM: number): string {
  const r = r1(radiusM);
  const parts: string[] = [];
  for (const f of features) {
    for (const pt of points(f.geometry)) {
      const [x, y] = proj.toXY(pt);
      parts.push(
        `M${r1(x - r)} ${r1(y)}a${r} ${r} 0 1 0 ${r1(2 * r)} 0a${r} ${r} 0 1 0 ${r1(-2 * r)} 0`,
      );
    }
  }
  return parts.join('');
}

// ------------------------------------------------------------------------ search

export interface SearchResult {
  id: string;
  name: string;
  featureType: string;
  layerId: string;
  districtId: string | null;
  position: Position;
}

/** Named features whose name or ID contains the query; a road's segments appear once. */
export function searchFeatures(
  layers: { layerId: string; features: CityFeature[] }[],
  query: string,
  limit = 20,
): SearchResult[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const out: SearchResult[] = [];
  const roads = new Set<string>();
  for (const { layerId, features } of layers) {
    if (layerId === 'city-boundary' || layerId === 'land-use') continue;
    for (const f of features) {
      const p = f.properties;
      const name = p.name ?? '';
      if (!name.toLowerCase().includes(q) && !p.id.toLowerCase().includes(q)) continue;
      if (layerId === 'road-segments' && p.road_id) {
        if (roads.has(p.road_id)) continue;
        roads.add(p.road_id);
      }
      out.push({
        id: p.id,
        name: name || p.id,
        featureType: p.feature_type,
        layerId,
        districtId: p.district_id ?? null,
        position: representativePoint(f.geometry),
      });
    }
  }
  out.sort(
    (a, b) =>
      Number(!a.name.toLowerCase().startsWith(q)) - Number(!b.name.toLowerCase().startsWith(q)) ||
      a.name.length - b.name.length,
  );
  return out.slice(0, limit);
}

export function formatDistance(m: number): string {
  return m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`;
}

export function humanizeType(featureType: string): string {
  const s = featureType.replace(/_/g, ' ');
  return s.charAt(0).toUpperCase() + s.slice(1);
}
