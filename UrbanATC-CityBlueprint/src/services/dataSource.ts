/**
 * Where the map gets its data. The application only talks to this interface, so a backend
 * (for example a PostGIS-backed API returning the same GeoJSON per layer) can replace the static
 * files without changing the map.
 */
import type { CityMetadata, DataDictionary, LayerMetadata, LayerMetadataFile } from '../core/types';
import type { CityFeatureCollection } from '../types';

export interface CityDataSource {
  readonly description: string;
  loadCityMetadata(): Promise<CityMetadata>;
  loadLayerMetadata(): Promise<LayerMetadataFile>;
  loadDictionary(): Promise<DataDictionary>;
  loadLayer(layer: LayerMetadata): Promise<CityFeatureCollection>;
  /** The original file text, for exact downloads. */
  loadRaw(path: string): Promise<string>;
}

export class StaticFileSource implements CityDataSource {
  readonly description: string;

  constructor(private readonly baseUrl = `${import.meta.env.BASE_URL}data/`) {
    this.description = `Static GeoJSON files (${baseUrl})`;
  }

  private async json<T>(path: string): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`);
    if (!res.ok) throw new Error(`Could not load ${path}: HTTP ${res.status}`);
    return (await res.json()) as T;
  }

  loadCityMetadata() {
    return this.json<CityMetadata>('metadata/city-metadata.json');
  }

  loadLayerMetadata() {
    return this.json<LayerMetadataFile>('metadata/layer-metadata.json');
  }

  loadDictionary() {
    return this.json<DataDictionary>('metadata/data-dictionary.json');
  }

  loadLayer(layer: LayerMetadata) {
    return this.json<CityFeatureCollection>(layer.file);
  }

  async loadRaw(path: string) {
    const res = await fetch(`${this.baseUrl}${path}`);
    if (!res.ok) throw new Error(`Could not load ${path}: HTTP ${res.status}`);
    return res.text();
  }
}

export const dataSource: CityDataSource = new StaticFileSource();
