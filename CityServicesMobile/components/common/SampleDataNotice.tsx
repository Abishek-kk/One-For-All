import { FlaskConical } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';

export interface SampleDataNoticeProps {
  /** Override the default wording, e.g. for the analysis screen. */
  message?: string;
}

/** Marks demo content so it is never mistaken for live operational data. */
export function SampleDataNotice({
  message = 'Sample data for demonstration. Not live city information.',
}: SampleDataNoticeProps) {
  return (
    <View style={styles.notice} accessibilityRole="text">
      <FlaskConical size={theme.sizes.icon.sm} color={theme.colors.textSecondary} />
      <AppText variant="caption" color="textSecondary" style={styles.text}>
        {message}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  notice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
    paddingHorizontal: theme.spacing.md,
    paddingVertical: theme.spacing.sm,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surfaceMuted,
  },
  text: {
    flex: 1,
  },
});
