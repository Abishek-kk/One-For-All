/** City Blueprint data for the maps: the city, its layers (each fetched once per dataset
 * version) and the infrastructure context of a point or an incident. */
import { useQueries, useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';

import { cityBlueprintApi, type CityFeature } from '@/api/cityBlueprint';
import { useSession } from '@/auth/useAuth';

const HOUR = 60 * 60 * 1000;

export function useCityBlueprint() {
  const { user, mode } = useSession();
  const api = cityBlueprintApi(mode);
  const city = useQuery({
    queryKey: ['city-blueprint', mode, user.id, 'city'],
    queryFn: api.city,
    enabled: api.available,
    staleTime: HOUR,
    gcTime: 12 * HOUR,
    retry: 1,
  });
  return { api, city, available: api.available };
}

/** The requested layers, keyed by layer ID. Missing entries are still loading or failed. */
export function useCityLayers(layerIds: string[]) {
  const { mode, user } = useSession();
  const { api, city } = useCityBlueprint();
  const results = useQueries({
    queries: layerIds.map((id) => ({
      queryKey: ['city-blueprint', mode, user.id, city.data?.dataset_version, 'layer', id],
      queryFn: () => api.layer(city.data!, id),
      enabled: city.data !== undefined,
      staleTime: HOUR,
      gcTime: 12 * HOUR,
      retry: 1,
    })),
  });
  const dataKey = results.map((r) => r.dataUpdatedAt).join(',');
  const idKey = layerIds.join(',');
  const layers = useMemo(() => {
    const out: Record<string, CityFeature[]> = {};
    idKey.split(',').forEach((id, i) => {
      const data = results[i]?.data;
      if (id && data) out[id] = data.features;
    });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataKey, idKey]);
  return {
    city,
    layers,
    loading: city.isPending || results.some((r) => r.isPending && r.fetchStatus !== 'idle'),
    error: city.error ?? results.find((r) => r.error)?.error ?? null,
  };
}

export function useIncidentCityContext(incidentId: string, enabled = true) {
  const { mode, user } = useSession();
  const { api } = useCityBlueprint();
  return useQuery({
    queryKey: ['city-blueprint', mode, user.id, 'incident-context', incidentId],
    queryFn: () => api.incidentContext!(incidentId),
    enabled: enabled && api.incidentContext !== null,
    retry: 1,
  });
}

export function usePointCityContext(latitude: number | null, longitude: number | null, department?: string) {
  const { mode, user } = useSession();
  const { api } = useCityBlueprint();
  return useQuery({
    queryKey: ['city-blueprint', mode, user.id, 'context', latitude, longitude, department],
    queryFn: () => api.context!(latitude!, longitude!, department),
    enabled: api.context !== null && latitude !== null && longitude !== null,
    retry: 1,
  });
}

export function useCityFeature(featureId: string | null) {
  const { mode, user } = useSession();
  const { api } = useCityBlueprint();
  return useQuery({
    queryKey: ['city-blueprint', mode, user.id, 'feature', featureId],
    queryFn: () => api.feature!(featureId!),
    enabled: api.feature !== null && featureId !== null,
    retry: 1,
  });
}
