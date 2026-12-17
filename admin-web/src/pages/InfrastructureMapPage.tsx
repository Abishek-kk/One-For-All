import { ZoomIn } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import type { AssetCategory, PlaceCategory } from '@/api/aiTypes';
import { serverApi } from '@/api/endpoints';
import { useSession } from '@/auth/useAuth';
import { MapView, type MapBounds, type MapPoint } from '@/components/map/MapView';
import { LegendSwatch } from '@/components/map/Legend';
import { CATEGORY_STYLE, PLACE_STYLE, PLANNED_WORK_COLOR, SEVERITY_COLOR } from '@/components/map/mapStyles';
import { Notice, PageHeader } from '@/components/ui/Page';
import { Panel } from '@/components/ui/Panel';
import { Spinner } from '@/components/ui/States';
import { formatDateTime, formatNumber } from '@/lib/format';
import { STATUS_LABEL } from '@/lib/status';

const MAX_SPAN = 0.5; // degrees: the server's bbox limit
const LAYERS: { key: string; label: string; categories: AssetCategory[] }[] = [
  { key: 'roads', label: 'Roads and routes', categories: ['ROAD'] },
  { key: 'water', label: 'Water infrastructure', categories: ['WATER_PIPELINE', 'WATER_ASSET', 'DRAINAGE'] },
  { key: 'power', label: 'Electricity infrastructure', categories: ['ELECTRICITY_LINE', 'ELECTRICITY_ASSET'] },
  { key: 'waste', label: 'Waste facilities and routes', categories: ['WASTE_ROUTE', 'WASTE_FACILITY'] },
];
const PLACE_LAYER: PlaceCategory[] = ['HOSPITAL', 'SCHOOL', 'COLLEGE'];

const round = (n: number) => Math.round(n * 1e4) / 1e4;

