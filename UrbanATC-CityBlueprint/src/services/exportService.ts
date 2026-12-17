/** Downloads: single layers, metadata, and the complete dataset as a ZIP. */
import JSZip from 'jszip';
import type { ValidationReport } from '../core/validation';
import type { LayerMetadata } from '../core/types';
import { downloadBlob, downloadText } from '../utils/download';
import type { CityDataSource } from './dataSource';

const METADATA_FILES = ['metadata/city-metadata.json', 'metadata/layer-metadata.json', 'metadata/data-dictionary.json'];

export async function downloadLayer(source: CityDataSource, layer: LayerMetadata) {
  const text = await source.loadRaw(layer.file);
  downloadText(text, layer.file.split('/').pop()!, 'application/geo+json');
}

export async function downloadMetadataFile(source: CityDataSource, path: string) {
  downloadText(await source.loadRaw(path), path.split('/').pop()!);
}

/** Every layer file (byte-for-byte), the metadata and the browser's validation report. */
export async function downloadCompleteDataset(source: CityDataSource, layers: LayerMetadata[], report: ValidationReport | null, version: string) {
  const zip = new JSZip();
  const root = zip.folder(`urbanatc-city-blueprint-${version}`)!;
  const data = root.folder('data')!;
  for (const path of [...layers.map((l) => l.file), ...METADATA_FILES]) data.file(path, await source.loadRaw(path));
  if (report) root.file('validation-report.json', JSON.stringify(report, null, 2));
  root.file(
    'README.txt',
    [
      'Urban ATC — City Blueprint dataset',
      '',
      'SIMULATED DATA. Every feature is generated (data_source: "simulated") and does not',
      'represent any real city or real infrastructure.',
      '',
      'Coordinate reference system: WGS 84 (EPSG:4326), longitude/latitude, RFC 7946 GeoJSON.',
      'Layers: see data/metadata/layer-metadata.json. Properties: data/metadata/data-dictionary.json.',
      'Relationships between features are stored as feature IDs (for example from_junction_id).',
      '',
    ].join('\n'),
  );
  const blob = await zip.generateAsync({ type: 'blob', compression: 'DEFLATE' });
  downloadBlob(blob, `urbanatc-city-blueprint-${version}.zip`);
}
