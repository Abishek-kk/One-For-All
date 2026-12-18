import { Maximize2, Minus, Plus } from 'lucide-react-native';
import { memo, useEffect, useMemo, useRef, useState, type ComponentRef } from 'react';
import {
  Pressable,
  StyleSheet,
  View,
  type GestureResponderEvent,
  type LayoutChangeEvent,
} from 'react-native';
import Svg, { Circle, G, Path, Rect, Text as SvgText } from 'react-native-svg';

import { theme } from '@/theme';
import type { CityBlueprintInfo, CityFeature, Position } from '@/types/cityBlueprint';
import {
  areaPath,
  linePath,
  makeProjection,
  pointPath,
  representativePoint,
  type Projection,
} from '@/utils/cityGeometry';

/** Colours of the City Blueprint layers (the same families as the blueprint viewer). */
export const CITY_COLORS = {
  sea: '#cfe3f1',
  land: '#f4f1ea',
  boundary: '#475569',
  district: '#94a3b8',
  water: '#9ecae1',
  waterLine: '#4b9fd5',
  roadMajor: '#475569',
  roadMinor: '#a3adb9',
  health: '#e11d74',
  education: '#7c3aed',
  public: '#0f766e',
  park: '#bbf7d0',
  commercial: '#1d4ed8',
  waterNetwork: '#1686c2',
  power: '#d97706',
  waste: '#15803d',
  traffic: '#dc2626',
} as const;

const DISTRICT_FILL: Record<string, string> = {
  'DIST-RES': '#fef3c7',
  'DIST-CBD': '#e0e7ff',
  'DIST-COM': '#fde4cf',
  'DIST-EDU': '#ede9fe',
  'DIST-HLT': '#fce7f3',
  'DIST-IND': '#e5e7eb',
  'DIST-PUB': '#e2e8f0',
};

const DEPARTMENT_COLOR: Record<string, string> = {
  'water-pipelines': CITY_COLORS.waterNetwork,
  'water-facilities': CITY_COLORS.waterNetwork,
  'power-lines': CITY_COLORS.power,
  'electricity-facilities': CITY_COLORS.power,
  'waste-collection-points': CITY_COLORS.waste,
  'waste-facilities': CITY_COLORS.waste,
  'waste-routes': CITY_COLORS.waste,
  'traffic-infrastructure': CITY_COLORS.traffic,
};

const MAJOR_ROADS = new Set(['national_highway', 'major_arterial']);
const MAX_ZOOM = 60; // times the fitted scale: about 200 m across a phone screen

interface View2D {
  s: number; // pixels per metre
  tx: number;
  ty: number;
}

export interface CityMapCanvasProps {
  info: CityBlueprintInfo;
  layers: Record<string, CityFeature[]>;
  departmentLayerIds: string[];
  showPlaces?: boolean;
  showDepartment?: boolean;
  /** The selected point, drawn as a pin. */
  selected: Position | null;
  /** False draws the pin as invalid (outside the city). */
  selectedValid?: boolean;
  /** Centre the map here; change `key` to re-centre on the same point. */
  focus?: { position: Position; acrossM: number; key: number } | null;
  interactive?: boolean;
  onTap?: (position: Position) => void;
  height?: number;
  accessibilityLabel: string;
}

function fitView(proj: Projection, w: number, h: number): View2D {
  const s = Math.min(w / proj.width, h / proj.height) * 0.94;
  return { s, tx: (w - proj.width * s) / 2, ty: (h - proj.height * s) / 2 };
}

/**
 * The City Blueprint drawn with SVG: land, districts, water, roads, important places and the
 * reporting department's network. Pan with one finger, pinch to zoom, tap to select a point.
 * No real-world map tiles are used.
 */
