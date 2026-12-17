# Data dictionary

Dataset `urbanatc-city-blueprint` version 1.0.0. CRS EPSG:4326 (longitude, latitude). Generated from `src/core/dataDictionary.ts` by `npm run docs`; do not edit by hand.

All generated features are simulated (`data_source: simulated`). Pipeline routes, electrical connections and service links are synthetic and are not verified real-world infrastructure.

## Layers

| Layer | File | Group | Feature types |
|---|---|---|---|
| City boundary | `data/city/city-boundary.geojson` | Master City Map | `city_boundary` |
| Land use | `data/city/land-use.geojson` | Master City Map | `land_use_parcel` |
| Water bodies and drainage | `data/city/water-bodies.geojson` | Master City Map | `river`, `lake`, `retention_pond`, `drainage_channel` |
| Districts | `data/city/districts.geojson` | Districts | `district` |
| Road segments | `data/roads/road-segments.geojson` | Roads | `road_segment` |
| Junctions | `data/roads/junctions.geojson` | Roads | `road_junction` |
| Traffic infrastructure | `data/roads/traffic-infrastructure.geojson` | Traffic Infrastructure | `traffic_signal`, `roundabout`, `bridge`, `flyover`, `underpass`, `road_construction`, `traffic_monitoring_point`, `parking_area` |
| Water pipelines | `data/water/water-pipelines.geojson` | Water Infrastructure | `water_pipeline` |
| Pipeline junctions | `data/water/water-network-nodes.geojson` | Water Infrastructure | `water_network_node` |
| Water facilities | `data/water/water-facilities.geojson` | Water Infrastructure | `water_treatment_plant`, `raw_water_intake`, `water_storage_tank`, `water_pumping_station`, `water_valve`, `water_distribution_point` |
| Water supply connections | `data/water/water-connections.geojson` | Water Infrastructure | `water_supply_connection` |
| Power lines and cables | `data/electricity/power-lines.geojson` | Electricity Infrastructure | `power_line` |
| Electrical network nodes | `data/electricity/electricity-network-nodes.geojson` | Electricity Infrastructure | `electricity_network_node` |
| Electricity facilities | `data/electricity/electricity-facilities.geojson` | Electricity Infrastructure | `power_supply_facility`, `substation`, `transformer`, `electricity_distribution_point` |
| Electricity service connections | `data/electricity/electricity-connections.geojson` | Electricity Infrastructure | `electricity_service_connection` |
| Waste collection points | `data/waste/waste-collection-points.geojson` | Waste Management | `waste_bin`, `community_collection_point` |
| Waste facilities | `data/waste/waste-facilities.geojson` | Waste Management | `waste_transfer_station`, `waste_processing_facility`, `recycling_centre`, `landfill` |
| Waste collection routes | `data/waste/waste-routes.geojson` | Waste Management | `waste_collection_route` |
| Educational institutions | `data/facilities/educational-institutions.geojson` | Educational Facilities | `school`, `college`, `university` |
| Healthcare facilities | `data/facilities/healthcare-facilities.geojson` | Healthcare Facilities | `hospital`, `clinic`, `primary_health_centre` |
| Commercial facilities | `data/facilities/commercial-facilities.geojson` | Commercial Facilities | `shopping_mall`, `market`, `hotel`, `restaurant` |
| Public facilities | `data/facilities/public-facilities.geojson` | Public Facilities | `park`, `government_office`, `police_station`, `fire_station`, `public_building` |
| Transport facilities | `data/facilities/transport-facilities.geojson` | Transport Facilities | `railway_line`, `railway_station`, `bus_station`, `bus_stop` |

## Common properties (every feature)

| Property | Type | Required | Description |
|---|---|---|---|
| `id` | string | yes | Unique, stable feature ID. Prefixes indicate the feature type (for example RD-, WP-, EDU-SCH-). |
| `feature_type` | string | yes | Feature type; one of the types in this dictionary. |
| `name` | string | yes | Human-readable name. |
| `district_id` | string | yes | District that contains the feature (its midpoint for lines). City-wide features use the city ID. References: `district`, `city_boundary`. |
| `data_source` | string | yes | Provenance. Every generated feature is "simulated". Allowed: `simulated`, `imported`, `surveyed`, `external`. |

