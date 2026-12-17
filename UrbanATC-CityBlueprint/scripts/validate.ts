/**
 * Validate the dataset in `data/` and write reports/validation-report.{json,md}.
 *
 *   npm run validate            validate data/
 *   npm run validate -- <dir>   validate another copy of the dataset (same folder layout)
 *
 * Exits with code 1 when any error is found, so it can gate CI or a data release.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { reportToMarkdown, validateDataset, type DatasetLayerInput } from '../src/core/validation';
import type { DataDictionary, LayerMetadataFile } from '../src/core/types';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const dataDir = resolve(process.argv[2] ?? join(ROOT, 'data'));
const reportDir = join(ROOT, 'reports');

function readJson<T>(path: string): T {
  if (!existsSync(path)) throw new Error(`missing file ${path}`);
  return JSON.parse(readFileSync(path, 'utf8')) as T;
}

const layerMetadata = readJson<LayerMetadataFile>(join(dataDir, 'metadata', 'layer-metadata.json'));
const dictionary = readJson<DataDictionary>(join(dataDir, 'metadata', 'data-dictionary.json'));

const layers: DatasetLayerInput[] = layerMetadata.layers.map((l) => {
  const path = join(dataDir, l.file);
  let data: unknown;
  try {
    data = JSON.parse(readFileSync(path, 'utf8'));
  } catch (e) {
    data = { error: `cannot read ${l.file}: ${(e as Error).message}` };
  }
  return { id: l.id, file: l.file, data };
});

// Metadata must agree with the files.
const metaIssues: string[] = [];
for (const l of layerMetadata.layers) {
  const fc = layers.find((x) => x.id === l.id)!.data as { features?: unknown[] };
  if (Array.isArray(fc.features) && fc.features.length !== l.feature_count) {
    metaIssues.push(`${l.id}: layer-metadata says ${l.feature_count} features, file has ${fc.features.length}`);
  }
}

const t0 = Date.now();
const report = validateDataset(layers, { dictionary, layerMetadata, requireSimulated: true });
for (const m of metaIssues) {
  report.issues.push({ severity: 'error', code: 'invalid_geojson', check: 'geojson_valid', layerId: 'metadata', message: m });
  report.totals.errors += 1;
  report.passed = false;
  report.checks[0].passed = false;
  report.checks[0].errors += 1;
}

mkdirSync(reportDir, { recursive: true });
writeFileSync(join(reportDir, 'validation-report.json'), `${JSON.stringify(report, null, 2)}\n`);
writeFileSync(join(reportDir, 'validation-report.md'), reportToMarkdown(report));

console.log(`Validated ${report.totals.features} features in ${report.totals.layers} layers in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
report.checks.forEach((c, i) => console.log(`  ${String(i + 1).padStart(2)}. ${c.passed ? 'PASS' : 'FAIL'}  ${c.title}${c.errors ? ` — ${c.errors} errors` : ''}${c.warnings ? `, ${c.warnings} warnings` : ''}`));
if (report.issues.length) {
  console.log('\nFirst issues:');
  for (const i of report.issues.slice(0, 25)) console.log(`  [${i.severity}] ${i.check} ${i.layerId} ${i.featureId ?? ''}: ${i.message}`);
}
console.log(`\n${report.passed ? 'PASSED' : 'FAILED'}: ${report.totals.errors} errors, ${report.totals.warnings} warnings. Reports in reports/validation-report.{json,md}`);
process.exit(report.passed ? 0 : 1);
