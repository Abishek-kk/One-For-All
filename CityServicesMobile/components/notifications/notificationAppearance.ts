import {
  Bell,
  CalendarClock,
  CircleCheckBig,
  ClipboardCheck,
  FilePen,
  RefreshCcw,
  ScanSearch,
  Undo2,
  type LucideIcon,
} from 'lucide-react-native';

import type { ColorToken } from '@/theme';
import type { NotificationType } from '@/types/notifications';

export const notificationAppearance: Record<
  NotificationType,
  { label: string; icon: LucideIcon; color: ColorToken; background: ColorToken }
> = {
  task_assigned: {
    label: 'New task',
    icon: ClipboardCheck,
    color: 'primary',
    background: 'primarySubtle',
  },
  plan_approved: {
    label: 'Plan approved',
    icon: CircleCheckBig,
    color: 'success',
    background: 'successSubtle',
  },
  report_rejected: {
    label: 'Report returned',
    icon: Undo2,
    color: 'error',
    background: 'errorSubtle',
  },
  instructions_modified: {
    label: 'Instructions modified',
    icon: FilePen,
    color: 'warning',
    background: 'warningSubtle',
  },
  verification_request: {
    label: 'Verification',
    icon: ScanSearch,
    color: 'secondary',
    background: 'secondarySubtle',
  },
  schedule_changed: {
    label: 'Schedule change',
    icon: CalendarClock,
    color: 'warning',
    background: 'warningSubtle',
  },
  replanning_alert: {
    label: 'Replanning',
    icon: RefreshCcw,
    color: 'error',
    background: 'errorSubtle',
  },
};

export const fallbackNotificationIcon = Bell;
