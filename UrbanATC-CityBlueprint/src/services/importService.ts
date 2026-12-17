/**
 * Import of user GeoJSON files. A file is validated against the loaded dataset (IDs must be new,
 * references must resolve, features must lie inside the city) before it can be added. Accepted
 * imports are kept in this browser's localStorage only; the dataset files are never changed.
 */
import { validateDataset, type DatasetLayerInput, type ValidationReport } from '../core/validation';
import type { DataDictionary, LayerMetadata } from '../core/types';
import type { CityFeatureCollection, LoadedLayer } from '../types';

const STORAGE_KEY = 'urbanatc-blueprint:imported-layers';

export interface StoredImport {
  id: string; // imported:<n>
  title: string;
  fileName: string;
  importedAt: string;
  data: CityFeatureCollection;
}

export interface ImportCheck {
  fileName: string;
  layerId: string;
  parseError?: string;
  data?: CityFeatureCollection;
  report?: ValidationReport;
}

export function parseGeoJson(text: string): CityFeatureCollection {
  const raw = JSON.parse(text) as { type?: string; features?: unknown[] };
  if (raw.type === 'Feature') return { type: 'FeatureCollection', features: [raw] } as unknown as CityFeatureCollection;
  return raw as CityFeatureCollection;
}

export function checkImport(
  fileName: string,
  text: string,
  existing: LoadedLayer[],
  dictionary: DataDictionary,
): ImportCheck {
  const layerId = `imported:${Date.now()}`;
  let data: CityFeatureCollection;
  try {
    data = parseGeoJson(text);
  } catch (e) {
    return { fileName, layerId, parseError: `Not valid JSON: ${(e as Error).message}` };
  }
  const layers: DatasetLayerInput[] = [
    ...existing.map((l) => ({ id: l.meta.id, file: l.meta.file, data: l.data })),
    { id: layerId, file: fileName, data },
  ];
  const report = validateDataset(layers, {
    dictionary,
    onlyLayers: [layerId],
    allowUnknownFeatureTypes: true,
    requireSimulated: false,
  });
  return { fileName, layerId, data, report };
}

export function loadStoredImports(): StoredImport[] {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]') as StoredImport[];
  } catch {
    return [];
  }
}

export function saveStoredImports(list: StoredImport[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
}

/** Present a stored import as a map layer. */
export function importToLayer(s: StoredImport): LoadedLayer {
  const types = [...new Set(s.data.features.map((f) => String(f.properties?.feature_type ?? 'imported')))];
  const meta: LayerMetadata = {
    id: s.id, title: s.title, group: 'master', department: 'city', file: s.fileName,
    description: `Imported from ${s.fileName} on ${s.importedAt}. Stored in this browser only.`,
    geometryTypes: [...new Set(s.data.features.map((f) => f.geometry.type))] as LayerMetadata['geometryTypes'],
    featureTypes: types, crs: 'EPSG:4326', data_source: 'imported', feature_count: s.data.features.length,
    feature_type_counts: {}, bbox: [0, 0, 0, 0],
  };
  return { meta, data: s.data, imported: true };
}
