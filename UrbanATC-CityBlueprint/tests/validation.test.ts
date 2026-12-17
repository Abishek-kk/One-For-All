/**
 * The validator must pass the generated dataset and must catch each kind of fault.
 * Faults are injected into copies of the real files.
 */
import { readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { validateDataset, type DatasetLayerInput, type IssueCode } from '../src/core/validation';
import type { DataDictionary, LayerMetadataFile } from '../src/core/types';

const DATA = resolve(__dirname, '..', 'data');
const read = <T>(rel: string) => JSON.parse(readFileSync(join(DATA, rel), 'utf8')) as T;

let meta: LayerMetadataFile;
let dictionary: DataDictionary;
let pristine: DatasetLayerInput[];

beforeAll(() => {
  meta = read('metadata/layer-metadata.json');
  dictionary = read('metadata/data-dictionary.json');
  pristine = meta.layers.map((l) => ({ id: l.id, file: l.file, data: read(l.file) }));
});

/** Deep copy of the dataset with one layer changed. */
function withChange(layerId: string, change: (fc: { features: any[] }) => void): DatasetLayerInput[] {
  return pristine.map((l) => {
    if (l.id !== layerId) return l;
    const copy = structuredClone(l.data) as { features: any[] };
    change(copy);
    return { ...l, data: copy };
  });
}

const codes = (layers: DatasetLayerInput[]) =>
  new Set(validateDataset(layers, { dictionary, layerMetadata: meta }).issues.filter((i) => i.severity === 'error').map((i) => i.code));

const expectCode = (layers: DatasetLayerInput[], code: IssueCode) => expect([...codes(layers)]).toContain(code);

describe('generated dataset', () => {
  it('passes every check', () => {
    const report = validateDataset(pristine, { dictionary, layerMetadata: meta });
    expect(report.issues).toEqual([]);
    expect(report.passed).toBe(true);
    expect(report.totals.features).toBeGreaterThan(4000);
  });

  it('marks every feature as simulated', () => {
    for (const l of pristine) {
      for (const f of (l.data as { features: any[] }).features) expect(f.properties.data_source).toBe('simulated');
    }
  });

  it('has the required layers with content', () => {
    const counts = Object.fromEntries(meta.layers.map((l) => [l.id, l.feature_count]));
    for (const id of ['road-segments', 'junctions', 'water-pipelines', 'power-lines', 'waste-collection-points', 'educational-institutions', 'healthcare-facilities']) {
      expect(counts[id]).toBeGreaterThan(20);
    }
  });
});

describe('validator catches faults', () => {
  it('invalid geometry (unclosed polygon ring)', () => {
    expectCode(withChange('districts', (fc) => fc.features[0].geometry.coordinates[0].pop()), 'invalid_geometry');
  });

  it('non-WGS84 coordinates', () => {
    expectCode(withChange('junctions', (fc) => (fc.features[0].geometry.coordinates = [512_000, 1_480_000])), 'invalid_geometry');
  });

  it('a file that is not a FeatureCollection', () => {
    expectCode(withChange('land-use', (fc) => ((fc as any).type = 'Feature')), 'invalid_geojson');
  });

  it('duplicate IDs across layers', () => {
    const first = (pristine.find((l) => l.id === 'road-segments')!.data as any).features[0].properties.id;
    expectCode(withChange('junctions', (fc) => (fc.features[0].properties.id = first)), 'duplicate_id');
  });

  it('missing required property', () => {
    expectCode(withChange('water-pipelines', (fc) => delete fc.features[3].properties.diameter_mm), 'missing_property');
  });

  it('value outside the allowed list', () => {
    expectCode(withChange('road-segments', (fc) => (fc.features[0].properties.category = 'motorway')), 'invalid_property');
  });

  it('broken reference', () => {
    expectCode(withChange('educational-institutions', (fc) => (fc.features[0].properties.access_road_segment_id = 'RD-9999')), 'broken_reference');
  });

  it('reference to the wrong feature type', () => {
    expectCode(withChange('waste-collection-points', (fc) => (fc.features[0].properties.road_segment_id = 'JN-0001')), 'broken_reference');
  });

  it('one-sided pipeline connection', () => {
    expectCode(
      withChange('water-pipelines', (fc) => {
        const f = fc.features.find((x) => x.properties.connected_pipeline_ids.length > 0);
        f.properties.connected_pipeline_ids = [...f.properties.connected_pipeline_ids, 'WP-0001'];
      }),
      'asymmetric_reference',
    );
  });

  it('road segment not ending at its junction', () => {
    expectCode(
      withChange('road-segments', (fc) => {
        const c = fc.features[10].geometry.coordinates;
        c[0] = [c[0][0] + 0.001, c[0][1]];
      }),
      'topology_mismatch',
    );
  });

  it('electricity line pointing at the wrong node', () => {
    expectCode(
      withChange('power-lines', (fc) => {
        const f = fc.features.find((x) => x.properties.line_type === 'distribution_line');
        f.properties.to_node_id = f.properties.from_node_id;
      }),
      'topology_mismatch',
    );
  });

  it('feature outside the city boundary', () => {
    expectCode(
      withChange('commercial-facilities', (fc) => {
        const f = fc.features.find((x) => x.geometry.type === 'Point');
        f.geometry.coordinates = [f.geometry.coordinates[0] - 0.2, f.geometry.coordinates[1]];
      }),
      'out_of_boundary',
    );
  });

  it('declared non-WGS84 CRS', () => {
    expectCode(withChange('districts', (fc) => ((fc as any).crs = { type: 'name', properties: { name: 'EPSG:32644' } })), 'crs_mismatch');
  });

  it('duplicate feature with a new ID', () => {
    expectCode(
      withChange('healthcare-facilities', (fc) => {
        const copy = structuredClone(fc.features[0]);
        copy.properties.id = 'HLT-HOS-99';
        copy.id = 'HLT-HOS-99';
        fc.features.push(copy);
      }),
      'duplicate_feature',
    );
  });

  it('generated feature not labelled simulated', () => {
    expectCode(withChange('transport-facilities', (fc) => (fc.features[0].properties.data_source = 'surveyed')), 'not_simulated');
  });

  it('feature type in the wrong layer', () => {
    expectCode(withChange('public-facilities', (fc) => (fc.features[0].properties.feature_type = 'hospital')), 'wrong_layer');
  });
});

describe('import validation (onlyLayers)', () => {
  const imported = (features: any[]): DatasetLayerInput => ({
    id: 'imported:test', file: 'test.geojson', data: { type: 'FeatureCollection', features },
  });

  it('accepts a valid custom feature inside the city', () => {
    const school = (pristine.find((l) => l.id === 'educational-institutions')!.data as any).features.find((f: any) => f.geometry.type === 'Point');
    const f = structuredClone(school);
    f.id = 'IMP-001';
    f.properties = { id: 'IMP-001', feature_type: 'survey_marker', name: 'Survey marker', district_id: 'DIST-RES', data_source: 'surveyed' };
    f.geometry.coordinates = [f.geometry.coordinates[0] + 0.0001, f.geometry.coordinates[1]];
    const report = validateDataset([...pristine, imported([f])], {
      dictionary, onlyLayers: ['imported:test'], allowUnknownFeatureTypes: true, requireSimulated: false,
    });
    expect(report.totals.errors).toBe(0);
    expect(report.issues.some((i) => i.code === 'unknown_feature_type' && i.severity === 'warning')).toBe(true);
  });

  it('rejects an imported feature that reuses an existing ID', () => {
    const report = validateDataset(
      [...pristine, imported([{ type: 'Feature', geometry: { type: 'Point', coordinates: [81.25, 13.43] }, properties: { id: 'RD-0001', feature_type: 'marker', name: 'x', district_id: 'DIST-RES', data_source: 'imported' } }])],
      { dictionary, onlyLayers: ['imported:test'], allowUnknownFeatureTypes: true, requireSimulated: false },
    );
    expect(report.issues.map((i) => i.code)).toContain('duplicate_id');
  });
});
