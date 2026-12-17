/**
 * The list of dataset layers. One entry per GeoJSON file under `data/`.
 *
 * The generator writes this list (with measured counts and bounding boxes) to
 * `data/metadata/layer-metadata.json`. The browser reads that JSON file, not this module, so a
 * layer added to the JSON (and its file) appears on the map without code changes.
 */
import type { LayerDefinition, LayerGroupId } from './types';

export const DATASET_ID = 'urbanatc-city-blueprint';
export const DATASET_VERSION = '1.0.0';

export const LAYER_GROUPS: { id: LayerGroupId; title: string; description: string }[] = [
  { id: 'master', title: 'Master City Map', description: 'City boundary, land use and water bodies' },
  { id: 'districts', title: 'Districts', description: 'The seven planning districts' },
  { id: 'roads', title: 'Roads', description: 'Road segments and junctions' },
  { id: 'water', title: 'Water Infrastructure', description: 'Pipelines, network nodes, facilities, service connections' },
  { id: 'electricity', title: 'Electricity Infrastructure', description: 'Power lines, network nodes, facilities, service connections' },
  { id: 'waste', title: 'Waste Management', description: 'Collection points, facilities and collection routes' },
  { id: 'traffic', title: 'Traffic Infrastructure', description: 'Signals, roundabouts, bridges, flyovers, underpasses, works, monitoring, parking' },
  { id: 'educational', title: 'Educational Facilities', description: 'Schools, colleges, universities' },
  { id: 'healthcare', title: 'Healthcare Facilities', description: 'Hospitals, clinics, health centres' },
  { id: 'commercial', title: 'Commercial Facilities', description: 'Malls, markets, hotels, restaurants' },
  { id: 'public', title: 'Public Facilities', description: 'Parks, government, police, fire, public buildings' },
  { id: 'transport', title: 'Transport Facilities', description: 'Railway, stations, bus stations and stops' },
];

