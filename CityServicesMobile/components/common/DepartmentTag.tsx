import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/ui';
import { departmentIcons } from '@/constants/departments';
import { theme } from '@/theme';
import type { Department } from '@/types/department';

export interface DepartmentTagProps {
  department: Department;
  /** Highlight the technician's own department. */
  highlighted?: boolean;
}

export function DepartmentTag({ department, highlighted = false }: DepartmentTagProps) {
  const Icon = departmentIcons[department];
  return (
    <View style={[styles.tag, highlighted && styles.highlighted]}>
      <Icon
        size={theme.sizes.icon.sm}
        color={highlighted ? theme.colors.primary : theme.colors.textSecondary}
      />
      <AppText
        variant="caption"
        color={highlighted ? 'primary' : 'textSecondary'}
        style={styles.text}
      >
        {department}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  tag: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: theme.spacing.xs,
    paddingHorizontal: theme.spacing.sm,
    paddingVertical: theme.spacing.xxs + 1,
    borderRadius: theme.radius.sm,
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  highlighted: {
    borderColor: theme.colors.primarySubtle,
    backgroundColor: theme.colors.primarySubtle,
  },
  text: {
    fontWeight: theme.fontWeights.medium,
  },
});
