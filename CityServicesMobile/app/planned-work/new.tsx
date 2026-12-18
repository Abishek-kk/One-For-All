import { zodResolver } from '@hookform/resolvers/zod';
import { router } from 'expo-router';
import { Send } from 'lucide-react-native';
import { useState } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { StyleSheet, View } from 'react-native';

import { SampleDataNotice } from '@/components/common';
import { EvidenceStep, PhotoPreviewModal } from '@/components/evidence';
import { ScreenContainer } from '@/components/layout';
import {
  CategorySelector,
  DepartmentSelector,
  DurationSelector,
  RequirementsSelector,
  StartTimePicker,
  SubmissionConfirmation,
} from '@/components/report';
import { AppButton, AppText, TextField } from '@/components/ui';
import { categoriesFor } from '@/constants/categories';
import {
  INCIDENT_DESCRIPTION_MAX_LENGTH,
  INCIDENT_TITLE_MAX_LENGTH,
} from '@/constants/incidentOptions';
import { useSubmitPlannedWork } from '@/hooks/queries';
import { useDiscardGuard } from '@/hooks/useDiscardGuard';
import { useReportEvidence } from '@/hooks/useReportEvidence';
import { useScrollToField } from '@/hooks/useScrollToField';
import { useTechnician } from '@/hooks/useTechnician';
import { theme } from '@/theme';
import type { Submission } from '@/types/reports';
import {
  plannedWorkSchema,
  type PlannedWorkFormInput,
  type PlannedWorkFormValues,
} from '@/utils/schemas';
import { hasErrors } from '@/utils/validation';

type Field = keyof PlannedWorkFormInput | 'photos' | 'location';

