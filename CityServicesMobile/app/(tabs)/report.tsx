import { FilePlus2 } from 'lucide-react-native';

import { ComingSoon } from '@/components/common';
import { AppHeader, ScreenContainer } from '@/components/layout';

/** TEMPORARY placeholder. Report an Incident is a future feature. */
export default function ReportScreen() {
  return (
    <ScreenContainer
      edges={['top', 'left', 'right']}
      header={<AppHeader title="Report an Incident" />}
    >
      <ComingSoon icon={FilePlus2} title="Report an Incident" />
    </ScreenContainer>
  );
}