## Feature types

### `city_boundary`: City boundary

Administrative boundary of the simulated city. Layer `city-boundary`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `city_code` | string | yes | Short city code. |
| `area_km2` | number | yes | Area inside the boundary. Unit: km². |
| `perimeter_km` | number | yes | Boundary length. Unit: km. |
| `population_simulated` | integer | yes | Simulated resident population. |

### `district`: District

Planning district. District polygons tile the city boundary without gaps or overlaps. Layer `districts`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `district_code` | string | yes | Short district code. |
| `district_type` | string | yes | Main function of the district. Allowed: `residential`, `commercial`, `industrial`, `educational`, `healthcare`, `central_business`, `public_infrastructure`. |
| `locality_name` | string | yes | Local name of the area. |
| `area_km2` | number | yes | District area. Unit: km². |
| `population_simulated` | integer | yes | Simulated resident population. |
| `description` | string | yes | Short description. |

### `land_use_parcel`: Land-use parcel

A city block (the land between roads) classified by its main use. Layer `land-use`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `land_use_class` | string | yes | Land-use class. Allowed: `residential_high_density`, `residential_low_density`, `mixed_use`, `commercial`, `central_business`, `industrial`, `institutional`, `healthcare`, `public_utility`, `government`, `park_recreation`, `riverfront_green`, `open_land`, `transport`. |
| `area_m2` | number | yes | Parcel area. Unit: m². |
| `block_ref` | string | yes | Grid cell reference of the block (column-row). |

### `river`: River

River channel polygon. Layer `water-bodies`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `width_m` | number | yes | Typical channel width. Unit: m. |
| `length_km` | number | yes | Length within the city. Unit: km. |
| `flow_direction` | string | yes | Direction of flow. |

### `lake`: Lake

Lake or large tank. Layer `water-bodies`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `area_m2` | number | yes | Surface area. Unit: m². |
| `max_depth_m` | number | yes | Maximum depth. Unit: m. |
| `use` | string | yes | Main use. |

### `retention_pond`: Stormwater retention pond

Pond that holds stormwater during heavy rain. Layer `water-bodies`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `area_m2` | number | yes | Surface area. Unit: m². |
| `capacity_m3` | number | yes | Storage capacity. Unit: m³. |

### `drainage_channel`: Drainage channel

Open stormwater drainage channel. Layer `water-bodies`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `channel_type` | string | yes | Construction. Allowed: `lined`, `unlined`. |
| `width_m` | number | yes | Channel width. Unit: m. |
| `length_m` | number | yes | Channel length. Unit: m. |
| `outfall_feature_id` | string | yes | Water body the channel drains into. References: `river`, `lake`. |

### `road_segment`: Road segment

Road centreline between two junctions. Its first and last vertices are the junction points. Layer `road-segments`; geometry LineString.

Topology: the line's first vertex must match `from_junction_id` and its last vertex `to_junction_id`.

| Property | Type | Required | Description |
|---|---|---|---|
| `road_id` | string | yes | ID of the named road this segment belongs to. |
| `category` | string | yes | Road category. Allowed: `national_highway`, `major_arterial`, `secondary`, `residential`, `service`, `local_street`. |
| `width_m` | number | yes | Carriageway width. Unit: m. |
| `lanes` | integer | yes | Total lane count (both directions). |
| `speed_limit_kmh` | integer | yes | Speed limit. Unit: km/h. |
| `surface` | string | yes | Surface material. Allowed: `asphalt`, `concrete`, `paver_block`. |
| `one_way` | boolean | yes | Whether traffic flows in one direction only. |
| `status` | string | yes | Current simulated status. Allowed: `open`, `under_maintenance`, `under_construction`, `closed`. |
| `from_junction_id` | string | yes | Junction at the first vertex. References: `road_junction`. |
| `to_junction_id` | string | yes | Junction at the last vertex. References: `road_junction`. |
| `length_m` | number | yes | Segment length. Unit: m. |
| `structure_ids` | string[] | yes | Bridges, flyovers and underpasses on this segment. References: `bridge`, `flyover`, `underpass`. |

### `road_junction`: Road junction

