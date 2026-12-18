import 'leaflet/dist/leaflet.css';

import L from 'leaflet';
import { useEffect, useRef } from 'react';

import type { CityBlueprint, CityFeature } from '@/api/cityBlueprint';
import { CITY_LAYER_COLOR } from '@/components/map/cityStyles';

export interface MapPoint {
  id: string;
  latitude: number;
  longitude: number;
  /** Fill colour. Shape and the legend carry meaning too, not colour alone. */
  color: string;
  shape?: 'circle' | 'ring';
  radius?: number;
  /** Plain text, shown as a tooltip (set as text, never as HTML). */
  label: string[];
  /** Dashed outline: simulated or unverified data. */
  dashed?: boolean;
}


const SEA = '#cfe3f1';
const LAND = '#f4f1ea';
const DISTRICT_FILL: Record<string, string> = {
  'DIST-RES': '#fef3c7',
  'DIST-CBD': '#e0e7ff',
  'DIST-COM': '#fde4cf',
  'DIST-EDU': '#ede9fe',
  'DIST-HLT': '#fce7f3',
  'DIST-IND': '#e5e7eb',
  'DIST-PUB': '#e2e8f0',
};
const LAND_USE_FILL: Record<string, string> = {
  residential_low_density: '#fdf6e3',
  residential_high_density: '#fbe7c6',
  mixed_use: '#fde8d7',
  commercial: '#fdd9c0',
  central_business: '#e0e7ff',
  institutional: '#ede9fe',
  healthcare: '#fce7f3',
  government: '#e0f2fe',
  industrial: '#e5e7eb',
  public_utility: '#e2e8f0',
  transport: '#f1f5f9',
  park_recreation: '#dcfce7',
  riverfront_green: '#d1fae5',
  open_land: '#f8fafc',
};
const ROAD_WIDTH_M: Record<string, number> = {
  national_highway: 32,
  major_arterial: 24,
  secondary: 16,
  residential: 10,
  local_street: 8,
  service: 6,
};
/** Drawn bottom to top. */
const LAYER_ORDER = [
  'city-boundary',
  'districts',
  'land-use',
  'water-bodies',
  'educational-institutions',
  'healthcare-facilities',
  'commercial-facilities',
  'public-facilities',
  'transport-facilities',
  'waste-facilities',
  'road-segments',
  'waste-routes',
  'water-connections',
  'electricity-connections',
  'water-pipelines',
  'power-lines',
  'traffic-infrastructure',
  'junctions',
  'water-network-nodes',
  'electricity-network-nodes',
  'water-facilities',
  'electricity-facilities',
  'waste-collection-points',
];

const metresPerPixel = (zoom: number, lat: number) => (156_543.03 * Math.cos((lat * Math.PI) / 180)) / 2 ** zoom;

function tooltip(lines: string[]): HTMLElement {
  const box = document.createElement('div');
  lines.forEach((line, i) => {
    const el = document.createElement(i === 0 ? 'strong' : 'div');
    el.textContent = line;
    if (i === 0) el.style.display = 'block';
    box.appendChild(el);
  });
  return box;
}

const humanize = (s: string) => s.replace(/_/g, ' ');

function featureStyle(layerId: string, feature: CityFeature, zoom: number, lat: number): L.PathOptions {
  const p = feature.properties;
  const color = CITY_LAYER_COLOR[layerId] ?? '#475569';
  switch (layerId) {
    case 'city-boundary':
      return { color, weight: 2, dashArray: '8 5', fillColor: LAND, fillOpacity: 1 };
    case 'districts':
      return { color, weight: 1.2, dashArray: '4 4', fillColor: DISTRICT_FILL[p.id] ?? '#f1f5f9', fillOpacity: 0.55 };
    case 'land-use':
      return { color: '#cbd5e1', weight: 0.5, fillColor: LAND_USE_FILL[String(p.land_use_class ?? '')] ?? '#f8fafc', fillOpacity: 0.6 };
    case 'water-bodies':
      return { color, weight: 1.5, fillColor: '#9ecae1', fillOpacity: 0.9, dashArray: feature.geometry.type.includes('Line') ? '5 4' : undefined };
    case 'road-segments': {
      const width = ROAD_WIDTH_M[String(p.category)] ?? 8;
      const weight = Math.max(String(p.category) === 'national_highway' || String(p.category) === 'major_arterial' ? 2.2 : 1, Math.min(30, width / metresPerPixel(zoom, lat)));
      return { color: weight > 6 ? '#8b95a3' : color, weight, opacity: 0.9, lineCap: 'round' };
    }
    case 'water-connections':
    case 'electricity-connections':
      return { color, weight: 1, opacity: 0.8 };
    case 'waste-routes':
      return { color, weight: 3, opacity: 0.7, dashArray: '6 6' };
    case 'power-lines':
      return { color, weight: String(p.line_type) === 'transmission_line' ? 4 : 2, dashArray: String(p.line_type) === 'underground_cable' ? '4 4' : undefined };
    case 'water-pipelines':
      return { color, weight: String(p.pipeline_type) === 'trunk_main' ? 4 : 2.2 };
    default:
      return { color, weight: 1.5, fillColor: color, fillOpacity: 0.25 };
  }
}

