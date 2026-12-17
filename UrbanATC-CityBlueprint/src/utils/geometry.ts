/** Geometry summaries and bounds, computed with Turf.js. */
import { area, bbox, centroid, length } from '@turf/turf';
import type { Feature, Geometry, Position } from 'geojson';

export interface GeometrySummary {
  type: string;
  vertices: number;
  lengthM?: number;
  areaM2?: number;
  start?: Position;
  end?: Position;
  centre: Position;
}

export function summarizeGeometry(feature: Feature<Geometry>): GeometrySummary {
  const g = feature.geometry;
  const c = centroid(feature).geometry.coordinates;
  switch (g.type) {
    case 'Point':
      return { type: 'Point', vertices: 1, centre: g.coordinates };
    case 'LineString':
      return {
        type: 'LineString', vertices: g.coordinates.length, lengthM: length(feature as Feature<never>, { units: 'meters' }),
        start: g.coordinates[0], end: g.coordinates[g.coordinates.length - 1], centre: c,
      };
    case 'MultiLineString':
      return { type: g.type, vertices: g.coordinates.flat().length, lengthM: length(feature as Feature<never>, { units: 'meters' }), centre: c };
    case 'Polygon':
    case 'MultiPolygon':
      return { type: g.type, vertices: g.type === 'Polygon' ? g.coordinates.flat().length : g.coordinates.flat(2).length, areaM2: area(feature), centre: c };
    default:
      return { type: g.type, vertices: 0, centre: c };
  }
}

/** [[south, west], [north, east]] for Leaflet. */
export function leafletBounds(features: Feature<Geometry>[]): [[number, number], [number, number]] {
  const fc = { type: 'FeatureCollection' as const, features };
  const [w, s, e, n] = bbox(fc);
  return [[s, w], [n, e]];
}
