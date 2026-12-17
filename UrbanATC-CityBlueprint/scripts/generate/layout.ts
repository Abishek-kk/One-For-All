/**
 * The master plan of the simulated city "Navapura": boundary, districts, the planning grid,
 * city blocks and natural features. All values are in metres from the south-west corner.
 *
 *   12.0 km (x) × 9.6 km (y), corners chamfered by 900 m.
 *   Major roads lie on a 1.2 km grid (GRID_X / GRID_Y). Each grid cell is subdivided by local
 *   streets according to its district (residential cells densely, campuses not at all).
 *   A river meanders west to east between y ≈ 3.3 and 3.9 km; a railway runs along y = 2.7 km.
 */
import {
  clipConvex, closeRing, insetConvex, insetRect, polylineNearRect, rectCenter, rectPolygon,
  type P, type Rect,
} from './geo';

export const CITY = {
  name: 'Navapura',
  code: 'NVP',
  id: 'CITY-NVP',
  width: 12_000,
  height: 9_600,
  chamfer: 900,
  seed: 20_261_218,
  population: 1_240_000,
} as const;

export const GRID_X = [600, 1800, 3000, 4200, 5400, 6600, 7800, 9000, 10200, 11400];
export const GRID_Y = [600, 1800, 3000, 4200, 5400, 6600, 7800, 9000];

/** Counter-clockwise boundary octagon. */
export const BOUNDARY: P[] = (() => {
  const { width: w, height: h, chamfer: c } = CITY;
  return [[c, 0], [w - c, 0], [w, c], [w, h - c], [w - c, h], [c, h], [0, h - c], [0, c]];
})();

/** Outer Ring Road centreline (closed polygon, counter-clockwise), chamfered by 600 m. */
export const RING: P[] = (() => {
  const x0 = GRID_X[0];
  const x1 = GRID_X[GRID_X.length - 1];
  const y0 = GRID_Y[0];
  const y1 = GRID_Y[GRID_Y.length - 1];
  const c = 600;
  return [[x0 + c, y0], [x1 - c, y0], [x1, y0 + c], [x1, y1 - c], [x1 - c, y1], [x0 + c, y1], [x0, y1 - c], [x0, y0 + c]];
})();

/* River ----------------------------------------------------------------------------------- */

export const RIVER_HALF_WIDTH = 45;
export const riverY = (x: number) =>
  3600 + 200 * Math.sin((2 * Math.PI * x) / 6000 + 0.8) + 70 * Math.sin((2 * Math.PI * x) / 1900 + 1.3);

/** River centreline from the west edge to the east edge (10 m inside the boundary). */
export function riverCentreline(step = 100): P[] {
  const pts: P[] = [];
  for (let x = 10; x < CITY.width - 10; x += step) pts.push([x, riverY(x)]);
  pts.push([CITY.width - 10, riverY(CITY.width - 10)]);
  return pts;
}

export const RAIL_Y = 2700;

/* Districts ------------------------------------------------------------------------------- */

export type DistrictType =
  | 'residential' | 'commercial' | 'industrial' | 'educational' | 'healthcare' | 'central_business' | 'public_infrastructure';

export interface District {
  id: string;
  code: string;
  name: string;
  type: DistrictType;
  locality: string;
  rect: Rect;
  population: number;
  description: string;
  polygon: P[];
}

const DISTRICT_DEFS: Omit<District, 'polygon'>[] = [
  {
    id: 'DIST-PUB', code: 'PUB', name: 'Public Infrastructure District', type: 'public_infrastructure', locality: 'Nagarseva',
    rect: [0, 0, 5400, 3600], population: 96_000,
    description: 'Utility district south of the river: water treatment, grid supply, depots and civic services.',
  },
  {
    id: 'DIST-IND', code: 'IND', name: 'Industrial District', type: 'industrial', locality: 'Southfield',
    rect: [5400, 0, 12_000, 3600], population: 88_000,
    description: 'Factories, warehouses, the solar park and the waste management sites, served by the coastal expressway and railway.',
  },
  {
    id: 'DIST-RES', code: 'RES', name: 'Residential District', type: 'residential', locality: 'Vasanth Nagar',
    rect: [0, 3600, 4200, 9600], population: 412_000,
    description: 'Dense residential neighbourhoods around Lake Park, with schools, clinics and markets.',
  },
  {
    id: 'DIST-CBD', code: 'CBD', name: 'Central Business District', type: 'central_business', locality: 'Kendra',
    rect: [4200, 3600, 7800, 6600], population: 158_000,
    description: 'City centre: City Hall, offices, hotels, malls, the central bus terminal and Central Park.',
  },
  {
    id: 'DIST-COM', code: 'COM', name: 'Commercial District', type: 'commercial', locality: 'Harbourgate',
    rect: [7800, 3600, 12_000, 6600], population: 176_000,
    description: 'Retail, wholesale markets, restaurants and hotels along Harbour Road and the Northern Expressway.',
  },
  {
    id: 'DIST-EDU', code: 'EDU', name: 'Educational District', type: 'educational', locality: 'Vidya Vihar',
    rect: [4200, 6600, 9000, 9600], population: 204_000,
    description: 'Two universities, colleges and schools along University Road and Central Avenue.',
  },
  {
    id: 'DIST-HLT', code: 'HLT', name: 'Healthcare District', type: 'healthcare', locality: 'Arogya Nagar',
    rect: [9000, 6600, 12_000, 9600], population: 106_000,
    description: 'General hospital, medical college hospital and clinics near the Northern Expressway.',
  },
];