export default function PlannedWorkScreen() {
  const technician = useTechnician();
  const submit = useSubmitPlannedWork();
  const [submission, setSubmission] = useState<Submission | null>(null);
  const { scrollRef, recordPosition, scrollToFirst } = useScrollToField<Field>();
  const evidence = useReportEvidence({ photosRequired: false, locationRequired: false });

  const {
    control,
    handleSubmit,
    setValue,
    formState: { isDirty },
  } = useForm<PlannedWorkFormInput, unknown, PlannedWorkFormValues>({
    resolver: zodResolver(plannedWorkSchema),
    defaultValues: {
      department: technician.department,
      categoryId: '',
      title: '',
      description: '',
      plannedStart: '',
      locationDescription: '',
      requirements: [],
      additionalNotes: '',
    },
  });
  const department = useWatch({ control, name: 'department' });

  useDiscardGuard((isDirty || evidence.hasContent) && submission === null && !submit.isPending);

  const onSubmit = () => {
    const evidenceErrors = evidence.check();
    void handleSubmit(
      (values) => {
        if (hasErrors(evidenceErrors)) {
          scrollToFirst(Object.keys(evidenceErrors));
          return;
        }
        submit.mutate(
          { input: values, evidence: evidence.evidence() },
          { onSuccess: (result) => setSubmission(result) },
        );
      },
      (formErrors) => scrollToFirst([...Object.keys(formErrors), ...Object.keys(evidenceErrors)]),
    )();
  };

  if (submission) {
    return (
      <ScreenContainer scrollable edges={['bottom', 'left', 'right']} contentStyle={styles.content}>
        <SubmissionConfirmation
          submission={submission}
          onDone={() => router.back()}
          onViewHistory={() => router.replace('/history')}
        />
      </ScreenContainer>
    );
  }

  const fieldLayout = (field: Field) => ({
    onLayout: (event: { nativeEvent: { layout: { y: number } } }) =>
      recordPosition([field], event.nativeEvent.layout.y),
  });

  return (
    <>
      <ScreenContainer
        scrollable
        keyboardAvoiding
        scrollRef={scrollRef}
        edges={['bottom', 'left', 'right']}
        contentStyle={styles.content}
      >
        <View style={styles.intro}>
          <AppText variant="body" color="textSecondary">
            Tell Urban ATC about maintenance or works you plan to carry out, so they can be
            coordinated with other departments before approval.
          </AppText>
          <SampleDataNotice message="Demo mode: reports are stored on this device only." />
        </View>

        <View {...fieldLayout('department')}>
          <Controller
            control={control}
            name="department"
            render={({ field, fieldState }) => (
              <DepartmentSelector
                value={field.value ?? null}
                onChange={(value) => {
                  if (value === field.value) return;
                  field.onChange(value);
                  setValue('categoryId', '', { shouldValidate: false });
                }}
                error={fieldState.error?.message}
              />
            )}
          />
        </View>

        <View {...fieldLayout('categoryId')}>
          <Controller
            control={control}
            name="categoryId"
            render={({ field, fieldState }) => (
              <CategorySelector
                options={department ? categoriesFor('planned', department) : null}
                value={field.value || null}
                onChange={field.onChange}
                error={fieldState.error?.message}
              />
            )}
          />
        </View>

        <View {...fieldLayout('title')}>
          <Controller
            control={control}
            name="title"
            render={({ field, fieldState }) => (
              <TextField
                label="Work Title"
                placeholder="e.g. Replace sluice valve on Anna Salai"
                value={field.value}
                onChangeText={field.onChange}
                onBlur={field.onBlur}
                maxLength={INCIDENT_TITLE_MAX_LENGTH}
                showCount
                error={fieldState.error?.message}
                ref={field.ref}
              />
            )}
          />
        </View>

        <View {...fieldLayout('description')}>
          <Controller
            control={control}
            name="description"
            render={({ field, fieldState }) => (
              <TextField
                label="Work Description"
                placeholder="What will be done, and why?"
                value={field.value}
                onChangeText={field.onChange}
                onBlur={field.onBlur}
                multiline
                maxLength={INCIDENT_DESCRIPTION_MAX_LENGTH}
                showCount
                error={fieldState.error?.message}
                ref={field.ref}
              />
            )}
          />
        </View>

        <View {...fieldLayout('plannedStart')}>
          <Controller
            control={control}
            name="plannedStart"
            render={({ field, fieldState }) => (
              <StartTimePicker
                value={field.value}
                onChange={field.onChange}
                error={fieldState.error?.message}
              />
            )}
          />
        </View>

        <View {...fieldLayout('expectedDuration')}>
          <Controller
            control={control}
            name="expectedDuration"
            render={({ field, fieldState }) => (
              <DurationSelector
                value={field.value ?? null}
                onToggle={field.onChange}
                optional={false}
                error={fieldState.error?.message}
              />
            )}
          />
        </View>

        <View {...fieldLayout('locationDescription')}>
          <Controller
            control={control}
            name="locationDescription"
            render={({ field, fieldState }) => (
              <TextField
                label="Work Location"
                placeholder="Street, landmark or asset ID"
                helperText="Describe the site in words. Add GPS below if you are there now."
                value={field.value}
                onChangeText={field.onChange}
                onBlur={field.onBlur}
                maxLength={200}
                error={fieldState.error?.message}
                ref={field.ref}
              />
            )}
          />
        </View>

        <View {...fieldLayout('requirements')}>
          <Controller
            control={control}
            name="requirements"
            render={({ field }) => (
              <RequirementsSelector value={field.value} onChange={field.onChange} />
            )}
          />
        </View>

        <View {...fieldLayout('additionalNotes')}>
          <Controller
            control={control}
            name="additionalNotes"
            render={({ field, fieldState }) => (
              <TextField
                label="Additional Notes"
                optional
                placeholder="Crew size, equipment, access needs…"
                value={field.value}
                onChangeText={field.onChange}
                onBlur={field.onBlur}
                multiline
                maxLength={500}
                showCount
                error={fieldState.error?.message}
                ref={field.ref}
              />
            )}
          />
        </View>

        <EvidenceStep
          photoCapture={evidence.photoCapture}
          cityLocation={evidence.cityLocation}
          onCityLocationChange={evidence.setCityLocation}
          department={department ?? null}
          photosRequired={false}
          locationRequired={false}
          locationLabel="Work Location (City Map)"
          locationHelperText="Optional: mark the work site on the city map."
          pickerTitle="Mark the work location"
          errors={evidence.errors}
          onOpenPhoto={evidence.setPreviewPhoto}
          onFieldLayout={recordPosition}
        />

        {submit.isError ? (
          <AppText variant="label" color="error" accessibilityRole="alert">
            The report could not be submitted. Check your connection and try again.
          </AppText>
        ) : null}

        <AppButton
          title="Submit Planned Work"
          icon={Send}
          size="lg"
          fullWidth
          loading={submit.isPending}
          onPress={onSubmit}
        />
      </ScreenContainer>

      <PhotoPreviewModal
        photo={evidence.previewPhoto}
        busy={evidence.photoCapture.busy}
        onClose={() => evidence.setPreviewPhoto(null)}
        onRemove={(id) => {
          evidence.photoCapture.removePhoto(id);
          evidence.setPreviewPhoto(null);
        }}
        onRetake={(id) => {
          evidence.setPreviewPhoto(null);
          void evidence.photoCapture.retakePhoto(id);
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: theme.spacing.xl,
    paddingTop: theme.spacing.lg,
    paddingBottom: theme.spacing.xxl,
  },
  intro: {
    gap: theme.spacing.md,
  },
});
