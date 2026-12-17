import { useEffect, useState } from 'react';

import { useMockDatabase } from '@/services/mock/mockDatabase';
import { useAppStore } from '@/store/appStore';
import { useAuthStore } from '@/store/authStore';

const stores = [useAuthStore, useAppStore, useMockDatabase];

const allHydrated = () => stores.every((store) => store.persist.hasHydrated());

/** True once every persisted store has finished loading from AsyncStorage. */
export function useStoresHydrated(): boolean {
  const [hydrated, setHydrated] = useState(allHydrated);

  useEffect(() => {
    if (hydrated) return undefined;
    const check = () => {
      if (allHydrated()) setHydrated(true);
    };
    const unsubscribers = stores.map((store) => store.persist.onFinishHydration(check));
    check();
    return () => unsubscribers.forEach((unsubscribe) => unsubscribe());
  }, [hydrated]);

  return hydrated;
}
