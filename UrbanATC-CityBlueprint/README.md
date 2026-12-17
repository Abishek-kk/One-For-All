# Urban ATC — 2D City Blueprint

Navapura is a fictional, simulated city: a GIS dataset and an interactive 2D map viewer. They show the city's roads and traffic, water, electricity and waste infrastructure, and its important places, all in one coordinate system.

> **Simulated data.** Every feature carries `data_source: "simulated"`. The pipelines, cables, service connections and facilities are synthetic. They are not verified real-world infrastructure. Do not use them for planning, excavation or emergency response. The city sits over open sea in the Bay of Bengal (south-west corner at 81.2° E, 13.4° N) so that it can't be mistaken for a real place.

This project is independent of the Urban ATC mobile app, the admin website and the backend. It shares no code with them, and it contains no AI, LLM or agent logic.

## Stack

React 19, Vite 8, TypeScript, Tailwind CSS 4, Leaflet with React-Leaflet, GeoJSON (RFC 7946), Turf.js, JSZip. Vitest runs the validator tests and Playwright runs the browser checks.

## Run it

Requirements: Node.js 20.19+ or 22.12+ and npm.

```powershell
npm install
npm run dev        # http://localhost:5180
```

The viewer loads static GeoJSON from `data/`. It needs no backend, no database and no internet: there are no basemap tiles, and the city boundary is drawn as the land.

## Commands

| Command | What it does |
|---|---|
| `npm run dev` | Development server on port 5180 (serves `data/` at `/data`) |
| `npm run build` | Typecheck, then build a production bundle in `dist/` (copies `data/` into `dist/data`) |
| `npm run preview` | Serve the production build |
| `npm run generate` | Regenerate the whole city from its seed (deterministic, about 1 s) |
| `npm run validate` | Validate every layer and write `reports/validation-report.{json,md}`. Exits 1 on errors |
| `npm run data` | `generate`, then `validate` |
| `npm run export` | Zip `data/` and `reports/` into `exports/urbanatc-city-blueprint-v1.0.0.zip` |
| `npm run docs` | Regenerate `docs/DATA_DICTIONARY.md` from the data dictionary |
| `npm test` | Validator tests: the real dataset passes, and each injected fault is caught |
| `npm run screenshots` | Build the app first, then run the 18 browser end-to-end checks and capture `docs/screenshots/` |
| `npm run typecheck` | TypeScript only |

On Windows, run `npm test` from a path with an upper-case drive letter (`F:\...`). Vitest can fail to find its runner when the shell's working directory is spelled `f:\...`.

## Folder structure

```text
data/                     Authoritative dataset (GeoJSON, EPSG:4326) and metadata
  city/                   city-boundary, districts, land-use, water-bodies
  roads/                  road-segments, junctions, traffic-infrastructure
  water/                  water-pipelines, water-network-nodes, water-facilities, water-connections
  electricity/            power-lines, electricity-network-nodes, electricity-facilities, electricity-connections
  waste/                  waste-collection-points, waste-facilities, waste-routes
  facilities/             educational, healthcare, commercial, public, transport
  metadata/               city-metadata, layer-metadata, data-dictionary (JSON)
src/
  core/                   Shared by generator, CLI validator and browser: types, layer registry,
                          data dictionary (single source of truth), validator
  config/layerStyles.ts   Symbology per feature type, legend, map panes
  services/               Data source (replaceable by an API), search index, export, import
  hooks/                  Data loading, layer visibility, imported layers
  components/             map/, layers/, panels/, controls/, layout/
  pages/BlueprintPage.tsx The single application page
scripts/
  generate/               Seeded city generator (layout, roads, utilities, places, waste)
  validate.ts             CLI validation and report writer
  export.ts               Dataset ZIP export
  docs.ts                 Data-dictionary Markdown writer
  screenshots.ts          Browser end-to-end checks and screenshots
tests/                    Validator tests
reports/                  Latest validation report
docs/                     DATA_DICTIONARY.md and screenshots/
```

## Data model

- Each layer is one GeoJSON `FeatureCollection` in EPSG:4326 (longitude, latitude; 7 decimal places, about 1 cm).
- Every feature has `id`, `feature_type`, `name`, `district_id` and `data_source`, plus the properties for its type. See [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md).
- IDs are stable and readable, for example `RD-0123`, `JN-0042`, `WP-0310`, `TR-0201` and `HOS-02`.
- Relationships are stored as IDs, never as copies:
  - Road segments name their start and end junctions.
  - Pipes and cables name their start and end network nodes, which sit exactly on their end vertices.
  - Transformers name their feeder line and substation.
  - Buildings name their access road, water connection and power connection.
  - Waste routes name the collection points they serve.
