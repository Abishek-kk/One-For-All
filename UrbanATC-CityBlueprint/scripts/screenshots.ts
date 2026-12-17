/**
 * End-to-end check and screenshots.
 *
 *   npm run build && npm run screenshots
 *
 * Serves dist/ with `vite preview`, opens it in headless Chromium, exercises the interface
 * (layer toggles, feature click, search, validation, import, export) and fails on any browser
 * error. Screenshots go to docs/screenshots/.
 */
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium, type Page } from 'playwright';
import { preview } from 'vite';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const OUT = join(ROOT, 'docs', 'screenshots');
mkdirSync(OUT, { recursive: true });

const results: { step: string; ok: boolean; detail?: string }[] = [];
const check = (step: string, ok: boolean, detail?: string) => {
  results.push({ step, ok, detail });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${step}${detail ? ` — ${detail}` : ''}`);
};

async function shot(page: Page, name: string) {
  await page.waitForTimeout(700);
  await page.screenshot({ path: join(OUT, `${name}.png`) });
}

async function only(page: Page, groups: string[]) {
  await page.getByRole('button', { name: 'Base only' }).click();
  for (const g of groups) await page.getByTestId(`toggle-${g}`).check();
}

async function main() {
  const server = await preview({ root: ROOT, preview: { port: 5199, open: false } });
  const url = 'http://localhost:5199/';
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1600, height: 960 } });
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('console', (m) => m.type() === 'error' && errors.push(`console: ${m.text()}`));

  try {
    await page.goto(url);
    await page.waitForSelector('.leaflet-container', { timeout: 30_000 });
    await page.waitForSelector('[data-testid="validation-button"]:has-text("Valid")', { timeout: 30_000 });
    const pathCount = await page.locator('.leaflet-container path').count();
    check('map loads with layers drawn', pathCount > 500, `${pathCount} SVG paths`);
    check('dataset validates in the browser', (await page.getByTestId('validation-button').innerText()).startsWith('Valid'));
    await shot(page, '01-city-overview');

    // Individual infrastructure layers.
    const layers: [string, string[]][] = [
      ['02-roads-and-traffic', ['roads', 'traffic']],
      ['03-water-infrastructure', ['roads', 'water']],
      ['04-electricity-infrastructure', ['roads', 'electricity']],
      ['05-waste-management', ['roads', 'waste']],
      ['06-important-places', ['roads', 'educational', 'healthcare', 'commercial', 'public', 'transport']],
      ['07-districts', ['districts']],
    ];
    for (const [name, groups] of layers) {
      await only(page, groups);
      const n = await page.locator('.leaflet-container path').count();
      check(`layer view ${name}`, n > 50, `${n} paths`);
      await shot(page, name);
    }

    // All layers at once, zoomed into the city centre.
    await page.getByRole('button', { name: 'All on' }).click();
    await page.getByTestId('search-input').fill('Kendra Central Mall');
    await page.getByTestId('search-results').locator('button').first().click();
    await page.waitForTimeout(1200);
    check('search selects a feature', (await page.getByTestId('details-title').innerText()).includes('Kendra Central Mall'));
    await shot(page, '08-all-layers-city-centre-detail');

    // Click a feature on the map.
    await only(page, ['roads', 'healthcare']);
    await page.getByTestId('search-category').selectOption('hospitals');
    await page.getByTestId('search-input').fill('General Hospital');
    await page.getByTestId('search-results').locator('button').first().click();
    await page.waitForTimeout(1200);
    const box = await page.locator('.leaflet-container').boundingBox();
    await page.mouse.click(box!.x + box!.width / 2, box!.y + box!.height / 2);
    await page.waitForTimeout(400);
    const title = await page.getByTestId('details-panel').count() ? await page.getByTestId('details-title').innerText() : '';
    check('clicking a feature on the map shows its details', title.length > 0, title);
    await shot(page, '09-feature-details-hospital');

    // Water pipeline details with references.
    await only(page, ['roads', 'water']);
    await page.getByTestId('search-category').selectOption('water');
    await page.getByTestId('search-input').fill('WP-0100');
    await page.getByTestId('search-results').locator('button').first().click();
    await page.waitForTimeout(1200);
    check('pipeline details show connected pipelines', (await page.getByTestId('details-panel').innerText()).includes('Connected pipeline'));
    await shot(page, '10-feature-details-pipeline');

    // Transformer details.
    await only(page, ['roads', 'electricity']);
    await page.getByTestId('search-category').selectOption('electricity');
    await page.getByTestId('search-input').fill('ELE-TRF-0010');
    await page.getByTestId('search-results').locator('button').first().click();
    await page.waitForTimeout(1200);
    check('transformer details show connected line', (await page.getByTestId('details-panel').innerText()).includes('EL-'));
    await shot(page, '11-feature-details-transformer');

    // Road search groups segments.
    await page.getByTestId('search-category').selectOption('roads');
    await page.getByTestId('search-input').fill('Harbour Road');
    const roadResult = await page.getByTestId('search-results').locator('button').first().innerText();
    check('road search groups segments of a road', /segments?/.test(roadResult), roadResult.replace(/\n/g, ' '));

    // Validation report.
    await page.getByTestId('validation-button').click();
    await page.waitForSelector('[data-testid="validation-report"]');
    check('validation report shows', (await page.getByTestId('validation-report').innerText()).includes('Passed'));
    await shot(page, '12-validation-report');
    await page.getByRole('button', { name: 'Close', exact: true }).click();

    // Import: one valid feature, then an invalid file.
    const valid = {
      type: 'FeatureCollection',
      features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: [81.255, 13.44] }, properties: { id: 'SURVEY-001', feature_type: 'survey_marker', name: 'Survey marker 1', district_id: 'DIST-CBD', data_source: 'surveyed' } }],
    };
    const invalid = {
      type: 'FeatureCollection',
      features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: [80.1, 13.0] }, properties: { id: 'RD-0001', name: 'bad' } }],
    };
    await page.getByTestId('import-input').setInputFiles({ name: 'invalid.geojson', mimeType: 'application/geo+json', buffer: Buffer.from(JSON.stringify(invalid)) });
    await page.waitForSelector('[data-testid="import-dialog"]');
    const invalidText = await page.getByTestId('import-dialog').innerText();
    check('invalid import is refused', invalidText.includes('has not been added') && (await page.getByRole('button', { name: 'Add to map' }).isDisabled()));
    await shot(page, '13-import-rejected');
    await page.getByRole('button', { name: 'Cancel' }).click();
    await page.getByTestId('import-input').setInputFiles({ name: 'survey.geojson', mimeType: 'application/geo+json', buffer: Buffer.from(JSON.stringify(valid)) });
    await page.waitForSelector('[data-testid="import-dialog"]');
    await page.getByRole('button', { name: 'Add to map' }).click();
    check('valid import is added', (await page.getByText('Imported (this browser only)').count()) === 1);

    // Export the complete dataset.
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      (async () => {
        await page.getByTestId('export-button').click();
        await page.getByRole('button', { name: 'Complete city dataset (.zip)' }).click();
      })(),
    ]);
    const zipPath = join(ROOT, 'exports', download.suggestedFilename());
    mkdirSync(dirname(zipPath), { recursive: true });
    await download.saveAs(zipPath);
    check('complete dataset exports as ZIP', download.suggestedFilename().endsWith('.zip'), download.suggestedFilename());

    check('no browser errors', errors.length === 0, errors.slice(0, 5).join(' | '));
  } finally {
    await browser.close();
    server.httpServer.close();
  }
  writeFileSync(join(OUT, 'e2e-results.json'), JSON.stringify(results, null, 2));
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed}/${results.length} checks passed. Screenshots in docs/screenshots/`);
  process.exit(failed ? 1 : 0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
