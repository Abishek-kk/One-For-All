/**
 * Shared data types for the Urban ATC City Blueprint dataset.
 *
 * This module is pure TypeScript (no DOM, no Node APIs) so the data generator, the command-line
 * validator and the browser application all use exactly the same definitions.
 */
import type { Feature, FeatureCollection, Geometry } from 'geojson';

/** Every generated feature carries `data_source: "simulated"`. Imported data may declare others. */
export type DataSource = 'simulated' | 'imported' | 'surveyed' | 'external';

/** Properties every feature in the dataset must have. */
export interface BaseProperties {
  id: string;
  feature_type: string;
  name: string;
  district_id: string;
  data_source: DataSource;
  [key: string]: unknown;
}

export type CityFeature<G extends Geometry = Geometry> = Feature<G, BaseProperties>;
export type CityFeatureCollection = FeatureCollection<Geometry, BaseProperties> & { name?: string };

/** Departments that own a layer. `city` and `facilities` are shared reference layers. */
export type Department = 'city' | 'roads_traffic' | 'water' | 'electricity' | 'waste' | 'facilities';

/** UI groups: each group has one toggle in the layer panel (spec section 8B). */
export type LayerGroupId =
  | 'master'
  | 'districts'
  | 'roads'
  | 'water'
  | 'electricity'
  | 'waste'
  | 'traffic'
  | 'educational'
  | 'healthcare'
  | 'commercial'
  | 'public'
  | 'transport';

export type GeometryKind = 'Point' | 'LineString' | 'MultiLineString' | 'Polygon' | 'MultiPolygon';

/** Static definition of one dataset layer (one GeoJSON file). */
export interface LayerDefinition {
  id: string;
  title: string;
  group: LayerGroupId;
  department: Department;
  /** Path relative to the `data/` folder. */
  file: string;
  description: string;
  geometryTypes: GeometryKind[];
  featureTypes: string[];
  /** Below this zoom the browser hides the layer to keep the map readable (data is unaffected). */
  minZoom?: number;
}

/** Entry in `metadata/layer-metadata.json`: the definition plus facts measured on the data. */
export interface LayerMetadata extends LayerDefinition {
  crs: 'EPSG:4326';
  data_source: DataSource;
  feature_count: number;
  feature_type_counts: Record<string, number>;
  /** [minLon, minLat, maxLon, maxLat] */
  bbox: [number, number, number, number];
}

export interface LayerMetadataFile {
  dataset_id: string;
  dataset_version: string;
  crs: 'EPSG:4326';
  layers: LayerMetadata[];
}

export interface DistrictSummary {
  id: string;
  name: string;
  district_type: string;
}

export interface CityMetadata {
  dataset_id: string;
  dataset_version: string;
  city_name: string;
  city_code: string;
  description: string;
  simulated: true;
  disclaimer: string;
  crs: { name: 'EPSG:4326'; description: string; axis_order: 'longitude, latitude' };
  anchor: { description: string; south_west_lon: number; south_west_lat: number };
  extent_m: { width: number; height: number; area_km2: number };
  bbox: [number, number, number, number];
  center: [number, number];
  generator: { name: string; version: string; seed: number; generated_on: string };
  districts: DistrictSummary[];
  layer_count: number;
  total_feature_count: number;
  provenance: string;
}

/* ---------------------------------------------------------------------------------------------
 * Data dictionary
 * ------------------------------------------------------------------------------------------- */

export type PropertyType = 'string' | 'number' | 'integer' | 'boolean' | 'string[]' | 'object' | 'date';

export interface PropertyDefinition {
  name: string;
  type: PropertyType;
  required: boolean;
  description: string;
  /** Allowed values for string properties. */
  enum?: string[];
  unit?: string;
  /**
   * The property holds feature IDs (a string or string[]). Each must exist in the dataset and have
   * one of these feature types. `*` accepts any feature type.
   */
  references?: string[] | '*';
  /** For references between features of the same kind: if A lists B, B must list A. */
  symmetric?: boolean;
}

export interface TopologyRule {
  /** Property holding the ID of the node at the first vertex of the line. */
  startField: string;
  /** Property holding the ID of the node at the last vertex of the line. */
  endField: string;
  /** Property on the node listing the lines that meet there (optional). */
  nodeListField?: string;
}

export interface FeatureTypeDefinition {
  feature_type: string;
  label: string;
  layer: string;
  description: string;
  geometry: GeometryKind[];
  properties: PropertyDefinition[];
  topology?: TopologyRule;
}

export interface DataDictionary {
  dataset_id: string;
  dataset_version: string;
  crs: 'EPSG:4326';
  common_properties: PropertyDefinition[];
  feature_types: FeatureTypeDefinition[];
}
