import type { SymbolStyle } from '../../config/layerStyles';

/** Small map symbol for legends and filters. */
export function Swatch({ geometry, style }: { geometry: 'point' | 'line' | 'polygon'; style: SymbolStyle }) {
  return (
    <svg width="22" height="14" viewBox="0 0 22 14" className="shrink-0" aria-hidden>
      {geometry === 'point' && (
        <circle cx="11" cy="7" r={Math.min(6, Math.max(3, style.radius ?? 4))} fill={style.fillColor ?? style.color} stroke={style.color === '#ffffff' ? '#64748b' : style.color} strokeWidth="1.2" />
      )}
      {geometry === 'line' && (
        <line x1="1" y1="7" x2="21" y2="7" stroke={style.color} strokeWidth={Math.min(5, Math.max(1.5, style.weight ?? 2))} strokeDasharray={style.dashArray} opacity={style.opacity ?? 1} />
      )}
      {geometry === 'polygon' && (
        <rect x="2" y="2" width="18" height="10" rx="1" fill={style.fillColor ?? 'none'} fillOpacity={style.fillOpacity ?? 1} stroke={style.color} strokeWidth="1.2" strokeDasharray={style.dashArray} />
      )}
    </svg>
  );
}
