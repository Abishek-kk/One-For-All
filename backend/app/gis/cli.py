"""GIS data commands, run from the backend folder:

    python -m app.gis.cli fetch-osm                 download Chennai OSM layers (cached)
    python -m app.gis.cli generate-simulated        write the synthetic sample dataset
    python -m app.gis.cli import-geojson FILE --data-source SIMULATED
    python -m app.gis.cli import-places FILE
    python -m app.gis.cli load-demo                 import the OSM layers and simulated data

Area and box come from OSM_AREA_NAME / OSM_BBOX (see .env.example) unless given here.
"""

import argparse
import json
import sys
from pathlib import Path

from app.core.config import get_settings
from app.db.session import Database
from app.gis import importer, overpass, simulated, sources

BACKEND_DIR = Path(__file__).resolve().parents[2]
SIMULATED_FILE = Path("simulated") / "chennai_simulated_assets.geojson"


def _data_dir() -> Path:
    path = get_settings().GIS_DATA_DIR
    return path if path.is_absolute() else BACKEND_DIR / path


def _print(report: importer.ImportReport, label: str) -> None:
    summary = report.summary()
    print(f"{label}: {json.dumps(summary)}")
    for error in report.errors[:10]:
        print(f"  rejected #{error['index']} {error['ref']}: {error['reason']}")


def _load(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(prog="python -m app.gis.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch-osm", help="Download OSM layers for the area (cached)")
    fetch.add_argument("--area", default=settings.OSM_AREA_NAME)
    fetch.add_argument("--bbox", default=settings.OSM_BBOX)
    fetch.add_argument("--refresh", action="store_true", help="Download again, ignore cache")
    fetch.add_argument("--url", default=settings.OVERPASS_URL, help="Overpass interpreter URL")

    gen = commands.add_parser("generate-simulated", help="Write the synthetic sample dataset")
    gen.add_argument("--bbox", default=settings.OSM_BBOX)
    gen.add_argument("--seed", type=int, default=simulated.DEFAULT_SEED)
    gen.add_argument("--out", type=Path, default=None)

    imp = commands.add_parser("import-geojson", help="Import infrastructure assets")
    imp.add_argument("file", type=Path)
    imp.add_argument("--data-source", required=True)

    places = commands.add_parser("import-places", help="Import places (schools, hospitals...)")
    places.add_argument("file", type=Path)
    places.add_argument("--data-source", default=sources.OPENSTREETMAP)

    demo = commands.add_parser("load-demo", help="Import OSM layers and the simulated dataset")
    demo.add_argument("--area", default=settings.OSM_AREA_NAME)

    args = parser.parse_args(argv)
    data_dir = _data_dir()

    if args.command == "fetch-osm":
        bbox = overpass.BBox.parse(args.bbox)
        counts = overpass.download_area(
            args.area, bbox, data_dir, url=args.url, refresh=args.refresh
        )
        print(f"OpenStreetMap layers for {args.area} {bbox.as_list()}: {counts}")
        return 0

    if args.command == "generate-simulated":
        out = args.out or data_dir / SIMULATED_FILE
        out.parent.mkdir(parents=True, exist_ok=True)
        collection = simulated.generate(overpass.BBox.parse(args.bbox), seed=args.seed)
        out.write_text(json.dumps(collection, indent=1), encoding="utf-8")
        print(f"Wrote {len(collection['features'])} SIMULATED features to {out}")
        return 0

    database = Database.from_settings(settings)
    try:
        with database.session_factory() as session:
            if args.command == "import-geojson":
                report = importer.import_assets(
                    session, _load(args.file), data_source=args.data_source
                )
                _print(report, args.file.name)
            elif args.command == "import-places":
                report = importer.import_places(
                    session, _load(args.file), data_source=args.data_source
                )
                _print(report, args.file.name)
            elif args.command == "load-demo":
                area_dir = data_dir / "osm" / args.area
                for layer in ("roads", "intersections", "utilities"):
                    path = area_dir / f"{layer}.geojson"
                    report = importer.import_assets(
                        session, _load(path), data_source=sources.OPENSTREETMAP
                    )
                    _print(report, f"OSM {layer}")
                report = importer.import_places(session, _load(area_dir / "places.geojson"))
                _print(report, "OSM places")
                report = importer.import_assets(
                    session, _load(data_dir / SIMULATED_FILE), data_source=sources.SIMULATED
                )
                _print(report, "Simulated assets")
    finally:
        database.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
