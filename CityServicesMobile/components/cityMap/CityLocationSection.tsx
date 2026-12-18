import { Map as MapIcon, MapPin, Trash2 } from 'lucide-react-native';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppButton, AppText, FormField } from '@/components/ui';
import { useCityBlueprint } from '@/hooks/useCityBlueprint';
import { theme } from '@/theme';
import type { CityLocationSelection } from '@/types/cityBlueprint';
import type { Department } from '@/types/department';
import { formatDistance } from '@/utils/cityGeometry';

import { CityLocationPicker, MapStatus } from './CityLocationPicker';
import { CityMapCanvas } from './CityMapCanvas';

export interface CityLocationSectionProps {
  selection: CityLocationSelection | null;
  onChange: (selection: CityLocationSelection | null) => void;
  department: Department | null;
  error?: string;
  label?: string;
  optional?: boolean;
  helperText?: string;
  pickerTitle?: string;
}

/** The report's location, chosen on the City Blueprint map and shown back for checking. */
export function CityLocationSection({
  selection,
  onChange,
  department,
  error,
  label = 'Location',
  optional = false,
  helperText,
  pickerTitle,
}: CityLocationSectionProps) {
  const [open, setOpen] = useState(false);
  const city = useCityBlueprint(department);

  return (
    <FormField label={label} error={error} optional={optional} helperText={helperText}>
      {selection ? (
        <View style={styles.card}>
          {city.status === 'ready' && city.info ? (
            <CityMapCanvas
              info={city.info}
              layers={city.layers}
              departmentLayerIds={city.departmentLayers}
              selected={[selection.longitude, selection.latitude]}
              focus={{ position: [selection.longitude, selection.latitude], acrossM: 700, key: 0 }}
              interactive={false}
              height={170}
              accessibilityLabel={`City map showing the selected location: ${selection.description}`}
            />
          ) : (
            <View style={styles.previewPlaceholder}>
              <MapStatus
                status={city.status}
                message={city.error?.message ?? null}
                onRetry={city.retry}
              />
            </View>
          )}
          <View style={styles.details}>
            <View style={styles.row}>
              <MapPin size={theme.sizes.icon.md} color={theme.colors.primary} />
              <AppText variant="bodyStrong" style={styles.flex}>
                {selection.description}
              </AppText>
            </View>
            <AppText variant="caption" color="textMuted" selectable>
              {selection.latitude.toFixed(6)}° N, {selection.longitude.toFixed(6)}° E (WGS 84)
              {selection.districtId ? ` · ${selection.districtId}` : ''}
            </AppText>
            {selection.nearestRoad ? (
              <AppText variant="caption" color="textSecondary">
                Nearest road: {selection.nearestRoad.name} ({selection.nearestRoad.id},{' '}
                {formatDistance(selection.nearestRoad.distanceM)})
              </AppText>
            ) : null}
            {selection.linkedFeature ? (
              <AppText variant="caption" color="textSecondary">
                Linked asset: {selection.linkedFeature.name} ({selection.linkedFeature.id})
              </AppText>
            ) : null}
            <AppText
              variant="caption"
              color={selection.checkedBy === 'server' ? 'success' : 'textMuted'}
            >
              {selection.checkedBy === 'server'
                ? 'Checked inside the city boundary by the Urban ATC server.'
                : 'Checked inside the city boundary on this device; the server checks again on submit.'}
            </AppText>
          </View>
          <View style={styles.actions}>
            <AppButton
              title="Adjust on Map"
              icon={MapIcon}
              variant="outline"
              style={styles.flex}
              onPress={() => setOpen(true)}
            />
            {optional ? (
              <AppButton
                title="Remove"
                icon={Trash2}
                variant="ghost"
                onPress={() => onChange(null)}
              />
            ) : null}
          </View>
        </View>
      ) : (
        <View style={styles.empty}>
          <AppText variant="label" color="textSecondary">
            No location selected. Mark it on the {city.info?.cityName ?? 'city'} map.
          </AppText>
          <AppButton
            title="Select on City Map"
            icon={MapIcon}
            variant="secondary"
            onPress={() => setOpen(true)}
          />
        </View>
      )}

      <CityLocationPicker
        visible={open}
        department={department}
        initial={selection}
        title={pickerTitle}
        onCancel={() => setOpen(false)}
        onConfirm={(next) => {
          onChange(next);
          setOpen(false);
        }}
      />
    </FormField>
  );
}

const styles = StyleSheet.create({
  card: {
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
    overflow: 'hidden',
  },
  previewPlaceholder: {
    height: 170,
  },
  details: {
    gap: theme.spacing.xs,
    padding: theme.spacing.lg,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  flex: {
    flex: 1,
  },
  actions: {
    flexDirection: 'row',
    gap: theme.spacing.sm,
    paddingHorizontal: theme.spacing.lg,
    paddingBottom: theme.spacing.lg,
  },
  empty: {
    gap: theme.spacing.md,
    alignItems: 'flex-start',
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
});
