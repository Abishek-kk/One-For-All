import { Check, MapPinOff, Search, X } from 'lucide-react-native';
import { useMemo, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Modal,
  Pressable,
  StyleSheet,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AppButton, AppText, Checkbox } from '@/components/ui';
import { DEPARTMENT_LAYERS, useCityBlueprint } from '@/hooks/useCityBlueprint';
import { ApiError } from '@/services/apiError';
import { locateOnServer } from '@/services/cityBlueprint';
import { theme } from '@/theme';
import type { CityLocationSelection, NearbyFeature, Position } from '@/types/cityBlueprint';
import type { Department } from '@/types/department';
import {
  formatDistance,
  geometryContains,
  humanizeType,
  makeProjection,
  nearestFeature,
  searchFeatures,
  type SearchResult,
} from '@/utils/cityGeometry';

import { CityMapCanvas } from './CityMapCanvas';

/** An asset this close to the point is offered for linking to the report. */
const ASSET_LINK_RADIUS_M = 60;

export interface CityLocationPickerProps {
  visible: boolean;
  department: Department | null;
  initial: CityLocationSelection | null;
  title?: string;
  onCancel: () => void;
  onConfirm: (selection: CityLocationSelection) => void;
}

/**
 * Full-screen City Blueprint map for choosing a report's location: search for a road or place,
 * or tap the map; tap again to move the point. Points outside the city boundary cannot be
 * confirmed. The device's GPS position is not used.
 */
export function CityLocationPicker({ visible, onCancel, ...props }: CityLocationPickerProps) {
  return (
    <Modal
      visible={visible}
      animationType="slide"
      presentationStyle="fullScreen"
      onRequestClose={onCancel}
    >
      {/* Mounted only while open, so each opening starts from the current selection. */}
      {visible ? <PickerBody onCancel={onCancel} {...props} /> : null}
    </Modal>
  );
}

