import { ExternalLink, ImageOff } from 'lucide-react';
import { useMemo, useState } from 'react';

import type { Evidence } from '@/api/types';
import { CityBlueprintMap, type MapPoint } from '@/components/map/CityBlueprintMap';
import { CITY_LAYER_COLOR } from '@/components/map/cityStyles';
import { LegendSwatch } from '@/components/map/Legend';
import { Dialog, Field } from '@/components/ui/Dialog';
import { inputClass } from '@/lib/forms';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from '@/components/ui/States';
import { useCityLayers } from '@/data/cityBlueprint';
import { useServerAction } from '@/data/live';
import { formatDateTime } from '@/lib/format';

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

const BASE_LAYERS = ['city-boundary', 'land-use', 'water-bodies', 'districts', 'road-segments', 'junctions'];
const PLACE_LAYERS = ['educational-institutions', 'healthcare-facilities', 'commercial-facilities', 'public-facilities', 'transport-facilities'];
const DEPARTMENT_LAYERS: Record<string, string[]> = {
  WATER: ['water-pipelines', 'water-facilities', 'water-network-nodes', 'water-connections'],
  ROADS_TRAFFIC: ['traffic-infrastructure'],
  ELECTRICITY: ['power-lines', 'electricity-facilities', 'electricity-network-nodes', 'electricity-connections'],
  WASTE_MANAGEMENT: ['waste-collection-points', 'waste-facilities', 'waste-routes'],
};

/** The record's location on the City Blueprint (the simulated city the field app uses), with the
 * department's network, important places and the features associated with the record. */
export function LocationMap({
  latitude,
  longitude,
  color,
  title,
  department,
  associated = [],
}: {
  latitude: number;
  longitude: number;
  color: string;
  title: string;
  department?: string;
  /** City Blueprint features linked to the record: highlighted, and their layers loaded. */
  associated?: { feature_id: string; layer_id: string }[];
}) {
  const departmentLayers = DEPARTMENT_LAYERS[department ?? ''];
  const associatedKey = associated.map((f) => `${f.layer_id}/${f.feature_id}`).join(',');
  const layerIds = useMemo(
    () => [...new Set([...BASE_LAYERS, ...(departmentLayers ?? []), ...PLACE_LAYERS, ...associatedKey.split(',').filter(Boolean).map((k) => k.split('/')[0])])],
    [departmentLayers, associatedKey],
  );
  const highlightIds = useMemo(() => associatedKey.split(',').filter(Boolean).map((k) => k.split('/')[1]), [associatedKey]);
  const { city, layers, loading, error } = useCityLayers(layerIds);
  const points = useMemo<MapPoint[]>(() => [{ id: 'subject', latitude, longitude, color, radius: 10, label: [title, 'Reported location'] }], [latitude, longitude, color, title]);
  const inside = city.data
    ? longitude >= city.data.bbox[0] && longitude <= city.data.bbox[2] && latitude >= city.data.bbox[1] && latitude <= city.data.bbox[3]
    : true;

  if (!city.data) {
    if (city.isPending && city.fetchStatus !== 'idle') return <SkeletonRows rows={4} />;
    if (city.isError) return <ErrorState error={city.error} onRetry={() => city.refetch()} compact />;
    return <EmptyState title="City map not available">Sign in to the Urban ATC server to see the City Blueprint map.</EmptyState>;
  }
  return (
    <div className="space-y-2 p-4">
      {!inside ? (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">
          This record was located outside {city.data.city_name} (reported before the City Blueprint was introduced), so it is off the city map.
        </p>
      ) : null}
      <CityBlueprintMap
        city={city.data}
        layers={layers}
        points={points}
        highlightIds={highlightIds}
        center={inside ? [latitude, longitude] : undefined}
        zoom={17}
        ariaLabel={`City Blueprint map of the location of ${title}`}
        className="h-[360px]"
      />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
        <span className="flex items-center gap-1.5"><LegendSwatch color={color} /> This record</span>
        <span className="flex items-center gap-1.5"><LegendSwatch color="#f59e0b" kind="ring" /> Associated city features</span>
        {departmentLayers?.[0] ? (
          <span className="flex items-center gap-1.5"><LegendSwatch color={CITY_LAYER_COLOR[departmentLayers[0]]} kind="line" /> Department network</span>
        ) : null}
        <span className="flex items-center gap-1.5"><LegendSwatch color={CITY_LAYER_COLOR['healthcare-facilities']} /> Healthcare</span>
        <span className="flex items-center gap-1.5"><LegendSwatch color={CITY_LAYER_COLOR['educational-institutions']} /> Education</span>
        {loading ? <span className="flex items-center gap-1"><Spinner className="size-3" /> Loading map layers…</span> : null}
        {error ? <span className="text-red-700">Some map layers could not be loaded.</span> : null}
      </div>
      <p className="text-[11px] text-slate-500">{city.data.disclaimer ?? 'City Blueprint: simulated city data, not real-world infrastructure.'}</p>
    </div>
  );
}
