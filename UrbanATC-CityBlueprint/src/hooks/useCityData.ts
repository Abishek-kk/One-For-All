/** Loads the metadata, dictionary and every layer, then validates the loaded dataset. */
import { useEffect, useState } from 'react';
import { validateDataset, type ValidationReport } from '../core/validation';
import type { CityMetadata, DataDictionary, LayerMetadataFile } from '../core/types';
import { dataSource } from '../services/dataSource';
import type { LoadedLayer } from '../types';

export interface CityData {
  city: CityMetadata;
  layerFile: LayerMetadataFile;
  dictionary: DataDictionary;
  layers: LoadedLayer[];
}

export type LoadState =
  | { status: 'loading'; progress: number; total: number }
  | { status: 'error'; error: string }
  | { status: 'ready'; data: CityData };

export function useCityData(): { state: LoadState; report: ValidationReport | null } {
  const [state, setState] = useState<LoadState>({ status: 'loading', progress: 0, total: 0 });
  const [report, setReport] = useState<ValidationReport | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [city, layerFile, dictionary] = await Promise.all([
          dataSource.loadCityMetadata(),
          dataSource.loadLayerMetadata(),
          dataSource.loadDictionary(),
        ]);
        let done = 0;
        if (!cancelled) setState({ status: 'loading', progress: 0, total: layerFile.layers.length });
        const layers = await Promise.all(
          layerFile.layers.map(async (meta) => {
            const data = await dataSource.loadLayer(meta);
            done += 1;
            if (!cancelled) setState({ status: 'loading', progress: done, total: layerFile.layers.length });
            return { meta, data };
          }),
        );
        if (cancelled) return;
        setState({ status: 'ready', data: { city, layerFile, dictionary, layers } });
        // Validate after the first paint so the map appears immediately.
        setTimeout(() => {
          if (cancelled) return;
          setReport(
            validateDataset(
              layers.map((l) => ({ id: l.meta.id, file: l.meta.file, data: l.data })),
              { dictionary, layerMetadata: layerFile },
            ),
          );
        }, 50);
      } catch (e) {
        if (!cancelled) setState({ status: 'error', error: (e as Error).message });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return { state, report };
}