function pointRadius(layerId: string, featureType: string, zoom: number): number {
  const big = ['hospital', 'substation', 'water_treatment_plant', 'landfill', 'university', 'power_supply_facility'];
  const base = big.includes(featureType) ? 7 : layerId.endsWith('facilities') || layerId === 'educational-institutions' ? 5 : 3.5;
  return zoom >= 16 ? base * 1.3 : zoom <= 13 ? base * 0.75 : base;
}

export interface CityBlueprintMapProps {
  city: CityBlueprint;
  /** Layers to draw, by layer ID. */
  layers: Record<string, CityFeature[]>;
  points?: MapPoint[];
  /** Blueprint features to emphasise (e.g. those associated with an incident). */
  highlightIds?: string[];
  /** [lat, lon] to open at; otherwise the whole city. */
  center?: [number, number];
  zoom?: number;
  onSelectPoint?: (id: string) => void;
  onSelectFeature?: (feature: CityFeature, layerId: string) => void;
  /** Click on empty map. */
  onSelectNothing?: () => void;
  className?: string;
  ariaLabel: string;
}

/**
 * The City Blueprint (simulated city) drawn with Leaflet. No real-world base map is loaded: the
 * sea is the background and the city boundary is the land. Every layer comes from the Urban ATC
 * server's /blueprint API, i.e. the same dataset as the mobile app.
 */
