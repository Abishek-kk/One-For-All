import { useQuery } from '@tanstack/react-query';
import { ExternalLink, X } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import type { CityFeature, CityFeatureRef } from '@/api/cityBlueprint';
import type { DepartmentCode } from '@/api/types';
import { serverApi } from '@/api/endpoints';
import { useSession } from '@/auth/useAuth';
import { CityBlueprintMap, type MapPoint } from '@/components/map/CityBlueprintMap';
import { CITY_LAYER_COLOR } from '@/components/map/cityStyles';
import { CityFeatureList } from '@/components/map/CityFeatureList';
import { LegendSwatch } from '@/components/map/Legend';
import { PLANNED_WORK_COLOR } from '@/components/map/mapStyles';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Notice, PageHeader } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from '@/components/ui/States';
import { useCityBlueprint, useCityFeature, useCityLayers } from '@/data/cityBlueprint';
import { useIncident, usePlanLookup } from '@/data/live';
import { DEPARTMENTS, departmentName } from '@/lib/departments';
import { formatDateTime, formatNumber, humanize } from '@/lib/format';
import { PLAN_STATUS_LABEL, PLAN_STATUS_TONE } from '@/lib/labels';
import { SEVERITY_LABEL, SEVERITY_TONE, STATUS_LABEL, STATUS_TONE } from '@/lib/status';

/** Incident markers are coloured by department (the legend names each colour). */
const DEPARTMENT_COLOR: Record<DepartmentCode, string> = {
  WATER: '#0369a1',
  ROADS_TRAFFIC: '#b91c1c',
  ELECTRICITY: '#ca8a04',
  WASTE_MANAGEMENT: '#15803d',
};
const SEVERITY_RADIUS = { CRITICAL: 11, HIGH: 9.5, MEDIUM: 8, LOW: 7 } as const;

/** Layer toggles: the blueprint's display groups. */
const GROUPS: { key: string; label: string; on: boolean }[] = [
  { key: 'master', label: 'City base (boundary, land use, water bodies)', on: true },
  { key: 'districts', label: 'Districts and zones', on: true },
  { key: 'roads', label: 'Roads and junctions', on: true },
  { key: 'traffic', label: 'Traffic infrastructure', on: false },
  { key: 'water', label: 'Water infrastructure', on: false },
  { key: 'electricity', label: 'Electricity infrastructure', on: false },
  { key: 'waste', label: 'Waste management', on: false },
  { key: 'educational', label: 'Schools, colleges, universities', on: true },
  { key: 'healthcare', label: 'Hospitals and clinics', on: true },
  { key: 'commercial', label: 'Hotels, markets, restaurants', on: false },
  { key: 'public', label: 'Parks and public facilities', on: true },
  { key: 'transport', label: 'Transport facilities', on: false },
];

type Selection = { kind: 'incident'; id: string } | { kind: 'feature'; id: string; layerId: string } | null;

