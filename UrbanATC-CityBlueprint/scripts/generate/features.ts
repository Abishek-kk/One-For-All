/** Building GeoJSON features from metric geometry. */
import type { Feature, Geometry } from 'geojson';
import { orient, toLonLat, type P } from './geo';

export type Props = Record<string, unknown> & {
  id: string;
  feature_type: string;
  name: string;
  district_id: string;
};

export type OutFeature = Feature<Geometry, Props & { data_source: 'simulated' }>;

function finish(geometry: Geometry, props: Props): OutFeature {
  // id first, data_source last, so the files read well.
  const { id, feature_type, name, district_id, ...rest } = props;
  return {
    type: 'Feature',
    id,
    geometry,
    properties: { id, feature_type, name, district_id, ...rest, data_source: 'simulated' },
  };
}

export const pointFeature = (p: P, props: Props): OutFeature =>
  finish({ type: 'Point', coordinates: toLonLat(p) }, props);

export const lineFeature = (pts: P[], props: Props): OutFeature =>
  finish({ type: 'LineString', coordinates: dedupe(pts).map(toLonLat) }, props);

/** Exterior ring counter-clockwise, holes clockwise (RFC 7946 right-hand rule). */
export const polygonFeature = (rings: P[][], props: Props): OutFeature =>
  finish({ type: 'Polygon', coordinates: rings.map((r, i) => orient(r, i === 0).map(toLonLat)) }, props);

function dedupe(pts: P[]): P[] {
  const out: P[] = [];
  for (const p of pts) {
    const last = out[out.length - 1];
    if (!last || Math.abs(last[0] - p[0]) > 1e-6 || Math.abs(last[1] - p[1]) > 1e-6) out.push(p);
  }
  return out;
}

export const pad = (n: number, width: number) => String(n).padStart(width, '0');

/** Sequential ID factory: ids('RD-', 4)() → RD-0001, RD-0002, ... */
export function idFactory(prefix: string, width: number) {
  let n = 0;
  return () => `${prefix}${pad(++n, width)}`;
}

export const r1 = (v: number) => Math.round(v * 10) / 10;
export const r0 = (v: number) => Math.round(v);
