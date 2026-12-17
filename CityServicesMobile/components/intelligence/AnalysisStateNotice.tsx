import { CircleAlert, Info, RefreshCw } from 'lucide-react-native';
import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { AppButton, AppText } from '@/components/ui';
import { analysisStateAppearance } from '@/constants/intelligence';
import { theme } from '@/theme';
import type { IncidentAnalysisView } from '@/types/intelligence';

export interface AnalysisStateNoticeProps {
  view: IncidentAnalysisView;
  onRequest?: () => void;
  requesting?: boolean;
  requestError?: string | null;
}

/** Why there is no analysis to show yet: running, failed, never run or not visible. */
export function AnalysisStateNotice({
  view,
  onRequest,
  requesting = false,
  requestError,
}: AnalysisStateNoticeProps) {
  if (view.state === 'COMPLETED') return null;
  const appearance = analysisStateAppearance[view.state];
  const canRun = view.can_request_analysis && view.state !== 'PENDING' && onRequest;
  const Icon = view.state === 'FAILED' ? CircleAlert : Info;
  return (
    <View
      style={[styles.box, { backgroundColor: theme.colors[appearance.subtleColor] }]}
      accessibilityRole={view.state === 'FAILED' ? 'alert' : undefined}
    >
      <View style={styles.title}>
        {view.state === 'PENDING' ? (
          <ActivityIndicator color={theme.colors.primary} />
        ) : (
          <Icon size={theme.sizes.icon.md} color={theme.colors[appearance.color]} />
        )}
        <AppText variant="bodyStrong" color={appearance.color}>
          {appearance.label}
        </AppText>
      </View>
      <AppText variant="label" color="textSecondary">
        {view.message}
      </AppText>
      {view.state === 'PENDING' ? (
        <AppText variant="caption" color="textMuted">
          This updates automatically when the analysis is stored.
        </AppText>
      ) : null}
      {!view.can_request_analysis && (view.state === 'FAILED' || view.state === 'NOT_ANALYSED') ? (
        <AppText variant="caption" color="textMuted">
          A department administrator can run the analysis.
        </AppText>
      ) : null}
      {canRun ? (
        <AppButton
          title={view.state === 'NOT_ANALYSED' ? 'Run AI Analysis' : 'Run Analysis Again'}
          icon={RefreshCw}
          variant="outline"
          size="sm"
          loading={requesting}
          onPress={onRequest}
        />
      ) : null}
      {requestError ? (
        <AppText variant="label" color="error" accessibilityRole="alert">
          {requestError}
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    gap: theme.spacing.sm,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
  },
  title: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
});
