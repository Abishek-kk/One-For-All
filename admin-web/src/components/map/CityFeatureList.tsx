import type { CityFeatureRef } from '@/api/cityBlueprint';
import { CITY_LAYER_COLOR } from '@/components/map/cityStyles';
import { humanize } from '@/lib/format';

/** How a feature relates to a record. Proximity is never presented as a dependency. */
function relationLabel(f: CityFeatureRef): string {
  const distance = f.distance_m != null ? `${Math.round(f.distance_m)} m` : null;
  if (f.relation === 'selected_by_reporter') return `picked by the reporter${distance ? `, ${distance}` : ''}`;
  if (f.relation === 'linked_by_id') return `linked in the dataset (${humanize(f.via ?? 'reference')})`;
  return `nearby${distance ? `, ${distance}` : ''} (proximity only, not a confirmed dependency)`;
}

/** A list of City Blueprint features with their IDs and relation to the record. */
export function CityFeatureList({
  refs,
  title,
  empty = 'None.',
  onFeature,
}: {
  refs: CityFeatureRef[];
  title?: string;
  empty?: string;
  onFeature?: (f: CityFeatureRef) => void;
}) {
  return (
    <div>
      {title ? <p className="mb-1 text-xs font-medium text-slate-700">{title}</p> : null}
      {refs.length === 0 ? (
        <p className="text-xs text-slate-500">{empty}</p>
      ) : (
        <ul className="space-y-1 text-xs">
          {refs.map((f) => (
            <li key={`${f.relation}:${f.feature_id}`} className="flex items-start gap-2">
              <span aria-hidden className="mt-1 size-2 shrink-0 rounded-full" style={{ background: CITY_LAYER_COLOR[f.layer_id] ?? '#64748b' }} />
              <span className="min-w-0 flex-1">
                {onFeature ? (
                  <button type="button" className="text-left font-medium text-blue-700 hover:underline" onClick={() => onFeature(f)}>
                    {f.name || f.feature_id}
                  </button>
                ) : (
                  <span className="font-medium text-slate-800">{f.name || f.feature_id}</span>
                )}{' '}
                <span className="font-mono text-[11px] text-slate-500">{f.feature_id}</span>
                <span className="block text-slate-500">
                  {humanize(f.feature_type)} · {relationLabel(f)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
