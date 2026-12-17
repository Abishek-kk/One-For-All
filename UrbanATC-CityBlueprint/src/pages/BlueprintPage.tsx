/** The application: top navigation, layer panel, map, legend and details panel. */
import { useCallback, useMemo, useState } from 'react';
import { CityMap } from '../components/map/CityMap';
import { ExportMenu } from '../components/controls/ExportMenu';
import { SearchBox } from '../components/controls/SearchBox';
import { TopNav } from '../components/layout/TopNav';
import { DetailsPanel } from '../components/panels/DetailsPanel';
import { ImportDialog } from '../components/panels/ImportDialog';
import { LayerPanel } from '../components/panels/LayerPanel';
import { LegendPanel } from '../components/panels/LegendPanel';
import { ValidationPanel } from '../components/panels/ValidationPanel';
import { useCityData, type CityData } from '../hooks/useCityData';
import { useImportedLayers } from '../hooks/useImportedLayers';
import { useLayerVisibility } from '../hooks/useLayerVisibility';
import { dataSource } from '../services/dataSource';
import { downloadCompleteDataset, downloadLayer, downloadMetadataFile } from '../services/exportService';
import { checkImport, type ImportCheck } from '../services/importService';
import { buildFeatureIndex, SearchIndex, type SearchResult } from '../services/searchIndex';
import type { ValidationReport } from '../core/validation';
import type { LoadedLayer, Selection } from '../types';
import { downloadText } from '../utils/download';
import { leafletBounds } from '../utils/geometry';

export function BlueprintPage() {
  const { state, report } = useCityData();
  if (state.status === 'loading') {
    return (
      <div className="flex h-full items-center justify-center text-slate-600">
        Loading city layers… {state.total ? `${state.progress} / ${state.total}` : ''}
      </div>
    );
  }
  if (state.status === 'error') {
    return (
      <div className="flex h-full items-center justify-center p-8">
        <div className="max-w-lg rounded bg-red-50 p-4 text-red-900">
          <strong>The city dataset could not be loaded.</strong>
          <p className="mt-2 text-sm">{state.error}</p>
          <p className="mt-2 text-sm">Generate it with <code>npm run generate</code>, then reload.</p>
        </div>
      </div>
    );
  }
  return <Blueprint data={state.data} report={report} />;
}