Node of the road network where segments meet. Layer `junctions`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `junction_type` | string | yes | Junction form. Allowed: `crossroads`, `t_junction`, `multi_leg`, `interchange`, `city_gateway`, `dead_end`. |
| `control_type` | string | yes | Traffic control. Allowed: `traffic_signal`, `roundabout`, `grade_separated`, `priority_give_way`, `none`. |
| `leg_count` | integer | yes | Number of road segments meeting here. |
| `connected_segment_ids` | string[] | yes | Road segments that start or end here. References: `road_segment`. |
| `connected_road_names` | string[] | yes | Names of the roads that meet here. |

### `traffic_signal`: Traffic signal

Signal installation controlling a junction. Layer `traffic-infrastructure`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `junction_id` | string | yes | Controlled junction. References: `road_junction`. |
| `signal_type` | string | yes | Control strategy. Allowed: `fixed_time`, `actuated`, `adaptive`. |
| `phase_count` | integer | yes | Number of signal phases. |
| `pedestrian_crossing` | boolean | yes | Pedestrian phase present. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `roundabout`: Roundabout

Roundabout at a junction. Layer `traffic-infrastructure`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `junction_id` | string | yes | Junction formed by the roundabout. References: `road_junction`. |
| `diameter_m` | number | yes | Inscribed circle diameter. Unit: m. |
| `circulating_lanes` | integer | yes | Lanes on the circulating carriageway. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `bridge`: Bridge

Road bridge. The line is the bridge deck along the road. Layer `traffic-infrastructure`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `road_segment_ids` | string[] | yes | Road segments carried by the bridge. References: `road_segment`. |
| `crosses_feature_id` | string | yes | Feature crossed. References: `river`, `railway_line`, `drainage_channel`. |
| `length_m` | number | yes | Bridge length. Unit: m. |
| `deck_width_m` | number | yes | Deck width. Unit: m. |
| `structure_type` | string | yes | Structural form. Allowed: `beam`, `box_girder`, `arch`, `cable_stayed`. |
| `year_built` | integer | yes | Year built. |
| `load_rating_tonnes` | number | yes | Maximum load rating. Unit: t. |
| `last_inspection` | date | yes | Date of the last structural inspection (YYYY-MM-DD). |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `flyover`: Flyover

Elevated road carrying a highway over a junction (grade separation). Layer `traffic-infrastructure`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `junction_id` | string | yes | Grade-separated junction. References: `road_junction`. |
| `road_segment_ids` | string[] | yes | Road segments carried by the flyover. References: `road_segment`. |
| `length_m` | number | yes | Length. Unit: m. |
| `lanes` | integer | yes | Lanes on the flyover. |
| `year_built` | integer | yes | Year built. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `underpass`: Underpass

Road passing under the railway. Layer `traffic-infrastructure`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `road_segment_ids` | string[] | yes | Road segments in the underpass. References: `road_segment`. |
| `crosses_feature_id` | string | yes | Feature passed under. References: `railway_line`. |
| `length_m` | number | yes | Length. Unit: m. |
| `clearance_m` | number | yes | Vertical clearance. Unit: m. |
| `flood_pump` | boolean | yes | Stormwater pump installed (underpasses flood in heavy rain). |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `road_construction`: Road construction

Active or planned road works on a segment. Layer `traffic-infrastructure`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `road_segment_id` | string | yes | Affected road segment. References: `road_segment`. |
| `work_type` | string | yes | Kind of work. Allowed: `resurfacing`, `widening`, `drainage_works`, `utility_works`, `junction_improvement`. |
| `executing_department` | string | yes | Department doing the work. Allowed: `roads_traffic`, `water`, `electricity`, `waste`. |
| `start_date` | date | yes | Start date (YYYY-MM-DD). |
| `expected_end_date` | date | yes | Expected completion date (YYYY-MM-DD). |
| `lane_closure` | string | yes | Traffic restriction. Allowed: `none`, `partial`, `full`. |
| `status` | string | yes | Works status. Allowed: `planned`, `in_progress`. |

### `traffic_monitoring_point`: Traffic monitoring point

Camera or counter that observes traffic. Layer `traffic-infrastructure`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `monitor_type` | string | yes | Device type. Allowed: `cctv_camera`, `vehicle_counter`, `speed_camera`. |
| `road_segment_id` | string | yes | Observed road segment. References: `road_segment`. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `parking_area`: Parking area

