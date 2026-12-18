/**
 * The City Blueprint: the simulated city map (Navapura) shared with the admin website.
 * The data comes from the Urban ATC server (or, in demo mode, from the blueprint project's own
 * static server). It is never bundled into the app.
 */

export type Position = [number, number]; // [longitude, latitude], EPSG:4326

export type CityGeometry =
  | { type: 'Point'; coordinates: Position }
  | { type: 'MultiPoint'; coordinates: Position[] }
  | { type: 'LineString'; coordinates: Position[] }
  | { type: 'MultiLineString'; coordinates: Position[][] }
  | { type: 'Polygon'; coordinates: Position[][] }
  | { type: 'MultiPolygon'; coordinates: Position[][][] };

export interface CityFeatureProperties {
  id: string;
  feature_type: string;
  name?: string;
  district_id?: string;
  category?: string;
  road_id?: string;
  pipeline_type?: string;
  line_type?: string;
  [key: string]: unknown;
}

export interface CityFeature {
  type: 'Feature';
  id?: string;
  geometry: CityGeometry;
  properties: CityFeatureProperties;
}

export interface CityFeatureCollection {
  type: 'FeatureCollection';
  features: CityFeature[];
}

export interface CityLayerInfo {
  id: string;
  title: string;
  group: string;
  /** Path of the file inside the blueprint's data/ folder (static source only). */
  file?: string;
  featureCount: number;
}

export interface CityBlueprintInfo {
  source: 'server' | 'static';
  datasetId: string;
  datasetVersion: string;
  cityName: string;
  /** [min_lon, min_lat, max_lon, max_lat] */
  bbox: [number, number, number, number];
  center: Position;
  disclaimer: string | null;
  districts: { id: string; name: string }[];
  layers: CityLayerInfo[];
}

export interface NearbyFeature {
  id: string;
  name: string;
  featureType: string;
  layerId: string;
  /** Straight-line distance from the selected point, metres. */
  distanceM: number;
}

/** A location the worker selected and confirmed on the City Blueprint map. */
export interface CityLocationSelection {
  latitude: number;
  longitude: number;
  districtId: string | null;
  districtName: string | null;
  nearestRoad: NearbyFeature | null;
  /** e.g. "Near Riverside Boulevard, Central Business District" */
  description: string;
  /** The asset the worker chose to link the report to (sent as selected_feature_id). */
  linkedFeature: NearbyFeature | null;
  datasetVersion: string;
  /** Who checked the point against the city boundary. */
  checkedBy: 'server' | 'device';
  /** ISO 8601 time the location was confirmed. */
  selectedAt: string;
}
