/**
 * Local (on-device) notifications. Remote push needs the backend and a
 * development build; Expo Go on Android only supports local notifications.
 * The module is loaded lazily so it is only initialised when the user opts in.
 */
type NotificationsModule = typeof import('expo-notifications');

let modulePromise: Promise<NotificationsModule> | null = null;

function loadNotifications(): Promise<NotificationsModule> {
  modulePromise ??= import('expo-notifications').then((Notifications) => {
    Notifications.setNotificationHandler({
      handleNotification: async () => ({
        shouldShowBanner: true,
        shouldShowList: true,
        shouldPlaySound: false,
        shouldSetBadge: false,
      }),
    });
    return Notifications;
  });
  return modulePromise;
}

export type DeviceAlertPermission = 'granted' | 'denied' | 'unavailable';

export async function requestDeviceAlertPermission(): Promise<DeviceAlertPermission> {
  try {
    const Notifications = await loadNotifications();
    const current = await Notifications.getPermissionsAsync();
    if (current.granted) return 'granted';
    if (!current.canAskAgain) return 'denied';
    const requested = await Notifications.requestPermissionsAsync();
    return requested.granted ? 'granted' : 'denied';
  } catch {
    return 'unavailable';
  }
}

export async function sendTestDeviceAlert(): Promise<boolean> {
  try {
    const Notifications = await loadNotifications();
    await Notifications.scheduleNotificationAsync({
      content: {
        title: 'Urban ATC alerts are on',
        body: 'You will be alerted about new tasks and plan changes on this device.',
      },
      trigger: null,
    });
    return true;
  } catch {
    return false;
  }
}
