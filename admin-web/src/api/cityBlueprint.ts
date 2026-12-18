/**
 * The City Blueprint: the simulated city map (Navapura) shared with the field workers' app.
 * The dataset lives only in the UrbanATC-CityBlueprint project; signed in, the console reads it
 * through the Urban ATC server (/api/v1/blueprint). The demo preview may read it from the
 * blueprint project's own server (VITE_CITY_BLUEPRINT_URL). It is never copied into this app.
 */
import { ApiError } from './apiError';
import { apiRequest } from './client';

export type Position = [number, number]; // [longitude, latitude], EPSG:4326

export interface CityFeature {
  type: 'Feature';
  id?: string;
  geometry: GeoJSON.Geometry;
  properties: { id: string; feature_type: string; name?: string; district_id?: string; [key: string]: unknown };
}

export interface CityFeatureCollection {
  type: 'FeatureCollection';
  features: CityFeature[];
}

export interface CityLayer {
  id: string;
  title: string;
  group: string;
  department: string;
  description: string;
  feature_count: number;
  min_zoom: number | null;
  /** Static source only: the file inside the blueprint's data/ folder. */
  file?: string;
}

export interface CityBlueprint {
  source: 'server' | 'static';
  dataset_id: string;
  dataset_version: string;
  city_name: string;
  bbox: [number, number, number, number];
  center: Position;
  disclaimer: string | null;
  districts: { id: string; name: string; district_type?: string }[];
  layers: CityLayer[];
}

export interface CityFeatureRef {
  feature_id: string;
  layer_id: string;
  feature_type: string;
  name: string;
  district_id: string | null;
  /** nearest / within_radius (proximity), linked_by_id (stored in the dataset), selected_by_reporter */
  relation: string;
  distance_m: number | null;
  via: string | null;
}

export interface CityLocation {
  longitude: number;
  latitude: number;
  inside_city: boolean;
  district_id: string | null;
  district_name: string | null;
  nearest_road: CityFeatureRef | null;
  nearest_junction: CityFeatureRef | null;
  description: string;
}

export interface CityContext {
  dataset_id: string;
  dataset_version: string;
  location: CityLocation;
  radius_m: number;
  place_radius_m: number;
  infrastructure: Record<'roads' | 'traffic' | 'water' | 'electricity' | 'waste', CityFeatureRef[]>;
  linked_features: CityFeatureRef[];
  places: CityFeatureRef[];
  place_counts: Record<string, number>;
  note: string;
}

export interface CityReference {
  dataset_id: string;
  dataset_version: string;
  district_id: string | null;
  district_name: string | null;
  location_description: string;
  features: CityFeatureRef[];
  note: string;
}

export interface IncidentCityContext {
  incident_id: string;
  incident_number: string;
  department: string | null;
  incident_type: string;
  location_source: string | null;
  city_district_id: string | null;
  city_feature_ids: string[];
  stored_reference: CityReference | null;
  context: CityContext;
}

const staticUrl = (import.meta.env.VITE_CITY_BLUEPRINT_URL as string | undefined)?.trim().replace(/\/+$/, '') || null;

async function fetchStatic<T>(path: string): Promise<T> {
  if (!staticUrl) {
    throw new ApiError('not_configured', 'The demo preview has no City Blueprint source. Set VITE_CITY_BLUEPRINT_URL, or sign in to the Urban ATC server.');
  }
  let response: Response;
  try {
    response = await fetch(`${staticUrl}/data/${path}`);
  } catch {
    throw new ApiError('network', 'Could not reach the City Blueprint map server.');
  }
  if (!response.ok) throw new ApiError('server', `The City Blueprint map server answered ${response.status}.`);
  return (await response.json()) as T;
}

/** live: the Urban ATC server; demo: the blueprint project's own server, if configured. */
export function cityBlueprintApi(mode: 'live' | 'demo') {
  if (mode === 'live') {
    return {
      available: true,
      city: async (): Promise<CityBlueprint> => ({ ...(await apiRequest<Omit<CityBlueprint, 'source'>>('/blueprint')), source: 'server' }),
      layer: (_city: CityBlueprint, id: string) =>
        apiRequest<CityFeatureCollection>(`/blueprint/layers/${encodeURIComponent(id)}`, { timeoutMs: 60_000 }),
      feature: (id: string) =>
        apiRequest<{ feature: CityFeature & { layer_id: string }; linked_features: CityFeatureRef[] }>(`/blueprint/features/${encodeURIComponent(id)}`),
      context: (latitude: number, longitude: number, department?: string) =>
        apiRequest<CityContext>('/blueprint/context', { query: { latitude, longitude, department } }),
      incidentContext: (incidentId: string) => apiRequest<IncidentCityContext>(`/blueprint/incidents/${incidentId}/context`),
    };
  }
  return {
    available: staticUrl !== null,
    city: async (): Promise<CityBlueprint> => {
      const [city, catalogue] = await Promise.all([
        fetchStatic<Omit<CityBlueprint, 'source' | 'layers'>>('metadata/city-metadata.json'),
        fetchStatic<{ layers: (CityLayer & { minZoom?: number })[] }>('metadata/layer-metadata.json'),
      ]);
      return { ...city, source: 'static', layers: catalogue.layers.map((l) => ({ ...l, min_zoom: l.minZoom ?? null })) };
    },
    layer: (city: CityBlueprint, id: string) => {
      const layer = city.layers.find((l) => l.id === id);
      if (!layer?.file) throw new ApiError('not_found', `No City Blueprint layer ${id}.`);
      return fetchStatic<CityFeatureCollection>(layer.file);
    },
    feature: null,
    context: null,
    incidentContext: null,
  };
}
