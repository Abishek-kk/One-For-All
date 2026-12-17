/**
 * Site planner: places facilities inside city blocks so that they make geographic sense.
 *
 * - Large sites (campuses, hospitals, parks, malls, depots) take a whole block that no road,
 *   railway or drain crosses.
 * - Point facilities sit 8–35 m inside a block edge (so they face a road), clear of every road
 *   carriageway, the railway, drains, other facilities and large sites.
 * - Every facility gets its access road: the nearest non-expressway road segment.
 */
import {
  clipConvex, closeRing, dist, inRect, insetRect, openRing, pointInPolygon, pointPolyline,
  polygonCentroid, polylineLength, rectCenter, rectPolygon, signedArea, type P, type Rect,
} from './geo';
import { CITY, INSIDE_RING, type Block } from './layout';
import { nearestSegment, ROAD_SPECS, type RoadNetwork, type RoadSegment } from './roads';
import type { Rng } from './rng';

export interface Site {
  id: string;
  ring?: P[];
  p: P;
}

export interface Access {
  segment: RoadSegment;
  distance: number;
  address: string;
}

export class SitePlanner {
  readonly sites: Site[] = [];
  private readonly points: P[] = [];

  constructor(
    readonly blocks: Block[],
    readonly roads: RoadNetwork,
    readonly rng: Rng,
    /** Railway, drains: points keep 20 m away. */
    readonly barriers: P[][],
  ) {}

  /** Free, unsplit blocks matching the predicate. */
  freeBlocks(pred: (b: Block) => boolean): Block[] {
    return this.blocks.filter((b) => !b.occupiedBy && !b.split && pred(b));
  }

  /** The free block closest to a target point. */
  blockNear(target: P, pred: (b: Block) => boolean): Block {
    const list = this.freeBlocks(pred);
    if (list.length === 0) throw new Error(`no free block near ${target}`);
    return list.reduce((best, b) => (dist(rectCenter(b.rect), target) < dist(rectCenter(best.rect), target) ? b : best));
  }

  /** A random free block of a district. */
  randomBlock(districtId: string, pred: (b: Block) => boolean = () => true): Block {
    const list = this.freeBlocks((b) => b.district.id === districtId && pred(b));
    if (list.length === 0) throw new Error(`no free block in ${districtId}`);
    return this.rng.pick(list);
  }

  /** Occupy a block with a polygon site, `margin` metres inside the block's land. */
  polygonInBlock(block: Block, id: string, margin = 15, shrink?: { w?: number; h?: number }): P[] {
    let r = insetRect(block.rect, margin);
    if (shrink) {
      const [cx, cy] = rectCenter(r);
      const w = Math.min(r[2] - r[0], shrink.w ?? Infinity) / 2;
      const h = Math.min(r[3] - r[1], shrink.h ?? Infinity) / 2;
      r = [cx - w, cy - h, cx + w, cy + h];
    }
    const ring = closeRing(clipConvex(rectPolygon(r).slice(0, 4), INSIDE_RING));
    block.occupiedBy = id;
    this.addSite(id, ring);
    return ring;
  }

  /** Record a site with an explicit polygon (checked against roads). */
  explicitPolygon(id: string, r: Rect): P[] {
    const existing = this.sites.find((s) => s.id === id);
    if (existing?.ring) return existing.ring;
    const ring = rectPolygon(r);
    for (const s of this.roads.segments) {
      // The site, grown by half the carriageway plus 10 m, must not touch the road centreline.
      const clear = ROAD_SPECS[s.category].width / 2 + 10;
      if (crossesRect(s.pts, insetRect(r, -clear))) throw new Error(`${id} overlaps road ${s.id} (${s.name})`);
    }
    for (const b of this.blocks) if (rectOverlap(b.rect, r)) b.occupiedBy = b.occupiedBy ?? id;
    this.addSite(id, ring);
    return ring;
  }

  addSite(id: string, ring: P[]) {
    this.sites.push({ id, ring, p: polygonCentroid(ring) });
  }

