/**
 * Data dictionary: every feature type in the dataset, its geometry and its properties.
 *
 * This is the single source of truth. The generator writes it to
 * `data/metadata/data-dictionary.json`; the validator checks every feature against that JSON
 * (required properties, types, allowed values, references between features, network topology).
 */
import { DATASET_ID, DATASET_VERSION } from './layerRegistry';
import type { DataDictionary, FeatureTypeDefinition, PropertyDefinition, PropertyType } from './types';

type Extra = Partial<Omit<PropertyDefinition, 'name' | 'type' | 'description'>>;

const req = (name: string, type: PropertyType, description: string, extra: Extra = {}): PropertyDefinition => ({
  name, type, required: true, description, ...extra,
});
const opt = (name: string, type: PropertyType, description: string, extra: Extra = {}): PropertyDefinition => ({
  name, type, required: false, description, ...extra,
});
const ref = (name: string, references: string[] | '*', description: string, extra: Extra = {}): PropertyDefinition => ({
  name, type: 'string', required: true, description, references, ...extra,
});
const refs = (name: string, references: string[] | '*', description: string, extra: Extra = {}): PropertyDefinition => ({
  name, type: 'string[]', required: true, description, references, ...extra,
});

/* Shared enumerations ------------------------------------------------------------------------ */

const FACILITY_STATUS = ['operational', 'under_construction', 'temporarily_closed'];
const ASSET_STATUS = ['operational', 'under_maintenance', 'faulty', 'planned', 'decommissioned'];
const PIPE_STATUS = ['operational', 'under_maintenance', 'leak_reported', 'planned'];
const LINE_STATUS = ['energised', 'under_maintenance', 'de_energised', 'planned'];
const WATER_NODE_TYPES = ['water_network_node', 'water_treatment_plant', 'raw_water_intake', 'water_storage_tank'];
const POWER_NODE_TYPES = ['electricity_network_node', 'substation', 'power_supply_facility'];
const WASTE_FACILITY_TYPES = ['waste_transfer_station', 'waste_processing_facility', 'recycling_centre', 'landfill'];
const STRUCTURE_TYPES = ['bridge', 'flyover', 'underpass'];

/** Properties every place-like facility shares. */
function facilityProps(polygonCapable: boolean): PropertyDefinition[] {
  const p = [
    req('category', 'string', 'Facility category shown to users (for example "Hospital").'),
    req('address', 'string', 'Simulated street address: access road and district.'),
    ref('access_road_segment_id', ['road_segment'], 'Nearest road segment, used for site access.'),
    req('access_road_name', 'string', 'Name of the access road.'),
    req('access_distance_m', 'number', 'Distance from the facility to the access road centreline.', { unit: 'm' }),
    req('status', 'string', 'Operating status.', { enum: FACILITY_STATUS }),
  ];
  if (polygonCapable) p.push(opt('area_m2', 'number', 'Footprint area (polygon features).', { unit: 'm²' }));
  return p;
}

const COMMON: PropertyDefinition[] = [
  req('id', 'string', 'Unique, stable feature ID. Prefixes indicate the feature type (for example RD-, WP-, EDU-SCH-).'),
  req('feature_type', 'string', 'Feature type; one of the types in this dictionary.'),
  req('name', 'string', 'Human-readable name.'),
  ref('district_id', ['district', 'city_boundary'], 'District that contains the feature (its midpoint for lines). City-wide features use the city ID.'),
  req('data_source', 'string', 'Provenance. Every generated feature is "simulated".', { enum: ['simulated', 'imported', 'surveyed', 'external'] }),
];