function Blueprint({ data, report }: { data: CityData; report: ValidationReport | null }) {
  const vis = useLayerVisibility();
  const imports = useImportedLayers();
  const [selection, setSelection] = useState<Selection | null>(null);
  const [view, setView] = useState<{ bounds: [[number, number], [number, number]] | null; request: number }>({ bounds: null, request: 0 });
  const [showValidation, setShowValidation] = useState(false);
  const [importCheck, setImportCheck] = useState<ImportCheck | null>(null);
  const [storeError, setStoreError] = useState<string | null>(null);

  const allLayers: LoadedLayer[] = useMemo(() => [...data.layers, ...imports.layers], [data.layers, imports.layers]);
  const index = useMemo(() => buildFeatureIndex(allLayers), [allLayers]);
  const districts = useMemo(() => data.layers.find((l) => l.meta.id === 'districts')?.data.features ?? [], [data.layers]);
  const districtNames = useMemo(() => new Map(districts.map((d) => [d.properties.id, String(d.properties.name)])), [districts]);
  const search = useMemo(() => new SearchIndex(allLayers, districtNames), [allLayers, districtNames]);
  const visibleLayers = allLayers.filter((l) => vis.isLayerVisible(l.meta.id, l.meta.group));

  const zoomTo = useCallback((ids: string[]) => {
    const feats = ids.map((id) => index.get(id)?.feature).filter((f) => !!f);
    if (feats.length) setView((v) => ({ bounds: leafletBounds(feats), request: v.request + 1 }));
  }, [index]);

  const ensureVisible = useCallback((featureId: string) => {
    const hit = index.get(featureId);
    if (!hit) return;
    const layer = allLayers.find((l) => l.meta.id === hit.layerId);
    if (!layer) return;
    vis.setGroup(layer.meta.group, true);
    if (vis.hiddenLayers.has(layer.meta.id)) vis.toggleLayer(layer.meta.id);
    if (vis.hiddenTypes.has(hit.feature.properties.feature_type)) vis.toggleType(hit.feature.properties.feature_type);
  }, [index, allLayers, vis]);

  const select = useCallback((featureId: string, opts: { zoom?: boolean; members?: string[] } = {}) => {
    if (!index.has(featureId)) return;
    setSelection({ featureId, highlightIds: opts.members });
    if (opts.zoom) {
      ensureVisible(featureId);
      zoomTo(opts.members ?? [featureId]);
    }
  }, [index, ensureVisible, zoomTo]);

  const onPick = (r: SearchResult) => select(r.id, { zoom: true, members: r.memberIds });
  const selected = selection ? index.get(selection.featureId) ?? null : null;
  const highlighted = (selection?.highlightIds ?? (selection ? [selection.featureId] : []))
    .map((id) => index.get(id)?.feature)
    .filter((f) => !!f);

  const fitCity = () => {
    const [w, s, e, n] = data.city.bbox;
    setView((v) => ({ bounds: [[s, w], [n, e]], request: v.request + 1 }));
  };

  const onImportFile = async (file: File) => {
    setStoreError(null);
    setImportCheck(checkImport(file.name, await file.text(), allLayers, data.dictionary));
  };

  const layerTitle = (id: string) => allLayers.find((l) => l.meta.id === id)?.meta.title ?? id;
  const version = data.city.dataset_version;

  return (
    <div className="flex h-full flex-col">
      <TopNav
        cityName={`${data.city.city_name} (${data.city.extent_m.area_km2} km²)`}
        search={<SearchBox index={search} onPick={onPick} />}
        exportMenu={
          <ExportMenu
            actions={[
              { label: 'Complete city dataset (.zip)', run: () => downloadCompleteDataset(dataSource, data.layerFile.layers, report, version) },
              { label: 'City metadata (city-metadata.json)', run: () => downloadMetadataFile(dataSource, 'metadata/city-metadata.json') },
              { label: 'Layer metadata (layer-metadata.json)', run: () => downloadMetadataFile(dataSource, 'metadata/layer-metadata.json') },
              { label: 'Data dictionary (data-dictionary.json)', run: () => downloadMetadataFile(dataSource, 'metadata/data-dictionary.json') },
              { label: 'Validation report (.json)', run: () => {
                if (report) downloadText(JSON.stringify(report, null, 2), 'validation-report.json');
              } },
            ]}
          />
        }
        report={report}
        onFitCity={fitCity}
        onOpenValidation={() => setShowValidation(true)}
        onImportFile={onImportFile}
      />
      <div className="flex min-h-0 flex-1">
        <LayerPanel
          layers={data.layers}
          imported={imports.layers}
          vis={vis}
          onDownload={(l) => (l.imported ? downloadText(JSON.stringify(l.data), l.meta.file) : downloadLayer(dataSource, l.meta))}
          onRemoveImport={imports.remove}
        />
        <main className="relative min-w-0 flex-1">
          <CityMap
            city={data.city}
            layers={allLayers}
            isVisible={(l) => vis.isLayerVisible(l.meta.id, l.meta.group)}
            hiddenTypes={vis.hiddenTypes}
            districts={districts}
            showDistrictLabels={vis.groups.has('districts')}
            highlighted={highlighted}
            onSelect={(id) => select(id)}
            onClearSelection={() => setSelection(null)}
            view={view}
          />
          <LegendPanel layers={visibleLayers} />
        </main>
        <DetailsPanel
          selected={selected}
          index={index}
          dictionary={data.dictionary}
          layerTitle={layerTitle}
          onSelect={(id) => select(id, { zoom: true })}
          onZoom={() => selection && zoomTo(selection.highlightIds ?? [selection.featureId])}
          onClose={() => setSelection(null)}
        />
      </div>
      {showValidation && <ValidationPanel report={report} onClose={() => setShowValidation(false)} onSelect={(id) => { setShowValidation(false); select(id, { zoom: true }); }} />}
      {importCheck && (
        <ImportDialog
          check={importCheck}
          storeError={storeError}
          onClose={() => setImportCheck(null)}
          onAdd={() => {
            const err = imports.add(importCheck.layerId, importCheck.fileName, importCheck.data!);
            if (err) setStoreError(err);
            else setImportCheck(null);
          }}
        />
      )}
    </div>
  );
}