export function InfrastructureMapPage() {
  const navigate = useNavigate();
  const { user, mode } = useSession();
  const [on, setOn] = useState<Record<string, boolean>>(() => ({
    ...Object.fromEntries(GROUPS.map((g) => [g.key, g.on])),
    incidents: true,
    works: true,
  }));
  const [department, setDepartment] = useState<DepartmentCode | 'ALL'>('ALL');
  const [selection, setSelection] = useState<Selection>(null);

  const { city: cityQuery } = useCityBlueprint();
  const city = cityQuery.data;
  const selectedIncident = useIncident(selection?.kind === 'incident' ? selection.id : '');
  // The layers of the selected incident's associated features are loaded even when toggled off,
  // so the highlight is always visible.
  const associatedLayers = (selection?.kind === 'incident' ? (selectedIncident.data?.city_reference?.features ?? []) : [])
    .map((f) => f.layer_id)
    .concat(selection?.kind === 'feature' ? [selection.layerId] : [])
    .join(',');
  const visibleLayerIds = useMemo(
    () => (city ? [...new Set([...city.layers.filter((l) => on[l.group]).map((l) => l.id), ...associatedLayers.split(',').filter(Boolean)])] : []),
    [city, on, associatedLayers],
  );
  const { layers, loading, error } = useCityLayers(visibleLayerIds);

  const live = mode === 'live';
  const key = ['live', user.id, 'city-map'];
  const incidents = useQuery({ queryKey: [...key, 'incidents'], queryFn: () => serverApi.incidentMarkers({}), enabled: live });
  const works = useQuery({ queryKey: [...key, 'works'], queryFn: () => serverApi.activePlannedWork(), enabled: live });

  const highlightIds = useMemo(() => {
    if (selection?.kind === 'feature') return [selection.id];
    if (selection?.kind === 'incident') return selectedIncident.data?.city_feature_ids ?? [];
    return [];
  }, [selection, selectedIncident.data]);

  const points = useMemo<MapPoint[]>(() => {
    const list: MapPoint[] = [];
    if (on.works)
      (works.data?.items ?? [])
        .filter((w) => w.location && (department === 'ALL' || w.department.code === department))
        .forEach((w) =>
          list.push({
            id: `work:${w.entity_id}`,
            latitude: w.location!.latitude,
            longitude: w.location!.longitude,
            color: PLANNED_WORK_COLOR,
            shape: 'ring',
            radius: 9,
            label: [w.name, `Planned work ${w.reference} · ${w.department.name}`, w.planned_start ? `From ${formatDateTime(w.planned_start)}` : ''].filter(Boolean),
          }),
        );
    if (on.incidents)
      (incidents.data?.items ?? [])
        .filter((i) => department === 'ALL' || i.department.code === department)
        .forEach((i) =>
          list.push({
            id: `incident:${i.id}`,
            latitude: i.latitude,
            longitude: i.longitude,
            color: DEPARTMENT_COLOR[i.department.code],
            radius: SEVERITY_RADIUS[i.severity],
            label: [i.title, `${i.incident_number} · ${i.department.name}`, `${STATUS_LABEL[i.status]} · ${SEVERITY_LABEL[i.severity]} · ${formatDateTime(i.reported_at)}`, 'Click for details'],
          }),
        );
    return list;
  }, [on, incidents.data, works.data, department]);

  const outside = useMemo(() => {
    if (!city) return 0;
    const [minLon, minLat, maxLon, maxLat] = city.bbox;
    return (incidents.data?.items ?? []).filter((i) => i.longitude < minLon || i.longitude > maxLon || i.latitude < minLat || i.latitude > maxLat).length;
  }, [city, incidents.data]);

  const counts = useMemo(() => {
    const all = incidents.data?.items ?? [];
    return DEPARTMENTS.map((d) => ({ ...d, count: all.filter((i) => i.department.code === d.code).length }));
  }, [incidents.data]);

  const failed = error ?? incidents.error ?? works.error;

  return (
    <div className="mx-auto max-w-[1600px] space-y-4">
      <PageHeader
        title="City Blueprint map"
        description={`${city?.city_name ?? 'Navapura'}, the simulated city shared with the field workers' app: infrastructure layers, important places, reported incidents and planned work. Every layer is simulated data from the City Blueprint.`}
      />

      {!cityQuery.isPending && !city ? (
        cityQuery.isError ? (
          <ErrorState error={cityQuery.error} onRetry={() => cityQuery.refetch()} />
        ) : (
          <Notice tone="warning" title="City map not available">
            The demo preview has no City Blueprint source. Sign in to the Urban ATC server, or set VITE_CITY_BLUEPRINT_URL to the UrbanATC-CityBlueprint dev server.
          </Notice>
        )
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="relative">
          {city ? (
            <CityBlueprintMap
              city={city}
              layers={layers}
              points={points}
              highlightIds={highlightIds}
              ariaLabel={`${city.city_name} City Blueprint map`}
              className="h-[calc(100dvh-13rem)] min-h-[480px]"
              onSelectPoint={(id) => {
                if (id.startsWith('incident:')) setSelection({ kind: 'incident', id: id.slice(9) });
                if (id.startsWith('work:')) navigate(`/records/planned-works/${id.slice(5)}`);
              }}
              onSelectFeature={(feature: CityFeature, layerId) => setSelection({ kind: 'feature', id: feature.properties.id, layerId })}
              onSelectNothing={() => setSelection(null)}
            />
          ) : (
            <div className="grid h-[480px] place-items-center rounded-md border border-slate-200 bg-[#cfe3f1] text-sm text-slate-600">
              {cityQuery.isPending ? (
                <span className="flex items-center gap-2">
                  <Spinner /> Loading the city map…
                </span>
              ) : (
                'No map'
              )}
            </div>
          )}
          {loading || incidents.isFetching ? (
            <div className="absolute bottom-8 left-3 z-[500] flex items-center gap-2 rounded-md bg-white/95 px-2.5 py-1.5 text-xs text-slate-600 shadow">
              <Spinner className="size-3" /> Loading map data…
            </div>
          ) : null}
        </div>

        <div className="space-y-4">
          {selection?.kind === 'incident' ? (
            <IncidentCard id={selection.id} query={selectedIncident} onClose={() => setSelection(null)} onFeature={(f) => setSelection({ kind: 'feature', id: f.feature_id, layerId: f.layer_id })} />
          ) : selection?.kind === 'feature' ? (
            <FeatureCard id={selection.id} layerId={selection.layerId} layers={layers} live={live} onClose={() => setSelection(null)} onFeature={(f) => setSelection({ kind: 'feature', id: f.feature_id, layerId: f.layer_id })} />
          ) : null}

          <Panel title="Incidents">
            <div className="space-y-3 p-4 text-sm">
              {!live ? <p className="text-xs text-slate-500">Reported incidents are shown when signed in to the Urban ATC server.</p> : null}
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={on.incidents} onChange={(e) => setOn({ ...on, incidents: e.target.checked })} />
                Reported incidents
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={on.works} onChange={(e) => setOn({ ...on, works: e.target.checked })} />
                Ongoing planned work <LegendSwatch color={PLANNED_WORK_COLOR} kind="ring" />
              </label>
              <label className="block text-xs text-slate-600">
                Department
                <select className="mt-1 block w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm" value={department} onChange={(e) => setDepartment(e.target.value as DepartmentCode | 'ALL')}>
                  <option value="ALL">All departments</option>
                  {DEPARTMENTS.map((d) => (
                    <option key={d.code} value={d.code}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </label>
              <ul className="space-y-1 text-xs text-slate-600">
                {counts.map((d) => (
                  <li key={d.code} className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2">
                      <LegendSwatch color={DEPARTMENT_COLOR[d.code]} /> {d.name}
                    </span>
                    <span className="tabular-nums">{formatNumber(d.count)}</span>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-slate-500">Marker size shows the reported severity. Click a marker for its details.</p>
              {outside > 0 ? (
                <p className="text-xs text-amber-800">{formatNumber(outside)} older incident(s) were reported outside the city (before the City Blueprint) and are not on this map.</p>
              ) : null}
            </div>
          </Panel>

          <Panel title="Layers">
            <fieldset className="space-y-1.5 p-4 text-sm">
              <legend className="sr-only">Visible layers</legend>
              {GROUPS.map((g) => {
                const groupLayers = city?.layers.filter((l) => l.group === g.key) ?? [];
                const count = groupLayers.reduce((n, l) => n + l.feature_count, 0);
                return (
                  <label key={g.key} className="flex items-center gap-2">
                    <input type="checkbox" checked={on[g.key]} onChange={(e) => setOn({ ...on, [g.key]: e.target.checked })} />
                    <LegendSwatch color={CITY_LAYER_COLOR[groupLayers[0]?.id ?? ''] ?? '#64748b'} kind={['roads', 'water', 'electricity'].includes(g.key) ? 'line' : undefined} />
                    <span className="flex-1">{g.label}</span>
                    <span className="text-xs tabular-nums text-slate-400">{formatNumber(count)}</span>
                  </label>
                );
              })}
              <p className="pt-2 text-xs text-slate-500">Dense layers (junctions, network nodes, service connections, bins) appear when zoomed in.</p>
            </fieldset>
          </Panel>

          {failed ? <Notice tone="danger" title="Some map data could not be loaded">{(failed as Error).message}</Notice> : null}
        </div>
      </div>
    </div>
  );
}

function IncidentCard({
  id,
  query,
  onClose,
  onFeature,
}: {
  id: string;
  query: ReturnType<typeof useIncident>;
  onClose: () => void;
  onFeature: (f: CityFeatureRef) => void;
}) {
  const plans = usePlanLookup();
  const plan = plans.lookup.get(id);
  const i = query.data;
  return (
    <Panel title="Incident" actions={<CloseButton onClose={onClose} />}>
      {query.isPending ? (
        <SkeletonRows rows={3} />
      ) : query.isError || !i ? (
        <ErrorState error={query.error} onRetry={() => query.refetch()} compact />
      ) : (
        <div className="space-y-3 p-4 text-sm">
          <div>
            <p className="font-semibold text-slate-900">{i.title}</p>
            <p className="text-xs text-slate-500">
              {i.incident_number} · {departmentName(i.department.code)}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Badge tone={STATUS_TONE[i.status]} dot>{STATUS_LABEL[i.status]}</Badge>
            <Badge tone={SEVERITY_TONE[i.severity]}>{SEVERITY_LABEL[i.severity]}</Badge>
            {plan ? <Badge tone={PLAN_STATUS_TONE[plan.status]}>Plan: {PLAN_STATUS_LABEL[plan.status]}</Badge> : <Badge>No decision yet</Badge>}
          </div>
          <dl className="grid grid-cols-[110px_1fr] gap-x-2 gap-y-1 text-xs">
            <dt className="text-slate-500">Category</dt>
            <dd>{humanize(i.incident_type)}</dd>
            <dt className="text-slate-500">Location</dt>
            <dd>{i.location_description ?? '—'}</dd>
            <dt className="text-slate-500">District</dt>
            <dd>{i.city_reference?.district_name ?? i.city_district_id ?? '—'}</dd>
            <dt className="text-slate-500">Reported</dt>
            <dd>{formatDateTime(i.reported_at)}</dd>
          </dl>
          {i.description ? <p className="line-clamp-4 whitespace-pre-line text-xs text-slate-700">{i.description}</p> : null}
          <CityFeatureList title="Associated City Blueprint features" refs={i.city_reference?.features ?? []} empty="No City Blueprint features are associated with this record." onFeature={onFeature} />
          <Link to={`/records/incidents/${i.id}`} className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline">
            Open incident (analysis, decisions, action plans) <ExternalLink className="size-3.5" aria-hidden />
          </Link>
        </div>
      )}
    </Panel>
  );
}

function FeatureCard({
  id,
  layerId,
  layers,
  live,
  onClose,
  onFeature,
}: {
  id: string;
  layerId: string;
  layers: Record<string, CityFeature[]>;
  live: boolean;
  onClose: () => void;
  onFeature: (f: CityFeatureRef) => void;
}) {
  const local = layers[layerId]?.find((f) => f.properties.id === id);
  const server = useCityFeature(live ? id : null);
  const feature = server.data?.feature ?? local;
  const props = feature ? Object.entries(feature.properties).filter(([k, v]) => v !== null && v !== '' && !(Array.isArray(v) && v.length === 0) && !['id', 'name', 'feature_type'].includes(k)) : [];
  return (
    <Panel title="City Blueprint feature" actions={<CloseButton onClose={onClose} />}>
      {!feature ? (
        server.isPending ? <SkeletonRows rows={3} /> : <EmptyState title="Feature not found" />
      ) : (
        <div className="space-y-3 p-4 text-sm">
          <div>
            <p className="font-semibold text-slate-900">{feature.properties.name ?? id}</p>
            <p className="text-xs text-slate-500">
              {humanize(feature.properties.feature_type)} · <span className="font-mono">{id}</span>
            </p>
          </div>
          <Badge tone="warning">Simulated data</Badge>
          <dl className="grid max-h-64 grid-cols-[130px_1fr] gap-x-2 gap-y-1 overflow-auto text-xs">
            {props.map(([k, v]) => (
              <FragmentRow key={k} label={humanize(k)} value={Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : String(v)} />
            ))}
          </dl>
          {server.data?.linked_features.length ? <CityFeatureList title="Linked in the dataset" refs={server.data.linked_features} onFeature={onFeature} /> : null}
        </div>
      )}
    </Panel>
  );
}

function FragmentRow({ label, value }: { label: string; value: string }) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className="break-words">{value}</dd>
    </>
  );
}

function CloseButton({ onClose }: { onClose: () => void }) {
  return (
    <Button variant="ghost" onClick={onClose} aria-label="Close details">
      <X className="size-4" aria-hidden />
    </Button>
  );
}
