import { createReadStream, existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, extname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, type Plugin } from 'vite';

const ROOT_DIR = dirname(fileURLToPath(import.meta.url));
const DATA_DIR = resolve(ROOT_DIR, 'data');
const REPORT_DIR = resolve(ROOT_DIR, 'reports');

/**
 * Serve the dataset from ./data at /data/ during development and copy it into dist/data on build.
 * The dataset stays in its own folder, independent of the frontend source.
 */
function cityData(): Plugin {
  const types: Record<string, string> = { '.geojson': 'application/geo+json', '.json': 'application/json' };
  const walk = (dir: string): string[] =>
    readdirSync(dir).flatMap((name) => {
      const p = join(dir, name);
      return statSync(p).isDirectory() ? walk(p) : [p];
    });
  return {
    name: 'urbanatc-city-data',
    configureServer(server) {
      const serveFolder = (prefix: string, root: string) => server.middlewares.use(prefix, (req, res, next) => {
        const path = resolve(root, `.${decodeURIComponent((req.url ?? '/').split('?')[0])}`);
        if (!path.startsWith(root + sep) || !existsSync(path) || statSync(path).isDirectory()) return next();
        res.setHeader('Content-Type', types[extname(path)] ?? 'application/octet-stream');
        res.setHeader('Cache-Control', 'no-cache');
        createReadStream(path).pipe(res);
      });
      serveFolder('/data', DATA_DIR);
      serveFolder('/reports', REPORT_DIR);
    },
    generateBundle() {
      for (const file of walk(DATA_DIR)) {
        this.emitFile({ type: 'asset', fileName: `data/${relative(DATA_DIR, file).split(sep).join('/')}`, source: readFileSync(file) });
      }
      for (const file of walk(REPORT_DIR)) {
        this.emitFile({ type: 'asset', fileName: `reports/${relative(REPORT_DIR, file).split(sep).join('/')}`, source: readFileSync(file) });
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), cityData()],
  server: { port: 5180 },
  preview: { port: 5181 },
});