Off-street public parking. Layer `traffic-infrastructure`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `parking_type` | string | yes | Parking form. Allowed: `surface`, `multi_level`. |
| `capacity` | integer | yes | Number of car spaces. |
| `fee_required` | boolean | yes | Paid parking. |
| `access_road_segment_id` | string | yes | Road segment giving access. References: `road_segment`. |
| `area_m2` | number | yes | Footprint area. Unit: m². |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |

### `water_pipeline`: Water pipeline

Pipe between two network nodes (junctions or facilities). Layer `water-pipelines`; geometry LineString.

Topology: the line's first vertex must match `from_node_id` and its last vertex `to_node_id`.

| Property | Type | Required | Description |
|---|---|---|---|
| `pipeline_type` | string | yes | Role in the network. Allowed: `raw_water_main`, `treated_water_main`, `trunk_main`, `secondary_main`, `distribution_main`, `tank_connection`. |
| `diameter_mm` | integer | yes | Nominal diameter. Unit: mm. |
| `material` | string | yes | Pipe material. Allowed: `ductile_iron`, `mild_steel`, `prestressed_concrete`, `hdpe`, `upvc`, `cast_iron`. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `leak_reported`, `planned`. |
| `install_year` | integer | yes | Year laid. |
| `installation` | string | yes | How the pipe is laid. Allowed: `buried`, `bridge_attached`. |
| `from_node_id` | string | yes | Node at the first vertex. References: `water_network_node`, `water_treatment_plant`, `raw_water_intake`, `water_storage_tank`. |
| `to_node_id` | string | yes | Node at the last vertex. References: `water_network_node`, `water_treatment_plant`, `raw_water_intake`, `water_storage_tank`. |
| `connected_pipeline_ids` | string[] | yes | Pipelines sharing a node with this one. References: `water_pipeline` (symmetric). |
| `pressure_zone_id` | string | no | Storage tank whose pressure zone the pipe is in. References: `water_storage_tank`. |
| `along_road_segment_id` | string | no | Road segment the pipe runs beside. References: `road_segment`. |
| `length_m` | number | yes | Pipe length. Unit: m. |

### `water_network_node`: Pipeline junction

Point where pipelines meet or end. Layer `water-network-nodes`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `node_type` | string | yes | Junction (3+ pipes), connection (2 pipes) or end (1 pipe). Allowed: `junction`, `connection`, `end`. |
| `connected_pipeline_ids` | string[] | yes | Pipelines that start or end here. References: `water_pipeline`. |
| `pressure_zone_id` | string | no | Pressure zone. References: `water_storage_tank`. |

### `water_treatment_plant`: Water treatment plant

Plant treating raw river water for supply. Layer `water-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `capacity_mld` | number | yes | Treatment capacity. Unit: million litres/day. |
| `treatment_process` | string | yes | Treatment stages. |
| `raw_water_source_id` | string | yes | Water source. References: `river`, `lake`. |
| `connected_pipeline_ids` | string[] | yes | Pipelines that start or end at the plant. References: `water_pipeline`. |
| `area_m2` | number | yes | Site area. Unit: m². |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `raw_water_intake`: Raw water intake

Intake drawing raw water from the river. Layer `water-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `source_feature_id` | string | yes | Water body drawn from. References: `river`, `lake`. |
| `capacity_mld` | number | yes | Intake capacity. Unit: million litres/day. |
| `connected_pipeline_ids` | string[] | yes | Pipelines leaving the intake. References: `water_pipeline`. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `water_storage_tank`: Water storage tank

Service reservoir feeding one pressure zone. Layer `water-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `tank_type` | string | yes | Tank form. Allowed: `overhead_tank`, `ground_reservoir`. |
| `capacity_kl` | integer | yes | Storage capacity. Unit: kL. |
| `staging_height_m` | number | yes | Height of the tank floor above ground (0 for ground reservoirs). Unit: m. |
| `connected_pipeline_ids` | string[] | yes | Connection pipelines. References: `water_pipeline`. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `water_pumping_station`: Water pumping station

Booster pumping station on a trunk main. Layer `water-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `node_id` | string | yes | Network node where the station sits. References: `water_network_node`. |
| `connected_pipeline_ids` | string[] | yes | Pipelines at the station. References: `water_pipeline`. |
| `pump_count` | integer | yes | Installed pumps. |
| `capacity_mld` | number | yes | Pumping capacity. Unit: million litres/day. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `water_valve`: Water valve