export function InfrastructureMapPage() {
  const navigate = useNavigate();
  const { user } = useSession();
  const [bounds, setBounds] = useState<MapBounds | null>(null);
  const [on, setOn] = useState<Record<string, boolean>>({ roads: true, water: true, power: true, waste: true, places: true, incidents: true, works: true });
  const [hideSimulated, setHideSimulated] = useState(false);

  const span = bounds ? Math.max(bounds.east - bounds.west, bounds.north - bounds.south) : Infinity;
  const bbox = bounds && span <= MAX_SPAN ? [bounds.west, bounds.south, bounds.east, bounds.north].map(round).join(',') : undefined;
  const center = bounds ? { lat: (bounds.north + bounds.south) / 2, lng: (bounds.east + bounds.west) / 2 } : null;
  const radius = bounds ? Math.min(10_000, Math.round(((bounds.north - bounds.south) * 111_000) / 2)) : 0;

  const key = ['live', user.id, 'map'];
  const incidents = useQuery({ queryKey: [...key, 'incidents'], queryFn: () => serverApi.incidentMarkers({}) });
  const works = useQuery({ queryKey: [...key, 'works'], queryFn: () => serverApi.activePlannedWork() });
  const assets = useQuery({ queryKey: [...key, 'assets', bbox], queryFn: () => serverApi.infrastructure({ bbox }), enabled: Boolean(bbox) });
  const places = useQuery({
    queryKey: [...key, 'places', center && round(center.lat), center && round(center.lng), radius],
    queryFn: () => serverApi.nearbyPlaces(center!.lat, center!.lng, radius),
    enabled: Boolean(bbox && center),
  });

  const features = useMemo(() => {
    const visible = new Set(LAYERS.filter((l) => on[l.key]).flatMap((l) => l.categories));
    return (assets.data?.features ?? []).filter((f) => visible.has(f.properties.category) && !(hideSimulated && f.properties.simulated));
  }, [assets.data, on, hideSimulated]);

  const points = useMemo<MapPoint[]>(() => {
    const list: MapPoint[] = [];
    if (on.places)
      (places.data?.items ?? [])
        .filter((p) => PLACE_LAYER.includes(p.category))
        .forEach((p) => list.push({ id: `place:${p.id}`, latitude: p.latitude, longitude: p.longitude, color: PLACE_STYLE[p.category].color, radius: 6, label: [p.name, PLACE_STYLE[p.category].label.replace(/s$/, ''), `Source: ${p.data_source}`] }));
    if (on.works)
      (works.data?.items ?? [])
        .filter((w) => w.location && !(hideSimulated && w.reliability.simulated))
        .forEach((w) =>
          list.push({
            id: `work:${w.entity_id}`,
            latitude: w.location!.latitude,
            longitude: w.location!.longitude,
            color: PLANNED_WORK_COLOR,
            shape: 'ring',
            radius: 9,
            dashed: w.reliability.status !== 'VERIFIED',
            label: [w.name, `Planned work ${w.reference} · ${w.department.name}`, w.planned_start ? `${formatDateTime(w.planned_start)} – ${w.planned_end ? formatDateTime(w.planned_end) : 'open'}` : '', `Data: ${w.reliability.status.toLowerCase()}`].filter(Boolean),
          }),
        );
    if (on.incidents)
      (incidents.data?.items ?? []).forEach((i) =>
        list.push({ id: `incident:${i.id}`, latitude: i.latitude, longitude: i.longitude, color: SEVERITY_COLOR[i.severity], radius: 8, label: [i.title, `${i.incident_number} · ${i.department.name}`, `${STATUS_LABEL[i.status]} · reported ${formatDateTime(i.reported_at)}`, 'Click to open'] }),
      );
    return list;
  }, [on, places.data, works.data, incidents.data, hideSimulated]);

  const counts = useMemo(() => {
    const all = assets.data?.features ?? [];
    return {
      verified: all.filter((f) => !f.properties.simulated && f.properties.verification_status === 'VERIFIED').length,
      unverified: all.filter((f) => !f.properties.simulated && f.properties.verification_status !== 'VERIFIED').length,
      simulated: all.filter((f) => f.properties.simulated).length,
    };
  }, [assets.data]);

  const loading = assets.isFetching || incidents.isFetching || works.isFetching || places.isFetching;
  const failed = [assets, incidents, works, places].find((q) => q.isError);

  return (
    <div className="mx-auto max-w-[1600px] space-y-4">
      <PageHeader title="Infrastructure map" description="Infrastructure, public facilities, reported incidents and ongoing planned work from the Urban ATC GIS service. Only data the server holds is drawn." />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_300px]">
        <div className="relative">
          <MapView
            ariaLabel="City infrastructure map"
            className="h-[calc(100dvh-14rem)] min-h-[460px]"
            points={points}
            features={features}
            zoom={14}
            fitToData
            onMoveEnd={setBounds}
            onSelect={(id) => {
              if (id.startsWith('incident:')) navigate(`/records/incidents/${id.slice(9)}`);
              if (id.startsWith('work:')) navigate(`/records/planned-works/${id.slice(5)}`);
            }}
          />
          {bounds && !bbox ? (
            <div className="pointer-events-none absolute inset-x-0 top-3 z-[500] mx-auto flex w-fit items-center gap-2 rounded-md bg-white/95 px-3 py-2 text-xs text-slate-700 shadow">
              <ZoomIn className="size-4" aria-hidden /> Zoom in to load infrastructure (the server serves at most {MAX_SPAN}° across).
            </div>
          ) : null}
          {loading ? (
            <div className="absolute bottom-3 left-3 z-[500] flex items-center gap-2 rounded-md bg-white/95 px-2.5 py-1.5 text-xs text-slate-600 shadow">
              <Spinner className="size-3" /> Loading map data…
            </div>
          ) : null}
        </div>

        <div className="space-y-4">
          <Panel title="Layers">
            <fieldset className="space-y-2 p-4 text-sm">
              <legend className="sr-only">Visible layers</legend>
              {LAYERS.map((l) => (
                <label key={l.key} className="flex items-start gap-2">
                  <input type="checkbox" className="mt-1" checked={on[l.key]} onChange={(e) => setOn({ ...on, [l.key]: e.target.checked })} />
                  <span>
                    {l.label}
                    <span className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-slate-500">
                      {l.categories.map((c) => (
                        <span key={c} className="flex items-center gap-1">
                          <LegendSwatch color={CATEGORY_STYLE[c].color} kind="line" /> {CATEGORY_STYLE[c].label}
                        </span>
                      ))}
                    </span>
                  </span>
                </label>
              ))}
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={on.places} onChange={(e) => setOn({ ...on, places: e.target.checked })} />
                Hospitals and schools
                <LegendSwatch color={PLACE_STYLE.HOSPITAL.color} /> <LegendSwatch color={PLACE_STYLE.SCHOOL.color} />
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={on.incidents} onChange={(e) => setOn({ ...on, incidents: e.target.checked })} />
                Reported incidents
                <LegendSwatch color={SEVERITY_COLOR.CRITICAL} /> <LegendSwatch color={SEVERITY_COLOR.MEDIUM} />
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={on.works} onChange={(e) => setOn({ ...on, works: e.target.checked })} />
                Ongoing planned work <LegendSwatch color={PLANNED_WORK_COLOR} kind="ring" />
              </label>
              <label className="flex items-center gap-2 border-t border-slate-100 pt-2">
                <input type="checkbox" checked={hideSimulated} onChange={(e) => setHideSimulated(e.target.checked)} />
                Hide simulated data
              </label>
            </fieldset>
          </Panel>

          <Panel title="Data reliability in view">
            <div className="space-y-2 p-4 text-sm">
              <p className="flex items-center justify-between gap-2"><span className="flex items-center gap-2"><LegendSwatch color="#334155" kind="line" /> Verified on site</span><span className="tabular-nums">{formatNumber(counts.verified)}</span></p>
              <p className="flex items-center justify-between gap-2"><span className="flex items-center gap-2"><LegendSwatch color="#334155" kind="line" dashed /> Unverified</span><span className="tabular-nums">{formatNumber(counts.unverified)}</span></p>
              <p className="flex items-center justify-between gap-2"><span className="flex items-center gap-2"><LegendSwatch color="#b91c1c" kind="line" dashed /> Simulated (sample data)</span><span className="tabular-nums">{formatNumber(counts.simulated)}</span></p>
              <p className="text-xs text-slate-500">
                Dashed lines and outlines are not confirmed on site. Each item’s tooltip names its source and whether it is simulated. An area with
                nothing drawn has no mapped data on the server; it is not confirmed to be empty.
              </p>
              {assets.data && assets.data.total > assets.data.features.length ? <p className="text-xs text-amber-800">Showing {formatNumber(assets.data.features.length)} of {formatNumber(assets.data.total)} assets: zoom in for the rest.</p> : null}
              {assets.data?.attribution ? <p className="text-[11px] text-slate-500">{assets.data.attribution}</p> : null}
            </div>
          </Panel>

          {failed ? <Notice tone="danger" title="Some map data could not be loaded">{(failed.error as Error).message}</Notice> : null}
        </div>
      </div>
    </div>
  );
}
