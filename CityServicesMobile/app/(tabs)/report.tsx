import { router } from 'expo-router';
import { CircleAlert, RotateCcw, Send } from 'lucide-react-native';
import { useRef } from 'react';
import { Alert, StyleSheet, View, type ScrollViewInstance } from 'react-native';

import { ScreenContainer } from '@/components/layout';
import {
  CategorySelector,
  DepartmentSelector,
  DurationSelector,
  IncidentDetailsForm,
  ReportTypeSelector,
  SeveritySelector,
  SubmissionConfirmation,
} from '@/components/report';
import { AppButton, AppText, Divider } from '@/components/ui';
import { useIncidentReportForm } from '@/hooks/useIncidentReportForm';
import { theme } from '@/theme';
import type { IncidentField } from '@/types/incident';

/** Fields in on-screen order, used to scroll to the first one with an error. */
const fieldOrder: IncidentField[] = [
  'reportType',
  'department',
  'category',
  'title',
  'description',
  'severity',
];

const SCROLL_OFFSET = theme.spacing.lg;

export default function ReportScreen() {
  const form = useIncidentReportForm();
  const { draft, errors, submitting } = form;

  const scrollRef = useRef<ScrollViewInstance>(null);
  const fieldPositions = useRef<Partial<Record<IncidentField, number>>>({});

  const recordPosition = (fields: IncidentField[], y: number) => {
    fields.forEach((field) => {
      fieldPositions.current[field] = y;
    });
  };

  const scrollToTop = () => scrollRef.current?.scrollTo({ y: 0, animated: true });

  const handleSubmit = async () => {
    const outcome = await form.submit();
    if (outcome.status === 'submitted') {
      scrollToTop();
    } else if (outcome.status === 'invalid') {
      const firstInvalid = fieldOrder.find((field) => outcome.errors[field]);
      const y = firstInvalid ? fieldPositions.current[firstInvalid] : undefined;
      if (y !== undefined) {
        scrollRef.current?.scrollTo({ y: Math.max(0, y - SCROLL_OFFSET), animated: true });
      }
    }
  };

  const handleClear = () => {
    Alert.alert('Clear form?', 'All details you have entered will be removed.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Clear',
        style: 'destructive',
        onPress: () => {
          form.reset();
          scrollToTop();
        },
      },
    ]);
  };

  const handleDone = () => {
    form.startNewReport();
    router.navigate('/home');
  };

  const handleNewReport = () => {
    form.startNewReport();
    scrollToTop();
  };

  const errorCount = Object.keys(errors).length;

  return (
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
          {errorCount > 0 || form.formError ? (
            <View style={styles.banner} accessibilityRole="alert">
              <CircleAlert size={theme.sizes.icon.md} color={theme.colors.error} />
              <AppText variant="label" color="error" style={styles.bannerText}>
                {form.formError ??
                  `Please complete ${errorCount} required ${errorCount === 1 ? 'field' : 'fields'}.`}
              </AppText>
            </View>
          ) : null}

          <View onLayout={(event) => recordPosition(['reportType'], event.nativeEvent.layout.y)}>
            <ReportTypeSelector
              value={draft.reportType}
              onChange={form.setReportType}
              error={errors.reportType}
              disabled={submitting}
            />
          </View>

          <View onLayout={(event) => recordPosition(['department'], event.nativeEvent.layout.y)}>
            <DepartmentSelector
              value={draft.department}
              onChange={form.setDepartment}
              error={errors.department}
              disabled={submitting}
            />
          </View>

          <View onLayout={(event) => recordPosition(['category'], event.nativeEvent.layout.y)}>
            <CategorySelector
              department={draft.department}
              value={draft.categoryId}
              onChange={form.setCategory}
              error={errors.category}
              disabled={submitting}
            />
          </View>

          <Divider />

          <View
            onLayout={(event) =>
              recordPosition(['title', 'description'], event.nativeEvent.layout.y)
            }
          >
            <IncidentDetailsForm
              reportType={draft.reportType}
              title={draft.title}
              description={draft.description}
              onTitleChange={form.setTitle}
              onDescriptionChange={form.setDescription}
              errors={errors}
              disabled={submitting}
            />
          </View>

          <View onLayout={(event) => recordPosition(['severity'], event.nativeEvent.layout.y)}>
            <SeveritySelector
              reportType={draft.reportType}
              value={draft.severity}
              onChange={form.setSeverity}
              error={errors.severity}
              disabled={submitting}
            />
          </View>

          <DurationSelector
            value={draft.expectedDuration}
            onToggle={form.toggleExpectedDuration}
            disabled={submitting}
          />

          <View style={styles.actions}>
            <AppButton
              title={submitting ? 'Submitting' : 'Submit Report'}
              icon={Send}
              size="lg"
              fullWidth
              loading={submitting}
              onPress={handleSubmit}
            />
            <AppButton
              title="Clear form"
              icon={RotateCcw}
              variant="ghost"
              fullWidth
              disabled={submitting || !form.isDirty}
              onPress={handleClear}
            />
          </View>
        </>
      )}
    </ScreenContainer>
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