function PickerBody({
  department,
  initial,
  title = 'Select location on city map',
  onCancel,
  onConfirm,
}: Omit<CityLocationPickerProps, 'visible'>) {
  const city = useCityBlueprint(department);
  const start: Position | null = initial ? [initial.longitude, initial.latitude] : null;
  const [point, setPoint] = useState<Position | null>(start);
  const [linkAsset, setLinkAsset] = useState(initial?.linkedFeature != null);
  const [query, setQuery] = useState('');
  const [focus, setFocus] = useState<{ position: Position; acrossM: number; key: number } | null>(
    start ? { position: start, acrossM: 700, key: 0 } : null,
  );
  const [showPlaces, setShowPlaces] = useState(true);
  const [showNetwork, setShowNetwork] = useState(true);
  const [checking, setChecking] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);

  const proj = useMemo(() => (city.info ? makeProjection(city.info.bbox) : null), [city.info]);

  const details = useMemo(() => {
    if (!point || !proj) return null;
    const boundary = city.layers['city-boundary']?.[0];
    const inside = boundary ? geometryContains(boundary.geometry, point, proj) : false;
    const district = (city.layers.districts ?? []).find((f) =>
      geometryContains(f.geometry, point, proj),
    );
    const road = inside
      ? nearestFeature(
          (city.layers['road-segments'] ?? []).map((feature) => ({
            feature,
            layerId: 'road-segments',
          })),
          point,
          proj,
          400,
        )
      : null;
    const assetLayers = department ? DEPARTMENT_LAYERS[department] : [];
    const asset = inside
      ? nearestFeature(
          assetLayers.flatMap((layerId) =>
            (city.layers[layerId] ?? []).map((feature) => ({ feature, layerId })),
          ),
          point,
          proj,
          ASSET_LINK_RADIUS_M,
        )
      : null;
    return {
      inside,
      districtId: district?.properties.id ?? null,
      districtName: district?.properties.name ?? null,
      road,
      asset,
    };
  }, [point, proj, city.layers, department]);

  const results = useMemo<SearchResult[]>(
    () =>
      query.trim().length >= 2
        ? searchFeatures(
            Object.entries(city.layers).map(([layerId, features]) => ({ layerId, features })),
            query,
            12,
          )
        : [],
    [query, city.layers],
  );

  const choose = (result: SearchResult) => {
    setPoint(result.position);
    setFocus((previous) => ({
      position: result.position,
      acrossM: 600,
      key: (previous?.key ?? 0) + 1,
    }));
    setQuery('');
    setConfirmError(null);
  };

  const confirm = async () => {
    if (!point || !details?.inside || !city.info) return;
    const [longitude, latitude] = point;
    const linkedFeature: NearbyFeature | null = linkAsset && details.asset ? details.asset : null;
    const description = [details.road ? `Near ${details.road.name}` : null, details.districtName]
      .filter(Boolean)
      .join(', ');
    let selection: CityLocationSelection = {
      latitude: round7(latitude),
      longitude: round7(longitude),
      districtId: details.districtId,
      districtName: details.districtName,
      nearestRoad: details.road,
      description: description || city.info.cityName,
      linkedFeature,
      datasetVersion: city.info.datasetVersion,
      checkedBy: 'device',
      selectedAt: new Date().toISOString(),
    };
    if (city.info.source === 'server') {
      setChecking(true);
      setConfirmError(null);
      try {
        const server = await locateOnServer(selection.latitude, selection.longitude);
        if (!server.insideCity) {
          setConfirmError(
            'The server reports this point is outside the city. Choose another point.',
          );
          return;
        }
        selection = {
          ...selection,
          districtId: server.districtId,
          districtName: server.districtName,
          nearestRoad: server.nearestRoad,
          description: server.description,
          checkedBy: 'server',
        };
      } catch (error) {
        setConfirmError(
          error instanceof ApiError
            ? error.message
            : 'The location could not be checked. Try again.',
        );
        return;
      } finally {
        setChecking(false);
      }
    }
    onConfirm(selection);
  };

  const departmentLabel =
    department === 'Water Management'
      ? 'Water network'
      : department === 'Electricity'
        ? 'Power network'
        : department === 'Waste Management'
          ? 'Waste points & routes'
          : department === 'Roads & Traffic'
            ? 'Traffic assets'
            : null;

  return (
    <>
      <SafeAreaView style={styles.screen} edges={['top', 'bottom', 'left', 'right']}>
        <View style={styles.header}>
          <View style={styles.headerText}>
            <AppText variant="heading">{title}</AppText>
            <AppText variant="caption" color="textMuted">
              {city.info
                ? `${city.info.cityName} City Blueprint · simulated city`
                : 'City Blueprint'}
            </AppText>
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Close map"
            onPress={onCancel}
            hitSlop={10}
            style={styles.close}
          >
            <X size={24} color={theme.colors.textPrimary} />
          </Pressable>
        </View>

        {city.status === 'ready' && city.info ? (
          <>
            <View style={styles.searchRow}>
              <Search size={18} color={theme.colors.textMuted} />
              <TextInput
                value={query}
                onChangeText={setQuery}
                placeholder="Search a road, school, hospital, asset ID…"
                placeholderTextColor={theme.colors.textMuted}
                style={styles.searchInput}
                accessibilityLabel="Search the city map"
                autoCorrect={false}
                returnKeyType="search"
              />
              {query ? (
                <Pressable
                  accessibilityLabel="Clear search"
                  onPress={() => setQuery('')}
                  hitSlop={8}
                >
                  <X size={18} color={theme.colors.textMuted} />
                </Pressable>
              ) : null}
            </View>

            <View style={styles.mapArea}>
              <CityMapCanvas
                info={city.info}
                layers={city.layers}
                departmentLayerIds={city.departmentLayers}
                showPlaces={showPlaces}
                showDepartment={showNetwork}
                selected={point}
                selectedValid={details?.inside ?? true}
                focus={focus}
                onTap={(p) => {
                  setPoint(p);
                  setConfirmError(null);
                }}
                accessibilityLabel="City Blueprint map. Tap to place the report location."
              />
              <View style={styles.toggles}>
                <Toggle label="Places" on={showPlaces} onPress={() => setShowPlaces((v) => !v)} />
                {departmentLabel ? (
                  <Toggle
                    label={departmentLabel}
                    on={showNetwork}
                    onPress={() => setShowNetwork((v) => !v)}
                  />
                ) : null}
              </View>
              {results.length > 0 ? (
                <View style={styles.results}>
                  <FlatList
                    keyboardShouldPersistTaps="handled"
                    data={results}
                    keyExtractor={(r) => r.id}
                    renderItem={({ item }) => (
                      <Pressable
                        onPress={() => choose(item)}
                        style={({ pressed }) => [styles.result, pressed && styles.resultPressed]}
                      >
                        <AppText variant="label">{item.name}</AppText>
                        <AppText variant="caption" color="textMuted">
                          {humanizeType(
                            item.layerId === 'road-segments' ? 'road' : item.featureType,
                          )}{' '}
                          · {item.id}
                        </AppText>
                      </Pressable>
                    )}
                  />
                </View>
              ) : query.trim().length >= 2 ? (
                <View style={styles.results}>
                  <AppText variant="label" color="textMuted" style={styles.noResults}>
                    Nothing in the city matches “{query.trim()}”.
                  </AppText>
                </View>
              ) : null}
            </View>

            <View style={styles.sheet}>
              {!point ? (
                <AppText variant="body" color="textSecondary">
                  Tap the map, or search above, to mark where the problem is.
                </AppText>
              ) : details && !details.inside ? (
                <View style={styles.outside} accessibilityRole="alert">
                  <MapPinOff size={20} color={theme.colors.error} />
                  <AppText variant="label" color="error" style={styles.flex}>
                    This point is outside the {city.info.cityName} city boundary. Only locations
                    inside the city can be reported.
                  </AppText>
                </View>
              ) : details ? (
                <View style={styles.detailList}>
                  <AppText variant="bodyStrong">
                    {[details.road ? `Near ${details.road.name}` : null, details.districtName]
                      .filter(Boolean)
                      .join(' · ') || city.info.cityName}
                  </AppText>
                  <AppText variant="caption" color="textMuted" selectable>
                    {point[1].toFixed(6)}° N, {point[0].toFixed(6)}° E ·{' '}
                    {details.districtId ?? 'no district'}
                    {details.road ? ` · road ${formatDistance(details.road.distanceM)} away` : ''}
                  </AppText>
                  {details.asset ? (
                    <Checkbox
                      label={`Link to ${details.asset.name} (${details.asset.id}, ${formatDistance(details.asset.distanceM)})`}
                      checked={linkAsset}
                      onChange={setLinkAsset}
                    />
                  ) : null}
                  <AppText variant="caption" color="textMuted">
                    Tap elsewhere to move the point.
                  </AppText>
                </View>
              ) : null}
              {confirmError ? (
                <AppText variant="label" color="error" accessibilityRole="alert">
                  {confirmError}
                </AppText>
              ) : null}
              <AppButton
                title={checking ? 'Checking location…' : 'Confirm Location'}
                icon={Check}
                fullWidth
                loading={checking}
                disabled={!point || !details?.inside || checking}
                onPress={() => void confirm()}
              />
            </View>
          </>
        ) : (
          <MapStatus
            status={city.status}
            message={city.error?.message ?? null}
            onRetry={city.retry}
          />
        )}
      </SafeAreaView>
    </>
  );
}