export const DISTRICTS: District[] = DISTRICT_DEFS.map((d) => ({
  ...d,
  polygon: closeRing(clipConvex(rectPolygon(d.rect).slice(0, 4), BOUNDARY)),
}));

export function districtAt([x, y]: P): District {
  const inside = (r: Rect) =>
    x >= r[0] && (x < r[2] || r[2] === CITY.width) && y >= r[1] && (y < r[3] || r[3] === CITY.height);
  return DISTRICTS.find((d) => inside(d.rect)) ?? nearestDistrict([x, y]);
}

function nearestDistrict(p: P): District {
  let best = DISTRICTS[0];
  let bd = Infinity;
  for (const d of DISTRICTS) {
    const c = rectCenter(d.rect);
    const dd = Math.hypot(c[0] - p[0], c[1] - p[1]);
    if (dd < bd) {
      bd = dd;
      best = d;
    }
  }
  return best;
}

/* Grid cells and their local-street patterns --------------------------------------------- */

export interface StreetPattern {
  vertical: number[]; // x offsets inside the 1200 m cell
  horizontal: number[]; // y offsets
}

const PATTERNS: Record<DistrictType, StreetPattern> = {
  residential: { vertical: [300, 600, 900], horizontal: [400, 800] },
  central_business: { vertical: [400, 800], horizontal: [400, 800] },
  commercial: { vertical: [400, 800], horizontal: [600] },
  educational: { vertical: [600], horizontal: [] },
  healthcare: { vertical: [600], horizontal: [600] },
  public_infrastructure: { vertical: [], horizontal: [600] },
  industrial: { vertical: [], horizontal: [600] },
};

/**
 * Cells kept free of local streets because one large site occupies them.
 * Key: "column-row" (column 0 = x 600–1800 m, row 0 = y 600–1800 m).
 */
export const SPECIAL_CELLS: Record<string, string> = {
  '0-0': 'green belt corner',
  '2-0': 'grid supply point',
  '7-0': 'solar park',
  '8-0': 'landfill',
  '1-1': 'water treatment plant',
  '2-3': 'city stadium',
  '3-4': 'central park',
  '0-6': 'north transfer station (corner)',
  '1-6': 'lake park',
  '3-5': 'university',
  '3-6': 'university',
  '4-5': 'college',
  '4-6': 'college',
  '8-5': 'general hospital',
  '8-6': 'medical college hospital (corner)',
};

export const RIVER_ROW = 2;

export interface Cell {
  key: string;
  col: number;
  row: number;
  rect: Rect;
  district: District;
  pattern: StreetPattern;
  special?: string;
}

export const CELLS: Cell[] = (() => {
  const cells: Cell[] = [];
  for (let col = 0; col < GRID_X.length - 1; col++) {
    for (let row = 0; row < GRID_Y.length - 1; row++) {
      const rect: Rect = [GRID_X[col], GRID_Y[row], GRID_X[col + 1], GRID_Y[row + 1]];
      const key = `${col}-${row}`;
      const district = districtAt(rectCenter(rect));
      const special = SPECIAL_CELLS[key] ?? (row === RIVER_ROW ? 'river corridor' : undefined);
      cells.push({
        key, col, row, rect, district, special,
        pattern: special ? { vertical: [], horizontal: [] } : PATTERNS[district.type],
      });
    }
  }
  return cells;
})();

export const cellAt = (col: number, row: number) => CELLS.find((c) => c.col === col && c.row === row)!;

/* Fixed sites ------------------------------------------------------------------------------
 * Sites with a designed footprint (x0, y0, x1, y1 in metres). They are reserved before any other
 * facility is placed, so nothing else can be put on their land.
 */
