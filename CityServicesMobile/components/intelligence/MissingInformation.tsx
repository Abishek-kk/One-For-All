import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { theme } from '@/theme';
import type { IncidentAnalysis } from '@/types/intelligence';

import { SourceBadge } from './SourceBadge';

/** Gaps the analysis found: what is not known and would change the result. */
export function MissingInformation({ analysis }: { analysis: IncidentAnalysis }) {
  if (analysis.missing_information.length === 0) {
    return (
      <AppText variant="label" color="textSecondary">
        The analysis listed no missing information.
      </AppText>
    );
  }
  return (
    <View style={styles.list}>
      {analysis.missing_information.map((entry, index) => (
        <View key={`${index}-${entry.item}`} style={styles.row}>
          <AppText variant="label" color="textSecondary" style={styles.text}>
            {entry.item}
          </AppText>
          <SourceBadge source={entry.source} />
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  list: {
    gap: theme.spacing.sm,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: theme.spacing.sm,
  },
  text: {
    flex: 1,
  },
});
