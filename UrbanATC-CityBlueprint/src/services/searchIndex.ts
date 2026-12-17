/** Text search over feature names and IDs, with category filters. */
import type { IndexedFeature, LoadedLayer } from '../types';

export interface SearchCategory {
  id: string;
  label: string;
  featureTypes: string[] | null; // null = all
}

export const SEARCH_CATEGORIES: SearchCategory[] = [
  { id: 'all', label: 'All features', featureTypes: null },
  { id: 'roads', label: 'Roads', featureTypes: ['road_segment'] },
  { id: 'districts', label: 'Districts', featureTypes: ['district'] },
  { id: 'schools', label: 'Schools', featureTypes: ['school'] },
  { id: 'colleges', label: 'Colleges', featureTypes: ['college'] },
  { id: 'universities', label: 'Universities', featureTypes: ['university'] },
  { id: 'hospitals', label: 'Hospitals and clinics', featureTypes: ['hospital', 'clinic', 'primary_health_centre'] },
  { id: 'hotels', label: 'Hotels and restaurants', featureTypes: ['hotel', 'restaurant'] },
  { id: 'water', label: 'Water pipelines', featureTypes: ['water_pipeline'] },
  { id: 'water-fac', label: 'Water facilities', featureTypes: ['water_treatment_plant', 'raw_water_intake', 'water_storage_tank', 'water_pumping_station', 'water_valve', 'water_distribution_point'] },
  { id: 'electricity', label: 'Electricity facilities', featureTypes: ['power_supply_facility', 'substation', 'transformer', 'electricity_distribution_point'] },
  { id: 'power-lines', label: 'Power lines', featureTypes: ['power_line'] },
  { id: 'waste', label: 'Waste facilities', featureTypes: ['waste_transfer_station', 'waste_processing_facility', 'recycling_centre', 'landfill', 'community_collection_point'] },
  { id: 'public', label: 'Public places', featureTypes: ['park', 'government_office', 'police_station', 'fire_station', 'public_building'] },
  { id: 'transport', label: 'Transport', featureTypes: ['railway_line', 'railway_station', 'bus_station', 'bus_stop'] },
  { id: 'traffic', label: 'Traffic infrastructure', featureTypes: ['traffic_signal', 'roundabout', 'bridge', 'flyover', 'underpass', 'road_construction', 'traffic_monitoring_point', 'parking_area'] },
];

export interface SearchResult {
  /** Feature to select. */
  id: string;
  title: string;
  subtitle: string;
  featureType: string;
  /** For roads: every segment of the road. */
  memberIds?: string[];
}

interface Entry {
  id: string;
  name: string;
  haystack: string;
  featureType: string;
  layerId: string;
  roadId?: string;
  district?: string;
}

export class SearchIndex {
  private readonly entries: Entry[] = [];
  private readonly roads = new Map<string, string[]>();

  constructor(layers: LoadedLayer[], districtNames: Map<string, string>) {
    for (const l of layers) {
      for (const f of l.data.features) {
        const p = f.properties;
        const e: Entry = {
          id: p.id, name: p.name, featureType: p.feature_type, layerId: l.meta.id,
          haystack: `${p.name} ${p.id}`.toLowerCase(), district: districtNames.get(p.district_id),
        };
        if (p.feature_type === 'road_segment') {
          e.roadId = String(p.road_id);
          this.roads.set(e.roadId, [...(this.roads.get(e.roadId) ?? []), p.id]);
        }
        this.entries.push(e);
      }
    }
  }

  search(query: string, categoryId: string, limit = 60): SearchResult[] {
    const q = query.trim().toLowerCase();
    const cat = SEARCH_CATEGORIES.find((c) => c.id === categoryId);
    const types = cat?.featureTypes ? new Set(cat.featureTypes) : null;
    if (!q && !types) return [];
    const terms = q.split(/\s+/).filter(Boolean);
    const scored: { e: Entry; score: number }[] = [];
    for (const e of this.entries) {
      if (types && !types.has(e.featureType)) continue;
      if (!terms.every((t) => e.haystack.includes(t))) continue;
      const name = e.name.toLowerCase();
      const score = !q ? 1 : e.id.toLowerCase() === q ? 0 : name.startsWith(q) ? 1 : name.includes(q) ? 2 : 3;
      scored.push({ e, score });
    }
    scored.sort((a, b) => a.score - b.score || a.e.name.localeCompare(b.e.name));
    const out: SearchResult[] = [];
    const seenRoads = new Set<string>();
    for (const { e } of scored) {
      if (e.roadId && !(q && e.id.toLowerCase() === q)) {
        // One result per named road, covering all of its segments.
        if (seenRoads.has(e.roadId)) continue;
        seenRoads.add(e.roadId);
        const members = this.roads.get(e.roadId)!;
        out.push({ id: members[0], title: e.name, subtitle: `Road · ${members.length} segment${members.length > 1 ? 's' : ''}`, featureType: e.featureType, memberIds: members });
      } else {
        out.push({ id: e.id, title: e.name, subtitle: `${e.featureType.replace(/_/g, ' ')} · ${e.id}${e.district ? ` · ${e.district}` : ''}`, featureType: e.featureType });
      }
      if (out.length >= limit) break;
    }
    return out;
  }
}

export function buildFeatureIndex(layers: LoadedLayer[]): Map<string, IndexedFeature> {
  const map = new Map<string, IndexedFeature>();
  for (const l of layers) for (const f of l.data.features) map.set(f.properties.id, { feature: f, layerId: l.meta.id });
  return map;
}