- `layer-metadata.json` lists every layer's file, group, geometry types, feature types, counts and bounding box. `city-metadata.json` holds the extent, districts, generator seed and disclaimer.

### Dataset summary (v1.0.0)

The city is 12 × 9.6 km (113.6 km²), with 7 districts. It has 5,020 features in 23 layers (2.7 MB).

| Area | Contents |
|---|---|
| City | 1 boundary, 7 districts, 265 land-use parcels, 7 water bodies (river, lake, 2 ponds, 3 drains) |
| Roads and traffic | 547 road segments (286 km), 305 junctions. 173 traffic assets: 67 signals, 4 roundabouts, 7 bridges, 10 flyovers, 9 underpasses, 29 works zones, 39 monitoring points, 8 parking sites |
| Water | 542 pipe segments (268 km), 300 network nodes, 266 facilities (treatment plant, intake, 9 tanks, 4 pumping stations, 239 valves, 12 distribution points), 142 service connections |
| Electricity | 546 lines (transmission, sub-transmission, 11 kV overhead and underground, feeder links), 297 network nodes, 584 facilities (2 supply points, 11 substations, 507 transformers, 64 distribution points), 135 service connections, 93 normally-open points between feeders |
| Waste | 525 bins, 30 community collection points, 7 facilities (landfill, transfer, recycling and composting), 20 collection routes along the roads |
| Places | 36 education, 30 healthcare, 70 commercial, 46 public and 139 transport facilities |

The road, water and electricity networks are each one connected network.

## Using the viewer

- **Layers** (left): one toggle per group, with feature counts. Expand a group to switch individual layers or feature types. Dense point layers (junctions, valves, nodes, bins) appear from zoom 14 or 15.
- **Search** (top): search by name or ID, filtered by category (roads, districts, schools, colleges, universities, hospitals and clinics, hotels and restaurants, water pipelines and facilities, power lines and electricity facilities, waste facilities, public places). Searching for a road returns the whole road and highlights all of its segments.
- **Details** (right): click any feature to see its properties. Referenced IDs are links that jump to that feature.
- **Legend, scale, coordinates and attribution** appear on the map.
- **Valid ✓**: the full validation report, computed in the browser on the loaded data.
- **Export**: one layer as GeoJSON, the metadata, or the complete dataset as a ZIP.
- **Import**: a GeoJSON FeatureCollection is validated before it is used, including its geometry, EPSG:4326 coordinates, unique IDs and position inside the city. Invalid files are rejected with the reasons. Accepted layers are kept in the browser's local storage and never written into `data/`.

The data source sits behind `CityDataSource` in `src/services/dataSource.ts`. An API or PostGIS service can implement the same interface without changing the map.

## Validation

`npm run validate` runs 12 checks. Results go to `reports/` and are never silently dropped.

1. GeoJSON and geometry validity
2. Unique IDs
3. Containment in the city boundary
4. Required properties and allowed values
5. Typed references, including symmetric links
6. Road segment and junction topology
7. Water pipe and node topology
8. Electricity line and node topology
9. A single CRS
10. No duplicate geometries
11. Simulated provenance
12. Network connectivity (reported as a warning)

The latest run passed with 0 errors and 0 warnings.

## Adding or changing data

The generated files are outputs. Change the generator in `scripts/generate/` and run `npm run data`. Output is deterministic for a given seed.

To add a layer:

1. Add its definition (file, group, geometry and feature types) to `src/core/layerRegistry.ts`.
2. Add its feature types and properties to `src/core/dataDictionary.ts`.
3. Add its symbology to `src/config/layerStyles.ts`.
4. Produce the GeoJSON from a generator module, or place the file under `data/`.
5. Run `npm run data`, `npm run docs`, `npm test` and `npm run build`.

## Screenshots

These are in `docs/screenshots/` and are produced by `npm run screenshots`:

1. City overview
2. Roads and traffic
3. Water
4. Electricity
5. Waste
6. Important places
7. Districts
8. All layers in the city centre
9. Details panel for a hospital
10. Details panel for a pipeline
11. Details panel for a transformer
12. Validation report
13. Rejected import

`e2e-results.json` records the 18 browser checks.
