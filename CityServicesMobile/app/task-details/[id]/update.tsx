import { zodResolver } from '@hookform/resolvers/zod';
import { router, Stack, useLocalSearchParams } from 'expo-router';
import { Ban, Send } from 'lucide-react-native';
import { useEffect, useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { StyleSheet, View } from 'react-native';

import { EmptyState, QueryView, SampleDataNotice } from '@/components/common';
import { PhotoCaptureSection, PhotoPreviewModal } from '@/components/evidence';
import { ScreenContainer } from '@/components/layout';
import { AppButton, AppText, ChoiceChip, FormField, TextField } from '@/components/ui';
import {
  assistanceOptions,
  detailLabel,
  obstacleOptions,
  progressSteps,
} from '@/constants/taskOptions';
import { useAddTaskUpdate, useTask } from '@/hooks/queries';
import { useDiscardGuard } from '@/hooks/useDiscardGuard';
import { usePhotoCapture } from '@/hooks/usePhotoCapture';
import { isServerConfigured } from '@/services/server/config';
import { theme } from '@/theme';
import type { EvidencePhoto } from '@/types/evidence';
import type { Task } from '@/types/tasks';
import {
  taskUpdateModes,
  taskUpdateSchema,
  type TaskUpdateFormInput,
  type TaskUpdateFormValues,
  type TaskUpdateMode,
} from '@/utils/schemas';

const modeCopy: Record<
  TaskUpdateMode,
  { title: string; intro: string; noteLabel: string; notePlaceholder: string; submit: string }
> = {
  progress: {
    title: 'Update Progress',
    intro: 'Record how far the work has got.',
    noteLabel: 'What was done',
    notePlaceholder: 'e.g. Old valve removed, new valve fitted',
    submit: 'Save Progress',
  },
  obstacle: {
    title: 'Report Obstacle',
    intro: 'Tell the control room what is stopping or slowing the work.',
    noteLabel: 'Describe the obstacle',
    notePlaceholder: 'What is blocking the work, and since when?',
    submit: 'Report Obstacle',
  },
  assistance: {
    title: 'Request Assistance',
    intro: 'Request help. Your supervisor and the control room are notified.',
    noteLabel: 'What do you need?',
    notePlaceholder: 'e.g. Second crew with a pump for about 2 hours',
    submit: 'Send Request',
  },
  completed: {
    title: 'Mark Completed',
    intro:
      'Confirm the work is finished and the site is safe. Add at least one photo of the completed work.',
    noteLabel: 'Completion notes',
    notePlaceholder: 'Work done, site condition, any follow-up needed',
    submit: 'Mark Work Completed',
  },
};

const isMode = (value: unknown): value is TaskUpdateMode =>
  taskUpdateModes.includes(value as TaskUpdateMode);

export default function TaskUpdateScreen() {
  const params = useLocalSearchParams<{ id: string; mode?: string }>();
  const mode: TaskUpdateMode = isMode(params.mode) ? params.mode : 'progress';
  const task = useTask(params.id);
  // Once the form is shown, keep it: completing the task refetches it as 'completed' before
  // the form can navigate back, which would otherwise swap in "Updates are closed".
  const [formOpened, setFormOpened] = useState(false);
  if (!formOpened && task.data?.status === 'in_progress') setFormOpened(true);

  return (
    <>
      <Stack.Screen options={{ title: modeCopy[mode].title }} />
      <View style={styles.screen}>
        <QueryView query={task} loadingMessage="Loading task…">
          {(data) =>
            formOpened || data.status === 'in_progress' ? (
              <TaskUpdateForm task={data} mode={mode} />
            ) : (
              <ScreenContainer edges={['bottom', 'left', 'right']} contentStyle={styles.centered}>
                <EmptyState
                  icon={Ban}
                  title="Updates are closed"
                  message={
                    data.status === 'completed'
                      ? 'This task is already completed.'
                      : 'Start the task before posting updates.'
                  }
                  actionLabel="Back to task"
                  onAction={() => router.back()}
                />
              </ScreenContainer>
            )
          }
        </QueryView>
      </View>
    </>
  );
}

function TaskUpdateForm({ task, mode }: { task: Task; mode: TaskUpdateMode }) {
  const copy = modeCopy[mode];
  const addUpdate = useAddTaskUpdate(task.id);
  const photoCapture = usePhotoCapture();
  const [previewPhoto, setPreviewPhoto] = useState<EvidencePhoto | null>(null);
  const [photoError, setPhotoError] = useState<string | undefined>();
  const photoRequired = mode === 'completed';

  const {
    control,
    handleSubmit,
    formState: { isDirty },
  } = useForm<TaskUpdateFormInput, unknown, TaskUpdateFormValues>({
    resolver: zodResolver(taskUpdateSchema),
    defaultValues: { mode, progress: null, detail: null, note: '' },
  });

  useDiscardGuard(
    (isDirty || photoCapture.photos.length > 0) && !addUpdate.isPending && !addUpdate.isSuccess,
    'Your update has not been sent.',
    'Discard this update?',
  );

  // Leave only after the render that switches the discard guard off.
  useEffect(() => {
    if (addUpdate.isSuccess) router.back();
  }, [addUpdate.isSuccess]);

  const onSubmit = () => {
    const missingPhoto = photoRequired && photoCapture.photos.length === 0;
    setPhotoError(missingPhoto ? 'Add a photo of the completed work.' : undefined);
    void handleSubmit((values) => {
      if (missingPhoto) return;
      addUpdate.mutate({
        type: values.mode,
        note: values.note,
        progress:
          values.mode === 'progress' ? values.progress : values.mode === 'completed' ? 100 : null,
        detail: values.detail ? detailLabel(values.detail) : null,
        photoUris: photoCapture.photos.map((photo) => photo.uri),
      });
    })();
  };

  const detailOptions =
    mode === 'obstacle' ? obstacleOptions : mode === 'assistance' ? assistanceOptions : null;

  return (
    <>
      <ScreenContainer
        scrollable
        keyboardAvoiding
        edges={['bottom', 'left', 'right']}
        contentStyle={styles.content}
      >
        <View style={styles.intro}>
          <AppText variant="caption" color="textMuted">
            {task.id}
          </AppText>
          <AppText variant="heading">{task.title}</AppText>
          <AppText variant="label" color="textSecondary">
            {copy.intro}
          </AppText>
        </View>

        {mode === 'progress' ? (
          <Controller
            control={control}
            name="progress"
            render={({ field, fieldState }) => (
              <FormField
                label="Progress"
                error={fieldState.error?.message}
                helperText={`Currently ${task.progress}%. Use "Mark Completed" when the work is finished.`}
              >
                <View
                  style={styles.chips}
                  accessibilityRole="radiogroup"
                  accessibilityLabel="Progress"
                >
                  {progressSteps.map((step) => (
                    <ChoiceChip
                      key={step}
                      label={`${step}%`}
                      selected={field.value === step}
                      onPress={() => field.onChange(step)}
                    />
                  ))}
                </View>
              </FormField>
            )}
          />
        ) : null}

        {detailOptions ? (
          <Controller
            control={control}
            name="detail"
            render={({ field, fieldState }) => (
              <FormField
                label={mode === 'obstacle' ? 'Type of obstacle' : 'Assistance needed'}
                error={fieldState.error?.message}
              >
                <View
                  style={styles.chips}
                  accessibilityRole="radiogroup"
                  accessibilityLabel={
                    mode === 'obstacle' ? 'Type of obstacle' : 'Assistance needed'
                  }
                >
                  {detailOptions.map((option) => (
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
        ) : null}

        <Controller
          control={control}
          name="note"
          render={({ field, fieldState }) => (
            <TextField
              label={copy.noteLabel}
              placeholder={copy.notePlaceholder}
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

        {isServerConfigured ? (
          <SampleDataNotice message="Photos stay on this device for now." />
        ) : null}

        <PhotoCaptureSection
          photos={photoCapture.photos}
          maxPhotos={photoCapture.maxPhotos}
          required={photoRequired}
          busy={photoCapture.busy}
          error={photoRequired && photoCapture.photos.length === 0 ? photoError : undefined}
          message={photoCapture.message}
          cameraPermission={photoCapture.cameraPermission}
          onTakePhoto={() => void photoCapture.takePhoto()}
          onPickFromLibrary={() => void photoCapture.pickFromLibrary()}
          onOpenPhoto={setPreviewPhoto}
          onRemovePhoto={photoCapture.removePhoto}
        />

        {addUpdate.isError ? (
          <AppText variant="label" color="error" accessibilityRole="alert">
            {addUpdate.error.message || 'The update could not be sent. Try again.'}
          </AppText>
        ) : null}

        <AppButton
          title={copy.submit}
          icon={Send}
          size="lg"
          fullWidth
          variant={mode === 'completed' ? 'secondary' : 'primary'}
          loading={addUpdate.isPending}
          onPress={onSubmit}
        />
      </ScreenContainer>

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
  screen: {
    flex: 1,
    backgroundColor: theme.colors.background,
  },
  centered: {
    justifyContent: 'center',
  },
  intro: {
    gap: theme.spacing.xs,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
});
