/**
 * Planar geometry in metres, and the projection to WGS84.
 *
 * The city is designed on a local metric grid: x metres east and y metres north of the south-west
 * corner of the city. Every feature is built in metres and projected once, on output, to WGS84
 * longitude/latitude (EPSG:4326). The same metric point always yields the same longitude/latitude,
 * so a junction and the ends of the road segments that meet there have identical coordinates.
 */

export type P = [number, number];
export type Rect = [number, number, number, number]; // x0, y0, x1, y1

/** South-west corner of the city. Chosen in open sea (Bay of Bengal, ~100 km offshore) so the
 * simulated city can never be mistaken for, or overlaid on, real infrastructure. */
export const ANCHOR = { lon: 81.2, lat: 13.4 } as const;

const M_PER_DEG_LAT = 110_574;
const M_PER_DEG_LON = 111_320 * Math.cos((ANCHOR.lat * Math.PI) / 180);

const round7 = (v: number) => Math.round(v * 1e7) / 1e7;

export function toLonLat([x, y]: P): [number, number] {
  return [round7(ANCHOR.lon + x / M_PER_DEG_LON), round7(ANCHOR.lat + y / M_PER_DEG_LAT)];
}

export const add = (a: P, b: P): P => [a[0] + b[0], a[1] + b[1]];
export const sub = (a: P, b: P): P => [a[0] - b[0], a[1] - b[1]];
export const mul = (a: P, k: number): P => [a[0] * k, a[1] * k];
export const cross = (a: P, b: P) => a[0] * b[1] - a[1] * b[0];
export const dot = (a: P, b: P) => a[0] * b[0] + a[1] * b[1];
export const norm = (a: P) => Math.hypot(a[0], a[1]);
export const dist = (a: P, b: P) => Math.hypot(a[0] - b[0], a[1] - b[1]);
export const lerp = (a: P, b: P, t: number): P => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
export const round2 = (v: number) => Math.round(v * 100) / 100;

export function unit(a: P): P {
  const n = norm(a);
  return n === 0 ? [0, 0] : [a[0] / n, a[1] / n];
}

/** Left-hand normal of a direction vector. */
export const leftNormal = (d: P): P => [-d[1], d[0]];

export function polylineLength(pts: P[]): number {
  let s = 0;
  for (let i = 1; i < pts.length; i++) s += dist(pts[i - 1], pts[i]);
  return s;
}

/** Point at distance `d` along a polyline, with the direction of the segment there. */
export function pointAlong(pts: P[], d: number): { p: P; dir: P } {
  let remaining = d;
  for (let i = 1; i < pts.length; i++) {
    const l = dist(pts[i - 1], pts[i]);
    if (remaining <= l || i === pts.length - 1) {
      const t = l === 0 ? 0 : Math.min(1, Math.max(0, remaining / l));
      return { p: lerp(pts[i - 1], pts[i], t), dir: unit(sub(pts[i], pts[i - 1])) };
    }
    remaining -= l;
  }
  return { p: pts[0], dir: [1, 0] };
}

/** Sub-polyline between distances d0 and d1 along a polyline. */
export function slicePolyline(pts: P[], d0: number, d1: number): P[] {
  const out: P[] = [pointAlong(pts, d0).p];
  let acc = 0;
  for (let i = 1; i < pts.length; i++) {
    acc += dist(pts[i - 1], pts[i]);
    if (acc > d0 && acc < d1) out.push(pts[i]);
  }
  out.push(pointAlong(pts, d1).p);
  return out;
}

export interface SegHit {
  t: number;
  u: number;
  p: P;
}

/** Intersection of segments ab and cd (including touching ends). Throws on collinear overlap. */
export function segmentIntersection(a: P, b: P, c: P, d: P, eps = 1e-9): SegHit | null {
  const r = sub(b, a);
  const s = sub(d, c);
  const den = cross(r, s);
  const qp = sub(c, a);
  if (Math.abs(den) < eps) {
    if (Math.abs(cross(qp, r)) > 1e-6) return null; // parallel, not collinear
    const rr = dot(r, r);
    const t0 = dot(qp, r) / rr;
    const t1 = t0 + dot(s, r) / rr;
    const lo = Math.max(0, Math.min(t0, t1));
    const hi = Math.min(1, Math.max(t0, t1));
    if (hi - lo > 1e-6) throw new Error(`collinear overlap between ${a}-${b} and ${c}-${d}`);
    return null;
  }
  const t = cross(qp, s) / den;
  const u = cross(qp, r) / den;
  const tol = 1e-9;
  if (t < -tol || t > 1 + tol || u < -tol || u > 1 + tol) return null;
  return { t: Math.min(1, Math.max(0, t)), u: Math.min(1, Math.max(0, u)), p: lerp(a, b, t) };
}

