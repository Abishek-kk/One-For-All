import { useEffect } from 'react';
import { useMap } from 'react-leaflet';

/** Applies view requests from outside the map (fit city, zoom to selection). */
export function MapController({ bounds, request }: { bounds: [[number, number], [number, number]] | null; request: number }) {
  const map = useMap();
  useEffect(() => {
    if (!bounds || request === 0) return;
    const [[s, w], [n, e]] = bounds;
    if (s === n && w === e) map.flyTo([s, w], Math.max(map.getZoom(), 17), { duration: 0.6 });
    else map.flyToBounds(bounds, { padding: [40, 40], maxZoom: 18, duration: 0.6 });
  }, [request]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
