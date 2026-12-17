import { useState } from 'react';
import { legendFor } from '../../config/layerStyles';
import type { LoadedLayer } from '../../types';
import { Swatch } from '../controls/Swatch';

/** Legend for the layers currently on the map. */
export function LegendPanel({ layers }: { layers: LoadedLayer[] }) {
  const [collapsed, setCollapsed] = useState(false);
  const types = [...new Set(layers.filter((l) => !l.imported).flatMap((l) => l.meta.featureTypes))].filter((t) => t !== 'land_use_parcel');
  const entries = legendFor(types);
  return (
    <div className="absolute bottom-12 right-3 z-[1000] w-52 rounded-lg bg-white/95 shadow-md" data-testid="legend">
      <button className="flex w-full items-center justify-between px-3 py-2 text-sm font-semibold" onClick={() => setCollapsed((c) => !c)}>
        Legend <span className="text-slate-400">{collapsed ? '▸' : '▾'}</span>
      </button>
      {!collapsed && (
        <ul className="max-h-[26vh] space-y-0.5 overflow-y-auto px-3 pb-2 text-[11px]">
          {entries.length === 0 && <li className="text-slate-500">No layers switched on.</li>}
          {entries.map((e) => (
            <li key={e.key} className="flex items-center gap-2">
              <Swatch geometry={e.geometry} style={e.style} />
              <span>{e.label}</span>
            </li>
          ))}
          {layers.some((l) => l.imported) && (
            <li className="flex items-center gap-2"><Swatch geometry="polygon" style={{ color: '#c026d3', fillColor: '#f0abfc' }} /><span>Imported feature</span></li>
          )}
        </ul>
      )}
    </div>
  );
}