export function CityBlueprintMap({
  city,
  layers,
  points = [],
  highlightIds = [],
  center,
  zoom = 16,
  onSelectPoint,
  onSelectFeature,
  onSelectNothing,
  className = 'h-[420px]',
  ariaLabel,
}: CityBlueprintMapProps) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const group = useRef<L.LayerGroup | null>(null);
  const handlers = useRef({ onSelectPoint, onSelectFeature, onSelectNothing });
  const [minLon, minLat, maxLon, maxLat] = city.bbox;
  const midLat = (minLat + maxLat) / 2;
  const initial = useRef({ center, zoom });
  const minZoom = useRef<Record<string, number>>({});

  useEffect(() => {
    handlers.current = { onSelectPoint, onSelectFeature, onSelectNothing };
  }, [onSelectPoint, onSelectFeature, onSelectNothing]);

  useEffect(() => {
    minZoom.current = Object.fromEntries(city.layers.filter((l) => l.min_zoom).map((l) => [l.id, l.min_zoom as number]));
  }, [city.layers]);

  // Create the map once per city.
  useEffect(() => {
    if (!container.current) return;
    const pad = 0.03;
    const bounds = L.latLngBounds([minLat, minLon], [maxLat, maxLon]);
    const instance = L.map(container.current, {
      zoomControl: true,
      attributionControl: true,
      preferCanvas: true,
      minZoom: 12,
      maxZoom: 19,
      maxBounds: L.latLngBounds([minLat - pad, minLon - pad], [maxLat + pad, maxLon + pad]),
      maxBoundsViscosity: 0.8,
    });
    instance.attributionControl.setPrefix(false);
    instance.attributionControl.addAttribution(`${city.city_name} City Blueprint · simulated data, not real infrastructure · EPSG:4326`);
    if (initial.current.center) instance.setView(initial.current.center, initial.current.zoom);
    else instance.fitBounds(bounds, { padding: [12, 12] });
    group.current = L.layerGroup().addTo(instance);
    instance.on('click', () => handlers.current.onSelectNothing?.());
    map.current = instance;
    return () => {
      instance.remove();
      map.current = null;
      group.current = null;
    };
  }, [city.city_name, minLat, minLon, maxLat, maxLon]);

  const lat = center?.[0];
  const lng = center?.[1];
  useEffect(() => {
    if (lat !== undefined && lng !== undefined && map.current) map.current.setView([lat, lng], Math.max(map.current.getZoom(), initial.current.zoom));
  }, [lat, lng]);

  // Draw (and redraw on zoom, for widths and dense layers).
  useEffect(() => {
    const instance = map.current;
    const target = group.current;
    if (!instance || !target) return;
    const renderer = L.canvas({ padding: 0.5, tolerance: 4 });
    const highlight = new Set(highlightIds);

    const draw = () => {
      target.clearLayers();
      const z = instance.getZoom();
      const ids = Object.keys(layers).sort((a, b) => {
        const ia = LAYER_ORDER.indexOf(a);
        const ib = LAYER_ORDER.indexOf(b);
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
      });
      const emphasised: { feature: CityFeature; layerId: string }[] = [];
      for (const layerId of ids) {
        if ((minZoom.current[layerId] ?? 0) > z && !layerId.endsWith('facilities')) continue;
        const features = layers[layerId];
        const layer = L.geoJSON(
          { type: 'FeatureCollection', features } as GeoJSON.FeatureCollection,
          {
            style: (f) => ({ ...featureStyle(layerId, f as unknown as CityFeature, z, midLat), renderer }),
            pointToLayer: (f, latlng) => {
              const color = CITY_LAYER_COLOR[layerId] ?? '#475569';
              return L.circleMarker(latlng, {
                renderer,
                radius: pointRadius(layerId, String(f.properties?.feature_type), z),
                color: '#ffffff',
                weight: 1,
                fillColor: color,
                fillOpacity: 0.95,
              });
            },
            interactive: layerId !== 'city-boundary' && layerId !== 'land-use',
            onEachFeature: (f, l) => {
              const feature = f as unknown as CityFeature;
              if (highlight.has(feature.properties.id)) emphasised.push({ feature, layerId });
              if (layerId === 'city-boundary' || layerId === 'land-use') return;
              const p = feature.properties;
              l.bindTooltip(tooltip([p.name || p.id, `${humanize(p.feature_type)} · ${p.id}`, 'Simulated City Blueprint data']), { sticky: true });
              l.on('click', (event) => {
                L.DomEvent.stopPropagation(event);
                handlers.current.onSelectFeature?.(feature, layerId);
              });
            },
          },
        );
        target.addLayer(layer);
      }

      for (const { feature, layerId } of emphasised) {
        const glow = L.geoJSON(feature as unknown as GeoJSON.Feature, {
          style: () => ({ renderer, color: '#f59e0b', weight: 7, opacity: 0.85, fillOpacity: 0.15, fillColor: '#f59e0b' }),
          pointToLayer: (_f, latlng) => L.circleMarker(latlng, { renderer, radius: 9, color: '#f59e0b', weight: 4, fillOpacity: 0 }),
          interactive: false,
        });
        target.addLayer(glow);
        void layerId;
      }

      for (const point of points) {
        const marker = L.circleMarker([point.latitude, point.longitude], {
          renderer,
          radius: point.radius ?? 8,
          color: point.shape === 'ring' ? point.color : '#ffffff',
          weight: point.shape === 'ring' ? 3 : 2,
          fillColor: point.color,
          fillOpacity: point.shape === 'ring' ? 0.15 : 0.95,
          dashArray: point.dashed ? '3 3' : undefined,
        });
        marker.bindTooltip(tooltip(point.label));
        marker.on('click', (event) => {
          L.DomEvent.stopPropagation(event);
          handlers.current.onSelectPoint?.(point.id);
        });
        target.addLayer(marker);
      }
    };

    draw();
    instance.on('zoomend', draw);
    return () => {
      instance.off('zoomend', draw);
    };
  }, [layers, points, highlightIds, midLat]);

  return (
    <div
      ref={container}
      role="region"
      aria-label={ariaLabel}
      style={{ background: SEA }}
      className={`city-blueprint-map z-0 w-full overflow-hidden rounded-md border border-slate-200 ${className}`}
    />
  );
}
