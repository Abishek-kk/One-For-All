import 'leaflet/dist/leaflet.css';

import L from 'leaflet';
import { useEffect, useRef } from 'react';

import type { AssetFeature } from '@/api/aiTypes';
import { config } from '@/config';

import { CATEGORY_STYLE } from './mapStyles';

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

/** Where the city map opens before any data has arrived; the map then fits to the data. */
const DEFAULT_CENTER: [number, number] = [13.0827, 80.2707];

export interface MapBounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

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

function assetLines(feature: AssetFeature): string[] {
  const p = feature.properties;
  const basis = p.simulated ? 'SIMULATED data' : p.verification_status === 'VERIFIED' ? 'Verified' : `${p.verification_status.toLowerCase()} (not confirmed on site)`;
  return [p.name || p.asset_code, `${p.category.replace(/_/g, ' ').toLowerCase()} · ${p.asset_code}`, `Source: ${p.data_source} · ${basis}`];
}

/**
 * A Leaflet map of incident and infrastructure layers. Base tiles come from VITE_MAP_TILE_URL
 * (OpenStreetMap by default). The layers come only from the Urban ATC server.
 */
export function MapView({
  points = [],
  features = [],
  center,
  zoom = 15,
  fitToData = false,
  onMoveEnd,
  onSelect,
  className = 'h-[420px]',
  ariaLabel,
}: {
  points?: MapPoint[];
  features?: AssetFeature[];
  center?: [number, number];
  zoom?: number;
  /** Fit the view to the points and features once they first arrive. */
  fitToData?: boolean;
  onMoveEnd?: (bounds: MapBounds, zoom: number) => void;
  onSelect?: (id: string) => void;
  className?: string;
  ariaLabel: string;
}) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const dataLayer = useRef<L.LayerGroup | null>(null);
  const fitted = useRef(false);
  const handlers = useRef({ onMoveEnd, onSelect });
  // The view the map opens with; later center changes are applied by the effect below.
  const initialView = useRef({ center: center ?? DEFAULT_CENTER, zoom });

  useEffect(() => {
    handlers.current = { onMoveEnd, onSelect };
  }, [onMoveEnd, onSelect]);

  useEffect(() => {
    if (!container.current) return;
    const instance = L.map(container.current, { zoomControl: true, attributionControl: true }).setView(initialView.current.center, initialView.current.zoom);
    L.tileLayer(config.mapTileUrl, { maxZoom: 19, attribution: config.mapAttribution }).addTo(instance);
    dataLayer.current = L.layerGroup().addTo(instance);
    const report = () => {
      const b = instance.getBounds();
      handlers.current.onMoveEnd?.({ west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() }, instance.getZoom());
    };
    instance.on('moveend', report);
    map.current = instance;
    report();
    return () => {
      instance.remove();
      map.current = null;
    };
  }, []);

  const lat = center?.[0];
  const lng = center?.[1];
  useEffect(() => {
    if (lat !== undefined && lng !== undefined && map.current) map.current.setView([lat, lng], map.current.getZoom());
  }, [lat, lng]);

  useEffect(() => {
    const group = dataLayer.current;
    if (!group || !map.current) return;
    group.clearLayers();

    for (const feature of features) {
      if (!feature.geometry) continue;
      const style = CATEGORY_STYLE[feature.properties.category];
      const unconfirmed = feature.properties.simulated || feature.properties.verification_status !== 'VERIFIED';
      const layer = L.geoJSON(feature.geometry as GeoJSON.GeoJsonObject, {
        style: { color: style.color, weight: 3, opacity: 0.85, dashArray: unconfirmed ? '6 5' : undefined },
        pointToLayer: (_f, latlng) =>
          L.circleMarker(latlng, { radius: 5, color: style.color, weight: 2, fillColor: '#ffffff', fillOpacity: 1, dashArray: unconfirmed ? '3 3' : undefined }),
      });
      layer.bindTooltip(tooltip(assetLines(feature)), { sticky: true });
      group.addLayer(layer);
    }

    for (const point of points) {
      const marker = L.circleMarker([point.latitude, point.longitude], {
        radius: point.radius ?? 7,
        color: point.shape === 'ring' ? point.color : '#ffffff',
        weight: point.shape === 'ring' ? 3 : 2,
        fillColor: point.color,
        fillOpacity: point.shape === 'ring' ? 0.15 : 0.95,
        dashArray: point.dashed ? '3 3' : undefined,
      });
      marker.bindTooltip(tooltip(point.label));
      if (handlers.current.onSelect) marker.on('click', () => handlers.current.onSelect?.(point.id));
      group.addLayer(marker);
    }

    if (fitToData && !fitted.current && (points.length || features.length)) {
      const bounds = L.latLngBounds([]);
      points.forEach((p) => bounds.extend([p.latitude, p.longitude]));
      features.forEach((f) => f.geometry && bounds.extend(L.geoJSON(f.geometry as GeoJSON.GeoJsonObject).getBounds()));
      if (bounds.isValid()) {
        map.current.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
        fitted.current = true;
      }
    }
  }, [points, features, fitToData]);

  return <div ref={container} role="region" aria-label={ariaLabel} className={`z-0 w-full overflow-hidden rounded-md border border-slate-200 ${className}`} />;
}
