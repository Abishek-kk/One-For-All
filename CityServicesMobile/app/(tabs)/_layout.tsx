import { Tabs } from 'expo-router/js-tabs';
import { Bell, ClipboardList, FilePlus2, House, UserRound } from 'lucide-react-native';

import {
  BottomNavigation,
  type BottomNavigationItem,
} from '@/components/navigation/BottomNavigation';
import type { TranslationKey } from '@/constants/translations';
import { useUnreadNotificationCount } from '@/hooks/queries';
import { useTranslation } from '@/hooks/useTranslation';
import { theme } from '@/theme';

type TabName = 'home' | 'report' | 'tasks' | 'notifications' | 'profile';

const tabConfig: { key: TabName; labelKey: TranslationKey; icon: BottomNavigationItem['icon'] }[] =
  [
    { key: 'home', labelKey: 'tab.home', icon: House },
    { key: 'report', labelKey: 'tab.report', icon: FilePlus2 },
    { key: 'tasks', labelKey: 'tab.tasks', icon: ClipboardList },
    { key: 'notifications', labelKey: 'tab.notifications', icon: Bell },
    { key: 'profile', labelKey: 'tab.profile', icon: UserRound },
  ];

export const unstable_settings = { anchor: 'home' };

const isTabName = (name: string): name is TabName => tabConfig.some((tab) => tab.key === name);

/** Authenticated area: every screen in this group shares the bottom navigation. */
export default function TabsLayout() {
  console.log('[diag] tabs render'); // TEMP DIAG
  const { t } = useTranslation();
  const unread = useUnreadNotificationCount();
  const tabs: BottomNavigationItem<TabName>[] = tabConfig.map((tab) => ({
    key: tab.key,
    label: t(tab.labelKey),
    icon: tab.icon,
    showBadge: tab.key === 'notifications' && unread > 0,
  }));

  return (
    <Tabs
      backBehavior="initialRoute"
      screenOptions={{
        headerShown: false,
        sceneStyle: { backgroundColor: theme.colors.background },
      }}
      tabBar={({ state, emitter, navigateToTab }) => {
        const activeName = state.routes[state.index]?.name ?? 'home';

        return (
          <BottomNavigation
            items={tabs}
            activeKey={isTabName(activeName) ? activeName : 'home'}
            onSelect={(name) => {
              const route = state.routes.find((r) => r.name === name);
              if (!route) return;
              // Emit tabPress so screens can react (e.g. scroll to top) like the default tab bar.
              const event = emitter.emit({
                type: 'tabPress',
                target: route.key,
                canPreventDefault: true,
              });
              if (name !== activeName && !event.defaultPrevented) {
                navigateToTab(route.key);
              }
            }}
          />
        );
      }}
    >
      {tabs.map((tab) => (
        <Tabs.Screen key={tab.key} name={tab.key} options={{ title: tab.label }} />
      ))}
    </Tabs>
  );
}