/** Distance from p to segment ab, with the foot point and its parameter. */
export function pointSegment(p: P, a: P, b: P): { d: number; t: number; foot: P } {
  const ab = sub(b, a);
  const l2 = dot(ab, ab);
  const t = l2 === 0 ? 0 : Math.min(1, Math.max(0, dot(sub(p, a), ab) / l2));
  const foot = lerp(a, b, t);
  return { d: dist(p, foot), t, foot };
}

/** Distance from p to a polyline, with the nearest point and the distance along the line. */
export function pointPolyline(p: P, pts: P[]): { d: number; foot: P; along: number } {
  let best = { d: Infinity, foot: pts[0], along: 0 };
  let acc = 0;
  for (let i = 1; i < pts.length; i++) {
    const r = pointSegment(p, pts[i - 1], pts[i]);
    const l = dist(pts[i - 1], pts[i]);
    if (r.d < best.d) best = { d: r.d, foot: r.foot, along: acc + r.t * l };
    acc += l;
  }
  return best;
}

/** Offset a polyline sideways by `d` metres (positive = left of travel direction), mitred joins. */
export function offsetPolyline(input: P[], d: number, closed = false): P[] {
  if (closed && samePoint(input[0], input[input.length - 1])) {
    const open = offsetPolyline(input.slice(0, -1), d, true);
    return [...open, open[0]];
  }
  const pts = input;
  const n = pts.length;
  const out: P[] = [];
  const dirAt = (i: number): P => unit(sub(pts[(i + 1) % n], pts[i]));
  for (let i = 0; i < n; i++) {
    const hasPrev = closed || i > 0;
    const hasNext = closed || i < n - 1;
    const prevDir = hasPrev ? dirAt((i - 1 + n) % n) : null;
    const nextDir = hasNext ? dirAt(i) : null;
    if (prevDir && nextDir) {
      const nPrev = leftNormal(prevDir);
      const nNext = leftNormal(nextDir);
      const bis = unit(add(nPrev, nNext));
      const cos = dot(bis, nNext);
      out.push(add(pts[i], mul(bis, d / (cos === 0 ? 1 : cos))));
    } else {
      const dir = (prevDir ?? nextDir)!;
      out.push(add(pts[i], mul(leftNormal(dir), d)));
    }
  }
  return out;
}

export const samePoint = (a: P, b: P, tol = 1e-6) => Math.abs(a[0] - b[0]) < tol && Math.abs(a[1] - b[1]) < tol;

/** Extend both ends of an open polyline by `e` metres along its end directions. */
export function extendPolyline(pts: P[], e: number): P[] {
  const out = pts.slice();
  const d0 = unit(sub(pts[0], pts[1]));
  const d1 = unit(sub(pts[pts.length - 1], pts[pts.length - 2]));
  out[0] = add(pts[0], mul(d0, e));
  out[out.length - 1] = add(pts[pts.length - 1], mul(d1, e));
  return out;
}

export const rectPolygon = ([x0, y0, x1, y1]: Rect): P[] => [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]];
export const rectCenter = ([x0, y0, x1, y1]: Rect): P => [(x0 + x1) / 2, (y0 + y1) / 2];
export const insetRect = ([x0, y0, x1, y1]: Rect, d: number): Rect => [x0 + d, y0 + d, x1 - d, y1 - d];
export const rectWidth = (r: Rect) => r[2] - r[0];
export const rectHeight = (r: Rect) => r[3] - r[1];
export const inRect = (p: P, [x0, y0, x1, y1]: Rect) => p[0] >= x0 && p[0] <= x1 && p[1] >= y0 && p[1] <= y1;
export const rectsOverlap = (a: Rect, b: Rect) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

/** Signed area (positive when counter-clockwise). Ring may be open or closed. */
export function signedArea(ring: P[]): number {
  let s = 0;
  for (let i = 0; i < ring.length; i++) {
    const a = ring[i];
    const b = ring[(i + 1) % ring.length];
    s += a[0] * b[1] - b[0] * a[1];
  }
  return s / 2;
}

