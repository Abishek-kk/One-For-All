export type Language = 'en' | 'ta';

export interface NotificationPreferences {
  taskAssignments: boolean;
  planUpdates: boolean;
  verificationRequests: boolean;
  scheduleChanges: boolean;
  /** Show alerts on the device (local notifications). */
  deviceAlerts: boolean;
}
