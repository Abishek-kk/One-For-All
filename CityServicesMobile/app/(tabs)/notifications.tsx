import { Bell } from 'lucide-react-native';

import { ComingSoon } from '@/components/common';
import { AppHeader, ScreenContainer } from '@/components/layout';

/** TEMPORARY placeholder. Notifications is a future feature. */
export default function NotificationsScreen() {
  return (
    <ScreenContainer edges={['top', 'left', 'right']} header={<AppHeader title="Notifications" />}>
      <ComingSoon icon={Bell} title="Notifications" />
    </ScreenContainer>
  );
}