Valve at a pipeline junction. Zone-boundary valves are normally closed. Layer `water-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `valve_type` | string | yes | Valve type. Allowed: `sluice_valve`, `butterfly_valve`, `air_release_valve`, `pressure_reducing_valve`, `zone_boundary_valve`. |
| `node_id` | string | yes | Network node where the valve sits. References: `water_network_node`. |
| `connected_pipeline_ids` | string[] | yes | Pipelines the valve controls. References: `water_pipeline`. |
| `diameter_mm` | integer | yes | Valve size. Unit: mm. |
| `normal_position` | string | yes | Normal operating position. Allowed: `open`, `closed`. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `water_distribution_point`: Water distribution point

Public standpost, water kiosk or tanker filling point. Layer `water-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `point_type` | string | yes | Kind of point. Allowed: `public_standpost`, `water_kiosk`, `tanker_filling_point`. |
| `daily_capacity_kl` | number | yes | Water dispensed per day. Unit: kL. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `water_supply_connection`: Water supply connection

Service pipe from a distribution pipeline to a consumer. Starts on the pipeline, ends at the consumer. Layer `water-connections`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `facility_id` | string | yes | Consumer facility supplied. References: any feature. |
| `pipeline_id` | string | yes | Pipeline the connection is tapped from. References: `water_pipeline`. |
| `connection_size_mm` | integer | yes | Service pipe size. Unit: mm. |
| `consumer_category` | string | yes | Consumer class. Allowed: `healthcare`, `institutional`, `commercial`, `industrial`, `public`, `water_utility`. |
| `metered` | boolean | yes | Metered connection. |
| `status` | string | yes | Operating status. Allowed: `active`, `disconnected`. |

### `power_line`: Power line / cable

Electrical circuit section between two nodes (substations, supply facilities or network nodes). Layer `power-lines`; geometry LineString.

Topology: the line's first vertex must match `from_node_id` and its last vertex `to_node_id`.

| Property | Type | Required | Description |
|---|---|---|---|
| `line_type` | string | yes | Role. Allowed: `transmission_line`, `sub_transmission_line`, `distribution_line`, `underground_cable`, `feeder_link`. |
| `voltage_kv` | number | yes | Nominal voltage. Unit: kV. |
| `voltage_category` | string | yes | Voltage class. Allowed: `extra_high_voltage`, `high_voltage`, `medium_voltage`. |
| `construction` | string | yes | Overhead line or underground cable. Allowed: `overhead`, `underground`. |
| `conductor` | string | yes | Conductor or cable specification. |
| `circuit_count` | integer | yes | Number of circuits. |
| `status` | string | yes | Operating status. Allowed: `energised`, `under_maintenance`, `de_energised`, `planned`. |
| `from_node_id` | string | yes | Node at the first vertex. References: `electricity_network_node`, `substation`, `power_supply_facility`. |
| `to_node_id` | string | yes | Node at the last vertex. References: `electricity_network_node`, `substation`, `power_supply_facility`. |
| `connected_line_ids` | string[] | yes | Lines sharing a node with this one. References: `power_line` (symmetric). |
| `source_substation_id` | string | yes | Facility that feeds this section. References: `substation`, `power_supply_facility`. |
| `feeder_id` | string | yes | Feeder or circuit name. |
| `along_road_segment_id` | string | no | Road segment the line runs beside. References: `road_segment`. |
| `length_m` | number | yes | Section length. Unit: m. |

### `electricity_network_node`: Electrical network node

11 kV network junction. Normally-open points separate feeders of different substations. Layer `electricity-network-nodes`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `node_type` | string | yes | Junction (3+ lines), connection (2) or end (1). Allowed: `junction`, `connection`, `end`. |
| `voltage_kv` | number | yes | Network voltage. Unit: kV. |
| `connected_line_ids` | string[] | yes | Lines that start or end here. References: `power_line`. |
| `normally_open_point` | boolean | yes | Switch kept open to separate two feeders. |
| `feeder_ids` | string[] | yes | Feeders meeting at this node. |

