/**
 * Renders one dataset layer. Features are split by geometry so polygons, lines and points each go
 * to their own drawing pane (polygons under roads, points on top). Styles follow the zoom.
 */
import L from 'leaflet';
import { useEffect, useMemo, useRef, useState } from 'react';
import { GeoJSON, useMapEvents } from 'react-leaflet';
import type { Feature, Geometry } from 'geojson';
import { featureStyle, PANE_FOR_LAYER } from '../../config/layerStyles';
import type { CityFeature, LoadedLayer } from '../../types';

type Kind = 'polygon' | 'line' | 'point';

const kindOf = (g: Geometry): Kind =>
  g.type === 'Point' || g.type === 'MultiPoint' ? 'point' : g.type === 'LineString' || g.type === 'MultiLineString' ? 'line' : 'polygon';

const FACILITY_LAYERS = new Set(['sites']);

function paneFor(layerId: string, kind: Kind): string {
  const pane = PANE_FOR_LAYER[layerId] ?? 'sites';
  if (kind === 'point') return FACILITY_LAYERS.has(pane) || pane === 'structures' ? 'site-points' : 'points';
  if (kind === 'polygon') return ['base', 'landuse', 'water', 'districts', 'sites'].includes(pane) ? pane : 'sites';
  return ['roads', 'structures', 'utilities', 'water'].includes(pane) ? pane : 'structures';
}

interface Props {
  layer: LoadedLayer;
  hiddenTypes: Set<string>;
  onSelect: (featureId: string) => void;
  interactive?: boolean;
}

export function GeoJsonLayer({ layer, hiddenTypes, onSelect, interactive = true }: Props) {
  const [zoom, setZoom] = useState<number | null>(null);
  const map = useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  const z = zoom ?? map.getZoom();
  const minZoom = layer.meta.minZoom ?? 0;

  const buckets = useMemo(() => {
    const out: Record<Kind, CityFeature[]> = { polygon: [], line: [], point: [] };
    for (const f of layer.data.features) {
      if (hiddenTypes.has(f.properties.feature_type)) continue;
      out[kindOf(f.geometry)].push(f);
    }
    return out;
  }, [layer, hiddenTypes]);

  if (z < minZoom) return null;
  const filterKey = [...hiddenTypes].filter((t) => layer.meta.featureTypes.includes(t)).join(',');
  return (
    <>
      {(['polygon', 'line', 'point'] as Kind[]).map((kind) =>
        buckets[kind].length ? (
          <Bucket
            key={`${layer.meta.id}-${kind}-${filterKey}`}
            features={buckets[kind]}
            pane={paneFor(layer.meta.id, kind)}
            zoom={z}
            onSelect={onSelect}
            interactive={interactive && !(layer.meta.id === 'land-use' || layer.meta.id === 'city-boundary')}
          />
        ) : null,
      )}
    </>
  );
}

function Bucket({ features, pane, zoom, onSelect, interactive }: { features: CityFeature[]; pane: string; zoom: number; onSelect: (id: string) => void; interactive: boolean }) {
  const ref = useRef<L.GeoJSON | null>(null);
  const data = useMemo(() => ({ type: 'FeatureCollection' as const, features }), [features]);
  const style = (f?: Feature) => {
    const p = (f?.properties ?? {}) as Record<string, unknown>;
    return { ...featureStyle(String(p.feature_type), p, zoom), pane };
  };

  useEffect(() => {
    ref.current?.setStyle((f) => style(f) as L.PathOptions);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zoom]);

  return (
    <GeoJSON
      ref={ref}
      data={data}
      pane={pane}
      interactive={interactive}
      style={(f) => style(f) as L.PathOptions}
      pointToLayer={(f, latlng) => L.circleMarker(latlng, { ...(style(f) as L.CircleMarkerOptions), pane, interactive })}
      onEachFeature={(f, l) => {
        if (!interactive) return;
        const p = f.properties as { id: string; name: string };
        l.bindTooltip(p.name, { sticky: true, className: 'feature-tooltip', direction: 'top', offset: [0, -6] });
        l.on('click', (e) => {
          L.DomEvent.stopPropagation(e);
          onSelect(p.id);
        });
      }}
    />
  );
}
