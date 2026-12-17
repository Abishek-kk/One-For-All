import { router, useFocusEffect } from 'expo-router';
import { ArrowLeft, ArrowRight, CircleAlert, RotateCcw, Send } from 'lucide-react-native';
import { useCallback, useRef, useState } from 'react';
import { Alert, BackHandler, StyleSheet, View, type ScrollViewInstance } from 'react-native';

import { EvidenceStep, PhotoPreviewModal } from '@/components/evidence';
import { ScreenContainer } from '@/components/layout';
import {
  ReportDetailsStep,
  ReportReview,
  StepIndicator,
  SubmissionConfirmation,
} from '@/components/report';
import { AppButton, AppText } from '@/components/ui';
import { useCurrentLocation } from '@/hooks/useCurrentLocation';
import { useIncidentReportForm } from '@/hooks/useIncidentReportForm';
import { usePhotoCapture } from '@/hooks/usePhotoCapture';
import { mockTechnician } from '@/services/mock/dashboardData';
import { theme } from '@/theme';
import type { EvidencePhoto } from '@/types/evidence';
import type { IncidentField } from '@/types/incident';
import {
  hasErrors,
  validateEvidence,
  validateIncidentReport,
  type EvidenceField,
} from '@/utils/validation';

type Step = 'details' | 'evidence' | 'review';

const STEP_ORDER: Step[] = ['details', 'evidence', 'review'];
const STEP_LABELS = ['Details', 'Photos & Location', 'Review'];

/** Fields in on-screen order, used to scroll to the first one with an error. */
const detailFieldOrder: IncidentField[] = [
  'reportType',
  'department',
  'category',
  'title',
  'description',
  'severity',
];
const evidenceFieldOrder: EvidenceField[] = ['photos', 'location'];

const SCROLL_OFFSET = theme.spacing.lg;
/** Lets the preview modal finish closing before the camera opens (required on iOS). */
const MODAL_DISMISS_DELAY_MS = 400;

// TEMPORARY: there is no session yet, so the worker ID comes from the same mock
// profile the dashboard shows. Replace with the signed-in technician's ID.
const WORKER_ID = mockTechnician.employeeId;