### `power_supply_facility`: Power supply facility

Where electricity enters the city network: grid supply point or generation. Layer `electricity-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `facility_type` | string | yes | Kind of facility. Allowed: `grid_supply_point`, `solar_power_plant`. |
| `capacity_mw` | number | yes | Capacity. Unit: MW. |
| `voltage_levels` | string | yes | Voltage levels handled. |
| `connected_line_ids` | string[] | yes | Lines that start or end here. References: `power_line`. |
| `area_m2` | number | yes | Site area. Unit: m². |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `substation`: Substation

Primary (110/33 kV) or distribution (33/11 kV) substation. Layer `electricity-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `substation_type` | string | yes | Level. Allowed: `primary_substation`, `distribution_substation`. |
| `voltage_ratio` | string | yes | Transformation ratio. |
| `capacity_mva` | number | yes | Installed capacity. Unit: MVA. |
| `upstream_facility_id` | string | yes | Facility feeding this substation. References: `substation`, `power_supply_facility`. |
| `connected_line_ids` | string[] | yes | Lines that start or end here. References: `power_line`. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `transformer`: Distribution transformer

11 kV / 415 V transformer on a distribution line. Layer `electricity-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `capacity_kva` | integer | yes | Rating. Unit: kVA. |
| `voltage_ratio` | string | yes | Transformation ratio. |
| `mounting` | string | yes | Mounting. Allowed: `pole_mounted`, `plinth_mounted`. |
| `connected_line_ids` | string[] | yes | Line the transformer is tapped from. References: `power_line`. |
| `substation_id` | string | yes | Distribution substation feeding the line. References: `substation`. |
| `install_year` | integer | yes | Year installed. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `electricity_distribution_point`: Electricity distribution point

Low-voltage feeder pillar served by a transformer. Layer `electricity-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `point_type` | string | yes | Kind of point. Allowed: `feeder_pillar`, `ring_main_unit`. |
| `transformer_id` | string | yes | Transformer feeding the point. References: `transformer`. |
| `outgoing_circuits` | integer | yes | Low-voltage circuits leaving the point. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_maintenance`, `faulty`, `planned`, `decommissioned`. |

### `electricity_service_connection`: Electricity service connection

Supply to a consumer: high-tension (11 kV) from a line, or low-tension (415 V) from a transformer. Layer `electricity-connections`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `facility_id` | string | yes | Consumer facility supplied. References: any feature. |
| `supply_type` | string | yes | Supply voltage class. Allowed: `ht_11kv`, `lt_415v`. |
| `line_id` | string | no | Line tapped (HT supply). References: `power_line`. |
| `transformer_id` | string | no | Transformer supplying (LT supply). References: `transformer`. |
| `substation_id` | string | yes | Distribution substation upstream. References: `substation`. |
| `sanctioned_load_kw` | number | yes | Sanctioned load. Unit: kW. |
| `backup_power` | boolean | yes | Consumer has backup generation. |
| `status` | string | yes | Operating status. Allowed: `active`, `disconnected`. |

### `waste_bin`: Public waste bin

Street-side public bin. Layer `waste-collection-points`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `bin_type` | string | yes | Bin type. Allowed: `litter_bin`, `twin_bin_wet_dry`, `smart_bin`. |
| `capacity_l` | integer | yes | Volume. Unit: L. |
| `road_segment_id` | string | yes | Road segment the bin stands on. References: `road_segment`. |
| `collection_route_id` | string | yes | Route that empties the bin. References: `waste_collection_route`. |
| `collection_frequency` | string | yes | How often it is emptied. |
| `status` | string | yes | Condition. Allowed: `in_service`, `damaged`, `overflow_reported`. |

### `community_collection_point`: Community collection point

Neighbourhood point with large containers. Layer `waste-collection-points`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `capacity_m3` | number | yes | Total container volume. Unit: m³. |
| `container_count` | integer | yes | Number of containers. |
| `waste_streams` | string[] | yes | Streams accepted. |
| `road_segment_id` | string | yes | Road segment giving access. References: `road_segment`. |
| `collection_route_id` | string | yes | Route that serves the point. References: `waste_collection_route`. |
| `status` | string | yes | Condition. Allowed: `in_service`, `damaged`, `overflow_reported`. |

### `waste_transfer_station`: Waste transfer station

Where collection vehicles unload into bulk haulers. Layer `waste-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `capacity_tpd` | number | yes | Throughput. Unit: tonnes/day. |

