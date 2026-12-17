/** Writes docs/DATA_DICTIONARY.md from the data dictionary in src/core (the single source of truth). */
import { writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { DATA_DICTIONARY } from '../src/core/dataDictionary';
import { LAYER_DEFINITIONS, LAYER_GROUPS } from '../src/core/layerRegistry';
import type { PropertyDefinition } from '../src/core/types';

const esc = (s: string) => s.replace(/\|/g, '\\|');
function table(props: PropertyDefinition[]): string[] {
  const rows = ['| Property | Type | Required | Description |', '|---|---|---|---|'];
  for (const p of props) {
    const extra: string[] = [];
    if (p.unit) extra.push(`Unit: ${p.unit}.`);
    if (p.enum) extra.push(`Allowed: ${p.enum.map((v) => `\`${v}\``).join(', ')}.`);
    if (p.references) extra.push(`References: ${p.references === '*' ? 'any feature' : p.references.map((r) => `\`${r}\``).join(', ')}${p.symmetric ? ' (symmetric)' : ''}.`);
    rows.push(`| \`${p.name}\` | ${p.type} | ${p.required ? 'yes' : 'no'} | ${esc([p.description, ...extra].join(' '))} |`);
  }
  return rows;
}

const d = DATA_DICTIONARY;
const out: string[] = [
  '# Data dictionary',
  '',
  `Dataset \`${d.dataset_id}\` version ${d.dataset_version}. CRS ${d.crs} (longitude, latitude). Generated from \`src/core/dataDictionary.ts\` by \`npm run docs\`; do not edit by hand.`,
  '',
  'All generated features are simulated (`data_source: simulated`). Pipeline routes, electrical connections and service links are synthetic and are not verified real-world infrastructure.',
  '',
  '## Layers',
  '',
  '| Layer | File | Group | Feature types |',
  '|---|---|---|---|',
  ...LAYER_DEFINITIONS.map((l) => `| ${l.title} | \`data/${l.file}\` | ${LAYER_GROUPS.find((g) => g.id === l.group)?.title ?? l.group} | ${l.featureTypes.map((t) => `\`${t}\``).join(', ')} |`),
  '',
  '## Common properties (every feature)',
  '',
  ...table(d.common_properties),
  '',
  '## Feature types',
  '',
];
for (const ft of d.feature_types) {
  out.push(`### \`${ft.feature_type}\`: ${ft.label}`, '', `${ft.description} Layer \`${ft.layer}\`; geometry ${ft.geometry.join(' / ')}.`, '');
  if (ft.topology) out.push(`Topology: the line's first vertex must match \`${ft.topology.startField}\` and its last vertex \`${ft.topology.endField}\`.`, '');
  if (ft.properties.length) out.push(...table(ft.properties), '');
}
mkdirSync(join(import.meta.dirname, '..', 'docs'), { recursive: true });
writeFileSync(join(import.meta.dirname, '..', 'docs', 'DATA_DICTIONARY.md'), out.join('\n'));
console.log(`Wrote docs/DATA_DICTIONARY.md (${d.feature_types.length} feature types)`);
