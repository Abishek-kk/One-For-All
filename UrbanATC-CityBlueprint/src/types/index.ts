/** Types used by the browser application. Dataset types live in core/types. */
import type { CityFeature, CityFeatureCollection, LayerMetadata } from '../core/types';

export type { CityFeature, CityFeatureCollection, LayerMetadata } from '../core/types';

export interface LoadedLayer {
  meta: LayerMetadata;
  data: CityFeatureCollection;
  /** Imported by the user in this browser (not part of the published dataset). */
  imported?: boolean;
}

export interface IndexedFeature {
  feature: CityFeature;
  layerId: string;
}

export interface Selection {
  featureId: string;
  /** Extra features to highlight (for example all segments of a searched road). */
  highlightIds?: string[];
  /** Fit the map to the selection when it is set. */
  zoomTo?: boolean;
}