  /** Place a point facility in a block (random free block of the district unless given). */
  point(id: string, districtId: string, opts: { block?: Block; pred?: (b: Block) => boolean; minSpacing?: number } = {}): P {
    const spacing = opts.minSpacing ?? 35;
    for (let attempt = 0; attempt < 400; attempt++) {
      const block =
        opts.block ??
        this.rng.pick(this.blocks.filter((b) => !b.occupiedBy && b.district.id === districtId && (opts.pred?.(b) ?? true)));
      if (!block) throw new Error(`no block for ${id} in ${districtId}`);
      const p = this.candidate(block);
      if (p && this.pointIsClear(p, block, spacing)) {
        this.points.push(p);
        this.sites.push({ id, p });
        return p;
      }
    }
    throw new Error(`could not place ${id} in ${districtId}`);
  }

  private candidate(b: Block): P | null {
    const [x0, y0, x1, y1] = b.rect;
    const side = this.rng.int(0, 3);
    const depth = this.rng.range(8, 35);
    const t = this.rng.range(0.15, 0.85);
    const p: P =
      side === 0 ? [x0 + t * (x1 - x0), y0 + depth]
        : side === 1 ? [x1 - depth, y0 + t * (y1 - y0)]
          : side === 2 ? [x0 + t * (x1 - x0), y1 - depth]
            : [x0 + depth, y0 + t * (y1 - y0)];
    return pointInPolygon(p, b.polygon) ? p : null;
  }

  pointIsClear(p: P, _b: Block | null, spacing: number): boolean {
    for (const s of this.roads.segments) {
      const r = pointPolyline(p, s.pts);
      if (r.d < ROAD_SPECS[s.category].width / 2 + 8) return false;
    }
    if (this.barriers.some((b) => pointPolyline(p, b).d < 20)) return false;
    if (this.points.some((q) => dist(p, q) < spacing)) return false;
    for (const s of this.sites) {
      if (s.ring && pointInPolygonWithMargin(p, s.ring, 10)) return false;
    }
    return p[0] > 0 && p[1] > 0 && p[0] < CITY.width && p[1] < CITY.height;
  }

  /** Access road (nearest non-expressway segment) for a point or polygon facility. */
  access(geom: P | P[], locality: string): Access {
    const samples = Array.isArray(geom[0]) ? sampleRing(geom as P[], 25) : [geom as P];
    let best: { segment: RoadSegment; distance: number } | null = null;
    for (const q of samples) {
      const n = nearestSegment(this.roads, q, (s) => s.category !== 'national_highway');
      if (!best || n.d < best.distance) best = { segment: n.seg, distance: n.d };
    }
    const house = this.rng.int(1, 240);
    return { ...best!, address: `${house}, ${best!.segment.name}, ${locality}, ${CITY.name}` };
  }
}

function sampleRing(ring: P[], step: number): P[] {
  const out: P[] = [];
  const open = openRing(ring);
  for (let i = 0; i < open.length; i++) {
    const a = open[i];
    const b = open[(i + 1) % open.length];
    const n = Math.max(1, Math.ceil(dist(a, b) / step));
    for (let k = 0; k < n; k++) out.push([a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n]);
  }
  return out;
}

function pointInPolygonWithMargin(p: P, ring: P[], margin: number): boolean {
  if (pointInPolygon(p, ring)) return true;
  return pointPolyline(p, closeRing(ring)).d < margin;
}

function rectOverlap(a: Rect, b: Rect) {
  return a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
}

function crossesRect(pts: P[], r: Rect): boolean {
  // A straight road crosses an axis-aligned rectangle if it passes between opposite sides.
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1];
    const b = pts[i];
    const steps = Math.ceil(dist(a, b) / 5);
    for (let k = 0; k <= steps; k++) {
      const t = k / steps;
      if (inRect([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], r)) return true;
    }
  }
  return false;
}

export const ringArea = (ring: P[]) => Math.abs(signedArea(openRing(ring)));
export { polylineLength };
