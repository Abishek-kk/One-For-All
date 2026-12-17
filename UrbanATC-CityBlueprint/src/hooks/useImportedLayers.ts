/** Layers the user imported in this browser (kept in localStorage, never written to data/). */
import { useCallback, useMemo, useState } from 'react';
import { importToLayer, loadStoredImports, saveStoredImports, type StoredImport } from '../services/importService';
import type { CityFeatureCollection } from '../types';

export function useImportedLayers() {
  const [stored, setStored] = useState<StoredImport[]>(() => loadStoredImports());

  const persist = (list: StoredImport[]) => {
    saveStoredImports(list);
    setStored(list);
  };

  const add = useCallback((layerId: string, fileName: string, data: CityFeatureCollection): string | null => {
    const entry: StoredImport = { id: layerId, title: fileName.replace(/\.(geo)?json$/i, ''), fileName, importedAt: new Date().toISOString(), data };
    try {
      persist([...loadStoredImports(), entry]);
      return null;
    } catch (e) {
      return `Could not store the import in this browser: ${(e as Error).message}`;
    }
  }, []);

  const remove = useCallback((id: string) => persist(loadStoredImports().filter((s) => s.id !== id)), []);
  const layers = useMemo(() => stored.map(importToLayer), [stored]);
  return { layers, add, remove };
}
