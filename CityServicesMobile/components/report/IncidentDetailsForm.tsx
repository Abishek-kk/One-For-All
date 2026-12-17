import { useRef } from 'react';
import { StyleSheet, View, type TextInputInstance } from 'react-native';

import { TextField } from '@/components/ui';
import {
  INCIDENT_DESCRIPTION_MAX_LENGTH,
  INCIDENT_TITLE_MAX_LENGTH,
} from '@/constants/incidentOptions';
import { theme } from '@/theme';
import type { IncidentFieldErrors, ReportType } from '@/types/incident';

export interface IncidentDetailsFormProps {
  reportType: ReportType | null;
  title: string;
  description: string;
  onTitleChange: (value: string) => void;
  onDescriptionChange: (value: string) => void;
  errors: Pick<IncidentFieldErrors, 'title' | 'description'>;
  disabled?: boolean;
}

export function IncidentDetailsForm({
  reportType,
  title,
  description,
  onTitleChange,
  onDescriptionChange,
  errors,
  disabled = false,
}: IncidentDetailsFormProps) {
  const descriptionRef = useRef<TextInputInstance>(null);
  const isPlanned = reportType === 'planned';

  return (
    <View style={styles.container}>
      <TextField
        label="Title"
        placeholder={
          isPlanned ? 'e.g. Valve replacement on Lake Road' : 'e.g. Burst pipe near Central Market'
        }
        value={title}
        onChangeText={onTitleChange}
        error={errors.title}
        editable={!disabled}
        maxLength={INCIDENT_TITLE_MAX_LENGTH}
        autoCapitalize="sentences"
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => descriptionRef.current?.focus()}
      />
      <TextField
        ref={descriptionRef}
        label="Description"
        placeholder={
          isPlanned
            ? 'Describe the planned work, location and any expected service impact.'
            : 'Describe what happened, the exact location and the impact on residents.'
        }
        value={description}
        onChangeText={onDescriptionChange}
        error={errors.description}
        editable={!disabled}
        multiline
        maxLength={INCIDENT_DESCRIPTION_MAX_LENGTH}
        showCount
        autoCapitalize="sentences"
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: theme.spacing.xl,
  },
});
