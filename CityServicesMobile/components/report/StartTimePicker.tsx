import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { AppText, ChoiceChip, FormField } from '@/components/ui';
import { PLANNING_HORIZON_DAYS, startTimeSlots } from '@/constants/incidentOptions';
import { theme } from '@/theme';
import { formatDayLabel } from '@/utils/date';

export interface StartTimePickerProps {
  /** ISO 8601, or empty string when not chosen. */
  value: string;
  onChange: (iso: string) => void;
  error?: string;
}

const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());

function combine(day: Date, slot: string): string {
  const [hours, minutes] = slot.split(':').map(Number);
  const date = new Date(day);
  date.setHours(hours ?? 0, minutes ?? 0, 0, 0);
  return date.toISOString();
}

/**
 * Touch-friendly date and time choice without a native picker dependency:
 * a strip of the next two weeks, then fixed start slots.
 */
export function StartTimePicker({ value, onChange, error }: StartTimePickerProps) {
  // Captured once per mount; the schema re-checks that the start is in the future on submit.
  const [now] = useState(Date.now);
  const today = startOfDay(new Date(now));
  const days = Array.from({ length: PLANNING_HORIZON_DAYS }, (_, index) => {
    const day = new Date(today);
    day.setDate(today.getDate() + index);
    return day;
  });

  const selected = value ? new Date(value) : null;
  const selectedDay = selected ? startOfDay(selected).getTime() : null;
  const selectedSlot = selected
    ? `${String(selected.getHours()).padStart(2, '0')}:${String(selected.getMinutes()).padStart(2, '0')}`
    : null;

  return (
    <FormField label="Planned Start" error={error} helperText="Choose a day, then a start time.">
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.row}
        accessibilityRole="radiogroup"
        accessibilityLabel="Start day"
      >
        {days.map((day) => (
          <ChoiceChip
            key={day.getTime()}
            label={formatDayLabel(day.toISOString())}
            selected={selectedDay === day.getTime()}
            onPress={() => onChange(combine(day, selectedSlot ?? startTimeSlots[1] ?? '09:00'))}
          />
        ))}
      </ScrollView>

      {selected ? (
        <View style={styles.slots} accessibilityRole="radiogroup" accessibilityLabel="Start time">
          {startTimeSlots.map((slot) => {
            const iso = combine(selected, slot);
            const past = new Date(iso).getTime() <= now;
            return (
              <ChoiceChip
                key={slot}
                label={slot}
                selected={selectedSlot === slot}
                disabled={past}
                onPress={() => onChange(iso)}
              />
            );
          })}
        </View>
      ) : (
        <AppText variant="caption" color="textMuted">
          Start times appear after you choose a day.
        </AppText>
      )}
    </FormField>
  );
}

const styles = StyleSheet.create({
  row: {
    gap: theme.spacing.sm,
    paddingVertical: theme.spacing.xxs,
  },
  slots: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
});
