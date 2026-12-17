import { zodResolver } from '@hookform/resolvers/zod';
import { router } from 'expo-router';
import { Send } from 'lucide-react-native';
import { useEffect, useState } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { StyleSheet, View } from 'react-native';

import { SampleDataNotice } from '@/components/common';
import { EvidenceStep, PhotoPreviewModal } from '@/components/evidence';
import { ScreenContainer } from '@/components/layout';
import {
  CategorySelector,
  DepartmentSelector,
  SeveritySelector,
  SituationSelector,
  SubmissionConfirmation,
} from '@/components/report';
import { AppButton, AppText, TextField } from '@/components/ui';
import { categoriesFor } from '@/constants/categories';
import {
  INCIDENT_DESCRIPTION_MAX_LENGTH,
  INCIDENT_TITLE_MAX_LENGTH,
} from '@/constants/incidentOptions';
import { useSubmitIncident } from '@/hooks/queries';
import { useDiscardGuard } from '@/hooks/useDiscardGuard';
import { useReportEvidence } from '@/hooks/useReportEvidence';
import { useScrollToField } from '@/hooks/useScrollToField';
import { useTechnician } from '@/hooks/useTechnician';
import { ApiError } from '@/services/apiError';
import { isServerConfigured } from '@/services/server/config';
import { theme } from '@/theme';
import type { Submission } from '@/types/reports';
import { incidentSchema, type IncidentFormInput, type IncidentFormValues } from '@/utils/schemas';
import { hasErrors } from '@/utils/validation';

type Field = keyof IncidentFormInput | 'photos' | 'location';

export default function IncidentReportScreen() {
  const technician = useTechnician();
  const submit = useSubmitIncident();
  const [submission, setSubmission] = useState<Submission | null>(null);
  const { scrollRef, recordPosition, scrollToFirst } = useScrollToField<Field>();
  const evidence = useReportEvidence({ photosRequired: true, locationRequired: true });

  const {
    control,
    handleSubmit,
    setValue,
    formState: { errors, isDirty },
  } = useForm<IncidentFormInput, unknown, IncidentFormValues>({
    resolver: zodResolver(incidentSchema),
    defaultValues: {
      department: technician.department,
      categoryId: '',
      title: '',
      description: '',
    },
  });
  const department = useWatch({ control, name: 'department' });

  // The technician reports from the site, so start the GPS fix straight away.
  const { refresh: locate } = evidence.currentLocation;
  useEffect(() => {
    void locate();
    // Run once on open; later fixes are requested by the technician.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useDiscardGuard(
    (isDirty || evidence.photoCapture.photos.length > 0) &&
      submission === null &&
      !submit.isPending,
  );

  const onSubmit = () => {
    const evidenceErrors = evidence.check();
    void handleSubmit(
      (values) => {
        if (hasErrors(evidenceErrors)) {
          scrollToFirst(Object.keys(evidenceErrors));
          return;
        }
        const captured = evidence.evidence();
        if (!captured.location) return;
        submit.mutate(
          { input: values, evidence: captured },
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

  const hasFormErrors = Object.keys(errors).length > 0 || hasErrors(evidence.errors);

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
            Report a fault, damage or disruption you have found. Photos and your verified location
            are required.
          </AppText>
          <SampleDataNotice
            message={
              isServerConfigured
                ? 'Reports go to the Urban ATC server and are analysed automatically. Photos stay on this device for now.'
                : 'Demo mode: reports are stored on this device only.'
            }
          />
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
                options={department ? categoriesFor('incident', department) : null}
                value={field.value || null}
                onChange={field.onChange}
                error={fieldState.error?.message}
              />
            )}
          />
        </View>

        <View {...fieldLayout('severity')}>
          <Controller
            control={control}
            name="severity"
            render={({ field, fieldState }) => (
              <SeveritySelector
                reportType="incident"
                value={field.value ?? null}
                onChange={field.onChange}
                error={fieldState.error?.message}
              />
            )}
          />
        </View>

        <View {...fieldLayout('situation')}>
          <Controller
            control={control}
            name="situation"
            render={({ field, fieldState }) => (
              <SituationSelector
                value={field.value ?? null}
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
                label="Incident Title"
                placeholder="e.g. Water main burst near bus stand"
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
                label="Description"
                placeholder="What happened, what is affected, any danger to the public?"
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

        <EvidenceStep
          photoCapture={evidence.photoCapture}
          currentLocation={evidence.currentLocation}
          photosRequired
          locationRequired
          locationLabel="Incident Location (GPS)"
          locationHelperText="Stand as close to the incident as is safe, then confirm the location."
          errors={evidence.errors}
          onOpenPhoto={evidence.setPreviewPhoto}
          onFieldLayout={recordPosition}
        />

        {hasFormErrors ? (
          <AppText variant="label" color="error" accessibilityRole="alert">
            Some details are missing. Check the highlighted fields.
          </AppText>
        ) : null}
        {submit.isError ? (
          <AppText variant="label" color="error" accessibilityRole="alert">
            {submit.error instanceof ApiError
              ? submit.error.message
              : 'The report could not be submitted. Check your connection and try again.'}
          </AppText>
        ) : null}

        <AppButton
          title="Submit Incident Report"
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
