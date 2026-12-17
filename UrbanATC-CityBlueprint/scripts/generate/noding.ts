/**
 * Planar noding: turn a set of polylines ("ways") into a network of nodes and edges.
 *
 * Every point where two ways cross or touch becomes a node, and every way is split at its nodes.
 * Used for roads (junctions), water pipes and 11 kV lines (network nodes). Because each node is
 * created once and shared, the edges that meet at a node end at exactly the same coordinate.
 */
import { dist, polylineLength, segmentIntersection, type P } from './geo';

export interface Way<T> {
  id: string;
  pts: P[];
  data: T;
}

export interface Edge<T> {
  way: Way<T>;
  pts: P[];
  a: number; // node index at pts[0]
  b: number; // node index at pts[last]
}

export interface Network<T> {
  nodes: P[];
  edges: Edge<T>[];
}

/** Registry that merges points closer than `tol` into one node. */
class NodeRegistry {
  readonly nodes: P[] = [];
  private readonly grid = new Map<string, number[]>();

  constructor(private readonly tol = 0.05) {}

  private cell(p: P) {
    return [Math.floor(p[0]), Math.floor(p[1])];
  }

  get(p: P): number {
    const [cx, cy] = this.cell(p);
    for (let dx = -1; dx <= 1; dx++) {
      for (let dy = -1; dy <= 1; dy++) {
        for (const i of this.grid.get(`${cx + dx},${cy + dy}`) ?? []) {
          if (dist(this.nodes[i], p) <= this.tol) return i;
        }
      }
    }
    const rounded: P = [Math.round(p[0] * 100) / 100, Math.round(p[1] * 100) / 100];
    const i = this.nodes.push(rounded) - 1;
    const key = `${cx},${cy}`;
    this.grid.set(key, [...(this.grid.get(key) ?? []), i]);
    return i;
  }
}

interface Cut {
  s: number; // position along the way: segment index + parameter
  node: number;
}

export function nodeWays<T>(ways: Way<T>[]): Network<T> {
  const reg = new NodeRegistry();
  const cuts: Cut[][] = ways.map(() => []);

  ways.forEach((w, wi) => {
    cuts[wi].push({ s: 0, node: reg.get(w.pts[0]) });
    cuts[wi].push({ s: w.pts.length - 1, node: reg.get(w.pts[w.pts.length - 1]) });
  });

  // Bounding boxes to skip far-apart pairs quickly.
  const boxes = ways.map((w) => {
    const xs = w.pts.map((p) => p[0]);
    const ys = w.pts.map((p) => p[1]);
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  });

  for (let i = 0; i < ways.length; i++) {
    for (let j = i; j < ways.length; j++) {
      const bi = boxes[i];
      const bj = boxes[j];
      if (bi[0] > bj[2] + 0.1 || bj[0] > bi[2] + 0.1 || bi[1] > bj[3] + 0.1 || bj[1] > bi[3] + 0.1) continue;
      const A = ways[i].pts;
      const B = ways[j].pts;
      for (let a = 0; a < A.length - 1; a++) {
        for (let b = i === j ? a + 2 : 0; b < B.length - 1; b++) {
          if (i === j && a === 0 && b === B.length - 2 && dist(A[0], A[A.length - 1]) < 1e-6) continue; // closed ring
          const hit = segmentIntersection(A[a], A[a + 1], B[b], B[b + 1]);
          if (!hit) continue;
          const node = reg.get(hit.p);
          cuts[i].push({ s: a + hit.t, node });
          cuts[j].push({ s: b + hit.u, node });
        }
      }
    }
  }

  const edges: Edge<T>[] = [];
  ways.forEach((w, wi) => {
    const sorted = cuts[wi].sort((x, y) => x.s - y.s);
    const unique: Cut[] = [];
    for (const c of sorted) {
      const last = unique[unique.length - 1];
      if (last && (last.node === c.node || Math.abs(last.s - c.s) < 1e-9)) continue;
      unique.push(c);
    }
    for (let k = 0; k < unique.length - 1; k++) {
      const c0 = unique[k];
      const c1 = unique[k + 1];
      const pts: P[] = [reg.nodes[c0.node]];
      for (let v = Math.floor(c0.s) + 1; v < c1.s; v++) {
        if (v > c0.s) pts.push(w.pts[v]);
      }
      pts.push(reg.nodes[c1.node]);
      if (polylineLength(pts) < 0.05) continue;
      edges.push({ way: w, pts, a: c0.node, b: c1.node });
    }
  });

  return { nodes: reg.nodes, edges };
}

export function nodeDegrees<T>(net: Network<T>): number[] {
  const deg = new Array(net.nodes.length).fill(0);
  for (const e of net.edges) {
    deg[e.a] += 1;
    deg[e.b] += 1;
  }
  return deg;
}

/**
 * Remove short dangling edges ("stubs"), repeatedly. Utility lines are drawn slightly longer than
 * needed so they cross the line they connect to; the overshoot beyond that crossing is a stub.
 */
export function pruneStubs<T>(net: Network<T>, maxLength: number, protectedNodes: Set<number>): Network<T> {
  let edges = net.edges;
  for (;;) {
    const deg = new Array(net.nodes.length).fill(0);
    for (const e of edges) {
      deg[e.a] += 1;
      deg[e.b] += 1;
    }
    const keep = edges.filter((e) => {
      const dangling = (deg[e.a] === 1 && !protectedNodes.has(e.a)) || (deg[e.b] === 1 && !protectedNodes.has(e.b));
      return !(dangling && polylineLength(e.pts) < maxLength);
    });
    if (keep.length === edges.length) break;
    edges = keep;
  }
  return { nodes: net.nodes, edges };
}

/** Join pairs of edges of the same way that meet at a node no other edge uses. */
export function mergeThroughNodes<T>(net: Network<T>, protectedNodes: Set<number>): Network<T> {
  let edges = net.edges.slice();
  let changed = true;
  while (changed) {
    changed = false;
    const at = new Map<number, number[]>();
    edges.forEach((e, i) => {
      at.set(e.a, [...(at.get(e.a) ?? []), i]);
      at.set(e.b, [...(at.get(e.b) ?? []), i]);
    });
    for (const [node, list] of at) {
      if (list.length !== 2 || protectedNodes.has(node)) continue;
      const [i, j] = list;
      if (i === j) continue;
      const e1 = edges[i];
      const e2 = edges[j];
      if (e1.way !== e2.way) continue;
      const p1 = e1.b === node ? e1.pts : e1.pts.slice().reverse();
      const p2 = e2.a === node ? e2.pts : e2.pts.slice().reverse();
      const start = e1.b === node ? e1.a : e1.b;
      const end = e2.a === node ? e2.b : e2.a;
      if (start === end) continue;
      const merged: Edge<T> = { way: e1.way, pts: [...p1, ...p2.slice(1)], a: start, b: end };
      edges = edges.filter((_, k) => k !== i && k !== j);
      edges.push(merged);
      changed = true;
      break;
    }
  }
  return { nodes: net.nodes, edges };
}

/** Keep only nodes used by an edge and renumber them. */
export function compactNodes<T>(net: Network<T>): Network<T> {
  const used = new Map<number, number>();
  const nodes: P[] = [];
  const idx = (n: number) => {
    let k = used.get(n);
    if (k === undefined) {
      k = nodes.push(net.nodes[n]) - 1;
      used.set(n, k);
    }
    return k;
  };
  const edges = net.edges.map((e) => ({ ...e, a: idx(e.a), b: idx(e.b) }));
  return { nodes, edges };
}
