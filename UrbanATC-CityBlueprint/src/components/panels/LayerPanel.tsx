/** Left sidebar: one toggle per infrastructure group, its layers, feature-type filters and counts. */
import { useState } from 'react';
import { GROUP_COLOR, legendFor } from '../../config/layerStyles';
import { LAYER_GROUPS } from '../../core/layerRegistry';
import type { LayerVisibility } from '../../hooks/useLayerVisibility';
import type { LoadedLayer } from '../../types';
import { Swatch } from '../controls/Swatch';

interface Props {
  layers: LoadedLayer[];
  imported: LoadedLayer[];
  vis: LayerVisibility;
  onDownload: (layer: LoadedLayer) => void;
  onRemoveImport: (id: string) => void;
}

export function LayerPanel({ layers, imported, vis, onDownload, onRemoveImport }: Props) {
  const [open, setOpen] = useState<Set<string>>(() => new Set());
  const toggleOpen = (id: string) => setOpen((o) => {
    const n = new Set(o);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    return n;
  });

  return (
    <aside className="flex w-80 shrink-0 flex-col overflow-hidden border-r border-slate-200 bg-white" aria-label="Infrastructure layers">
      <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
        <h2 className="text-sm font-semibold text-slate-700">Infrastructure layers</h2>
        <div className="flex gap-1 text-[11px]">
          <button className="rounded px-1.5 py-0.5 text-slate-600 hover:bg-slate-100" onClick={() => LAYER_GROUPS.forEach((g) => vis.setGroup(g.id, true))}>All on</button>
          <button className="rounded px-1.5 py-0.5 text-slate-600 hover:bg-slate-100" onClick={() => vis.showOnly([])}>Base only</button>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto py-1">
        {LAYER_GROUPS.map((g) => {
          const groupLayers = layers.filter((l) => l.meta.group === g.id);
          const count = groupLayers.reduce((n, l) => n + l.meta.feature_count, 0);
          const on = vis.groups.has(g.id);
          const expanded = open.has(g.id);
          return (
            <div key={g.id} className="border-b border-slate-100">
              <div className="flex items-center gap-2 px-3 py-1.5 hover:bg-slate-50">
                <input
                  type="checkbox"
                  id={`group-${g.id}`}
                  data-testid={`toggle-${g.id}`}
                  checked={on}
                  onChange={() => vis.toggleGroup(g.id)}
                  className="h-4 w-4 accent-cyan-600"
                />
                <span className="h-3 w-3 rounded-sm" style={{ background: GROUP_COLOR[g.id] }} />
                <label htmlFor={`group-${g.id}`} className="flex-1 cursor-pointer text-sm font-medium" title={g.description}>{g.title}</label>
                <span className="rounded bg-slate-100 px-1.5 text-[11px] tabular-nums text-slate-600" title="Features in this group">{count.toLocaleString('en-IN')}</span>
                <button className="w-5 text-slate-400 hover:text-slate-700" onClick={() => toggleOpen(g.id)} aria-label={`${expanded ? 'Collapse' : 'Expand'} ${g.title}`}>{expanded ? '▾' : '▸'}</button>
              </div>
              {expanded && (
                <div className="pb-2 pl-9 pr-3">
                  {groupLayers.map((l) => (
                    <div key={l.meta.id} className="mt-1">
                      <div className="flex items-center gap-2 text-[13px]">
                        <input type="checkbox" checked={!vis.hiddenLayers.has(l.meta.id)} onChange={() => vis.toggleLayer(l.meta.id)} className="h-3.5 w-3.5 accent-cyan-600" aria-label={`Show ${l.meta.title}`} />
                        <span className="flex-1 font-medium text-slate-700" title={l.meta.description}>{l.meta.title}</span>
                        <span className="text-[11px] tabular-nums text-slate-500">{l.meta.feature_count}</span>
                        <button className="text-[11px] text-cyan-700 hover:underline" onClick={() => onDownload(l)} title={`Download ${l.meta.file}`}>GeoJSON</button>
                      </div>
                      {l.meta.minZoom ? <div className="ml-5 text-[11px] text-slate-400">Shown from zoom {l.meta.minZoom}</div> : null}
                      <div className="ml-5 mt-0.5 space-y-0.5">
                        {l.meta.featureTypes.map((ft) => {
                          const entries = legendFor([ft]);
                          const first = entries[0];
                          return (
                            <label key={ft} className="flex cursor-pointer items-center gap-1.5 text-[12px] text-slate-600">
                              <input type="checkbox" checked={!vis.hiddenTypes.has(ft)} onChange={() => vis.toggleType(ft)} className="h-3 w-3 accent-cyan-600" />
                              {first && <Swatch geometry={first.geometry} style={first.style} />}
                              <span className="flex-1">{ft.replace(/_/g, ' ')}</span>
                              <span className="tabular-nums text-slate-400">{l.meta.feature_type_counts[ft] ?? 0}</span>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
        {imported.length > 0 && (
          <div className="px-3 py-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-fuchsia-700">Imported (this browser only)</h3>
            {imported.map((l) => (
              <div key={l.meta.id} className="mt-1 flex items-center gap-2 text-[13px]">
                <input type="checkbox" checked={!vis.hiddenLayers.has(l.meta.id)} onChange={() => vis.toggleLayer(l.meta.id)} className="h-3.5 w-3.5 accent-fuchsia-600" aria-label={`Show ${l.meta.title}`} />
                <span className="flex-1 truncate" title={l.meta.description}>{l.meta.title}</span>
                <span className="text-[11px] text-slate-500">{l.meta.feature_count}</span>
                <button className="text-[11px] text-red-600 hover:underline" onClick={() => onRemoveImport(l.meta.id)}>Remove</button>
              </div>
            ))}
          </div>
        )}
      </div>
      <p className="border-t border-slate-200 px-3 py-2 text-[11px] leading-snug text-slate-500">
        All layers are simulated and share one coordinate system (WGS 84, EPSG:4326). Expand a group to switch its layers or feature types.
      </p>
    </aside>
  );
}
