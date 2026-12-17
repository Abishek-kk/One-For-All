import { Tabs } from 'expo-router/js-tabs';
import { Bell, ClipboardList, FilePlus2, House, UserRound } from 'lucide-react-native';

import {
  BottomNavigation,
  type BottomNavigationItem,
} from '@/components/navigation/BottomNavigation';
import { mockUnreadNotificationCount } from '@/services/mock/dashboardData';
import { theme } from '@/theme';

type TabName = 'home' | 'report' | 'tasks' | 'notifications' | 'profile';

const tabs: BottomNavigationItem<TabName>[] = [
  { key: 'home', label: 'Home', icon: House },
  { key: 'report', label: 'Report', icon: FilePlus2 },
  { key: 'tasks', label: 'My Tasks', icon: ClipboardList },
  {
    key: 'notifications',
    label: 'Notifications',
    icon: Bell,
    showBadge: mockUnreadNotificationCount > 0,
  },
  { key: 'profile', label: 'Profile', icon: UserRound },
];

export const unstable_settings = { initialRouteName: 'home' };

const isTabName = (name: string): name is TabName => tabs.some((tab) => tab.key === name);

/** Authenticated area: every screen in this group shares the bottom navigation. */
export default function TabsLayout() {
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