const FEATURE_TYPES: FeatureTypeDefinition[] = [
  /* City ------------------------------------------------------------------------------------- */
  {
    feature_type: 'city_boundary', label: 'City boundary', layer: 'city-boundary', geometry: ['Polygon'],
    description: 'Administrative boundary of the simulated city.',
    properties: [
      req('city_code', 'string', 'Short city code.'),
      req('area_km2', 'number', 'Area inside the boundary.', { unit: 'km²' }),
      req('perimeter_km', 'number', 'Boundary length.', { unit: 'km' }),
      req('population_simulated', 'integer', 'Simulated resident population.'),
    ],
  },
  {
    feature_type: 'district', label: 'District', layer: 'districts', geometry: ['Polygon'],
    description: 'Planning district. District polygons tile the city boundary without gaps or overlaps.',
    properties: [
      req('district_code', 'string', 'Short district code.'),
      req('district_type', 'string', 'Main function of the district.', {
        enum: ['residential', 'commercial', 'industrial', 'educational', 'healthcare', 'central_business', 'public_infrastructure'],
      }),
      req('locality_name', 'string', 'Local name of the area.'),
      req('area_km2', 'number', 'District area.', { unit: 'km²' }),
      req('population_simulated', 'integer', 'Simulated resident population.'),
      req('description', 'string', 'Short description.'),
    ],
  },
  {
    feature_type: 'land_use_parcel', label: 'Land-use parcel', layer: 'land-use', geometry: ['Polygon'],
    description: 'A city block (the land between roads) classified by its main use.',
    properties: [
      req('land_use_class', 'string', 'Land-use class.', {
        enum: [
          'residential_high_density', 'residential_low_density', 'mixed_use', 'commercial', 'central_business',
          'industrial', 'institutional', 'healthcare', 'public_utility', 'government', 'park_recreation',
          'riverfront_green', 'open_land', 'transport',
        ],
      }),
      req('area_m2', 'number', 'Parcel area.', { unit: 'm²' }),
      req('block_ref', 'string', 'Grid cell reference of the block (column-row).'),
    ],
  },
  {
    feature_type: 'river', label: 'River', layer: 'water-bodies', geometry: ['Polygon'],
    description: 'River channel polygon.',
    properties: [
      req('width_m', 'number', 'Typical channel width.', { unit: 'm' }),
      req('length_km', 'number', 'Length within the city.', { unit: 'km' }),
      req('flow_direction', 'string', 'Direction of flow.'),
    ],
  },
  {
    feature_type: 'lake', label: 'Lake', layer: 'water-bodies', geometry: ['Polygon'],
    description: 'Lake or large tank.',
    properties: [
      req('area_m2', 'number', 'Surface area.', { unit: 'm²' }),
      req('max_depth_m', 'number', 'Maximum depth.', { unit: 'm' }),
      req('use', 'string', 'Main use.'),
    ],
  },
  {
    feature_type: 'retention_pond', label: 'Stormwater retention pond', layer: 'water-bodies', geometry: ['Polygon'],
    description: 'Pond that holds stormwater during heavy rain.',
    properties: [
      req('area_m2', 'number', 'Surface area.', { unit: 'm²' }),
      req('capacity_m3', 'number', 'Storage capacity.', { unit: 'm³' }),
    ],
  },
  {
    feature_type: 'drainage_channel', label: 'Drainage channel', layer: 'water-bodies', geometry: ['LineString'],
    description: 'Open stormwater drainage channel.',
    properties: [
      req('channel_type', 'string', 'Construction.', { enum: ['lined', 'unlined'] }),
      req('width_m', 'number', 'Channel width.', { unit: 'm' }),
      req('length_m', 'number', 'Channel length.', { unit: 'm' }),
      ref('outfall_feature_id', ['river', 'lake'], 'Water body the channel drains into.'),
    ],
  },

  /* Roads and traffic ------------------------------------------------------------------------ */
  {
    feature_type: 'road_segment', label: 'Road segment', layer: 'road-segments', geometry: ['LineString'],
    description: 'Road centreline between two junctions. Its first and last vertices are the junction points.',
    topology: { startField: 'from_junction_id', endField: 'to_junction_id', nodeListField: 'connected_segment_ids' },
    properties: [
      req('road_id', 'string', 'ID of the named road this segment belongs to.'),
      req('category', 'string', 'Road category.', {
        enum: ['national_highway', 'major_arterial', 'secondary', 'residential', 'service', 'local_street'],
      }),
      req('width_m', 'number', 'Carriageway width.', { unit: 'm' }),
      req('lanes', 'integer', 'Total lane count (both directions).'),
      req('speed_limit_kmh', 'integer', 'Speed limit.', { unit: 'km/h' }),
      req('surface', 'string', 'Surface material.', { enum: ['asphalt', 'concrete', 'paver_block'] }),
      req('one_way', 'boolean', 'Whether traffic flows in one direction only.'),
      req('status', 'string', 'Current simulated status.', { enum: ['open', 'under_maintenance', 'under_construction', 'closed'] }),
      ref('from_junction_id', ['road_junction'], 'Junction at the first vertex.'),
      ref('to_junction_id', ['road_junction'], 'Junction at the last vertex.'),
      req('length_m', 'number', 'Segment length.', { unit: 'm' }),
      refs('structure_ids', STRUCTURE_TYPES, 'Bridges, flyovers and underpasses on this segment.'),
    ],
  },
  {
    feature_type: 'road_junction', label: 'Road junction', layer: 'junctions', geometry: ['Point'],
    description: 'Node of the road network where segments meet.',
    properties: [
      req('junction_type', 'string', 'Junction form.', {
        enum: ['crossroads', 't_junction', 'multi_leg', 'interchange', 'city_gateway', 'dead_end'],
      }),
      req('control_type', 'string', 'Traffic control.', {
        enum: ['traffic_signal', 'roundabout', 'grade_separated', 'priority_give_way', 'none'],
      }),
      req('leg_count', 'integer', 'Number of road segments meeting here.'),
      refs('connected_segment_ids', ['road_segment'], 'Road segments that start or end here.'),
      req('connected_road_names', 'string[]', 'Names of the roads that meet here.'),
    ],
  },
  {
    feature_type: 'traffic_signal', label: 'Traffic signal', layer: 'traffic-infrastructure', geometry: ['Point'],
    description: 'Signal installation controlling a junction.',
    properties: [
      ref('junction_id', ['road_junction'], 'Controlled junction.'),
      req('signal_type', 'string', 'Control strategy.', { enum: ['fixed_time', 'actuated', 'adaptive'] }),
      req('phase_count', 'integer', 'Number of signal phases.'),
      req('pedestrian_crossing', 'boolean', 'Pedestrian phase present.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'roundabout', label: 'Roundabout', layer: 'traffic-infrastructure', geometry: ['Point'],
    description: 'Roundabout at a junction.',
    properties: [
      ref('junction_id', ['road_junction'], 'Junction formed by the roundabout.'),
      req('diameter_m', 'number', 'Inscribed circle diameter.', { unit: 'm' }),
      req('circulating_lanes', 'integer', 'Lanes on the circulating carriageway.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'bridge', label: 'Bridge', layer: 'traffic-infrastructure', geometry: ['LineString'],
    description: 'Road bridge. The line is the bridge deck along the road.',
    properties: [
      refs('road_segment_ids', ['road_segment'], 'Road segments carried by the bridge.'),
      ref('crosses_feature_id', ['river', 'railway_line', 'drainage_channel'], 'Feature crossed.'),
      req('length_m', 'number', 'Bridge length.', { unit: 'm' }),
      req('deck_width_m', 'number', 'Deck width.', { unit: 'm' }),
      req('structure_type', 'string', 'Structural form.', { enum: ['beam', 'box_girder', 'arch', 'cable_stayed'] }),
      req('year_built', 'integer', 'Year built.'),
      req('load_rating_tonnes', 'number', 'Maximum load rating.', { unit: 't' }),
      req('last_inspection', 'date', 'Date of the last structural inspection (YYYY-MM-DD).'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'flyover', label: 'Flyover', layer: 'traffic-infrastructure', geometry: ['LineString'],
    description: 'Elevated road carrying a highway over a junction (grade separation).',
    properties: [
      ref('junction_id', ['road_junction'], 'Grade-separated junction.'),
      refs('road_segment_ids', ['road_segment'], 'Road segments carried by the flyover.'),
      req('length_m', 'number', 'Length.', { unit: 'm' }),
      req('lanes', 'integer', 'Lanes on the flyover.'),
      req('year_built', 'integer', 'Year built.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'underpass', label: 'Underpass', layer: 'traffic-infrastructure', geometry: ['LineString'],
    description: 'Road passing under the railway.',
    properties: [
      refs('road_segment_ids', ['road_segment'], 'Road segments in the underpass.'),
      ref('crosses_feature_id', ['railway_line'], 'Feature passed under.'),
      req('length_m', 'number', 'Length.', { unit: 'm' }),
      req('clearance_m', 'number', 'Vertical clearance.', { unit: 'm' }),
      req('flood_pump', 'boolean', 'Stormwater pump installed (underpasses flood in heavy rain).'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'road_construction', label: 'Road construction', layer: 'traffic-infrastructure', geometry: ['Point'],
    description: 'Active or planned road works on a segment.',
    properties: [
      ref('road_segment_id', ['road_segment'], 'Affected road segment.'),
      req('work_type', 'string', 'Kind of work.', { enum: ['resurfacing', 'widening', 'drainage_works', 'utility_works', 'junction_improvement'] }),
      req('executing_department', 'string', 'Department doing the work.', { enum: ['roads_traffic', 'water', 'electricity', 'waste'] }),
      req('start_date', 'date', 'Start date (YYYY-MM-DD).'),
      req('expected_end_date', 'date', 'Expected completion date (YYYY-MM-DD).'),
      req('lane_closure', 'string', 'Traffic restriction.', { enum: ['none', 'partial', 'full'] }),
      req('status', 'string', 'Works status.', { enum: ['planned', 'in_progress'] }),
    ],
  },
  {
    feature_type: 'traffic_monitoring_point', label: 'Traffic monitoring point', layer: 'traffic-infrastructure', geometry: ['Point'],
    description: 'Camera or counter that observes traffic.',
    properties: [
      req('monitor_type', 'string', 'Device type.', { enum: ['cctv_camera', 'vehicle_counter', 'speed_camera'] }),
      ref('road_segment_id', ['road_segment'], 'Observed road segment.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'parking_area', label: 'Parking area', layer: 'traffic-infrastructure', geometry: ['Polygon'],
    description: 'Off-street public parking.',
    properties: [
      req('parking_type', 'string', 'Parking form.', { enum: ['surface', 'multi_level'] }),
      req('capacity', 'integer', 'Number of car spaces.'),
      req('fee_required', 'boolean', 'Paid parking.'),
      ref('access_road_segment_id', ['road_segment'], 'Road segment giving access.'),
      req('area_m2', 'number', 'Footprint area.', { unit: 'm²' }),
      req('status', 'string', 'Operating status.', { enum: FACILITY_STATUS }),
    ],
  },

  /* Water ------------------------------------------------------------------------------------ */
  {
    feature_type: 'water_pipeline', label: 'Water pipeline', layer: 'water-pipelines', geometry: ['LineString'],
    description: 'Pipe between two network nodes (junctions or facilities).',
    topology: { startField: 'from_node_id', endField: 'to_node_id', nodeListField: 'connected_pipeline_ids' },
    properties: [
      req('pipeline_type', 'string', 'Role in the network.', {
        enum: ['raw_water_main', 'treated_water_main', 'trunk_main', 'secondary_main', 'distribution_main', 'tank_connection'],
      }),
      req('diameter_mm', 'integer', 'Nominal diameter.', { unit: 'mm' }),
      req('material', 'string', 'Pipe material.', {
        enum: ['ductile_iron', 'mild_steel', 'prestressed_concrete', 'hdpe', 'upvc', 'cast_iron'],
      }),
      req('status', 'string', 'Operating status.', { enum: PIPE_STATUS }),
      req('install_year', 'integer', 'Year laid.'),
      req('installation', 'string', 'How the pipe is laid.', { enum: ['buried', 'bridge_attached'] }),
      ref('from_node_id', WATER_NODE_TYPES, 'Node at the first vertex.'),
      ref('to_node_id', WATER_NODE_TYPES, 'Node at the last vertex.'),
      refs('connected_pipeline_ids', ['water_pipeline'], 'Pipelines sharing a node with this one.', { symmetric: true }),
      opt('pressure_zone_id', 'string', 'Storage tank whose pressure zone the pipe is in.', { references: ['water_storage_tank'] }),
      opt('along_road_segment_id', 'string', 'Road segment the pipe runs beside.', { references: ['road_segment'] }),
      req('length_m', 'number', 'Pipe length.', { unit: 'm' }),
    ],
  },
  {
    feature_type: 'water_network_node', label: 'Pipeline junction', layer: 'water-network-nodes', geometry: ['Point'],
    description: 'Point where pipelines meet or end.',
    properties: [
      req('node_type', 'string', 'Junction (3+ pipes), connection (2 pipes) or end (1 pipe).', { enum: ['junction', 'connection', 'end'] }),
      refs('connected_pipeline_ids', ['water_pipeline'], 'Pipelines that start or end here.'),
      opt('pressure_zone_id', 'string', 'Pressure zone.', { references: ['water_storage_tank'] }),
    ],
  },
  {
    feature_type: 'water_treatment_plant', label: 'Water treatment plant', layer: 'water-facilities', geometry: ['Polygon'],
    description: 'Plant treating raw river water for supply.',
    properties: [
      req('capacity_mld', 'number', 'Treatment capacity.', { unit: 'million litres/day' }),
      req('treatment_process', 'string', 'Treatment stages.'),
      ref('raw_water_source_id', ['river', 'lake'], 'Water source.'),
      refs('connected_pipeline_ids', ['water_pipeline'], 'Pipelines that start or end at the plant.'),
      req('area_m2', 'number', 'Site area.', { unit: 'm²' }),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'raw_water_intake', label: 'Raw water intake', layer: 'water-facilities', geometry: ['Point'],
    description: 'Intake drawing raw water from the river.',
    properties: [
      ref('source_feature_id', ['river', 'lake'], 'Water body drawn from.'),
      req('capacity_mld', 'number', 'Intake capacity.', { unit: 'million litres/day' }),
      refs('connected_pipeline_ids', ['water_pipeline'], 'Pipelines leaving the intake.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'water_storage_tank', label: 'Water storage tank', layer: 'water-facilities', geometry: ['Point'],
    description: 'Service reservoir feeding one pressure zone.',
    properties: [
      req('tank_type', 'string', 'Tank form.', { enum: ['overhead_tank', 'ground_reservoir'] }),
      req('capacity_kl', 'integer', 'Storage capacity.', { unit: 'kL' }),
      req('staging_height_m', 'number', 'Height of the tank floor above ground (0 for ground reservoirs).', { unit: 'm' }),
      refs('connected_pipeline_ids', ['water_pipeline'], 'Connection pipelines.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'water_pumping_station', label: 'Water pumping station', layer: 'water-facilities', geometry: ['Point'],
    description: 'Booster pumping station on a trunk main.',
    properties: [
      ref('node_id', ['water_network_node'], 'Network node where the station sits.'),
      refs('connected_pipeline_ids', ['water_pipeline'], 'Pipelines at the station.'),
      req('pump_count', 'integer', 'Installed pumps.'),
      req('capacity_mld', 'number', 'Pumping capacity.', { unit: 'million litres/day' }),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'water_valve', label: 'Water valve', layer: 'water-facilities', geometry: ['Point'],
    description: 'Valve at a pipeline junction. Zone-boundary valves are normally closed.',
    properties: [
      req('valve_type', 'string', 'Valve type.', {
        enum: ['sluice_valve', 'butterfly_valve', 'air_release_valve', 'pressure_reducing_valve', 'zone_boundary_valve'],
      }),
      ref('node_id', ['water_network_node'], 'Network node where the valve sits.'),
      refs('connected_pipeline_ids', ['water_pipeline'], 'Pipelines the valve controls.'),
      req('diameter_mm', 'integer', 'Valve size.', { unit: 'mm' }),
      req('normal_position', 'string', 'Normal operating position.', { enum: ['open', 'closed'] }),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'water_distribution_point', label: 'Water distribution point', layer: 'water-facilities', geometry: ['Point'],
    description: 'Public standpost, water kiosk or tanker filling point.',
    properties: [
      req('point_type', 'string', 'Kind of point.', { enum: ['public_standpost', 'water_kiosk', 'tanker_filling_point'] }),
      req('daily_capacity_kl', 'number', 'Water dispensed per day.', { unit: 'kL' }),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'water_supply_connection', label: 'Water supply connection', layer: 'water-connections', geometry: ['LineString'],
    description: 'Service pipe from a distribution pipeline to a consumer. Starts on the pipeline, ends at the consumer.',
    properties: [
      ref('facility_id', '*', 'Consumer facility supplied.'),
      ref('pipeline_id', ['water_pipeline'], 'Pipeline the connection is tapped from.'),
      req('connection_size_mm', 'integer', 'Service pipe size.', { unit: 'mm' }),
      req('consumer_category', 'string', 'Consumer class.', {
        enum: ['healthcare', 'institutional', 'commercial', 'industrial', 'public', 'water_utility'],
      }),
      req('metered', 'boolean', 'Metered connection.'),
      req('status', 'string', 'Operating status.', { enum: ['active', 'disconnected'] }),
    ],
  },

  /* Electricity ------------------------------------------------------------------------------ */
  {
    feature_type: 'power_line', label: 'Power line / cable', layer: 'power-lines', geometry: ['LineString'],
    description: 'Electrical circuit section between two nodes (substations, supply facilities or network nodes).',
    topology: { startField: 'from_node_id', endField: 'to_node_id', nodeListField: 'connected_line_ids' },
    properties: [
      req('line_type', 'string', 'Role.', {
        enum: ['transmission_line', 'sub_transmission_line', 'distribution_line', 'underground_cable', 'feeder_link'],
      }),
      req('voltage_kv', 'number', 'Nominal voltage.', { unit: 'kV' }),
      req('voltage_category', 'string', 'Voltage class.', { enum: ['extra_high_voltage', 'high_voltage', 'medium_voltage'] }),
      req('construction', 'string', 'Overhead line or underground cable.', { enum: ['overhead', 'underground'] }),
      req('conductor', 'string', 'Conductor or cable specification.'),
      req('circuit_count', 'integer', 'Number of circuits.'),
      req('status', 'string', 'Operating status.', { enum: LINE_STATUS }),
      ref('from_node_id', POWER_NODE_TYPES, 'Node at the first vertex.'),
      ref('to_node_id', POWER_NODE_TYPES, 'Node at the last vertex.'),
      refs('connected_line_ids', ['power_line'], 'Lines sharing a node with this one.', { symmetric: true }),
      ref('source_substation_id', ['substation', 'power_supply_facility'], 'Facility that feeds this section.'),
      req('feeder_id', 'string', 'Feeder or circuit name.'),
      opt('along_road_segment_id', 'string', 'Road segment the line runs beside.', { references: ['road_segment'] }),
      req('length_m', 'number', 'Section length.', { unit: 'm' }),
    ],
  },
  {
    feature_type: 'electricity_network_node', label: 'Electrical network node', layer: 'electricity-network-nodes', geometry: ['Point'],
    description: '11 kV network junction. Normally-open points separate feeders of different substations.',
    properties: [
      req('node_type', 'string', 'Junction (3+ lines), connection (2) or end (1).', { enum: ['junction', 'connection', 'end'] }),
      req('voltage_kv', 'number', 'Network voltage.', { unit: 'kV' }),
      refs('connected_line_ids', ['power_line'], 'Lines that start or end here.'),
      req('normally_open_point', 'boolean', 'Switch kept open to separate two feeders.'),
      req('feeder_ids', 'string[]', 'Feeders meeting at this node.'),
    ],
  },
  {
    feature_type: 'power_supply_facility', label: 'Power supply facility', layer: 'electricity-facilities', geometry: ['Polygon'],
    description: 'Where electricity enters the city network: grid supply point or generation.',
    properties: [
      req('facility_type', 'string', 'Kind of facility.', { enum: ['grid_supply_point', 'solar_power_plant'] }),
      req('capacity_mw', 'number', 'Capacity.', { unit: 'MW' }),
      req('voltage_levels', 'string', 'Voltage levels handled.'),
      refs('connected_line_ids', ['power_line'], 'Lines that start or end here.'),
      req('area_m2', 'number', 'Site area.', { unit: 'm²' }),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'substation', label: 'Substation', layer: 'electricity-facilities', geometry: ['Point'],
    description: 'Primary (110/33 kV) or distribution (33/11 kV) substation.',
    properties: [
      req('substation_type', 'string', 'Level.', { enum: ['primary_substation', 'distribution_substation'] }),
      req('voltage_ratio', 'string', 'Transformation ratio.'),
      req('capacity_mva', 'number', 'Installed capacity.', { unit: 'MVA' }),
      ref('upstream_facility_id', ['substation', 'power_supply_facility'], 'Facility feeding this substation.'),
      refs('connected_line_ids', ['power_line'], 'Lines that start or end here.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'transformer', label: 'Distribution transformer', layer: 'electricity-facilities', geometry: ['Point'],
    description: '11 kV / 415 V transformer on a distribution line.',
    properties: [
      req('capacity_kva', 'integer', 'Rating.', { unit: 'kVA' }),
      req('voltage_ratio', 'string', 'Transformation ratio.'),
      req('mounting', 'string', 'Mounting.', { enum: ['pole_mounted', 'plinth_mounted'] }),
      refs('connected_line_ids', ['power_line'], 'Line the transformer is tapped from.'),
      ref('substation_id', ['substation'], 'Distribution substation feeding the line.'),
      req('install_year', 'integer', 'Year installed.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'electricity_distribution_point', label: 'Electricity distribution point', layer: 'electricity-facilities', geometry: ['Point'],
    description: 'Low-voltage feeder pillar served by a transformer.',
    properties: [
      req('point_type', 'string', 'Kind of point.', { enum: ['feeder_pillar', 'ring_main_unit'] }),
      ref('transformer_id', ['transformer'], 'Transformer feeding the point.'),
      req('outgoing_circuits', 'integer', 'Low-voltage circuits leaving the point.'),
      req('status', 'string', 'Operating status.', { enum: ASSET_STATUS }),
    ],
  },
  {
    feature_type: 'electricity_service_connection', label: 'Electricity service connection', layer: 'electricity-connections', geometry: ['LineString'],
    description: 'Supply to a consumer: high-tension (11 kV) from a line, or low-tension (415 V) from a transformer.',
    properties: [
      ref('facility_id', '*', 'Consumer facility supplied.'),
      req('supply_type', 'string', 'Supply voltage class.', { enum: ['ht_11kv', 'lt_415v'] }),
      opt('line_id', 'string', 'Line tapped (HT supply).', { references: ['power_line'] }),
      opt('transformer_id', 'string', 'Transformer supplying (LT supply).', { references: ['transformer'] }),
      ref('substation_id', ['substation'], 'Distribution substation upstream.'),
      req('sanctioned_load_kw', 'number', 'Sanctioned load.', { unit: 'kW' }),
      req('backup_power', 'boolean', 'Consumer has backup generation.'),
      req('status', 'string', 'Operating status.', { enum: ['active', 'disconnected'] }),
    ],
  },

  /* Waste ------------------------------------------------------------------------------------ */
  {
    feature_type: 'waste_bin', label: 'Public waste bin', layer: 'waste-collection-points', geometry: ['Point'],
    description: 'Street-side public bin.',
    properties: [
      req('bin_type', 'string', 'Bin type.', { enum: ['litter_bin', 'twin_bin_wet_dry', 'smart_bin'] }),
      req('capacity_l', 'integer', 'Volume.', { unit: 'L' }),
      ref('road_segment_id', ['road_segment'], 'Road segment the bin stands on.'),
      ref('collection_route_id', ['waste_collection_route'], 'Route that empties the bin.'),
      req('collection_frequency', 'string', 'How often it is emptied.'),
      req('status', 'string', 'Condition.', { enum: ['in_service', 'damaged', 'overflow_reported'] }),
    ],
  },
  {
    feature_type: 'community_collection_point', label: 'Community collection point', layer: 'waste-collection-points', geometry: ['Point'],
    description: 'Neighbourhood point with large containers.',
    properties: [
      req('capacity_m3', 'number', 'Total container volume.', { unit: 'm³' }),
      req('container_count', 'integer', 'Number of containers.'),
      req('waste_streams', 'string[]', 'Streams accepted.'),
      ref('road_segment_id', ['road_segment'], 'Road segment giving access.'),
      ref('collection_route_id', ['waste_collection_route'], 'Route that serves the point.'),
      req('status', 'string', 'Condition.', { enum: ['in_service', 'damaged', 'overflow_reported'] }),
    ],
  },
  {
    feature_type: 'waste_transfer_station', label: 'Waste transfer station', layer: 'waste-facilities', geometry: ['Polygon'],
    description: 'Where collection vehicles unload into bulk haulers.',
    properties: [...facilityProps(true), req('capacity_tpd', 'number', 'Throughput.', { unit: 'tonnes/day' })],
  },
  {
    feature_type: 'waste_processing_facility', label: 'Waste processing facility', layer: 'waste-facilities', geometry: ['Polygon'],
    description: 'Composting and material recovery plant.',
    properties: [
      ...facilityProps(true),
      req('process_type', 'string', 'Processes.'),
      req('capacity_tpd', 'number', 'Capacity.', { unit: 'tonnes/day' }),
    ],
  },
  {
    feature_type: 'recycling_centre', label: 'Recycling centre', layer: 'waste-facilities', geometry: ['Point', 'Polygon'],
    description: 'Drop-off and sorting centre for recyclables.',
    properties: [
      ...facilityProps(true),
      req('materials', 'string[]', 'Materials accepted.'),
      req('capacity_tpd', 'number', 'Capacity.', { unit: 'tonnes/day' }),
    ],
  },
  {
    feature_type: 'landfill', label: 'Landfill', layer: 'waste-facilities', geometry: ['Polygon'],
    description: 'Engineered landfill for residual waste.',
    properties: [
      ...facilityProps(true),
      req('total_capacity_tonnes', 'number', 'Design capacity.', { unit: 't' }),
      req('remaining_capacity_pct', 'number', 'Capacity remaining.', { unit: '%' }),
      req('lined', 'boolean', 'Engineered liner present.'),
    ],
  },
  {
    feature_type: 'waste_collection_route', label: 'Waste collection route', layer: 'waste-routes', geometry: ['LineString'],
    description: 'Vehicle route along road segments, from and back to a waste facility.',
    properties: [
      req('route_type', 'string', 'Route kind.', { enum: ['primary_collection', 'transfer_haul'] }),
      req('vehicle_type', 'string', 'Vehicle used.'),
      req('schedule_days', 'string[]', 'Days of operation.'),
      req('start_time', 'string', 'Start time (HH:MM).'),
      req('shift', 'string', 'Shift.', { enum: ['morning', 'afternoon', 'night'] }),
      ref('start_facility_id', WASTE_FACILITY_TYPES, 'Facility where the route starts.'),
      ref('end_facility_id', WASTE_FACILITY_TYPES, 'Facility where the route ends.'),
      refs('served_point_ids', ['waste_bin', 'community_collection_point'], 'Collection points served, in visiting order.'),
      refs('road_segment_ids', ['road_segment'], 'Road segments travelled (each listed once, in first-visit order).'),
      refs('district_ids', ['district'], 'Districts the route passes through.'),
      req('stop_count', 'integer', 'Number of collection stops.'),
      req('length_km', 'number', 'Route length.', { unit: 'km' }),
      req('status', 'string', 'Operating status.', { enum: ['active', 'suspended'] }),
    ],
  },

  /* Educational ------------------------------------------------------------------------------ */
  {
    feature_type: 'school', label: 'School', layer: 'educational-institutions', geometry: ['Point'],
    description: 'Primary, secondary or higher-secondary school.',
    properties: [
      ...facilityProps(false),
      req('school_level', 'string', 'Level.', { enum: ['primary', 'secondary', 'higher_secondary'] }),
      req('management', 'string', 'Management.', { enum: ['government', 'aided', 'private'] }),
      req('student_capacity', 'integer', 'Enrolment capacity.'),
    ],
  },
  {
    feature_type: 'college', label: 'College', layer: 'educational-institutions', geometry: ['Polygon'],
    description: 'College campus.',
    properties: [
      ...facilityProps(true),
      req('college_type', 'string', 'Type.', { enum: ['arts_and_science', 'engineering', 'polytechnic', 'womens_college'] }),
      req('student_capacity', 'integer', 'Enrolment capacity.'),
      ref('affiliated_university_id', ['university'], 'University the college is affiliated to.'),
    ],
  },
  {
    feature_type: 'university', label: 'University', layer: 'educational-institutions', geometry: ['Polygon'],
    description: 'University campus.',
    properties: [
      ...facilityProps(true),
      req('university_type', 'string', 'Type.', { enum: ['state_university', 'technical_university'] }),
      req('student_capacity', 'integer', 'Enrolment capacity.'),
      req('faculty_count', 'integer', 'Number of faculties.'),
    ],
  },

  /* Healthcare ------------------------------------------------------------------------------- */
  {
    feature_type: 'hospital', label: 'Hospital', layer: 'healthcare-facilities', geometry: ['Polygon'],
    description: 'Hospital campus.',
    properties: [
      ...facilityProps(true),
      req('hospital_type', 'string', 'Type.', {
        enum: ['general', 'multi_speciality', 'medical_college_hospital', 'community', 'industrial_workers'],
      }),
      req('beds', 'integer', 'Inpatient beds.'),
      req('emergency_services', 'boolean', '24-hour emergency department.'),
      req('trauma_centre', 'boolean', 'Trauma centre.'),
      req('ambulance_count', 'integer', 'Ambulances based here.'),
    ],
  },
  {
    feature_type: 'clinic', label: 'Clinic', layer: 'healthcare-facilities', geometry: ['Point'],
    description: 'Outpatient clinic.',
    properties: [
      ...facilityProps(false),
      req('clinic_type', 'string', 'Type.', { enum: ['general_practice', 'dental', 'maternity', 'diagnostic_centre', 'paediatric'] }),
      req('operating_hours', 'string', 'Opening hours.'),
    ],
  },
  {
    feature_type: 'primary_health_centre', label: 'Primary health centre', layer: 'healthcare-facilities', geometry: ['Point'],
    description: 'Public primary health centre.',
    properties: [
      ...facilityProps(false),
      req('beds', 'integer', 'Observation beds.'),
      req('catchment_population', 'integer', 'Population served.'),
      req('operating_hours', 'string', 'Opening hours.'),
    ],
  },

  /* Commercial ------------------------------------------------------------------------------- */
  {
    feature_type: 'shopping_mall', label: 'Shopping mall', layer: 'commercial-facilities', geometry: ['Polygon'],
    description: 'Enclosed shopping centre.',
    properties: [
      ...facilityProps(true),
      req('floors', 'integer', 'Floors.'),
      req('shop_count', 'integer', 'Shops.'),
      req('parking_capacity', 'integer', 'Parking spaces.'),
    ],
  },
  {
    feature_type: 'market', label: 'Market', layer: 'commercial-facilities', geometry: ['Polygon'],
    description: 'Public market.',
    properties: [
      ...facilityProps(true),
      req('market_type', 'string', 'Type.', { enum: ['vegetable', 'wholesale', 'fish', 'general'] }),
      req('stall_count', 'integer', 'Stalls.'),
    ],
  },
  {
    feature_type: 'hotel', label: 'Hotel', layer: 'commercial-facilities', geometry: ['Point'],
    description: 'Hotel.',
    properties: [
      ...facilityProps(false),
      req('star_rating', 'integer', 'Star rating (1-5).'),
      req('rooms', 'integer', 'Rooms.'),
    ],
  },
  {
    feature_type: 'restaurant', label: 'Restaurant', layer: 'commercial-facilities', geometry: ['Point'],
    description: 'Restaurant.',
    properties: [
      ...facilityProps(false),
      req('cuisine', 'string', 'Cuisine.'),
      req('seating_capacity', 'integer', 'Seats.'),
    ],
  },

  /* Public ----------------------------------------------------------------------------------- */
  {
    feature_type: 'park', label: 'Park', layer: 'public-facilities', geometry: ['Polygon'],
    description: 'Public park or green space.',
    properties: [
      ...facilityProps(true),
      req('park_type', 'string', 'Type.', { enum: ['city_park', 'neighbourhood_park', 'lake_park', 'riverfront_park'] }),
      req('amenities', 'string[]', 'Amenities.'),
    ],
  },
  {
    feature_type: 'government_office', label: 'Government office', layer: 'public-facilities', geometry: ['Point', 'Polygon'],
    description: 'Government or municipal office.',
    properties: [
      ...facilityProps(true),
      req('office_type', 'string', 'Office.', {
        enum: ['city_hall', 'district_collectorate', 'water_department', 'electricity_department', 'roads_department', 'waste_department', 'revenue_office', 'courts'],
      }),
    ],
  },
  {
    feature_type: 'police_station', label: 'Police station', layer: 'public-facilities', geometry: ['Point'],
    description: 'Police station.',
    properties: [
      ...facilityProps(false),
      req('station_type', 'string', 'Type.', { enum: ['police_station', 'traffic_police_station'] }),
      ref('jurisdiction_district_id', ['district'], 'District policed.'),
    ],
  },
  {
    feature_type: 'fire_station', label: 'Fire station', layer: 'public-facilities', geometry: ['Point'],
    description: 'Fire and rescue station.',
    properties: [
      ...facilityProps(false),
      req('fire_engine_count', 'integer', 'Fire engines.'),
      req('response_radius_km', 'number', 'Target response radius.', { unit: 'km' }),
    ],
  },
  {
    feature_type: 'public_building', label: 'Public building', layer: 'public-facilities', geometry: ['Point', 'Polygon'],
    description: 'Library, post office, community hall or stadium.',
    properties: [
      ...facilityProps(true),
      req('building_type', 'string', 'Type.', { enum: ['library', 'post_office', 'community_hall', 'stadium'] }),
    ],
  },

  /* Transport -------------------------------------------------------------------------------- */
  {
    feature_type: 'railway_line', label: 'Railway line', layer: 'transport-facilities', geometry: ['LineString'],
    description: 'Railway track centreline.',
    properties: [
      req('track_count', 'integer', 'Tracks.'),
      req('gauge', 'string', 'Track gauge.'),
      req('electrified', 'boolean', 'Electrified.'),
      req('length_km', 'number', 'Length in the city.', { unit: 'km' }),
      refs('station_ids', ['railway_station'], 'Stations on the line, west to east.'),
    ],
  },
  {
    feature_type: 'railway_station', label: 'Railway station', layer: 'transport-facilities', geometry: ['Polygon'],
    description: 'Railway station.',
    properties: [
      ...facilityProps(true),
      req('station_code', 'string', 'Station code.'),
      req('platform_count', 'integer', 'Platforms.'),
      ref('railway_line_id', ['railway_line'], 'Line served.'),
      req('daily_footfall', 'integer', 'Passengers per day.'),
    ],
  },
  {
    feature_type: 'bus_station', label: 'Bus station', layer: 'transport-facilities', geometry: ['Polygon'],
    description: 'Bus terminal or depot.',
    properties: [
      ...facilityProps(true),
      req('bay_count', 'integer', 'Bus bays.'),
      req('daily_departures', 'integer', 'Departures per day.'),
    ],
  },
  {
    feature_type: 'bus_stop', label: 'Bus stop', layer: 'transport-facilities', geometry: ['Point'],
    description: 'Kerbside bus stop.',
    properties: [
      ...facilityProps(false),
      req('shelter', 'boolean', 'Shelter present.'),
      req('route_numbers', 'string[]', 'Bus routes stopping here.'),
    ],
  },
];

export const DATA_DICTIONARY: DataDictionary = {
  dataset_id: DATASET_ID,
  dataset_version: DATASET_VERSION,
  crs: 'EPSG:4326',
  common_properties: COMMON,
  feature_types: FEATURE_TYPES,
};
