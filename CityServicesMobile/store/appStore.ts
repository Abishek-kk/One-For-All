import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import type { Language, NotificationPreferences } from '@/types/settings';

interface AppState {
  language: Language;
  notificationPreferences: NotificationPreferences;
  /** Local URI of the technician's chosen profile photo. */
  profilePhotoUri: string | null;
  setLanguage: (language: Language) => void;
  setNotificationPreference: (key: keyof NotificationPreferences, value: boolean) => void;
  setProfilePhotoUri: (uri: string | null) => void;
}

const defaultPreferences: NotificationPreferences = {
  taskAssignments: true,
  planUpdates: true,
  verificationRequests: true,
  scheduleChanges: true,
  deviceAlerts: false,
};

/** Device-level preferences. Persisted locally. */
export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      language: 'en',
      notificationPreferences: defaultPreferences,
      profilePhotoUri: null,
      setLanguage: (language) => set({ language }),
      setNotificationPreference: (key, value) =>
        set((state) => ({
          notificationPreferences: { ...state.notificationPreferences, [key]: value },
        })),
      setProfilePhotoUri: (profilePhotoUri) => set({ profilePhotoUri }),
    }),
    {
      name: 'urban-atc-settings',
      storage: createJSONStorage(() => AsyncStorage),
    },
  ),
);
