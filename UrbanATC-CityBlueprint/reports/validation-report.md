# Validation report — urbanatc-city-blueprint 1.0.0

Validated: 2026-12-17T23:22:21.106Z  
Coordinate reference system: EPSG:4326  
Result: **PASSED** — 5020 features in 23 layers, 0 errors, 0 warnings

## Checks

| # | Check | Result | Errors | Warnings |
| - | ----- | ------ | -----: | -------: |
| 1 | Every GeoJSON file and geometry is valid | pass | 0 | 0 |
| 2 | Every feature has a unique ID | pass | 0 | 0 |
| 3 | Every feature lies within the city boundary | pass | 0 | 0 |
| 4 | Every feature has its required properties with valid values | pass | 0 | 0 |
| 5 | Every reference points to an existing feature of the right type | pass | 0 | 0 |
| 6 | Road segments connect to their junctions | pass | 0 | 0 |
| 7 | Water pipeline connections are valid | pass | 0 | 0 |
| 8 | Electricity network connections are valid | pass | 0 | 0 |
| 9 | All layers use the same coordinate reference system (EPSG:4326) | pass | 0 | 0 |
| 10 | No unintended duplicate features | pass | 0 | 0 |
| 11 | Every generated feature is labelled data_source: simulated | pass | 0 | 0 |
| 12 | Road, water and electricity networks are each one connected network | pass | 0 | 0 |

## Layers

| Layer | File | Features | Invalid features | Missing properties | Broken references | Duplicate IDs | Out of boundary | Duplicate features | Topology errors |
| ----- | ---- | -------: | ---------------: | -----------------: | ----------------: | ------------: | --------------: | -----------------: | --------------: |
| city-boundary | city/city-boundary.geojson | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| land-use | city/land-use.geojson | 265 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| water-bodies | city/water-bodies.geojson | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| districts | city/districts.geojson | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| road-segments | roads/road-segments.geojson | 547 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| junctions | roads/junctions.geojson | 305 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| traffic-infrastructure | roads/traffic-infrastructure.geojson | 173 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| water-pipelines | water/water-pipelines.geojson | 542 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| water-network-nodes | water/water-network-nodes.geojson | 300 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| water-facilities | water/water-facilities.geojson | 266 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| water-connections | water/water-connections.geojson | 142 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| power-lines | electricity/power-lines.geojson | 546 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| electricity-network-nodes | electricity/electricity-network-nodes.geojson | 297 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| electricity-facilities | electricity/electricity-facilities.geojson | 584 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| electricity-connections | electricity/electricity-connections.geojson | 135 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| waste-collection-points | waste/waste-collection-points.geojson | 555 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| waste-facilities | waste/waste-facilities.geojson | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| waste-routes | waste/waste-routes.geojson | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| educational-institutions | facilities/educational-institutions.geojson | 36 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| healthcare-facilities | facilities/healthcare-facilities.geojson | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| commercial-facilities | facilities/commercial-facilities.geojson | 70 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| public-facilities | facilities/public-facilities.geojson | 46 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| transport-facilities | facilities/transport-facilities.geojson | 139 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Issues

None.
