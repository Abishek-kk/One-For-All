import L from 'leaflet';
import { GeoJSON } from 'react-leaflet';
import { HIGHLIGHT_COLOR } from '../../config/layerStyles';
import type { CityFeature } from '../../types';

/** Bright outline around the selected feature(s), drawn above everything else. */
export function SelectionHighlight({ features }: { features: CityFeature[] }) {
  if (features.length === 0) return null;
  const key = features.map((f) => f.properties.id).join('|');
  return (
    <GeoJSON
      key={key}
      data={{ type: 'FeatureCollection', features } as GeoJSON.FeatureCollection}
      pane="highlight"
      interactive={false}
      style={() => ({ color: HIGHLIGHT_COLOR, weight: 6, opacity: 0.9, fillColor: HIGHLIGHT_COLOR, fillOpacity: 0.15, pane: 'highlight' })}
      pointToLayer={(_, latlng) =>
        L.circleMarker(latlng, { radius: 13, color: HIGHLIGHT_COLOR, weight: 4, fillOpacity: 0.15, pane: 'highlight', interactive: false })
      }
    />
  );
}