export default function ReportScreen() {
  const form = useIncidentReportForm();
  const photoCapture = usePhotoCapture();
  const currentLocation = useCurrentLocation();

  const [step, setStep] = useState<Step>('details');
  const [evidenceAttempted, setEvidenceAttempted] = useState(false);
  const [previewPhoto, setPreviewPhoto] = useState<EvidencePhoto | null>(null);

  const scrollRef = useRef<ScrollViewInstance>(null);
  const fieldPositions = useRef<Partial<Record<IncidentField | EvidenceField, number>>>({});

  const { submitting } = form;
  const photosRequired = form.draft.reportType === 'incident';

  // Evidence errors are derived live once the worker has tried to continue,
  // so they disappear as soon as the missing item is provided.
  const evidenceErrors = evidenceAttempted
    ? validateEvidence({
        reportType: form.draft.reportType,
        photoCount: photoCapture.photos.length,
        hasLocation: currentLocation.status === 'ready' && currentLocation.location !== null,
        locationVerified: currentLocation.verified,
      })
    : {};

  const recordPosition = (fields: (IncidentField | EvidenceField)[], y: number) => {
    fields.forEach((field) => {
      fieldPositions.current[field] = y;
    });
  };

  const scrollTo = (y: number, animated = true) =>
    scrollRef.current?.scrollTo({ y: Math.max(0, y - SCROLL_OFFSET), animated });

  const scrollToFirstError = <F extends IncidentField | EvidenceField>(
    order: F[],
    errors: Partial<Record<F, string>>,
  ) => {
    const first = order.find((field) => errors[field]);
    const y = first ? fieldPositions.current[first] : undefined;
    if (y !== undefined) scrollTo(y);
  };

  const goToStep = (next: Step) => {
    setStep(next);
    scrollTo(0, false);
  };

  const goBack = () => {
    if (step === 'review') goToStep('evidence');
    else if (step === 'evidence') goToStep('details');
  };

  // Android hardware back moves to the previous step instead of leaving the tab.
  const canStepBack = step !== 'details' && !form.submission && !submitting;
  useFocusEffect(
    useCallback(() => {
      const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
        if (!canStepBack) return false;
        setStep((current) => (current === 'review' ? 'evidence' : 'details'));
        return true;
      });
      return () => subscription.remove();
    }, [canStepBack]),
  );

  const handleDetailsContinue = () => {
    const errors = form.validateDetails();
    if (hasErrors(errors)) {
      scrollToFirstError(detailFieldOrder, errors);
      return;
    }
    goToStep('evidence');
    // Capture the location automatically the first time the worker reaches this step.
    if (currentLocation.status === 'idle') void currentLocation.refresh();
  };

  const handleEvidenceContinue = () => {
    setEvidenceAttempted(true);
    const errors = validateEvidence({
      reportType: form.draft.reportType,
      photoCount: photoCapture.photos.length,
      hasLocation: currentLocation.status === 'ready' && currentLocation.location !== null,
      locationVerified: currentLocation.verified,
    });
    if (hasErrors(errors)) {
      scrollToFirstError(evidenceFieldOrder, errors);
      return;
    }
    goToStep('review');
  };

  const resetAll = () => {
    form.reset();
    photoCapture.reset();
    currentLocation.reset();
    setEvidenceAttempted(false);
    setStep('details');
  };

  const handleSubmit = async () => {
    const location = currentLocation.location;
    if (!location) {
      goToStep('evidence');
      return;
    }

    const outcome = await form.submit({ photos: photoCapture.photos, location }, WORKER_ID);
    if (outcome.status === 'submitted') {
      photoCapture.reset();
      currentLocation.reset();
      setEvidenceAttempted(false);
      setStep('details');
      scrollTo(0);
    } else if (outcome.status === 'invalid') {
      goToStep('details');
    }
  };

  const handleClear = () => {
    Alert.alert('Clear form?', 'All details, photos and the captured location will be removed.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Clear',
        style: 'destructive',
        onPress: () => {
          resetAll();
          scrollTo(0);
        },
      },
    ]);
  };

  const handleRetake = (id: string) => {
    setPreviewPhoto(null);
    setTimeout(() => void photoCapture.retakePhoto(id), MODAL_DISMISS_DELAY_MS);
  };

  const handleDone = () => {
    form.startNewReport();
    router.navigate('/home');
  };

  const handleNewReport = () => {
    form.startNewReport();
    scrollTo(0);
  };

  const detailErrorCount = Object.keys(form.errors).length;
  const evidenceErrorCount = Object.keys(evidenceErrors).length;
  const bannerMessage =
    form.formError ??
    (step === 'details' && detailErrorCount > 0
      ? `Please complete ${detailErrorCount} required ${detailErrorCount === 1 ? 'field' : 'fields'}.`
      : step === 'evidence' && evidenceErrorCount > 0
        ? 'Add the required evidence before continuing.'
        : null);

  const reviewReport = step === 'review' ? validateIncidentReport(form.draft) : null;

  return (
    <>
      <ScreenContainer
        scrollable
        keyboardAvoiding
        scrollRef={scrollRef}
        edges={['top', 'left', 'right']}
        contentStyle={styles.content}
      >
        <View style={styles.intro}>
          <AppText variant="display" accessibilityRole="header">
            Report an Incident
          </AppText>
          <AppText variant="body" color="textSecondary">
            Submit planned work or report an unexpected issue.
          </AppText>
        </View>

        {form.submission ? (
          <SubmissionConfirmation
            submission={form.submission}
            onNewReport={handleNewReport}
            onDone={handleDone}
          />
        ) : (
          <>
            <StepIndicator steps={STEP_LABELS} current={STEP_ORDER.indexOf(step)} />

            {bannerMessage ? (
              <View style={styles.banner} accessibilityRole="alert">
                <CircleAlert size={theme.sizes.icon.md} color={theme.colors.error} />
                <AppText variant="label" color="error" style={styles.bannerText}>
                  {bannerMessage}
                </AppText>
              </View>
            ) : null}

            {step === 'details' ? (
              <ReportDetailsStep form={form} onFieldLayout={recordPosition} />
            ) : null}

            {step === 'evidence' ? (
              <EvidenceStep
                photoCapture={photoCapture}
                currentLocation={currentLocation}
                photosRequired={photosRequired}
                errors={evidenceErrors}
                onOpenPhoto={setPreviewPhoto}
                onFieldLayout={recordPosition}
              />
            ) : null}

            {step === 'review' && reviewReport?.ok && currentLocation.location ? (
              <ReportReview
                report={reviewReport.report}
                photos={photoCapture.photos}
                location={currentLocation.location}
                workerId={WORKER_ID}
              />
            ) : null}

            <View style={styles.actions}>
              {step === 'review' ? (
                <AppButton
                  title={submitting ? 'Submitting' : 'Submit Report'}
                  icon={Send}
                  size="lg"
                  fullWidth
                  loading={submitting}
                  onPress={handleSubmit}
                />
              ) : (
                <AppButton
                  title="Continue"
                  icon={ArrowRight}
                  iconPosition="right"
                  size="lg"
                  fullWidth
                  disabled={photoCapture.busy}
                  onPress={step === 'details' ? handleDetailsContinue : handleEvidenceContinue}
                />
              )}

              {step === 'details' ? (
                <AppButton
                  title="Clear form"
                  icon={RotateCcw}
                  variant="ghost"
                  fullWidth
                  disabled={!form.isDirty && photoCapture.photos.length === 0}
                  onPress={handleClear}
                />
              ) : (
                <AppButton
                  title="Back"
                  icon={ArrowLeft}
                  variant="ghost"
                  fullWidth
                  disabled={submitting}
                  onPress={goBack}
                />
              )}
            </View>
          </>
        )}
      </ScreenContainer>
      <PhotoPreviewModal
        photo={previewPhoto}
        busy={photoCapture.busy}
        onClose={() => setPreviewPhoto(null)}
        onRemove={photoCapture.removePhoto}
        onRetake={handleRetake}
      />
    </>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: theme.spacing.xl,
    paddingTop: theme.spacing.xl,
    paddingBottom: theme.spacing.xxl,
  },
  intro: {
    gap: theme.spacing.xs,
  },
  banner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.errorSubtle,
  },
  bannerText: {
    flex: 1,
  },
  actions: {
    gap: theme.spacing.sm,
    marginTop: theme.spacing.sm,
  },
});
