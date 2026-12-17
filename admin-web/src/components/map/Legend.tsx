export function LegendSwatch({ color, kind = 'dot', dashed = false }: { color: string; kind?: 'dot' | 'line' | 'ring'; dashed?: boolean }) {
  if (kind === 'line')
    return <span aria-hidden className="inline-block w-5 border-t-[3px]" style={{ borderColor: color, borderStyle: dashed ? 'dashed' : 'solid' }} />;
  if (kind === 'ring') return <span aria-hidden className="inline-block size-3 rounded-full border-[3px]" style={{ borderColor: color }} />;
  return <span aria-hidden className="inline-block size-3 rounded-full ring-2 ring-white" style={{ background: color, outline: dashed ? `1px dashed ${color}` : undefined }} />;
}
