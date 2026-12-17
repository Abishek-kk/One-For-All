/** Shortest paths on the road network (Dijkstra with a binary heap). */
import type { P } from './geo';
import type { RoadCategory, RoadNetwork, RoadSegment } from './roads';

type Cost = (s: RoadSegment) => number;

export const COST_PREFER_MAJOR: Cost = (s) =>
  s.length * ({ national_highway: 0.8, major_arterial: 1, secondary: 1.4, residential: 3, service: 2, local_street: 2.5 } as Record<RoadCategory, number>)[s.category];
export const COST_DISTANCE: Cost = (s) => s.length;
export const COST_NO_HIGHWAY: Cost = (s) => (s.category === 'national_highway' ? s.length * 50 : s.length);

class Heap {
  private items: [number, string][] = [];
  push(item: [number, string]) {
    const a = this.items;
    a.push(item);
    let i = a.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (a[p][0] <= a[i][0]) break;
      [a[p], a[i]] = [a[i], a[p]];
      i = p;
    }
  }
  pop(): [number, string] | undefined {
    const a = this.items;
    if (a.length === 0) return undefined;
    const top = a[0];
    const last = a.pop()!;
    if (a.length > 0) {
      a[0] = last;
      let i = 0;
      for (;;) {
        const l = 2 * i + 1;
        const r = l + 1;
        let m = i;
        if (l < a.length && a[l][0] < a[m][0]) m = l;
        if (r < a.length && a[r][0] < a[m][0]) m = r;
        if (m === i) break;
        [a[m], a[i]] = [a[i], a[m]];
        i = m;
      }
    }
    return top;
  }
  get size() {
    return this.items.length;
  }
}

export interface Path {
  junctions: string[];
  segments: RoadSegment[];
  /** Polyline from the first to the last junction. */
  pts: P[];
  cost: number;
}

export class RoadGraph {
  private readonly adj = new Map<string, { to: string; seg: RoadSegment }[]>();

  constructor(private readonly net: RoadNetwork) {
    for (const s of net.segments) {
      if (s.status === 'closed') continue;
      this.adj.set(s.from, [...(this.adj.get(s.from) ?? []), { to: s.to, seg: s }]);
      this.adj.set(s.to, [...(this.adj.get(s.to) ?? []), { to: s.from, seg: s }]);
    }
  }

  shortest(from: string, to: string, cost: Cost = COST_DISTANCE): Path {
    if (from === to) return { junctions: [from], segments: [], pts: [this.net.junctionById.get(from)!.p], cost: 0 };
    const distMap = new Map<string, number>([[from, 0]]);
    const prev = new Map<string, { node: string; seg: RoadSegment }>();
    const heap = new Heap();
    heap.push([0, from]);
    while (heap.size > 0) {
      const [d, u] = heap.pop()!;
      if (u === to) break;
      if (d > (distMap.get(u) ?? Infinity)) continue;
      for (const { to: v, seg } of this.adj.get(u) ?? []) {
        const nd = d + cost(seg);
        if (nd < (distMap.get(v) ?? Infinity)) {
          distMap.set(v, nd);
          prev.set(v, { node: u, seg });
          heap.push([nd, v]);
        }
      }
    }
    if (!prev.has(to)) throw new Error(`no road path ${from} → ${to}`);
    const junctions = [to];
    const segments: RoadSegment[] = [];
    let cur = to;
    while (cur !== from) {
      const p = prev.get(cur)!;
      segments.unshift(p.seg);
      junctions.unshift(p.node);
      cur = p.node;
    }
    return { junctions, segments, pts: this.polyline(junctions, segments), cost: distMap.get(to)! };
  }

  /** Concatenate segment geometries in travel order. */
  polyline(junctions: string[], segments: RoadSegment[]): P[] {
    const pts: P[] = [this.net.junctionById.get(junctions[0])!.p];
    segments.forEach((s, i) => {
      const forward = s.from === junctions[i];
      const g = forward ? s.pts : s.pts.slice().reverse();
      pts.push(...g.slice(1));
    });
    return pts;
  }

  /** Nearest junction to a point, optionally only junctions touching an accepted segment. */
  nearestJunction(p: P, accept: (s: RoadSegment) => boolean = () => true): string {
    let best = '';
    let bd = Infinity;
    for (const j of this.net.junctions) {
      if (!j.segmentIds.some((id) => accept(this.net.segmentById.get(id)!))) continue;
      const d = Math.hypot(j.p[0] - p[0], j.p[1] - p[1]);
      if (d < bd) {
        bd = d;
        best = j.id;
      }
    }
    return best;
  }
}