export const LAYER_DEFINITIONS: LayerDefinition[] = [
  // City (master map)
  {
    id: 'city-boundary', title: 'City boundary', group: 'master', department: 'city',
    file: 'city/city-boundary.geojson', geometryTypes: ['Polygon'], featureTypes: ['city_boundary'],
    description: 'Administrative boundary of the simulated city. Every other feature lies inside it.',
  },
  {
    id: 'land-use', title: 'Land use', group: 'master', department: 'city',
    file: 'city/land-use.geojson', geometryTypes: ['Polygon'], featureTypes: ['land_use_parcel'],
    description: 'Land-use parcels (city blocks between roads) classified by use.',
  },
  {
    id: 'water-bodies', title: 'Water bodies and drainage', group: 'master', department: 'city',
    file: 'city/water-bodies.geojson', geometryTypes: ['Polygon', 'LineString'],
    featureTypes: ['river', 'lake', 'retention_pond', 'drainage_channel'],
    description: 'River, lake, stormwater retention ponds and open drainage channels.',
  },
  {
    id: 'districts', title: 'Districts', group: 'districts', department: 'city',
    file: 'city/districts.geojson', geometryTypes: ['Polygon'], featureTypes: ['district'],
    description: 'Planning districts; every feature records the district it lies in.',
  },
  // Roads
  {
    id: 'road-segments', title: 'Road segments', group: 'roads', department: 'roads_traffic',
    file: 'roads/road-segments.geojson', geometryTypes: ['LineString'], featureTypes: ['road_segment'],
    description: 'Road centrelines split at every junction. Each segment names its two junctions.',
  },
  {
    id: 'junctions', title: 'Junctions', group: 'roads', department: 'roads_traffic',
    file: 'roads/junctions.geojson', geometryTypes: ['Point'], featureTypes: ['road_junction'],
    description: 'Road network nodes: intersections, gateways and dead ends.', minZoom: 14,
  },
  {
    id: 'traffic-infrastructure', title: 'Traffic infrastructure', group: 'traffic', department: 'roads_traffic',
    file: 'roads/traffic-infrastructure.geojson', geometryTypes: ['Point', 'LineString', 'Polygon'],
    featureTypes: ['traffic_signal', 'roundabout', 'bridge', 'flyover', 'underpass', 'road_construction', 'traffic_monitoring_point', 'parking_area'],
    description: 'Traffic control and road structures, each tied to junctions or road segments.',
  },
  // Water
  {
    id: 'water-pipelines', title: 'Water pipelines', group: 'water', department: 'water',
    file: 'water/water-pipelines.geojson', geometryTypes: ['LineString'],
    featureTypes: ['water_pipeline'],
    description: 'Raw-water, treated-water, trunk, secondary and distribution pipelines.',
  },
  {
    id: 'water-network-nodes', title: 'Pipeline junctions', group: 'water', department: 'water',
    file: 'water/water-network-nodes.geojson', geometryTypes: ['Point'], featureTypes: ['water_network_node'],
    description: 'Pipeline junctions and end points of the water network.', minZoom: 15,
  },
  {
    id: 'water-facilities', title: 'Water facilities', group: 'water', department: 'water',
    file: 'water/water-facilities.geojson', geometryTypes: ['Point', 'Polygon'],
    featureTypes: ['water_treatment_plant', 'raw_water_intake', 'water_storage_tank', 'water_pumping_station', 'water_valve', 'water_distribution_point'],
    description: 'Treatment plant, intake, storage tanks, pumping stations, valves and distribution points.',
  },
  {
    id: 'water-connections', title: 'Water supply connections', group: 'water', department: 'water',
    file: 'water/water-connections.geojson', geometryTypes: ['LineString'], featureTypes: ['water_supply_connection'],
    description: 'Service connections from distribution pipelines to consumer facilities.', minZoom: 14,
  },
  // Electricity
  {
    id: 'power-lines', title: 'Power lines and cables', group: 'electricity', department: 'electricity',
    file: 'electricity/power-lines.geojson', geometryTypes: ['LineString'], featureTypes: ['power_line'],
    description: 'Transmission lines, sub-transmission lines, overhead distribution lines and underground cables.',
  },
  {
    id: 'electricity-network-nodes', title: 'Electrical network nodes', group: 'electricity', department: 'electricity',
    file: 'electricity/electricity-network-nodes.geojson', geometryTypes: ['Point'], featureTypes: ['electricity_network_node'],
    description: '11 kV network junctions, including normally-open points between feeders.', minZoom: 15,
  },
  {
    id: 'electricity-facilities', title: 'Electricity facilities', group: 'electricity', department: 'electricity',
    file: 'electricity/electricity-facilities.geojson', geometryTypes: ['Point', 'Polygon'],
    featureTypes: ['power_supply_facility', 'substation', 'transformer', 'electricity_distribution_point'],
    description: 'Grid supply point, solar park, substations, transformers and distribution points.',
  },
  {
    id: 'electricity-connections', title: 'Electricity service connections', group: 'electricity', department: 'electricity',
    file: 'electricity/electricity-connections.geojson', geometryTypes: ['LineString'], featureTypes: ['electricity_service_connection'],
    description: 'Supply connections from the network to consumer facilities.', minZoom: 14,
  },
  // Waste
  {
    id: 'waste-collection-points', title: 'Waste collection points', group: 'waste', department: 'waste',
    file: 'waste/waste-collection-points.geojson', geometryTypes: ['Point'],
    featureTypes: ['waste_bin', 'community_collection_point'],
    description: 'Public bins and community collection points.', minZoom: 14,
  },
  {
    id: 'waste-facilities', title: 'Waste facilities', group: 'waste', department: 'waste',
    file: 'waste/waste-facilities.geojson', geometryTypes: ['Point', 'Polygon'],
    featureTypes: ['waste_transfer_station', 'waste_processing_facility', 'recycling_centre', 'landfill'],
    description: 'Transfer stations, processing plant, recycling centres and the landfill.',
  },
  {
    id: 'waste-routes', title: 'Waste collection routes', group: 'waste', department: 'waste',
    file: 'waste/waste-routes.geojson', geometryTypes: ['LineString'], featureTypes: ['waste_collection_route'],
    description: 'Collection and transfer-haul routes along the road network.',
  },
  // Facilities and important places
  {
    id: 'educational-institutions', title: 'Educational institutions', group: 'educational', department: 'facilities',
    file: 'facilities/educational-institutions.geojson', geometryTypes: ['Point', 'Polygon'],
    featureTypes: ['school', 'college', 'university'],
    description: 'Schools, colleges and universities.',
  },
  {
    id: 'healthcare-facilities', title: 'Healthcare facilities', group: 'healthcare', department: 'facilities',
    file: 'facilities/healthcare-facilities.geojson', geometryTypes: ['Point', 'Polygon'],
    featureTypes: ['hospital', 'clinic', 'primary_health_centre'],
    description: 'Hospitals, clinics and primary health centres.',
  },
  {
    id: 'commercial-facilities', title: 'Commercial facilities', group: 'commercial', department: 'facilities',
    file: 'facilities/commercial-facilities.geojson', geometryTypes: ['Point', 'Polygon'],
    featureTypes: ['shopping_mall', 'market', 'hotel', 'restaurant'],
    description: 'Shopping malls, markets, hotels and restaurants.',
  },
  {
    id: 'public-facilities', title: 'Public facilities', group: 'public', department: 'facilities',
    file: 'facilities/public-facilities.geojson', geometryTypes: ['Point', 'Polygon'],
    featureTypes: ['park', 'government_office', 'police_station', 'fire_station', 'public_building'],
    description: 'Parks, government offices, police and fire stations, libraries, halls, post offices, stadium.',
  },
  {
    id: 'transport-facilities', title: 'Transport facilities', group: 'transport', department: 'facilities',
    file: 'facilities/transport-facilities.geojson', geometryTypes: ['Point', 'Polygon', 'LineString'],
    featureTypes: ['railway_line', 'railway_station', 'bus_station', 'bus_stop'],
    description: 'Railway line and stations, bus stations and bus stops.',
  },
];

export function layerById(id: string): LayerDefinition | undefined {
  return LAYER_DEFINITIONS.find((l) => l.id === id);
}
