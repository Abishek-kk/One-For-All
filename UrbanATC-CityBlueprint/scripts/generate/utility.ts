/**
 * Utility networks laid along the road corridors (water pipes on one side of the road,
 * 11 kV lines on the other), noded into a connected network.
 */
import { add, dist, mul, offsetPolyline, samePoint, sub, unit, type P } from './geo';
import { compactNodes, mergeThroughNodes, nodeWays, pruneStubs, type Network, type Way } from './noding';
import type { RoadCategory, RoadNetwork } from './roads';

export interface UtilData {
  kind: string;
  roadId?: string;
  category?: RoadCategory;
}

/** One utility way per named road, offset sideways (positive = left of the road's direction). */
export function corridorWays(
  roads: RoadNetwork,
  offsetFor: (category: RoadCategory) => number | null,
  kindFor: (category: RoadCategory) => string,
  extension = 15,
): Way<UtilData>[] {
  const ways: Way<UtilData>[] = [];
  const all = [...roads.roads.values()];
  // An end that meets the end of another road running the same way is not extended (the two
  // utility lines would otherwise overlap).
  for (const [roadId, road] of roads.roads) {
    const off = offsetFor(road.category);
    if (off === null) continue;
    const n = road.pts.length;
    const closed = samePoint(road.pts[0], road.pts[n - 1]);
    let pts = offsetPolyline(road.pts, off, closed);
    if (!closed) {
      const d0 = unit([road.pts[1][0] - road.pts[0][0], road.pts[1][1] - road.pts[0][1]]);
      const d1 = unit([road.pts[n - 1][0] - road.pts[n - 2][0], road.pts[n - 1][1] - road.pts[n - 2][1]]);
      const startFree = !all.some((r) => r !== road && continuesAt(r, road.pts[0], d0));
      const endFree = !all.some((r) => r !== road && continuesAt(r, road.pts[n - 1], d1));
      pts = extendEnds(pts, startFree ? extension : 0, endFree ? extension : 0);
    }
    ways.push({ id: `U-${roadId}`, pts, data: { kind: kindFor(road.category), roadId, category: road.category } });
  }
  return ways;
}

/** True if road r has an end at `end` and leaves it parallel to `dir`. */
function continuesAt(r: { pts: P[] }, end: P, dir: P): boolean {
  const n = r.pts.length;
  for (const [p, q] of [[r.pts[0], r.pts[1]], [r.pts[n - 1], r.pts[n - 2]]] as [P, P][]) {
    if (!samePoint(p, end, 0.5)) continue;
    const d = unit(sub(q, p));
    if (Math.abs(d[0] * dir[1] - d[1] * dir[0]) < 1e-6) return true;
  }
  return false;
}

function extendEnds(pts: P[], e0: number, e1: number): P[] {
  const out = pts.slice();
  const n = pts.length;
  out[0] = add(pts[0], mul(unit(sub(pts[0], pts[1])), e0));
  out[n - 1] = add(pts[n - 1], mul(unit(sub(pts[n - 1], pts[n - 2])), e1));
  return out;
}

export interface UtilityNetwork extends Network<UtilData> {
  /** Node index for each protected point, in the order given. */
  protectedNodes: number[];
}

/**
 * Node the ways, remove overshoot stubs, join pieces split only by removed stubs, and report
 * the node of each protected point (facility connection points that must stay end nodes).
 */
export function buildNetwork(ways: Way<UtilData>[], protectedPoints: P[], stubLength = 30): UtilityNetwork {
  const raw = nodeWays(ways);
  const findNode = (net: Network<UtilData>, p: P) => {
    let best = -1;
    let bd = Infinity;
    net.nodes.forEach((q, i) => {
      const d = dist(p, q);
      if (d < bd) {
        bd = d;
        best = i;
      }
    });
    if (bd > 0.1) throw new Error(`protected point ${p} is not a network node (nearest ${bd.toFixed(2)} m)`);
    return best;
  };
  const prot = new Set(protectedPoints.map((p) => findNode(raw, p)));
  const pruned = mergeThroughNodes(pruneStubs(raw, stubLength, prot), prot);
  const net = compactNodes(pruned);
  return { ...net, protectedNodes: protectedPoints.map((p) => findNode(net, p)) };
}

/** Lines sharing a node with each edge, and edges at each node. */
export function adjacency(net: Network<UtilData>) {
  const atNode = new Map<number, number[]>();
  net.edges.forEach((e, i) => {
    atNode.set(e.a, [...(atNode.get(e.a) ?? []), i]);
    if (e.b !== e.a) atNode.set(e.b, [...(atNode.get(e.b) ?? []), i]);
  });
  const neighbours = net.edges.map((e, i) =>
    [...new Set([...(atNode.get(e.a) ?? []), ...(atNode.get(e.b) ?? [])])].filter((k) => k !== i),
  );
  return { atNode, neighbours };
}
