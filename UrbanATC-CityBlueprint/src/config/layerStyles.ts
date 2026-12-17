/**
 * Map symbols. One consistent colour family per department/group:
 *   roads grey · water blue · electricity amber/orange · waste green · traffic red ·
 *   education purple · healthcare pink · commercial dark blue · public teal/green · transport black.
 * Styles are keyed by feature_type and, for networks, by a sub-type property. The legend is built
 * from the same table so the two never disagree.
 */
import type { LayerGroupId } from '../core/types';

export interface SymbolStyle {
  color: string;
  weight?: number;
  fillColor?: string;
  fillOpacity?: number;
  opacity?: number;
  dashArray?: string;
  radius?: number;
}

interface StyleRule {
  label: string;
  geometry: 'point' | 'line' | 'polygon';
  style: SymbolStyle;
  /** For roads: real width in metres; the drawn width follows the zoom. */
  widthM?: number;
  minWeight?: number;
}

type Keyed = Record<string, StyleRule>;

/** feature_type → rule, or feature_type → property → value → rule. */
export const STYLE_BY_TYPE: Record<string, StyleRule | { by: string; values: Keyed; fallback: StyleRule }> = {
  /* Master map */
  city_boundary: { label: 'City boundary', geometry: 'polygon', style: { color: '#0f172a', weight: 2.5, fillColor: '#f4f1e8', fillOpacity: 1, dashArray: '8 4' } },
  land_use_parcel: {
    by: 'land_use_class',
    fallback: { label: 'Land use', geometry: 'polygon', style: { color: '#d6d3c4', weight: 0.5, fillColor: '#efeadb', fillOpacity: 1 } },
    values: {
      residential_high_density: lu('Residential (high density)', '#f1dfc0'),
      residential_low_density: lu('Residential (low density)', '#f6ecd6'),
      mixed_use: lu('Mixed use', '#efd8c4'),
      commercial: lu('Commercial', '#e5dbef'),
      central_business: lu('Central business', '#e9d4d4'),
      industrial: lu('Industrial', '#dfdce8'),
      institutional: lu('Institutional', '#e7e1f6'),
      healthcare: lu('Healthcare', '#f8e2ea'),
      public_utility: lu('Public utility', '#e2e5ea'),
      government: lu('Government', '#dfe6f0'),
      park_recreation: lu('Park and recreation', '#d3ebc9'),
      riverfront_green: lu('Riverfront green', '#d9eed2'),
      open_land: lu('Open land / green belt', '#e9efda'),
      transport: lu('Transport', '#e8e8e8'),
    },
  },
  river: { label: 'River', geometry: 'polygon', style: { color: '#4f8fc7', weight: 1, fillColor: '#9cc8ec', fillOpacity: 1 } },
  lake: { label: 'Lake', geometry: 'polygon', style: { color: '#4f8fc7', weight: 1, fillColor: '#9cc8ec', fillOpacity: 1 } },
  retention_pond: { label: 'Retention pond', geometry: 'polygon', style: { color: '#4f8fc7', weight: 1, fillColor: '#b6d7f1', fillOpacity: 1 } },
  drainage_channel: { label: 'Drainage channel', geometry: 'line', style: { color: '#3b82c4', weight: 3, dashArray: '6 3' } },
  district: { label: 'District boundary', geometry: 'polygon', style: { color: '#475569', weight: 2, fillOpacity: 0, dashArray: '2 6' } },

  /* Roads (grey) */
  road_segment: {
    by: 'category',
    fallback: road('Road', '#9ca3af', 10, 1),
    values: {
      national_highway: road('National highway / expressway', '#4b5563', 30, 3),
      major_arterial: road('Major arterial road', '#6b7280', 24, 2.5),
      secondary: road('Secondary road', '#8b929c', 16, 1.8),
      residential: road('Residential road', '#a3a9b2', 9, 1),
      service: road('Service road', '#a8a29e', 10, 1),
      local_street: road('Local street', '#a3a9b2', 12, 1),
    },
  },
  road_junction: { label: 'Junction', geometry: 'point', style: { color: '#374151', weight: 1, fillColor: '#ffffff', fillOpacity: 1, radius: 2.5 } },

  /* Traffic (red) */
  traffic_signal: pt('Traffic signal', '#dc2626', 3.5),
  roundabout: { label: 'Roundabout', geometry: 'point', style: { color: '#b91c1c', weight: 2.5, fillColor: '#ffffff', fillOpacity: 1, radius: 7 } },
  bridge: { label: 'Bridge', geometry: 'line', style: { color: '#991b1b', weight: 7, opacity: 0.75 } },
  flyover: { label: 'Flyover', geometry: 'line', style: { color: '#ef4444', weight: 8, opacity: 0.55 } },
  underpass: { label: 'Underpass', geometry: 'line', style: { color: '#7f1d1d', weight: 6, opacity: 0.8, dashArray: '3 3' } },
  road_construction: { label: 'Road construction', geometry: 'point', style: { color: '#7f1d1d', weight: 2, fillColor: '#f87171', fillOpacity: 1, radius: 6 } },
  traffic_monitoring_point: pt('Traffic monitoring point', '#fb7185', 3),
  parking_area: { label: 'Parking area', geometry: 'polygon', style: { color: '#dc2626', weight: 1, fillColor: '#fecaca', fillOpacity: 0.9 } },

  /* Water (blue) */
  water_pipeline: {
    by: 'pipeline_type',
    fallback: line('Pipeline', '#60a5fa', 1.5),
    values: {
      raw_water_main: line('Raw water main', '#0e7490', 4, '8 4'),
      treated_water_main: line('Treated water main', '#1e3a8a', 4),
      trunk_main: line('Trunk main', '#1d4ed8', 3),
      secondary_main: line('Secondary main', '#2563eb', 2),
      distribution_main: line('Distribution main', '#60a5fa', 1.4),
      tank_connection: line('Tank connection', '#3b82f6', 2.5),
    },
  },
  water_network_node: pt('Pipeline junction', '#1e3a8a', 2),
  water_treatment_plant: poly('Water treatment plant', '#1d4ed8', '#bfdbfe'),
  raw_water_intake: pt('Raw water intake', '#0e7490', 6),
  water_storage_tank: { label: 'Storage tank', geometry: 'point', style: { color: '#1e3a8a', weight: 2, fillColor: '#93c5fd', fillOpacity: 1, radius: 7 } },
  water_pumping_station: { label: 'Pumping station', geometry: 'point', style: { color: '#ffffff', weight: 2, fillColor: '#1d4ed8', fillOpacity: 1, radius: 7 } },
  water_valve: {
    by: 'normal_position',
    fallback: pt('Valve (open)', '#2563eb', 2.5),
    values: {
      open: pt('Valve (normally open)', '#2563eb', 2.5),
      closed: { label: 'Valve (normally closed, zone boundary)', geometry: 'point', style: { color: '#1e3a8a', weight: 2, fillColor: '#ffffff', fillOpacity: 1, radius: 3.5 } },
    },
  },
  water_distribution_point: pt('Water distribution point', '#0284c7', 4.5),
  water_supply_connection: line('Water supply connection', '#38bdf8', 1.2, '2 3'),

  /* Electricity (amber / orange) */
  power_line: {
    by: 'line_type',
    fallback: line('Power line', '#f59e0b', 1.5),
    values: {
      transmission_line: line('Transmission line (110–230 kV)', '#c2410c', 3.5, '12 5'),
      sub_transmission_line: line('Sub-transmission line (33 kV)', '#ea580c', 2.5, '8 4'),
      distribution_line: line('11 kV overhead line', '#f59e0b', 1.6),
      underground_cable: line('11 kV underground cable', '#b45309', 1.6, '4 3'),
      feeder_link: line('Substation feeder link', '#92400e', 2.5),
    },
  },
  electricity_network_node: {
    by: 'normally_open_point',
    fallback: pt('11 kV node', '#92400e', 2),
    values: {
      true: { label: 'Normally-open point', geometry: 'point', style: { color: '#92400e', weight: 2, fillColor: '#ffffff', fillOpacity: 1, radius: 3.5 } },
      false: pt('11 kV node', '#92400e', 2),
    },
  },
  power_supply_facility: poly('Grid supply point / solar park', '#c2410c', '#fed7aa'),
  substation: {
    by: 'substation_type',
    fallback: pt('Substation', '#c2410c', 7),
    values: {
      primary_substation: { label: 'Primary substation (110/33 kV)', geometry: 'point', style: { color: '#7c2d12', weight: 2, fillColor: '#ea580c', fillOpacity: 1, radius: 8 } },
      distribution_substation: { label: 'Distribution substation (33/11 kV)', geometry: 'point', style: { color: '#7c2d12', weight: 2, fillColor: '#fb923c', fillOpacity: 1, radius: 6 } },
    },
  },
  transformer: pt('Distribution transformer', '#d97706', 3),
  electricity_distribution_point: pt('LT feeder pillar', '#a16207', 3),
  electricity_service_connection: line('Electricity service connection', '#fbbf24', 1.2, '2 3'),

  /* Waste (green) */
  waste_bin: pt('Public waste bin', '#16a34a', 2.5),
  community_collection_point: { label: 'Community collection point', geometry: 'point', style: { color: '#14532d', weight: 1.5, fillColor: '#22c55e', fillOpacity: 1, radius: 5 } },
  waste_transfer_station: poly('Transfer station', '#15803d', '#bbf7d0'),
  waste_processing_facility: poly('Processing facility', '#166534', '#86efac'),
  recycling_centre: { label: 'Recycling centre', geometry: 'polygon', style: { color: '#15803d', weight: 1.5, fillColor: '#4ade80', fillOpacity: 0.8, radius: 6 } },
  landfill: poly('Landfill', '#3f6212', '#d9f99d'),
  waste_collection_route: {
    by: 'route_type',
    fallback: line('Collection route', '#22c55e', 2),
    values: {
      primary_collection: line('Collection route', '#22c55e', 2.2),
      transfer_haul: line('Transfer haul route', '#15803d', 3, '10 4'),
    },
  },

  /* Educational (purple) */
  university: poly('University', '#6d28d9', '#ddd6fe'),
  college: poly('College', '#7c3aed', '#e9d5ff'),
  school: { label: 'School', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#7c3aed', fillOpacity: 1, radius: 5.5 } },

  /* Healthcare (pink) */
  hospital: poly('Hospital', '#be185d', '#fbcfe8'),
  clinic: { label: 'Clinic', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#ec4899', fillOpacity: 1, radius: 4.5 } },
  primary_health_centre: { label: 'Primary health centre', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#be185d', fillOpacity: 1, radius: 5.5 } },

  /* Commercial (dark blue) */
  shopping_mall: poly('Shopping mall', '#1e3a8a', '#c7d2fe'),
  market: poly('Market', '#1e40af', '#dbeafe'),
  hotel: { label: 'Hotel', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#1e3a8a', fillOpacity: 1, radius: 5 } },
  restaurant: pt('Restaurant', '#3730a3', 3.5),

  /* Public (teal, parks green) */
  park: poly('Park', '#15803d', '#bbf7d0'),
  government_office: { label: 'Government office', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#0f766e', fillOpacity: 1, radius: 5.5 } },
  police_station: { label: 'Police station', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#0c4a6e', fillOpacity: 1, radius: 5.5 } },
  fire_station: { label: 'Fire station', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#9f1239', fillOpacity: 1, radius: 5.5 } },
  public_building: { label: 'Public building', geometry: 'point', style: { color: '#ffffff', weight: 1.5, fillColor: '#0d9488', fillOpacity: 1, radius: 4.5 } },

  /* Transport (black / dark grey) */
  railway_line: line('Railway', '#111827', 3, '12 6'),
  railway_station: poly('Railway station', '#111827', '#d1d5db'),
  bus_station: poly('Bus station', '#374151', '#e5e7eb'),
  bus_stop: pt('Bus stop', '#374151', 3),
};

export const IMPORTED_STYLE: SymbolStyle = { color: '#c026d3', weight: 2.5, fillColor: '#f0abfc', fillOpacity: 0.6, radius: 6 };
export const HIGHLIGHT_COLOR = '#06b6d4';

function lu(label: string, fill: string): StyleRule {
  return { label, geometry: 'polygon', style: { color: '#ffffff', weight: 0.6, fillColor: fill, fillOpacity: 1 } };
}
function road(label: string, color: string, widthM: number, minWeight: number): StyleRule {
  return { label, geometry: 'line', style: { color, weight: minWeight, opacity: 1 }, widthM, minWeight };
}
function line(label: string, color: string, weight: number, dashArray?: string): StyleRule {
  return { label, geometry: 'line', style: { color, weight, opacity: 0.95, dashArray } };
}
function pt(label: string, fill: string, radius: number): StyleRule {
  return { label, geometry: 'point', style: { color: fill, weight: 1, fillColor: fill, fillOpacity: 1, radius } };
}
function poly(label: string, color: string, fill: string): StyleRule {
  return { label, geometry: 'polygon', style: { color, weight: 1.5, fillColor: fill, fillOpacity: 0.85, radius: 6 } };
}

function ruleFor(featureType: string, props: Record<string, unknown>): StyleRule | undefined {
  const entry = STYLE_BY_TYPE[featureType];
  if (!entry) return undefined;
  if ('by' in entry) return entry.values[String(props[entry.by])] ?? entry.fallback;
  return entry;
}

/** Metres per screen pixel at the city's latitude. */
const metresPerPixel = (zoom: number) => (156_543.03 * Math.cos((13.44 * Math.PI) / 180)) / 2 ** zoom;

/** Style for one feature at the current zoom. */
export function featureStyle(featureType: string, props: Record<string, unknown>, zoom: number): SymbolStyle {
  const rule = ruleFor(featureType, props);
  if (!rule) return IMPORTED_STYLE;
  if (rule.widthM) {
    const w = Math.min(36, Math.max(rule.minWeight ?? 1, rule.widthM / metresPerPixel(zoom)));
    return { ...rule.style, weight: w };
  }
  if (rule.geometry === 'point') {
    const r = rule.style.radius ?? 4;
    const k = zoom >= 17 ? 1.5 : zoom >= 15 ? 1.2 : zoom >= 14 ? 1 : r <= 3 ? 0.6 : 0.85;
    return { ...rule.style, radius: r * k };
  }
  return rule.style;
}

export interface LegendEntry {
  key: string;
  label: string;
  geometry: 'point' | 'line' | 'polygon';
  style: SymbolStyle;
}

/** Legend entries for the given feature types (variants expanded). */
export function legendFor(featureTypes: string[]): LegendEntry[] {
  const out: LegendEntry[] = [];
  for (const ft of featureTypes) {
    const entry = STYLE_BY_TYPE[ft];
    if (!entry) continue;
    if ('by' in entry) {
      const seen = new Set<string>();
      for (const [value, rule] of Object.entries(entry.values)) {
        if (seen.has(rule.label)) continue;
        seen.add(rule.label);
        out.push({ key: `${ft}:${value}`, label: rule.label, geometry: rule.geometry, style: rule.style });
      }
    } else {
      out.push({ key: ft, label: entry.label, geometry: entry.geometry, style: entry.style });
    }
  }
  return out;
}

/** Colour used for a whole group (layer panel badges). */
export const GROUP_COLOR: Record<LayerGroupId, string> = {
  master: '#a8a29e',
  districts: '#475569',
  roads: '#6b7280',
  water: '#2563eb',
  electricity: '#f59e0b',
  waste: '#16a34a',
  traffic: '#dc2626',
  educational: '#7c3aed',
  healthcare: '#db2777',
  commercial: '#1e3a8a',
  public: '#0f766e',
  transport: '#111827',
};

/** Drawing order (Leaflet panes) by layer: lower values draw first. */
export const PANE_FOR_LAYER: Record<string, string> = {
  'city-boundary': 'base',
  'land-use': 'landuse',
  'water-bodies': 'water',
  districts: 'districts',
  'road-segments': 'roads',
  junctions: 'points',
  'traffic-infrastructure': 'structures',
  'water-pipelines': 'utilities',
  'water-network-nodes': 'points',
  'water-facilities': 'sites',
  'water-connections': 'utilities',
  'power-lines': 'utilities',
  'electricity-network-nodes': 'points',
  'electricity-facilities': 'sites',
  'electricity-connections': 'utilities',
  'waste-collection-points': 'points',
  'waste-facilities': 'sites',
  'waste-routes': 'utilities',
  'educational-institutions': 'sites',
  'healthcare-facilities': 'sites',
  'commercial-facilities': 'sites',
  'public-facilities': 'sites',
  'transport-facilities': 'sites',
};

export const PANES: { name: string; zIndex: number }[] = [
  { name: 'base', zIndex: 200 },
  { name: 'landuse', zIndex: 210 },
  { name: 'water', zIndex: 220 },
  { name: 'sites', zIndex: 300 },
  { name: 'roads', zIndex: 320 },
  { name: 'structures', zIndex: 330 },
  { name: 'utilities', zIndex: 340 },
  { name: 'districts', zIndex: 350 },
  { name: 'points', zIndex: 420 },
  { name: 'site-points', zIndex: 430 },
  { name: 'labels', zIndex: 460 },
  { name: 'highlight', zIndex: 480 },
];
