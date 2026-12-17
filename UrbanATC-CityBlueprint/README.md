# Urban ATC — 2D City Blueprint

Navapura is a fictional, simulated city dataset and interactive 2D GIS viewer. All generated assets are labelled `data_source: simulated`; they do not describe verified real-world roads, facilities, underground pipes, or electrical infrastructure. The dataset uses WGS84 longitude/latitude (EPSG:4326).

## Run the application

Requirements: Node.js 20.19+ or 22.12+ and npm.

```powershell
npm install
npm run dev
```

Open the Vite URL printed in the terminal (default `http://localhost:5180`). The interface loads its static GeoJSON directly from `data/`; no backend or database is required. The basemap uses OpenStreetMap tiles as visual context, while every simulated feature comes from the project’s own dataset.

## Commands

```powershell
npm run generate   # regenerate deterministic city data
npm run validate   # validate data and refresh reports/
npm run data       # generate then validate
npm run typecheck  # TypeScript check
npm run build      # production bundle in dist/
npm run preview    # preview production build on port 5181
npm test           # validation utility tests
```

The validation command exits nonzero on errors. Its machine-readable and Markdown summaries are written to `reports/validation-report.json` and `.md`.

## Project structure

```text
data/                 Authoritative GeoJSON and metadata
  city/               Boundary, districts, land use, water bodies
  roads/              Road segments, junctions, traffic assets
  water/              Pipelines, nodes, facilities, service connections
  electricity/        Power lines, nodes, facilities, service connections
  waste/              Collection points, facilities, routes
  facilities/         Education, health, commercial, public, transport
  metadata/           Dataset metadata, layer catalog, data dictionary
src/pages/             GIS workspace and feature inspection interface
src/core/              Shared types, layer model, validation and dictionary
src/services/          Static data source abstraction (replaceable by an API)
scripts/generate/      Seeded city and network generation
scripts/validate.ts    Dataset validation and report generation
reports/               Latest validation report
docs/screenshots/       Browser captures of the city and infrastructure views
tests/                 Validation tests
```

## Data model and layers

Each GeoJSON file is a standard `FeatureCollection`. Feature properties include stable `id`, `feature_type`, `name`, `district_id`, and provenance. Network relationships use feature IDs; for example, road endpoints reference junction IDs and utility lines reference network node IDs. The data dictionary in `data/metadata/data-dictionary.json` documents feature types, required properties, allowed values, and references. `layer-metadata.json` lists the path, geometry types, feature counts, bounding box, and display group for every layer.

The generator is deterministic (seed recorded in `city-metadata.json`). Edit its modules in `scripts/generate/`, then run `npm run data` to recreate data and update the validation report. Avoid editing generated GeoJSON by hand unless you also update metadata and rerun validation.

## Viewer capabilities

- Pan and zoom over the common city extent, with scale and live coordinate readout.
- Independent toggles for city context, districts, roads, utilities, waste, traffic, and facility groups.
- Search across feature properties; click any feature to inspect properties and coordinates.
- Filter search results by roads, districts, schools and colleges, healthcare, hotels, water, electricity, or waste categories.
- Export the complete dataset as a ZIP archive, or use the source GeoJSON files directly.
- Import GeoJSON FeatureCollections into the current browser session. Imports are temporary and are not added to the authoritative files; check that imported coordinates use EPSG:4326.
- Review or download the latest dataset validation report.

Screenshots captured from the running application: [city overview](docs/screenshots/city-map.png), [water](docs/screenshots/water-layer.png), [electricity](docs/screenshots/electricity-layer.png), [waste](docs/screenshots/waste-layer.png), and [validation panel](docs/screenshots/validation-view.png).

The static-file data source is isolated behind `CityDataSource` in `src/services/dataSource.ts`. A future API or PostGIS service can implement the same interface without changing map rendering.

## Validation

`npm run validate` checks GeoJSON and geometry validity, unique IDs, boundary containment, required properties, typed references, road/water/electricity topology, common CRS, duplicate geometries, simulated provenance, and connected utility/road networks. Validation issues are written to the report rather than being silently discarded.

## Adding a layer

1. Add the GeoJSON file beneath the appropriate `data/` folder.
2. Add its schema to `data/metadata/data-dictionary.json` and its entry to `data/metadata/layer-metadata.json` (or update the generator that writes the layer catalog).
3. Add a layer definition/group in `src/core/layerRegistry.ts` if its display group is new.
4. Run `npm run validate`, then `npm run typecheck` and `npm run build`.

