/**
 * Packages the authoritative dataset for hand-off: every file under data/ plus the
 * latest validation report, zipped into exports/. Run `npm run validate` first.
 */
import { readdirSync, readFileSync, statSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import JSZip from 'jszip';
import { DATASET_ID, DATASET_VERSION } from '../src/core/layerRegistry';

const ROOT = join(import.meta.dirname, '..');
const DATA = join(ROOT, 'data');
const REPORTS = join(ROOT, 'reports');
const OUT = join(ROOT, 'exports');

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
}

const zip = new JSZip();
const files = walk(DATA);
for (const f of files) zip.file(`data/${relative(DATA, f).split(sep).join('/')}`, readFileSync(f));
if (existsSync(REPORTS)) for (const f of walk(REPORTS)) zip.file(`reports/${relative(REPORTS, f).split(sep).join('/')}`, readFileSync(f));
else console.warn('No reports/ folder found: run `npm run validate` first to include the validation report.');

const report = existsSync(join(REPORTS, 'validation-report.json'))
  ? JSON.parse(readFileSync(join(REPORTS, 'validation-report.json'), 'utf8'))
  : null;
zip.file(
  'README.txt',
  [
    `${DATASET_ID} v${DATASET_VERSION}`,
    'Simulated city infrastructure dataset (Navapura). All features carry data_source: simulated.',
    'They do not describe verified real-world roads, pipes or electrical connections.',
    'CRS: EPSG:4326 (WGS84 longitude, latitude).',
    report ? `Validation: ${report.passed ? 'PASSED' : 'FAILED'} (${report.summary?.errors ?? '?'} errors, ${report.summary?.warnings ?? '?'} warnings)` : 'Validation: not run',
    '',
  ].join('\n'),
);

mkdirSync(OUT, { recursive: true });
const target = join(OUT, `${DATASET_ID}-v${DATASET_VERSION}.zip`);
const buf = await zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE', compressionOptions: { level: 6 } });
writeFileSync(target, buf);
console.log(`Wrote ${relative(ROOT, target)}: ${files.length} data files, ${(buf.length / 1024).toFixed(0)} KiB`);