### `waste_processing_facility`: Waste processing facility

Composting and material recovery plant. Layer `waste-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `process_type` | string | yes | Processes. |
| `capacity_tpd` | number | yes | Capacity. Unit: tonnes/day. |

### `recycling_centre`: Recycling centre

Drop-off and sorting centre for recyclables. Layer `waste-facilities`; geometry Point / Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `materials` | string[] | yes | Materials accepted. |
| `capacity_tpd` | number | yes | Capacity. Unit: tonnes/day. |

### `landfill`: Landfill

Engineered landfill for residual waste. Layer `waste-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `total_capacity_tonnes` | number | yes | Design capacity. Unit: t. |
| `remaining_capacity_pct` | number | yes | Capacity remaining. Unit: %. |
| `lined` | boolean | yes | Engineered liner present. |

### `waste_collection_route`: Waste collection route

Vehicle route along road segments, from and back to a waste facility. Layer `waste-routes`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `route_type` | string | yes | Route kind. Allowed: `primary_collection`, `transfer_haul`. |
| `vehicle_type` | string | yes | Vehicle used. |
| `schedule_days` | string[] | yes | Days of operation. |
| `start_time` | string | yes | Start time (HH:MM). |
| `shift` | string | yes | Shift. Allowed: `morning`, `afternoon`, `night`. |
| `start_facility_id` | string | yes | Facility where the route starts. References: `waste_transfer_station`, `waste_processing_facility`, `recycling_centre`, `landfill`. |
| `end_facility_id` | string | yes | Facility where the route ends. References: `waste_transfer_station`, `waste_processing_facility`, `recycling_centre`, `landfill`. |
| `served_point_ids` | string[] | yes | Collection points served, in visiting order. References: `waste_bin`, `community_collection_point`. |
| `road_segment_ids` | string[] | yes | Road segments travelled (each listed once, in first-visit order). References: `road_segment`. |
| `district_ids` | string[] | yes | Districts the route passes through. References: `district`. |
| `stop_count` | integer | yes | Number of collection stops. |
| `length_km` | number | yes | Route length. Unit: km. |
| `status` | string | yes | Operating status. Allowed: `active`, `suspended`. |

### `school`: School

Primary, secondary or higher-secondary school. Layer `educational-institutions`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `school_level` | string | yes | Level. Allowed: `primary`, `secondary`, `higher_secondary`. |
| `management` | string | yes | Management. Allowed: `government`, `aided`, `private`. |
| `student_capacity` | integer | yes | Enrolment capacity. |

### `college`: College

College campus. Layer `educational-institutions`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `college_type` | string | yes | Type. Allowed: `arts_and_science`, `engineering`, `polytechnic`, `womens_college`. |
| `student_capacity` | integer | yes | Enrolment capacity. |
| `affiliated_university_id` | string | yes | University the college is affiliated to. References: `university`. |

### `university`: University

University campus. Layer `educational-institutions`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `university_type` | string | yes | Type. Allowed: `state_university`, `technical_university`. |
| `student_capacity` | integer | yes | Enrolment capacity. |
| `faculty_count` | integer | yes | Number of faculties. |

### `hospital`: Hospital

Hospital campus. Layer `healthcare-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `hospital_type` | string | yes | Type. Allowed: `general`, `multi_speciality`, `medical_college_hospital`, `community`, `industrial_workers`. |
| `beds` | integer | yes | Inpatient beds. |
| `emergency_services` | boolean | yes | 24-hour emergency department. |
| `trauma_centre` | boolean | yes | Trauma centre. |
| `ambulance_count` | integer | yes | Ambulances based here. |

### `clinic`: Clinic

Outpatient clinic. Layer `healthcare-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `clinic_type` | string | yes | Type. Allowed: `general_practice`, `dental`, `maternity`, `diagnostic_centre`, `paediatric`. |
| `operating_hours` | string | yes | Opening hours. |

