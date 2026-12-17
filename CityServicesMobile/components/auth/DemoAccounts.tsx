import { FlaskConical } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { departmentIcons } from '@/constants/departments';
import { sampleTechnicians } from '@/services/mock/seed';
import { theme } from '@/theme';

export interface DemoAccountsProps {
  onSelect: (employeeId: string) => void;
}

/** Demo-only helper listing the sample accounts. Remove with the mock backend. */
export function DemoAccounts({ onSelect }: DemoAccountsProps) {
  return (
    <View style={styles.box}>
      <View style={styles.header}>
        <FlaskConical size={theme.sizes.icon.sm} color={theme.colors.textSecondary} />
        <AppText variant="label" color="textSecondary" style={styles.headerText}>
          Sample accounts · any password with 6+ characters
        </AppText>
      </View>
      {sampleTechnicians.map((tech) => {
        const Icon = departmentIcons[tech.department];
        return (
          <Pressable
            key={tech.employeeId}
            accessibilityRole="button"
            accessibilityLabel={`Use sample account ${tech.employeeId}, ${tech.department}`}
            onPress={() => onSelect(tech.employeeId)}
            style={({ pressed }) => [styles.row, pressed && styles.pressed]}
          >
            <Icon size={theme.sizes.icon.sm} color={theme.colors.primary} />
            <AppText variant="label" style={styles.id}>
              {tech.employeeId}
            </AppText>
            <AppText variant="caption" color="textSecondary" numberOfLines={1} style={styles.dept}>
              {tech.department}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surfaceMuted,
    gap: theme.spacing.xxs,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
    marginBottom: theme.spacing.xs,
  },
  headerText: {
    flex: 1,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
    minHeight: 40,
    paddingHorizontal: theme.spacing.sm,
    borderRadius: theme.radius.sm,
  },
  pressed: {
    backgroundColor: theme.colors.border,
  },
  id: {
    fontWeight: theme.fontWeights.semibold,
    width: 84,
  },
  dept: {
    flex: 1,
  },
});
