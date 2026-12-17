/** The main 2D map: every visible layer, labels, selection, scale, coordinates and attribution. */
import { AttributionControl, MapContainer, Pane, ScaleControl, useMapEvents } from 'react-leaflet';
import { PANES } from '../../config/layerStyles';
import type { CityMetadata } from '../../core/types';
import type { CityFeature, LoadedLayer } from '../../types';
import { CoordinateDisplay } from '../controls/CoordinateDisplay';
import { GeoJsonLayer } from '../layers/GeoJsonLayer';
import { DistrictLabels } from './DistrictLabels';
import { MapController } from './MapController';
import { SelectionHighlight } from './SelectionHighlight';

interface Props {
  city: CityMetadata;
  layers: LoadedLayer[];
  isVisible: (layer: LoadedLayer) => boolean;
  hiddenTypes: Set<string>;
  districts: CityFeature[];
  showDistrictLabels: boolean;
  highlighted: CityFeature[];
  onSelect: (featureId: string) => void;
  onClearSelection: () => void;
  view: { bounds: [[number, number], [number, number]] | null; request: number };
}

export function CityMap({ city, layers, isVisible, hiddenTypes, districts, showDistrictLabels, highlighted, onSelect, onClearSelection, view }: Props) {
  const [w, s, e, n] = city.bbox;
  const pad = 0.03;
  return (
    <MapContainer
      bounds={[[s, w], [n, e]]}
      maxBounds={[[s - pad, w - pad], [n + pad, e + pad]]}
      minZoom={11}
      maxZoom={20}
      zoomSnap={0.25}
      zoomDelta={0.5}
      attributionControl={false}
      className="h-full w-full"
      data-testid="city-map"
    >
      {PANES.map((p) => (
        <Pane key={p.name} name={p.name} style={{ zIndex: p.zIndex }} />
      ))}
      {layers.filter(isVisible).map((l) => (
        <GeoJsonLayer key={l.meta.id} layer={l} hiddenTypes={hiddenTypes} onSelect={onSelect} />
      ))}
      {showDistrictLabels && <DistrictLabels districts={districts} />}
      <SelectionHighlight features={highlighted} />
      <MapController bounds={view.bounds} request={view.request} />
      <ScaleControl position="bottomleft" imperial={false} />
      <AttributionControl position="bottomright" prefix='<a href="https://leafletjs.com">Leaflet</a>' />
      <SimulatedAttribution name={city.city_name} />
      <CoordinateDisplay />
      <ClickAway onClick={onClearSelection} />
    </MapContainer>
  );
}

/** A click on empty map clears the selection. */
function ClickAway({ onClick }: { onClick: () => void }) {
  useMapEvents({ click: onClick });
  return null;
}

/** The attribution names the dataset and states that it is simulated. */
function SimulatedAttribution({ name }: { name: string }) {
  return (
    <div className="pointer-events-none absolute right-2 bottom-6 z-[1000] rounded bg-white/90 px-2 py-0.5 text-[11px] text-slate-600 shadow">
      Simulated city data — {name}, Urban ATC City Blueprint. Not real infrastructure. No base map is used.
    </div>
  );
}
