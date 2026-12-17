import L from 'leaflet';
import { centroid } from '@turf/turf';
import { useMemo, useState } from 'react';
import { Marker, useMapEvents } from 'react-leaflet';
import type { CityFeature } from '../../types';

/** District names at the district centres (hidden when zoomed far in). */
export function DistrictLabels({ districts }: { districts: CityFeature[] }) {
  const [zoom, setZoom] = useState<number | null>(null);
  const map = useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  const labels = useMemo(
    () =>
      districts.map((d) => {
        const [lon, lat] = centroid(d).geometry.coordinates;
        return { id: d.properties.id, name: String(d.properties.name), lat, lon };
      }),
    [districts],
  );
  if ((zoom ?? map.getZoom()) > 15.5) return null;
  return (
    <>
      {labels.map((l) => (
        <Marker
          key={l.id}
          position={[l.lat, l.lon]}
          pane="labels"
          interactive={false}
          icon={L.divIcon({ className: 'district-label', html: `<span>${l.name}</span>`, iconSize: [0, 0] })}
        />
      ))}
    </>
  );
}
