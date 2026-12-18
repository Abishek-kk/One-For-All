import { zodResolver } from '@hookform/resolvers/zod';
import { router, useLocalSearchParams } from 'expo-router';
import { Send, Workflow } from 'lucide-react-native';
import { useState } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { StyleSheet, View } from 'react-native';

import {
  AppearanceBadge,
  PhotoThumbnails,
  QueryView,
  SampleDataNotice,
  Section,
  SiteLocationCard,
} from '@/components/common';
import { PhotoCaptureSection, PhotoPreviewModal } from '@/components/evidence';
import { ScreenContainer } from '@/components/layout';
import {
  AppButton,
  AppText,
  Badge,
  ChoiceChip,
  Divider,
  FormField,
  InfoRow,
  TextField,
} from '@/components/ui';
import { severityAppearance } from '@/constants/incidentOptions';
import { verificationStatusAppearance } from '@/constants/statusAppearance';
import { useRespondToVerification, useVerification } from '@/hooks/queries';
import { useDiscardGuard } from '@/hooks/useDiscardGuard';
import { usePhotoCapture } from '@/hooks/usePhotoCapture';
import { useTranslation } from '@/hooks/useTranslation';
import { theme } from '@/theme';
import type { EvidencePhoto } from '@/types/evidence';
import type { VerificationOutcome, VerificationRequest } from '@/types/verification';
import { formatDateTime } from '@/utils/date';
import {
  verificationResponseSchema,
  type VerificationFormInput,
  type VerificationFormValues,
} from '@/utils/schemas';

const outcomeOptions: { value: VerificationOutcome; label: string; description: string }[] = [
  {
    value: 'confirmed',
    label: 'Confirm',
    description: 'The site matches the recorded information.',
  },
  {
    value: 'different',
    label: 'Report different',
    description: 'The site differs from the record.',
  },
  {
    value: 'unavailable',
    label: 'Unavailable',
    description: 'You could not check it (no access, unsafe…).',
  },
];

const outcomeLabels: Record<VerificationOutcome, string> = {
  confirmed: 'Confirmed as recorded',
  different: 'Different from record',
  unavailable: 'Could not be verified',
};

export default function VerificationDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const verification = useVerification(id);

  return (
    <ScreenContainer
      scrollable
      keyboardAvoiding
      edges={['bottom', 'left', 'right']}
      contentStyle={styles.content}
    >
      <QueryView query={verification} loadingMessage="Loading request…">
        {(request) => <VerificationDetail request={request} />}
      </QueryView>
    </ScreenContainer>
  );
}

function VerificationDetail({ request }: { request: VerificationRequest }) {
  const { departmentName } = useTranslation();
  const priority = severityAppearance[request.priority];
  const pending = request.status === 'pending';

  return (
    <>
      <View style={styles.summary}>
        <View style={styles.badges}>
          <AppearanceBadge appearance={verificationStatusAppearance[request.status]} />
          <Badge
            label={`${priority.label} priority`}
            color={priority.color}
            background={priority.subtleColor}
            dot={false}
          />
        </View>
        <AppText variant="title" accessibilityRole="header">
          {request.infoToVerify}
        </AppText>
        <AppText variant="caption" color="textMuted" selectable>
          {request.id}
        </AppText>
      </View>
      <SampleDataNotice />

      <SiteLocationCard location={request.location} />

      <Section title="Request Details">
        <InfoRow label="Recorded information" value={request.recordedValue} stacked />
        <Divider />
        <InfoRow label="Why it is needed" value={request.reason} stacked />
        <Divider />
        <InfoRow label="Department" value={departmentName(request.department)} />
        <Divider />
        <InfoRow label="Requested" value={formatDateTime(request.requestedAt)} />
        <Divider />
        <InfoRow label="Requested by" value={request.requestedBy} />
      </Section>

      {request.relatedPlanId ? (
        <AppButton
          title={`Related Action Plan ${request.relatedPlanId}`}
          variant="outline"
          icon={Workflow}
          fullWidth
          onPress={() =>
            router.push({
              pathname: '/action-plans/[id]',
              params: { id: request.relatedPlanId ?? '' },
            })
          }
        />
      ) : null}

      {pending ? (
        <VerificationResponseForm request={request} />
      ) : (
        <SubmittedResponse request={request} />
      )}
    </>
  );
}

