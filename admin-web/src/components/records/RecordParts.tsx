import { ExternalLink, ImageOff } from 'lucide-react';
import { useMemo, useState } from 'react';

import type { Evidence } from '@/api/types';
import { MapView, type MapPoint } from '@/components/map/MapView';
import { LegendSwatch } from '@/components/map/Legend';
import { PLACE_STYLE } from '@/components/map/mapStyles';
import { Dialog, Field } from '@/components/ui/Dialog';
import { inputClass } from '@/lib/forms';
import { EmptyState, Spinner } from '@/components/ui/States';
import { useNearby, useServerAction } from '@/data/live';
import { formatDateTime, humanize } from '@/lib/format';

const viewable = (url: string) => /^https?:\/\//i.test(url);

/** Submitted photographs. Only http(s) links are shown as images: the server stores references
 * (photo upload is a later server phase), which may be paths only the phone can open. */
export function Photos({ evidence }: { evidence: Evidence[] }) {
  if (!evidence.length) return <EmptyState title="No photographs submitted" icon={<ImageOff className="size-5" />} />;
  return (
    <ul className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-3 lg:grid-cols-4">
      {evidence.map((e) => (
        <li key={e.id} className="overflow-hidden rounded-md border border-slate-200 bg-slate-50">
          {viewable(e.file_url) && e.file_type.startsWith('image/') ? (
            <a href={e.file_url} target="_blank" rel="noreferrer noopener" className="block">
              <img src={e.file_url} alt={`Submitted photograph${e.captured_at ? ` taken ${formatDateTime(e.captured_at)}` : ''}`} loading="lazy" referrerPolicy="no-referrer" className="aspect-[4/3] w-full object-cover" />
            </a>
          ) : (
            <div className="flex aspect-[4/3] flex-col items-center justify-center gap-1 p-2 text-center text-[11px] text-slate-500">
              <ImageOff className="size-5" aria-hidden />
              Not viewable in the browser: the server stores a reference only (photo upload is not on the server yet).
              <code className="mt-1 line-clamp-2 break-all font-mono text-[10px]">{e.file_url}</code>
            </div>
          )}
          <p className="px-2 py-1.5 text-[11px] text-slate-500">
            {e.captured_at ? `Taken ${formatDateTime(e.captured_at)}` : `Uploaded ${formatDateTime(e.uploaded_at)}`}
            {viewable(e.file_url) ? (
              <a href={e.file_url} target="_blank" rel="noreferrer noopener" className="ml-1 inline-flex items-center text-brand-700" aria-label="Open photograph">
                <ExternalLink className="size-3" />
              </a>
            ) : null}
          </p>
        </li>
      ))}
    </ul>
  );
}

/** Change a record's status, within the transitions the server allows (it enforces them too). */
export function StatusDialog<S extends string>({
  current,
  currentLabel,
  options,
  labels,
  open,
  onClose,
  submit,
  noteRequiredFor = [],
}: {
  current: S;
  currentLabel: string;
  options: S[];
  labels: Record<S, string>;
  open: boolean;
  onClose: () => void;
  submit: (status: S, note: string) => Promise<unknown>;
  noteRequiredFor?: S[];
}) {
  const [next, setNext] = useState<S | ''>('');
  const [note, setNote] = useState('');
  const action = useServerAction(() => submit(next as S, note.trim()));
  const close = () => {
    setNext('');
    setNote('');
    action.reset();
    onClose();
  };
  const noteRequired = next !== '' && noteRequiredFor.includes(next);
  return (
    <Dialog
      open={open}
      onClose={close}
      title="Change the status"
      description={`Currently ${currentLabel}. The change and your note are kept in the audit log.`}
      submitLabel="Confirm status change"
      submitDisabled={!next || next === current || (noteRequired && note.trim().length === 0)}
      pending={action.isPending}
      error={action.error}
      onSubmit={() => action.mutate(undefined, { onSuccess: close })}
    >
      <Field label="New status" htmlFor="status-next">
        <select id="status-next" className={inputClass} value={next} onChange={(e) => setNext(e.target.value as S)}>
          <option value="">Choose…</option>
          {options.map((s) => (
            <option key={s} value={s}>
              {labels[s]}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Note" htmlFor="status-note" hint={noteRequired ? 'Required for this change.' : 'Optional.'}>
        <textarea id="status-note" rows={3} className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
    </Dialog>
  );
}

/** The record's location with nearby infrastructure and public places from the GIS service. */
export function LocationMap({ latitude, longitude, color, title }: { latitude: number; longitude: number; color: string; title: string }) {
  const nearby = useNearby(latitude, longitude);
  const points = useMemo<MapPoint[]>(() => {
    const list: MapPoint[] = (nearby.data?.places.items ?? []).map((p) => ({
      id: p.id,
      latitude: p.latitude,
      longitude: p.longitude,
      color: PLACE_STYLE[p.category].color,
      radius: 5,
      label: [p.name, `${humanize(p.category)} · ${Math.round(p.distance_m)} m`, `Source: ${p.data_source}`],
    }));
    list.push({ id: 'subject', latitude, longitude, color, radius: 10, label: [title, 'Reported location'] });
    return list;
  }, [nearby.data, latitude, longitude, color, title]);

  return (
    <div className="space-y-2 p-4">
      <MapView ariaLabel="Map of the record's location and nearby infrastructure" center={[latitude, longitude]} zoom={16} points={points} features={nearby.data?.assets.features ?? []} className="h-[360px]" />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
        <span className="flex items-center gap-1.5"><LegendSwatch color={color} /> This record</span>
        <span className="flex items-center gap-1.5"><LegendSwatch color="#1d6fd1" kind="line" /> Verified infrastructure</span>
        <span className="flex items-center gap-1.5"><LegendSwatch color="#1d6fd1" kind="line" dashed /> Unverified or simulated</span>
        <span className="flex items-center gap-1.5"><LegendSwatch color={PLACE_STYLE.HOSPITAL.color} /> Hospital</span>
        <span className="flex items-center gap-1.5"><LegendSwatch color={PLACE_STYLE.SCHOOL.color} /> School</span>
        {nearby.isPending ? <span className="flex items-center gap-1"><Spinner className="size-3" /> Loading nearby data…</span> : null}
        {nearby.isError ? <span className="text-red-700">Nearby infrastructure could not be loaded.</span> : null}
        {nearby.data ? <span>{nearby.data.assets.features.length} assets within 500 m · {nearby.data.places.items.length} places within 1 km (mapped data only)</span> : null}
      </div>
      {nearby.data?.assets.attribution || nearby.data?.places.attribution ? <p className="text-[11px] text-slate-500">{nearby.data.assets.attribution ?? nearby.data.places.attribution}</p> : null}
    </div>
  );
}
