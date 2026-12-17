import { ClipboardList } from 'lucide-react';

import { Panel } from '@/components/ui/Panel';
import { EmptyState } from '@/components/ui/States';

/** The server has task tables but no task endpoints yet: say so instead of inventing updates. */
export function TaskUpdates({ className = '' }: { className?: string }) {
  return (
    <Panel title="Recent task updates" description="Progress posted by field teams" className={className}>
      <EmptyState title="Task updates are not connected yet" icon={<ClipboardList className="size-5" />}>
        The Urban ATC server records tasks and progress updates, but has no endpoint to read them yet. This list fills in once one is
        added.
      </EmptyState>
    </Panel>
  );
}