function SubmittedResponse({ request }: { request: VerificationRequest }) {
  const response = request.response;
  if (!response) return null;
  return (
    <Section title="Your Response">
      <InfoRow label="Outcome" value={outcomeLabels[response.outcome]} />
      {response.observation ? (
        <>
          <Divider />
          <InfoRow label="Observed" value={response.observation} stacked />
        </>
      ) : null}
      <Divider />
      <InfoRow label="Description" value={response.description} stacked />
      <Divider />
      <InfoRow label="Submitted" value={formatDateTime(response.respondedAt)} />
      <PhotoThumbnails uris={response.photoUris} label="Verification photo" size={72} />
    </Section>
  );
}

function VerificationResponseForm({ request }: { request: VerificationRequest }) {
  const respond = useRespondToVerification(request.id);
  const photoCapture = usePhotoCapture();
  const [previewPhoto, setPreviewPhoto] = useState<EvidencePhoto | null>(null);

  const {
    control,
    handleSubmit,
    formState: { isDirty },
  } = useForm<VerificationFormInput, unknown, VerificationFormValues>({
    resolver: zodResolver(verificationResponseSchema),
    defaultValues: { observation: '', description: '' },
  });
  const outcome = useWatch({ control, name: 'outcome' });

  useDiscardGuard(
    (isDirty || photoCapture.photos.length > 0) && !respond.isPending && !respond.isSuccess,
    'Your verification response has not been submitted.',
    'Discard this response?',
  );

  const onSubmit = handleSubmit((values) =>
    respond.mutate({
      outcome: values.outcome,
      observation: values.outcome === 'different' ? values.observation : null,
      description: values.description,
      photoUris: photoCapture.photos.map((photo) => photo.uri),
    }),
  );

  return (
    <>
      <Section title="Your Response" bare>
        <View style={styles.form}>
          <Controller
            control={control}
            name="outcome"
            render={({ field, fieldState }) => (
              <FormField
                label="What did you find?"
                error={fieldState.error?.message}
                helperText={
                  outcomeOptions.find((option) => option.value === field.value)?.description
                }
              >
                <View
                  style={styles.chips}
                  accessibilityRole="radiogroup"
                  accessibilityLabel="What did you find?"
                >
                  {outcomeOptions.map((option) => (
                    <ChoiceChip
                      key={option.value}
                      label={option.label}
                      selected={field.value === option.value}
                      onPress={() => field.onChange(option.value)}
                    />
                  ))}
                </View>
              </FormField>
            )}
          />

          {outcome === 'different' ? (
            <Controller
              control={control}
              name="observation"
              render={({ field, fieldState }) => (
                <TextField
                  label="What you observed"
                  placeholder="e.g. Valve is fully closed, not half open"
                  value={field.value}
                  onChangeText={field.onChange}
                  onBlur={field.onBlur}
                  maxLength={300}
                  error={fieldState.error?.message}
                  ref={field.ref}
                />
              )}
            />
          ) : null}

          <Controller
            control={control}
            name="description"
            render={({ field, fieldState }) => (
              <TextField
                label="Description"
                placeholder="What did you check and how?"
                value={field.value}
                onChangeText={field.onChange}
                onBlur={field.onBlur}
                multiline
                maxLength={1000}
                showCount
                error={fieldState.error?.message}
                ref={field.ref}
              />
            )}
          />

          <PhotoCaptureSection
            photos={photoCapture.photos}
            maxPhotos={photoCapture.maxPhotos}
            required={false}
            busy={photoCapture.busy}
            message={photoCapture.message}
            cameraPermission={photoCapture.cameraPermission}
            onTakePhoto={() => void photoCapture.takePhoto()}
            onPickFromLibrary={() => void photoCapture.pickFromLibrary()}
            onOpenPhoto={setPreviewPhoto}
            onRemovePhoto={photoCapture.removePhoto}
          />

          {respond.isError ? (
            <AppText variant="label" color="error" accessibilityRole="alert">
              {respond.error.message || 'Your response could not be submitted. Try again.'}
            </AppText>
          ) : null}

          <AppButton
            title="Submit Verification"
            icon={Send}
            size="lg"
            fullWidth
            loading={respond.isPending}
            onPress={() => void onSubmit()}
          />
        </View>
      </Section>

      <PhotoPreviewModal
        photo={previewPhoto}
        busy={photoCapture.busy}
        onClose={() => setPreviewPhoto(null)}
        onRemove={(photoId) => {
          photoCapture.removePhoto(photoId);
          setPreviewPhoto(null);
        }}
        onRetake={(photoId) => {
          setPreviewPhoto(null);
          void photoCapture.retakePhoto(photoId);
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
  summary: {
    gap: theme.spacing.sm,
  },
  badges: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  form: {
    gap: theme.spacing.xl,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
});
