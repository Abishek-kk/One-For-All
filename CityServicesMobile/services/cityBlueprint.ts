/**
 * Where the City Blueprint map data comes from. The dataset lives in one place, the
 * UrbanATC-CityBlueprint project; this app never bundles a copy.
 *
 * - Connected to the Urban ATC server: GET /api/v1/blueprint/* (signed in). The server also
 *   checks the selected point against the city boundary.
 * - Demo mode: the blueprint project's own server, if EXPO_PUBLIC_CITY_BLUEPRINT_URL is set
 *   (e.g. http://192.168.1.20:5180 while `npm run dev` runs in UrbanATC-CityBlueprint).
 * - Neither: the map is unavailable and the report cannot be located (nothing is invented).
 */
import { ApiError } from '@/services/apiError';
import { serverRequest } from '@/services/server/client';
import { isServerConfigured } from '@/services/server/config';
import type {
  CityBlueprintInfo,
  CityFeatureCollection,
  NearbyFeature,
  Position,
} from '@/types/cityBlueprint';

const staticUrl = process.env.EXPO_PUBLIC_CITY_BLUEPRINT_URL?.trim().replace(/\/+$/, '') || null;

export const cityBlueprintSource: 'server' | 'static' | null = isServerConfigured
  ? 'server'
  : staticUrl
    ? 'static'
    : null;

interface ServerSummary {
  dataset_id: string;
  dataset_version: string;
  city_name: string;
  bbox: [number, number, number, number];
  center: Position;
  disclaimer: string | null;
  districts: { id: string; name: string }[];
  layers: { id: string; title: string; group: string; feature_count: number }[];
}

async function fetchStatic<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${staticUrl}/data/${path}`, {
      headers: { Accept: 'application/json' },
    });
  } catch {
    throw new ApiError('network', 'Could not reach the City Blueprint map server.');
  }
  if (!response.ok) {
    throw new ApiError('server', `The City Blueprint map server answered ${response.status}.`);
  }
  return (await response.json()) as T;
}

function unavailable(): never {
  throw new ApiError(
    'not_configured',
    'The city map is not available in this build. Connect the app to the Urban ATC server.',
  );
}

export async function fetchCityBlueprint(): Promise<CityBlueprintInfo> {
  if (cityBlueprintSource === 'server') {
    const s = await serverRequest<ServerSummary>('/blueprint');
    return {
      source: 'server',
      datasetId: s.dataset_id,
      datasetVersion: s.dataset_version,
      cityName: s.city_name,
      bbox: s.bbox,
      center: s.center,
      disclaimer: s.disclaimer,
      districts: s.districts,
      layers: s.layers.map((l) => ({
        id: l.id,
        title: l.title,
        group: l.group,
        featureCount: l.feature_count,
      })),
    };
  }
  if (cityBlueprintSource === 'static') {
    const [city, catalogue] = await Promise.all([
      fetchStatic<Omit<ServerSummary, 'layers'>>('metadata/city-metadata.json'),
      fetchStatic<{
        layers: { id: string; title: string; group: string; file: string; feature_count: number }[];
      }>('metadata/layer-metadata.json'),
    ]);
    return {
      source: 'static',
      datasetId: city.dataset_id,
      datasetVersion: city.dataset_version,
      cityName: city.city_name,
      bbox: city.bbox,
      center: city.center,
      disclaimer: city.disclaimer,
      districts: city.districts.map((d) => ({ id: d.id, name: d.name })),
      layers: catalogue.layers.map((l) => ({
        id: l.id,
        title: l.title,
        group: l.group,
        file: l.file,
        featureCount: l.feature_count,
      })),
    };
  }
  return unavailable();
}

export async function fetchCityLayer(
  info: CityBlueprintInfo,
  layerId: string,
): Promise<CityFeatureCollection> {
  if (info.source === 'server') {
    return serverRequest<CityFeatureCollection>(
      `/blueprint/layers/${encodeURIComponent(layerId)}`,
      {
        query: { compact: true },
        timeoutMs: 45_000,
      },
    );
  }
  const layer = info.layers.find((l) => l.id === layerId);
  if (!layer?.file) throw new ApiError('not_found', `The city map has no layer ${layerId}.`);
  return fetchStatic<CityFeatureCollection>(layer.file);
}

export interface ServerLocation {
  insideCity: boolean;
  districtId: string | null;
  districtName: string | null;
  nearestRoad: NearbyFeature | null;
  description: string;
}

/** The server's check of a point (connected builds only). */
export async function locateOnServer(latitude: number, longitude: number): Promise<ServerLocation> {
  const r = await serverRequest<{
    inside_city: boolean;
    district_id: string | null;
    district_name: string | null;
    description: string;
    nearest_road: {
      feature_id: string;
      name: string;
      feature_type: string;
      layer_id: string;
      distance_m: number;
    } | null;
  }>('/blueprint/locate', { query: { latitude, longitude } });
  return {
    insideCity: r.inside_city,
    districtId: r.district_id,
    districtName: r.district_name,
    description: r.description,
    nearestRoad: r.nearest_road
      ? {
          id: r.nearest_road.feature_id,
          name: r.nearest_road.name,
          featureType: r.nearest_road.feature_type,
          layerId: r.nearest_road.layer_id,
          distanceM: r.nearest_road.distance_m,
        }
      : null,
  };
}