export const FIXED_SITES: Record<string, Rect> = {
  'WAT-WTP-01': [1880, 1880, 2920, 2560], // water treatment plant, cell 1-1
  'ELE-GSP-01': [3150, 800, 3850, 1400], // grid supply point, cell 2-0
  'ELE-SOL-01': [9080, 680, 10_120, 1720], // solar park, cell 7-0
  'WST-LDF-01': [10_260, 1250, 11_340, 1740], // landfill, cell 8-0 (clear of the ring-road chamfer)
  'WST-TS-01': [1150, 7850, 1750, 8250], // north transfer station, corner cell 0-6
  'HLT-HOS-02': [10_260, 7860, 10_980, 8360], // medical college hospital, corner cell 8-6
  'TRN-RST-01': [1150, 2630, 1650, 2770], // railway stations straddle the railway (y = 2700)
  'TRN-RST-02': [4450, 2620, 5150, 2780],
  'TRN-RST-03': [8250, 2630, 8750, 2770],
};

/* Blocks ---------------------------------------------------------------------------------- */

/** Usable land inside the Outer Ring Road, 25 m clear of the ring centreline. */
export const INSIDE_RING: P[] = insetConvex(RING, 25);

export interface Block {
  id: string;
  cell: Cell;
  /** The block between road centrelines. */
  outer: Rect;
  /** Land inside the block, clear of the roads (25 m from centrelines). */
  rect: Rect;
  /** Polygon of the land (rect clipped by the ring road at the chamfered corners). */
  polygon: P[];
  district: District;
  /** Crossed by Central Avenue or the railway: no large sites. */
  split: boolean;
  landUse: string;
  /** Set when a polygon site has been placed here. */
  occupiedBy?: string;
}

export const BLOCK_INSET = 25;

export function buildBlocks(barriers: P[][]): Block[] {
  const blocks: Block[] = [];
  for (const cell of CELLS) {
    if (cell.row === RIVER_ROW) continue; // river corridor parcels are built separately
    const [x0, y0, x1, y1] = cell.rect;
    const xs = [x0, ...cell.pattern.vertical.map((o) => x0 + o), x1];
    const ys = [y0, ...cell.pattern.horizontal.map((o) => y0 + o), y1];
    for (let i = 0; i < xs.length - 1; i++) {
      for (let j = 0; j < ys.length - 1; j++) {
        const outer: Rect = [xs[i], ys[j], xs[i + 1], ys[j + 1]];
        const rect = insetRect(outer, BLOCK_INSET);
        const polygon = closeRing(clipConvex(rectPolygon(rect).slice(0, 4), INSIDE_RING));
        if (polygon.length < 4) continue;
        const split = barriers.some((b) => polylineNearRect(b, rect, 5));
        blocks.push({
          id: `B${cell.key}-${i}${j}`,
          cell, outer, rect, polygon, split,
          district: districtAt(rectCenter(rect)),
          landUse: '',
        });
      }
    }
  }
  return blocks;
}

/** Parcels of the river corridor (row 2): one south and one north of the river per column. */
export function riverCorridorParcels(): { key: string; side: 'south' | 'north'; ring: P[] }[] {
  const out: { key: string; side: 'south' | 'north'; ring: P[] }[] = [];
  const row = GRID_Y[RIVER_ROW];
  const top = GRID_Y[RIVER_ROW + 1];
  for (let col = 0; col < GRID_X.length - 1; col++) {
    const xa = GRID_X[col] + BLOCK_INSET;
    const xb = GRID_X[col + 1] - BLOCK_INSET;
    const bankS: P[] = [];
    const bankN: P[] = [];
    for (let x = xb; x >= xa - 1e-6; x -= 50) bankS.push([x, riverY(x) - RIVER_HALF_WIDTH - 20]);
    if (bankS[bankS.length - 1][0] !== xa) bankS.push([xa, riverY(xa) - RIVER_HALF_WIDTH - 20]);
    for (let x = xa; x <= xb + 1e-6; x += 50) bankN.push([x, riverY(x) + RIVER_HALF_WIDTH + 20]);
    if (bankN[bankN.length - 1][0] !== xb) bankN.push([xb, riverY(xb) + RIVER_HALF_WIDTH + 20]);
    out.push({ key: `${col}-${RIVER_ROW}`, side: 'south', ring: closeRing([[xa, row + BLOCK_INSET], [xb, row + BLOCK_INSET], ...bankS]) });
    out.push({ key: `${col}-${RIVER_ROW}`, side: 'north', ring: closeRing([...bankN, [xb, top - BLOCK_INSET], [xa, top - BLOCK_INSET]]) });
  }
  return out;
}
