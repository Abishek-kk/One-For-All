import { useQueries, useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';

import { cityBlueprintSource, fetchCityBlueprint, fetchCityLayer } from '@/services/cityBlueprint';
import type { CityFeature } from '@/types/cityBlueprint';
import type { Department } from '@/types/department';

/** Drawn first and needed before a location can be picked. */
export const BASE_LAYERS = ['city-boundary', 'districts', 'water-bodies', 'road-segments'] as const;
/** Schools, colleges, hospitals, hotels, parks and other places (search and context). */
export const PLACE_LAYERS = [
  'healthcare-facilities',
  'educational-institutions',
  'public-facilities',
  'commercial-facilities',
] as const;
/** Each department's own network, shown while it is reporting. */
export const DEPARTMENT_LAYERS: Record<Department, string[]> = {
  'Water Management': ['water-pipelines', 'water-facilities'],
  'Roads & Traffic': ['traffic-infrastructure'],
  Electricity: ['power-lines', 'electricity-facilities'],
  'Waste Management': ['waste-collection-points', 'waste-facilities', 'waste-routes'],
};

const HOUR = 60 * 60 * 1000;

export type CityMapStatus = 'unavailable' | 'loading' | 'error' | 'ready';

/** The City Blueprint metadata and the layers needed for a department's report. Each layer
 * is fetched once per dataset version and kept for the session. */
export function useCityBlueprint(department: Department | null) {
  const info = useQuery({
    queryKey: ['city-blueprint', 'info'],
    queryFn: fetchCityBlueprint,
    enabled: cityBlueprintSource !== null,
    staleTime: HOUR,
    gcTime: 12 * HOUR,
    retry: 1,
  });

  const departmentLayers = department ? DEPARTMENT_LAYERS[department] : [];
  const layerIds = [...BASE_LAYERS, ...PLACE_LAYERS, ...departmentLayers];
  const results = useQueries({
    queries: layerIds.map((id) => ({
      queryKey: ['city-blueprint', info.data?.datasetVersion, 'layer', id],
      queryFn: () => fetchCityLayer(info.data!, id),
      enabled: info.data !== undefined,
      staleTime: HOUR,
      gcTime: 12 * HOUR,
      retry: 1,
    })),
  });

  const dataKey = results.map((r) => r.dataUpdatedAt).join(',');
  const layerKey = layerIds.join(',');
  const layers = useMemo(() => {
    const out: Record<string, CityFeature[]> = {};
    layerIds.forEach((id, i) => {
      const data = results[i]?.data;
      if (data) out[id] = data.features;
    });
    return out;
    // `dataKey` changes exactly when a layer's data does.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataKey, layerKey]);

  const baseResults = results.slice(0, BASE_LAYERS.length);
  const failed = info.error ?? baseResults.find((r) => r.error)?.error ?? null;
  const status: CityMapStatus =
    cityBlueprintSource === null
      ? 'unavailable'
      : failed
        ? 'error'
        : info.data && baseResults.every((r) => r.data)
          ? 'ready'
          : 'loading';

  const retry = () => {
    void info.refetch();
    results.forEach((r) => r.error && void r.refetch());
  };

  return {
    status,
    error: failed instanceof Error ? failed : null,
    info: info.data ?? null,
    layers,
    departmentLayers,
    retry,
  };
}
