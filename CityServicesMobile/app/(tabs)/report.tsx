import { router } from 'expo-router';
import {
  CalendarPlus,
  ChevronRight,
  FileText,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { EmptyState, QueryView, SectionHeader } from '@/components/common';
import { ScreenContainer } from '@/components/layout';
import { SubmissionCard } from '@/components/report';
import { AppText } from '@/components/ui';
import { useSubmissions } from '@/hooks/queries';
import { useTranslation } from '@/hooks/useTranslation';
import { theme } from '@/theme';

const RECENT_LIMIT = 3;

export default function ReportScreen() {
  const submissions = useSubmissions();
  const { t } = useTranslation();

  return (
    <ScreenContainer scrollable edges={['top', 'left', 'right']} contentStyle={styles.content}>
      <View style={styles.intro}>
        <AppText variant="display" accessibilityRole="header">
          {t('report.title')}
        </AppText>
        <AppText variant="body" color="textSecondary">
          {t('report.description')}
        </AppText>
      </View>

      <View style={styles.choices}>
        <ReportChoice
          icon={TriangleAlert}
          title={t('report.unexpectedIncident')}
          description="Faults, damage or service disruptions happening now."
          emphasis
          onPress={() => router.push('/incidents/new')}
        />
        <ReportChoice
          icon={CalendarPlus}
          title={t('report.plannedWork')}
          description="Maintenance or works you plan to carry out."
          onPress={() => router.push('/planned-work/new')}
        />
      </View>

      <View style={styles.section}>
        <SectionHeader
          title={t('report.recentReports')}
          actionLabel={t('report.history')}
          onActionPress={() => router.push('/history')}
        />
        <QueryView query={submissions} loadingMessage="Loading your reports…">
          {(items) =>
            items.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="No reports yet"
                message="Reports you submit will appear here."
              />
            ) : (
              <View style={styles.list}>
                {items.slice(0, RECENT_LIMIT).map((submission) => (
                  <SubmissionCard key={submission.id} submission={submission} />
                ))}
              </View>
            )
          }
        </QueryView>
      </View>
    </ScreenContainer>
  );
}

interface ReportChoiceProps {
  icon: LucideIcon;
  title: string;
  description: string;
  emphasis?: boolean;
  onPress: () => void;
}

function ReportChoice({
  icon: Icon,
  title,
  description,
  emphasis = false,
  onPress,
}: ReportChoiceProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${title}. ${description}`}
      onPress={onPress}
      style={({ pressed }) => [
        styles.choice,
        emphasis ? styles.choiceEmphasis : styles.choiceDefault,
        pressed && (emphasis ? styles.choiceEmphasisPressed : styles.choicePressed),
      ]}
    >
      <View style={[styles.choiceIcon, emphasis && styles.choiceIconEmphasis]}>
        <Icon
          size={theme.sizes.icon.lg}
          color={emphasis ? theme.colors.onPrimary : theme.colors.primary}
        />
      </View>
      <View style={styles.choiceText}>
        <AppText variant="heading" color={emphasis ? 'textInverse' : 'textPrimary'}>
          {title}
        </AppText>
        <AppText
          variant="label"
          style={{ color: emphasis ? theme.colors.primarySubtle : theme.colors.textSecondary }}
        >
          {description}
        </AppText>
      </View>
      <ChevronRight
        size={theme.sizes.icon.md}
        color={emphasis ? theme.colors.onPrimary : theme.colors.textMuted}
      />
    </Pressable>
  );
}

const ICON_TILE = 48;

const styles = StyleSheet.create({
  content: {
    gap: theme.spacing.xl,
    paddingTop: theme.spacing.xl,
    paddingBottom: theme.spacing.xl,
  },
  intro: {
    gap: theme.spacing.xs,
  },
  choices: {
    gap: theme.spacing.md,
  },
  choice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.lg,
    minHeight: 96,
    padding: theme.spacing.lg,
    borderRadius: theme.radius.md,
  },
  choiceDefault: {
    borderWidth: theme.sizes.borderWidth,
    borderColor: theme.colors.borderStrong,
    backgroundColor: theme.colors.surface,
  },
  choicePressed: {
    backgroundColor: theme.colors.surfaceMuted,
  },
  choiceEmphasis: {
    backgroundColor: theme.colors.primary,
  },
  choiceEmphasisPressed: {
    backgroundColor: theme.colors.primaryPressed,
  },
  choiceIcon: {
    width: ICON_TILE,
    height: ICON_TILE,
    borderRadius: theme.radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.primarySubtle,
  },
  choiceIconEmphasis: {
    backgroundColor: 'rgba(255, 255, 255, 0.16)',
  },
  choiceText: {
    flex: 1,
    gap: theme.spacing.xxs,
  },
  section: {
    gap: theme.spacing.sm,
  },
  list: {
    gap: theme.spacing.sm,
  },
});