export function CityMapCanvas({
  info,
  layers,
  departmentLayerIds,
  showPlaces = true,
  showDepartment = true,
  selected,
  selectedValid = true,
  focus = null,
  interactive = true,
  onTap,
  height,
  accessibilityLabel,
}: CityMapCanvasProps) {
  const proj = useMemo(() => makeProjection(info.bbox), [info.bbox]);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const container = useRef<ComponentRef<typeof View>>(null);

  // The view follows the size and the requested focus until the user pans or zooms; a new
  // focus (or size) starts again from it.
  const focusKey = focus ? `${focus.key}:${focus.position.join(',')}:${focus.acrossM}` : '';
  const basis = size ? `${size.w}x${size.h}|${focusKey}` : '';
  const fit = useMemo(() => (size ? fitView(proj, size.w, size.h) : null), [proj, size]);
  const defaultView = useMemo<View2D | null>(() => {
    if (!size || !fit) return null;
    if (!focus) return fit;
    const s = Math.min(fit.s * MAX_ZOOM, Math.max(fit.s, size.w / focus.acrossM));
    const [x, y] = proj.toXY(focus.position);
    return { s, tx: size.w / 2 - x * s, ty: size.h / 2 - y * s };
    // The focus object is compared by its key.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fit, focusKey, proj, size]);
  const [userView, setUserView] = useState<{ basis: string; view: View2D } | null>(null);
  const view = userView && userView.basis === basis ? userView.view : defaultView;

  // Values the gesture callbacks read; refs are written after render, read only in events.
  const live = useRef({
    view,
    basis,
    fitScale: fit?.s ?? 1,
    proj,
    interactive,
    onTap,
    origin: { x: 0, y: 0 },
  });
  useEffect(() => {
    Object.assign(live.current, { view, basis, fitScale: fit?.s ?? 1, proj, interactive, onTap });
  });

  const onLayout = (event: LayoutChangeEvent) => {
    const { width, height: h } = event.nativeEvent.layout;
    if (width <= 0 || h <= 0) return;
    setSize({ w: width, h });
    container.current?.measureInWindow((x, y) => {
      live.current.origin = { x, y };
    });
  };

  const gesture = useRef({
    start: { s: 1, tx: 0, ty: 0 },
    startDistance: 1,
    startMid: { x: 0, y: 0 },
    touches: 0,
    moved: false,
    startedAt: 0,
    firstPage: { x: 0, y: 0 },
  });

  const clampScale = (next: number) => {
    const f = live.current.fitScale;
    return Math.max(f * 0.7, Math.min(f * MAX_ZOOM, next));
  };
  const apply = (next: View2D) => {
    live.current.view = next;
    setUserView({ basis: live.current.basis, view: next });
  };
  const begin = (event: GestureResponderEvent) => {
    const g = gesture.current;
    const touches = event.nativeEvent.touches;
    g.touches = touches.length;
    g.start = { ...(live.current.view ?? { s: 1, tx: 0, ty: 0 }) };
    if (touches.length >= 2) {
      const [a, b] = touches;
      g.startDistance = Math.hypot(a.pageX - b.pageX, a.pageY - b.pageY) || 1;
      g.startMid = { x: (a.pageX + b.pageX) / 2, y: (a.pageY + b.pageY) / 2 };
    } else if (touches.length === 1) {
      g.startMid = { x: touches[0].pageX, y: touches[0].pageY };
    }
  };
  const onGrant = (event: GestureResponderEvent) => {
    const g = gesture.current;
    g.moved = false;
    g.startedAt = event.nativeEvent.timestamp;
    g.firstPage = { x: event.nativeEvent.pageX, y: event.nativeEvent.pageY };
    container.current?.measureInWindow((x, y) => {
      live.current.origin = { x, y };
    });
    begin(event);
  };
  const onMove = (event: GestureResponderEvent) => {
    const g = gesture.current;
    const touches = event.nativeEvent.touches;
    const origin = live.current.origin;
    if (touches.length !== g.touches) begin(event); // a finger was added or lifted
    if (touches.length >= 2) {
      const [a, b] = touches;
      const distance = Math.hypot(a.pageX - b.pageX, a.pageY - b.pageY);
      const mid = { x: (a.pageX + b.pageX) / 2, y: (a.pageY + b.pageY) / 2 };
      const next = clampScale(g.start.s * (distance / g.startDistance));
      // Keep the world point under the starting midpoint under the fingers.
      const wx = (g.startMid.x - origin.x - g.start.tx) / g.start.s;
      const wy = (g.startMid.y - origin.y - g.start.ty) / g.start.s;
      apply({ s: next, tx: mid.x - origin.x - wx * next, ty: mid.y - origin.y - wy * next });
      g.moved = true;
    } else if (touches.length === 1) {
      const dx = touches[0].pageX - g.startMid.x;
      const dy = touches[0].pageY - g.startMid.y;
      if (Math.abs(dx) + Math.abs(dy) > 6) g.moved = true;
      if (g.moved) apply({ ...g.start, tx: g.start.tx + dx, ty: g.start.ty + dy });
    }
  };
  const onRelease = (event: GestureResponderEvent) => {
    const g = gesture.current;
    const { view: v, origin, onTap: tap, proj: p } = live.current;
    const { pageX, pageY, timestamp } = event.nativeEvent;
    const still = Math.abs(pageX - g.firstPage.x) + Math.abs(pageY - g.firstPage.y) < 10;
    if (!g.moved && still && timestamp - g.startedAt < 500 && v && tap) {
      const x = (pageX - origin.x - v.tx) / v.s;
      const y = (pageY - origin.y - v.ty) / v.s;
      tap(p.toLonLat(x, y));
    }
  };
  const zoomBy = (factor: number) => {
    const v = view;
    if (!v || !size) return;
    const next = clampScale(v.s * factor);
    const cx = size.w / 2;
    const cy = size.h / 2;
    apply({ s: next, tx: cx - ((cx - v.tx) / v.s) * next, ty: cy - ((cy - v.ty) / v.s) * next });
  };

  const s = view?.s ?? 1;
  const zoomLevel = s / (fit?.s || 1);
  const screen = (p: Position) => {
    const [x, y] = proj.toXY(p);
    return { x: x * s + (view?.tx ?? 0), y: y * s + (view?.ty ?? 0) };
  };

  return (
    <View
      ref={container}
      style={[styles.frame, height !== undefined ? { height } : styles.fill]}
      onLayout={onLayout}
      accessible
      accessibilityLabel={accessibilityLabel}
      onStartShouldSetResponder={() => interactive}
      onMoveShouldSetResponder={() => interactive}
      onResponderTerminationRequest={() => false}
      onResponderGrant={onGrant}
      onResponderMove={onMove}
      onResponderRelease={onRelease}
    >
      {size && view ? (
        <Svg width={size.w} height={size.h}>
          <Rect x={0} y={0} width={size.w} height={size.h} fill={CITY_COLORS.sea} />
          <G transform={`translate(${view.tx} ${view.ty}) scale(${s})`}>
            <CityLayers
              proj={proj}
              layers={layers}
              departmentLayerIds={showDepartment ? departmentLayerIds : []}
              showPlaces={showPlaces}
              s={s}
              zoomLevel={zoomLevel}
            />
          </G>
          {zoomLevel < 3
            ? info.districts.map((d) => {
                const feature = layers.districts?.find((f) => f.properties.id === d.id);
                if (!feature) return null;
                const p = screen(representativePoint(feature.geometry));
                const text = d.name.replace(' District', '').toUpperCase();
                return (
                  <G key={d.id}>
                    {/* White halo first, then the label, so it reads over roads. */}
                    <SvgText
                      x={p.x}
                      y={p.y}
                      fontSize={10}
                      fontWeight="700"
                      fill="#ffffff"
                      stroke="#ffffff"
                      strokeWidth={3}
                      textAnchor="middle"
                    >
                      {text}
                    </SvgText>
                    <SvgText
                      x={p.x}
                      y={p.y}
                      fontSize={10}
                      fontWeight="700"
                      fill="#334155"
                      textAnchor="middle"
                    >
                      {text}
                    </SvgText>
                  </G>
                );
              })
            : null}
          {selected ? <Pin {...screen(selected)} valid={selectedValid} /> : null}
        </Svg>
      ) : null}

      {interactive && view ? (
        <View style={styles.controls}>
          <MapButton
            label="Zoom in"
            onPress={() => zoomBy(2)}
            icon={<Plus size={20} color={theme.colors.textPrimary} />}
          />
          <MapButton
            label="Zoom out"
            onPress={() => zoomBy(0.5)}
            icon={<Minus size={20} color={theme.colors.textPrimary} />}
          />
          <MapButton
            label="Show the whole city"
            onPress={() => fit && setUserView({ basis, view: fit })}
            icon={<Maximize2 size={18} color={theme.colors.textPrimary} />}
          />
        </View>
      ) : null}
    </View>
  );
}

function Pin({ x, y, valid }: { x: number; y: number; valid: boolean }) {
  const color = valid ? theme.colors.primary : theme.colors.error;
  return (
    <G>
      <Circle cx={x} cy={y} r={14} fill={color} opacity={0.18} />
      <Path
        d={`M${x} ${y} l-9 -16 a11 11 0 1 1 18 0 z`}
        fill={color}
        stroke="#ffffff"
        strokeWidth={2}
      />
      <Circle cx={x} cy={y - 21} r={4} fill="#ffffff" />
    </G>
  );
}

function MapButton({
  label,
  onPress,
  icon,
}: {
  label: string;
  onPress: () => void;
  icon: React.ReactNode;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      hitSlop={6}
      style={({ pressed }) => [styles.button, pressed && styles.buttonPressed]}
    >
      {icon}
    </Pressable>
  );
}

/** The layers, in world metres. Paths are built once per dataset; only widths follow zoom. */
const CityLayers = memo(function CityLayers({
  proj,
  layers,
  departmentLayerIds,
  showPlaces,
  s,
  zoomLevel,
}: {
  proj: Projection;
  layers: Record<string, CityFeature[]>;
  departmentLayerIds: string[];
  showPlaces: boolean;
  s: number;
  zoomLevel: number;
}) {
  const base = useMemo(() => {
    const roads = layers['road-segments'] ?? [];
    const water = layers['water-bodies'] ?? [];
    return {
      boundary: areaPath(layers['city-boundary'] ?? [], proj),
      districts: (layers.districts ?? []).map((f) => ({
        id: f.properties.id,
        d: areaPath([f], proj),
      })),
      waterAreas: areaPath(water, proj),
      waterLines: linePath(
        water.filter((f) => f.geometry.type === 'LineString'),
        proj,
      ),
      major: linePath(
        roads.filter((f) => MAJOR_ROADS.has(String(f.properties.category))),
        proj,
      ),
      minor: linePath(
        roads.filter((f) => !MAJOR_ROADS.has(String(f.properties.category))),
        proj,
      ),
    };
  }, [layers, proj]);

  const placeGroups = useMemo(() => {
    const group = (id: string, color: string, fill: string) => {
      const features = layers[id] ?? [];
      return {
        id,
        color,
        fill,
        areas: areaPath(features, proj),
        points: features.filter((f) => f.geometry.type === 'Point'),
      };
    };
    return [
      group('public-facilities', CITY_COLORS.public, CITY_COLORS.park),
      group('commercial-facilities', CITY_COLORS.commercial, '#dbeafe'),
      group('educational-institutions', CITY_COLORS.education, '#ede9fe'),
      group('healthcare-facilities', CITY_COLORS.health, '#fce7f3'),
    ];
  }, [layers, proj]);

  const department = useMemo(
    () =>
      departmentLayerIds.map((id) => {
        const features = layers[id] ?? [];
        return {
          id,
          color: DEPARTMENT_COLOR[id] ?? CITY_COLORS.traffic,
          lines: linePath(
            features.filter((f) => f.geometry.type.includes('Line')),
            proj,
          ),
          areas: areaPath(features, proj),
          points: features.filter((f) => f.geometry.type === 'Point'),
        };
      }),
    [departmentLayerIds, layers, proj],
  );

  // Point symbols are rebuilt only when the zoom changes by half a step.
  const bucket = Math.round(Math.log2(s) * 2) / 2;
  const px = (n: number) => n / 2 ** bucket;
  const placePoints = useMemo(
    () => placeGroups.map((g) => pointPath(g.points, proj, px(zoomLevel > 4 ? 5 : 3.5))),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [placeGroups, proj, bucket],
  );
  const departmentPoints = useMemo(
    () => department.map((g) => pointPath(g.points, proj, px(zoomLevel > 8 ? 3.5 : 2.2))),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [department, proj, bucket],
  );

  const w = (n: number) => n / s;
  const showSmallPoints = zoomLevel >= 2.5;

  return (
    <G>
      <Path
        d={base.boundary}
        fill={CITY_COLORS.land}
        stroke={CITY_COLORS.boundary}
        strokeWidth={w(1.5)}
        strokeDasharray={`${w(6)} ${w(4)}`}
      />
      {base.districts.map((d) => (
        <Path
          key={d.id}
          d={d.d}
          fill={DISTRICT_FILL[d.id] ?? '#f1f5f9'}
          fillOpacity={0.75}
          stroke={CITY_COLORS.district}
          strokeWidth={w(1)}
          strokeDasharray={`${w(3)} ${w(3)}`}
        />
      ))}
      {showPlaces
        ? placeGroups.map((g) => (
            <Path
              key={`${g.id}-a`}
              d={g.areas}
              fill={g.fill}
              stroke={g.color}
              strokeWidth={w(1)}
              fillRule="evenodd"
            />
          ))
        : null}
      <Path
        d={base.waterAreas}
        fill={CITY_COLORS.water}
        stroke={CITY_COLORS.waterLine}
        strokeWidth={w(1)}
        fillRule="evenodd"
      />
      <Path
        d={base.waterLines}
        fill="none"
        stroke={CITY_COLORS.waterLine}
        strokeWidth={w(1.5)}
        strokeDasharray={`${w(4)} ${w(3)}`}
      />
      <Path
        d={base.minor}
        fill="none"
        stroke={CITY_COLORS.roadMinor}
        strokeWidth={w(zoomLevel > 6 ? 3 : 1.4)}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <Path
        d={base.major}
        fill="none"
        stroke={CITY_COLORS.roadMajor}
        strokeWidth={w(zoomLevel > 6 ? 5 : 2.6)}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {department.map((g) => (
        <G key={g.id}>
          {g.areas ? (
            <Path
              d={g.areas}
              fill={g.color}
              fillOpacity={0.2}
              stroke={g.color}
              strokeWidth={w(1.2)}
              fillRule="evenodd"
            />
          ) : null}
          {g.lines ? (
            <Path
              d={g.lines}
              fill="none"
              stroke={g.color}
              strokeWidth={w(zoomLevel > 6 ? 2.5 : 1.3)}
              strokeOpacity={0.9}
              strokeLinecap="round"
            />
          ) : null}
        </G>
      ))}
      {showSmallPoints
        ? department.map((g, i) =>
            departmentPoints[i] ? (
              <Path
                key={`${g.id}-p`}
                d={departmentPoints[i]}
                fill={g.color}
                stroke="#ffffff"
                strokeWidth={w(0.8)}
              />
            ) : null,
          )
        : null}
      {showPlaces
        ? placeGroups.map((g, i) =>
            placePoints[i] ? (
              <Path
                key={`${g.id}-p`}
                d={placePoints[i]}
                fill={g.color}
                stroke="#ffffff"
                strokeWidth={w(1)}
              />
            ) : null,
          )
        : null}
    </G>
  );
});

const styles = StyleSheet.create({
  frame: {
    overflow: 'hidden',
    backgroundColor: CITY_COLORS.sea,
  },
  fill: {
    flex: 1,
  },
  controls: {
    position: 'absolute',
    right: theme.spacing.md,
    top: theme.spacing.md,
    gap: theme.spacing.sm,
  },
  button: {
    width: 44,
    height: 44,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
  },
  buttonPressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
});