### `primary_health_centre`: Primary health centre

Public primary health centre. Layer `healthcare-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `beds` | integer | yes | Observation beds. |
| `catchment_population` | integer | yes | Population served. |
| `operating_hours` | string | yes | Opening hours. |

### `shopping_mall`: Shopping mall

Enclosed shopping centre. Layer `commercial-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `floors` | integer | yes | Floors. |
| `shop_count` | integer | yes | Shops. |
| `parking_capacity` | integer | yes | Parking spaces. |

### `market`: Market

Public market. Layer `commercial-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `market_type` | string | yes | Type. Allowed: `vegetable`, `wholesale`, `fish`, `general`. |
| `stall_count` | integer | yes | Stalls. |

### `hotel`: Hotel

Hotel. Layer `commercial-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `star_rating` | integer | yes | Star rating (1-5). |
| `rooms` | integer | yes | Rooms. |

### `restaurant`: Restaurant

Restaurant. Layer `commercial-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `cuisine` | string | yes | Cuisine. |
| `seating_capacity` | integer | yes | Seats. |

### `park`: Park

Public park or green space. Layer `public-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `park_type` | string | yes | Type. Allowed: `city_park`, `neighbourhood_park`, `lake_park`, `riverfront_park`. |
| `amenities` | string[] | yes | Amenities. |

### `government_office`: Government office

Government or municipal office. Layer `public-facilities`; geometry Point / Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `office_type` | string | yes | Office. Allowed: `city_hall`, `district_collectorate`, `water_department`, `electricity_department`, `roads_department`, `waste_department`, `revenue_office`, `courts`. |

### `police_station`: Police station

Police station. Layer `public-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `station_type` | string | yes | Type. Allowed: `police_station`, `traffic_police_station`. |
| `jurisdiction_district_id` | string | yes | District policed. References: `district`. |

### `fire_station`: Fire station

Fire and rescue station. Layer `public-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `fire_engine_count` | integer | yes | Fire engines. |
| `response_radius_km` | number | yes | Target response radius. Unit: km. |

### `public_building`: Public building

Library, post office, community hall or stadium. Layer `public-facilities`; geometry Point / Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `building_type` | string | yes | Type. Allowed: `library`, `post_office`, `community_hall`, `stadium`. |

### `railway_line`: Railway line

Railway track centreline. Layer `transport-facilities`; geometry LineString.

| Property | Type | Required | Description |
|---|---|---|---|
| `track_count` | integer | yes | Tracks. |
| `gauge` | string | yes | Track gauge. |
| `electrified` | boolean | yes | Electrified. |
| `length_km` | number | yes | Length in the city. Unit: km. |
| `station_ids` | string[] | yes | Stations on the line, west to east. References: `railway_station`. |

### `railway_station`: Railway station

Railway station. Layer `transport-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `station_code` | string | yes | Station code. |
| `platform_count` | integer | yes | Platforms. |
| `railway_line_id` | string | yes | Line served. References: `railway_line`. |
| `daily_footfall` | integer | yes | Passengers per day. |

### `bus_station`: Bus station

Bus terminal or depot. Layer `transport-facilities`; geometry Polygon.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `area_m2` | number | no | Footprint area (polygon features). Unit: m². |
| `bay_count` | integer | yes | Bus bays. |
| `daily_departures` | integer | yes | Departures per day. |

### `bus_stop`: Bus stop

Kerbside bus stop. Layer `transport-facilities`; geometry Point.

| Property | Type | Required | Description |
|---|---|---|---|
| `category` | string | yes | Facility category shown to users (for example "Hospital"). |
| `address` | string | yes | Simulated street address: access road and district. |
| `access_road_segment_id` | string | yes | Nearest road segment, used for site access. References: `road_segment`. |
| `access_road_name` | string | yes | Name of the access road. |
| `access_distance_m` | number | yes | Distance from the facility to the access road centreline. Unit: m. |
| `status` | string | yes | Operating status. Allowed: `operational`, `under_construction`, `temporarily_closed`. |
| `shelter` | boolean | yes | Shelter present. |
| `route_numbers` | string[] | yes | Bus routes stopping here. |