function round7(n: number) {
  return Math.round(n * 1e7) / 1e7;
}

function Toggle({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="switch"
      accessibilityState={{ checked: on }}
      onPress={onPress}
      style={[styles.toggle, on && styles.toggleOn]}
    >
      <AppText variant="caption" color={on ? 'onPrimary' : 'textSecondary'}>
        {label}
      </AppText>
    </Pressable>
  );
}

export function MapStatus({
  status,
  message,
  onRetry,
}: {
  status: 'unavailable' | 'loading' | 'error' | 'ready';
  message: string | null;
  onRetry: () => void;
}) {
  if (status === 'loading' || status === 'ready') {
    return (
      <View style={styles.status}>
        <ActivityIndicator color={theme.colors.primary} />
        <AppText variant="label" color="textSecondary">
          Loading the city map…
        </AppText>
      </View>
    );
  }
  return (
    <View style={styles.status}>
      <MapPinOff size={28} color={theme.colors.textMuted} />
      <AppText variant="bodyStrong">
        {status === 'unavailable' ? 'City map not available' : 'The city map could not be loaded'}
      </AppText>
      <AppText variant="label" color="textSecondary" style={styles.center}>
        {status === 'unavailable'
          ? 'This build is not connected to the Urban ATC server, and no City Blueprint map server is set (EXPO_PUBLIC_CITY_BLUEPRINT_URL).'
          : (message ?? 'Check your connection and try again.')}
      </AppText>
      {status === 'error' ? <AppButton title="Try Again" size="sm" onPress={onRetry} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: theme.colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: theme.spacing.lg,
    paddingVertical: theme.spacing.md,
    gap: theme.spacing.md,
    borderBottomWidth: theme.sizes.borderWidth,
    borderBottomColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  headerText: {
    flex: 1,
  },
  close: {
    width: theme.sizes.touchTarget,
    height: theme.sizes.touchTarget,
    alignItems: 'center',
    justifyContent: 'center',
  },
  searchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
    margin: theme.spacing.md,
    paddingHorizontal: theme.spacing.md,
    height: 44,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
    backgroundColor: theme.colors.surface,
  },
  searchInput: {
    flex: 1,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  mapArea: {
    flex: 1,
  },
  toggles: {
    position: 'absolute',
    left: theme.spacing.md,
    top: theme.spacing.md,
    gap: theme.spacing.xs,
  },
  toggle: {
    paddingHorizontal: theme.spacing.md,
    paddingVertical: theme.spacing.xs,
    borderRadius: theme.radius.full,
    backgroundColor: theme.colors.surface,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
    alignSelf: 'flex-start',
  },
  toggleOn: {
    backgroundColor: theme.colors.primary,
    borderColor: theme.colors.primary,
  },
  results: {
    position: 'absolute',
    top: 0,
    left: theme.spacing.md,
    right: theme.spacing.md,
    maxHeight: 280,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surface,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
  },
  result: {
    paddingHorizontal: theme.spacing.md,
    paddingVertical: theme.spacing.sm,
    borderBottomWidth: theme.sizes.borderWidth,
    borderBottomColor: theme.colors.border,
  },
  resultPressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  noResults: {
    padding: theme.spacing.md,
  },
  sheet: {
    gap: theme.spacing.md,
    padding: theme.spacing.lg,
    borderTopWidth: theme.sizes.borderWidth,
    borderTopColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  detailList: {
    gap: theme.spacing.xs,
  },
  outside: {
    flexDirection: 'row',
    gap: theme.spacing.sm,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.errorSubtle,
  },
  flex: {
    flex: 1,
  },
  status: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: theme.spacing.md,
    padding: theme.spacing.xl,
  },
  center: {
    textAlign: 'center',
  },
});
