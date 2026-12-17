import { useState } from 'react';
import { useMapEvents } from 'react-leaflet';

/** Cursor longitude/latitude and zoom level, bottom-left of the map. */
export function CoordinateDisplay() {
  const [pos, setPos] = useState<{ lat: number; lng: number } | null>(null);
  const [zoom, setZoom] = useState<number | null>(null);
  const map = useMapEvents({
    mousemove: (e) => setPos(e.latlng),
    mouseout: () => setPos(null),
    zoomend: () => setZoom(map.getZoom()),
  });
  return (
    <div className="pointer-events-none absolute bottom-7 left-2 z-[1000] rounded bg-white/90 px-2 py-1 font-mono text-[11px] text-slate-700 shadow">
      {pos ? `${pos.lat.toFixed(6)}° N  ${pos.lng.toFixed(6)}° E` : 'Move the pointer over the map'} · z{(zoom ?? map.getZoom()).toFixed(1)} · EPSG:4326
    </div>
  );
}
