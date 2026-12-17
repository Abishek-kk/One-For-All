import { ClipboardList } from 'lucide-react-native';

import { ComingSoon } from '@/components/common';
import { AppHeader, ScreenContainer } from '@/components/layout';

/** TEMPORARY placeholder. My Tasks is a future feature. */
export default function TasksScreen() {
  return (
    <ScreenContainer edges={['top', 'left', 'right']} header={<AppHeader title="My Tasks" />}>
      <ComingSoon icon={ClipboardList} title="My Tasks" />
    </ScreenContainer>
  );
}
