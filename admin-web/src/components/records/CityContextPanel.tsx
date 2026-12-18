import { CityFeatureList } from '@/components/map/CityFeatureList';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/States';
import { useIncidentCityContext } from '@/data/cityBlueprint';
import { humanize } from '@/lib/format';

const GROUP_LABEL: Record<string, string> = {
  roads: 'Roads and junctions',
  traffic: 'Traffic infrastructure',
  water: 'Water infrastructure',
  electricity: 'Electricity infrastructure',
  waste: 'Waste management',
};

/**
 * The incident's place in the City Blueprint: what was stored when it was reported (district and
 * associated features) and what is around it now. Read-only structured data from
 * GET /blueprint/incidents/{id}/context, prepared for the coordinating agents; no AI here.
 */
export function CityContextPanel({ incidentId }: { incidentId: string }) {
  const query = useIncidentCityContext(incidentId);
  const data = query.data;
  return (
    <Panel
      title="City Blueprint context"
      description="District, associated features and nearby infrastructure and places from the City Blueprint (simulated data). Proximity alone is not a dependency."
    >
      {query.isPending && query.fetchStatus !== 'idle' ? (
        <SkeletonRows rows={4} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} compact />
      ) : !data ? (
        <EmptyState title="Not available">The City Blueprint context needs the Urban ATC server.</EmptyState>
      ) : (
        <div className="grid gap-4 p-4 text-sm lg:grid-cols-2">
          <div className="space-y-3">
            <dl className="grid grid-cols-[130px_1fr] gap-x-2 gap-y-1 text-xs">
              <dt className="text-slate-500">Location source</dt>
              <dd>{data.location_source === 'CITY_BLUEPRINT' ? 'Picked on the city map' : data.location_source === 'GPS' ? 'Device GPS (legacy report)' : '—'}</dd>
              <dt className="text-slate-500">Inside the city</dt>
              <dd>{data.context.location.inside_city ? 'Yes' : 'No'}</dd>
              <dt className="text-slate-500">District</dt>
              <dd>
                {data.context.location.district_name ?? '—'}{' '}
                {data.context.location.district_id ? <span className="font-mono text-[11px] text-slate-500">{data.context.location.district_id}</span> : null}
              </dd>
              <dt className="text-slate-500">Location</dt>
              <dd>{data.context.location.description}</dd>
              <dt className="text-slate-500">Dataset</dt>
              <dd className="font-mono text-[11px]">
                {data.context.dataset_id} v{data.context.dataset_version}
              </dd>
            </dl>
            <CityFeatureList
              title="Associated when reported"
              refs={data.stored_reference?.features ?? []}
              empty="No City Blueprint features were stored with this report."
            />
            <CityFeatureList title="Linked in the dataset" refs={data.context.linked_features} empty="No dataset links from the associated features." />
          </div>
          <div className="space-y-3">
            {Object.entries(data.context.infrastructure).map(([group, refs]) => (
              <CityFeatureList key={group} title={`${GROUP_LABEL[group] ?? humanize(group)} within ${data.context.radius_m} m`} refs={refs.slice(0, 5)} empty="None nearby." />
            ))}
            <CityFeatureList title={`Important places within ${data.context.place_radius_m} m`} refs={data.context.places.slice(0, 8)} empty="None nearby." />
            {Object.keys(data.context.place_counts).length ? (
              <p className="text-xs text-slate-500">
                {Object.entries(data.context.place_counts)
                  .map(([type, n]) => `${n} ${humanize(type).toLowerCase()}`)
                  .join(' · ')}
              </p>
            ) : null}
            <p className="text-[11px] text-slate-500">{data.context.note}</p>
          </div>
        </div>
      )}
    </Panel>
  );
}
