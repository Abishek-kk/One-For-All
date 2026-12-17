/** Right sidebar: properties of the selected feature, its references and its geometry. */
import type { DataDictionary, PropertyDefinition } from '../../core/types';
import type { IndexedFeature } from '../../types';
import { downloadText } from '../../utils/download';
import { formatArea, formatLatLon, formatLength, formatNumber, humanize } from '../../utils/format';
import { summarizeGeometry } from '../../utils/geometry';

interface Props {
  selected: IndexedFeature | null;
  index: Map<string, IndexedFeature>;
  dictionary: DataDictionary;
  layerTitle: (layerId: string) => string;
  onSelect: (featureId: string) => void;
  onZoom: () => void;
  onClose: () => void;
}

const HEADER_PROPS = new Set(['id', 'name', 'feature_type', 'data_source']);

export function DetailsPanel({ selected, index, dictionary, layerTitle, onSelect, onZoom, onClose }: Props) {
  if (!selected) {
    return (
      <aside className="w-96 shrink-0 border-l border-slate-200 bg-white p-4 text-sm text-slate-500" aria-label="Feature details">
        <h2 className="mb-2 text-sm font-semibold text-slate-700">Feature details</h2>
        <p>Click a feature on the map, or search for one, to see its properties.</p>
        <p className="mt-3">Feature IDs that refer to other features (junctions, connected pipelines, access roads, substations…) are links: click one to jump to that feature.</p>
      </aside>
    );
  }
  const { feature, layerId } = selected;
  const p = feature.properties;
  const type = dictionary.feature_types.find((t) => t.feature_type === p.feature_type);
  const defs = new Map<string, PropertyDefinition>([...dictionary.common_properties, ...(type?.properties ?? [])].map((d) => [d.name, d]));
  const ordered = [
    ...[...dictionary.common_properties, ...(type?.properties ?? [])].map((d) => d.name),
    ...Object.keys(p).filter((k) => !defs.has(k)),
  ].filter((k, i, a) => a.indexOf(k) === i && !HEADER_PROPS.has(k) && p[k] !== undefined);
  const geo = summarizeGeometry(feature);

  const renderValue = (key: string, value: unknown) => {
    const def = defs.get(key);
    if (def?.references) {
      const ids = (Array.isArray(value) ? value : [value]) as string[];
      if (ids.length === 0) return <span className="text-slate-400">none</span>;
      return (
        <span className="flex flex-wrap gap-1">
          {ids.map((id) => {
            const target = index.get(id);
            return target ? (
              <button key={id} onClick={() => onSelect(id)} className="rounded bg-cyan-50 px-1.5 py-0.5 font-mono text-[11px] text-cyan-800 hover:bg-cyan-100" title={target.feature.properties.name}>
                {id}
              </button>
            ) : (
              <span key={id} className="rounded bg-red-50 px-1.5 font-mono text-[11px] text-red-700" title="Not found in the dataset">{id}</span>
            );
          })}
        </span>
      );
    }
    if (typeof value === 'boolean') return value ? 'Yes' : 'No';
    if (typeof value === 'number') return /(_year|^year)$/.test(key) ? String(value) : `${formatNumber(value, 2)}${def?.unit ? ` ${def.unit}` : ''}`;
    if (Array.isArray(value)) return value.length ? value.map((v) => humanize(String(v))).join(', ') : '—';
    if (typeof value === 'string' && def?.enum) return humanize(value);
    return String(value);
  };

  const accessId = p.access_road_segment_id ?? p.road_segment_id ?? p.along_road_segment_id;
  const accessRoad = typeof accessId === 'string' ? index.get(accessId) : undefined;

  return (
    <aside className="flex w-96 shrink-0 flex-col overflow-hidden border-l border-slate-200 bg-white" aria-label="Feature details" data-testid="details-panel">
      <div className="border-b border-slate-200 p-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wide text-cyan-700">{type?.label ?? humanize(String(p.feature_type))}</div>
            <h2 className="text-base font-semibold leading-snug" data-testid="details-title">{p.name}</h2>
            <div className="mt-1 font-mono text-xs text-slate-500">{p.id}</div>
          </div>
          <button className="rounded px-2 py-1 text-slate-400 hover:bg-slate-100" onClick={onClose} aria-label="Close details">✕</button>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
          <span className="rounded bg-amber-100 px-1.5 py-0.5 font-semibold text-amber-800">{String(p.data_source).toUpperCase()}</span>
          <span className="text-slate-500">Layer: {layerTitle(layerId)}</span>
        </div>
        {type && <p className="mt-2 text-xs text-slate-600">{type.description}</p>}
        <div className="mt-3 flex gap-2">
          <button className="rounded bg-cyan-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-cyan-700" onClick={onZoom}>Zoom to feature</button>
          <button className="rounded border border-slate-300 px-2.5 py-1 text-xs hover:bg-slate-50" onClick={() => downloadText(JSON.stringify(feature, null, 2), `${p.id}.geojson`, 'application/geo+json')}>
            Download GeoJSON
          </button>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-4 text-sm">
        {accessRoad && (
          <div className="mb-3 rounded bg-slate-50 p-2 text-xs">
            <span className="text-slate-500">Nearby road: </span>
            <button className="font-medium text-cyan-800 hover:underline" onClick={() => onSelect(accessRoad.feature.properties.id)}>{accessRoad.feature.properties.name}</button>
            <span className="text-slate-500"> ({accessRoad.feature.properties.id})</span>
          </div>
        )}
        <table className="w-full text-[13px]">
          <tbody>
            {ordered.map((k) => (
              <tr key={k} className="border-b border-slate-100 align-top">
                <th className="w-2/5 py-1.5 pr-2 text-left font-normal text-slate-500" title={defs.get(k)?.description}>{humanize(k.replace(/_id(s)?$/, '$1').replace(/_m2$/, '').replace(/_(m|mm|kv|kva|kl|mld|kmh|km2|km|mw|mva|tpd|kw|l|m3|pct)$/, ''))}</th>
                <td className="py-1.5 text-slate-800">{renderValue(k, p[k])}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <h3 className="mb-1 mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">Geometry</h3>
        <table className="w-full text-[13px]">
          <tbody>
            <Row k="Type" v={`${geo.type} (${geo.vertices} vertices)`} />
            {feature.geometry.type === 'Point' ? (
              <Row k="Coordinates" v={formatLatLon(geo.centre[0], geo.centre[1])} />
            ) : (
              <Row k="Centre" v={formatLatLon(geo.centre[0], geo.centre[1])} />
            )}
            {geo.lengthM !== undefined && <Row k="Length" v={formatLength(geo.lengthM)} />}
            {geo.start && <Row k="Start" v={formatLatLon(geo.start[0], geo.start[1])} />}
            {geo.end && <Row k="End" v={formatLatLon(geo.end[0], geo.end[1])} />}
            {geo.areaM2 !== undefined && <Row k="Area" v={formatArea(geo.areaM2)} />}
            <Row k="CRS" v="WGS 84 (EPSG:4326)" />
          </tbody>
        </table>
      </div>
    </aside>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <tr className="border-b border-slate-100">
      <th className="w-2/5 py-1.5 pr-2 text-left font-normal text-slate-500">{k}</th>
      <td className="py-1.5 font-mono text-[12px] text-slate-800">{v}</td>
    </tr>
  );
}