export function closeRing(ring: P[]): P[] {
  return samePoint(ring[0], ring[ring.length - 1]) ? ring : [...ring, ring[0]];
}

export function openRing(ring: P[]): P[] {
  return samePoint(ring[0], ring[ring.length - 1]) ? ring.slice(0, -1) : ring;
}

/** Closed ring oriented counter-clockwise (exterior rings) or clockwise (holes), per RFC 7946. */
export function orient(ring: P[], ccw: boolean): P[] {
  const open = openRing(ring);
  const isCcw = signedArea(open) > 0;
  return closeRing(isCcw === ccw ? open : open.slice().reverse());
}

export function polygonCentroid(ring: P[]): P {
  const open = openRing(ring);
  let a = 0;
  let cx = 0;
  let cy = 0;
  for (let i = 0; i < open.length; i++) {
    const p = open[i];
    const q = open[(i + 1) % open.length];
    const c = p[0] * q[1] - q[0] * p[1];
    a += c;
    cx += (p[0] + q[0]) * c;
    cy += (p[1] + q[1]) * c;
  }
  a /= 2;
  return [cx / (6 * a), cy / (6 * a)];
}

/** Clip a polygon against a convex polygon (Sutherland–Hodgman). Both counter-clockwise. */
export function clipConvex(subject: P[], clip: P[]): P[] {
  let output = openRing(subject);
  const c = openRing(clip);
  for (let i = 0; i < c.length && output.length > 0; i++) {
    const a = c[i];
    const b = c[(i + 1) % c.length];
    const inside = (p: P) => cross(sub(b, a), sub(p, a)) >= -1e-9;
    const input = output;
    output = [];
    for (let j = 0; j < input.length; j++) {
      const cur = input[j];
      const prev = input[(j - 1 + input.length) % input.length];
      const curIn = inside(cur);
      const prevIn = inside(prev);
      if (curIn) {
        if (!prevIn) output.push(lineIntersect(prev, cur, a, b));
        output.push(cur);
      } else if (prevIn) {
        output.push(lineIntersect(prev, cur, a, b));
      }
    }
  }
  return output;
}

function lineIntersect(p1: P, p2: P, a: P, b: P): P {
  const r = sub(p2, p1);
  const s = sub(b, a);
  const t = cross(sub(a, p1), s) / cross(r, s);
  return lerp(p1, p2, t);
}

/** Move every edge of a convex counter-clockwise polygon inward by d (outward if negative). */
export function insetConvex(poly: P[], d: number): P[] {
  const c = openRing(poly);
  const n = c.length;
  const lines = c.map((a, i) => {
    const b = c[(i + 1) % n];
    const nrm = leftNormal(unit(sub(b, a))); // inward for CCW polygons
    return [add(a, mul(nrm, d)), add(b, mul(nrm, d))] as [P, P];
  });
  return lines.map((l, i) => {
    const prev = lines[(i - 1 + n) % n];
    return lineIntersect(prev[0], prev[1], l[0], l[1]);
  });
}

export function pointInPolygon(p: P, ring: P[]): boolean {
  const r = openRing(ring);
  let inside = false;
  for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
    const [xi, yi] = r[i];
    const [xj, yj] = r[j];
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

/** True if any part of the polyline comes within `margin` of the rectangle. */
export function polylineNearRect(pts: P[], r: Rect, margin: number): boolean {
  const big = insetRect(r, -margin);
  for (const p of pts) if (inRect(p, big)) return true;
  const corners = openRing(rectPolygon(big));
  for (let i = 1; i < pts.length; i++) {
    for (let k = 0; k < 4; k++) {
      if (segmentIntersection(pts[i - 1], pts[i], corners[k], corners[(k + 1) % 4])) return true;
    }
  }
  return false;
}

/** Points around an axis-aligned ellipse, counter-clockwise, closed. */
export function ellipse(c: P, rx: number, ry: number, n = 36, wobble: (i: number) => number = () => 1): P[] {
  const out: P[] = [];
  for (let i = 0; i < n; i++) {
    const a = (2 * Math.PI * i) / n;
    const k = wobble(i);
    out.push([c[0] + rx * k * Math.cos(a), c[1] + ry * k * Math.sin(a)]);
  }
  return closeRing(out);
}
