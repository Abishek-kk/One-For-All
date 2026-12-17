import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import { createSeed, type SeedData } from './seed';

/** Bump when the seed shape changes so stale demo data is replaced. */
const SEED_VERSION = 2;

interface MockDatabaseState extends SeedData {
  seedVersion: number;
  /** planId -> employee IDs that acknowledged the instructions. */
  acknowledgements: Record<string, string[]>;
  reset: () => void;
}

/**
 * Device-local stand-in for the backend. Holds sample data and every change the
 * technician makes, so the demo behaves consistently across app restarts.
 */
export const useMockDatabase = create<MockDatabaseState>()(
  persist(
    (set) => ({
      ...createSeed(),
      seedVersion: SEED_VERSION,
      acknowledgements: {},
      reset: () => set({ ...createSeed(), seedVersion: SEED_VERSION, acknowledgements: {} }),
    }),
    {
      name: 'urban-atc-demo-db',
      storage: createJSONStorage(() => AsyncStorage),
      version: SEED_VERSION,
      // Any older demo data is discarded and reseeded rather than migrated.
      migrate: () => ({ ...createSeed(), seedVersion: SEED_VERSION, acknowledgements: {} }),
      partialize: ({ reset: _reset, ...data }) => data,
    },
  ),
);

/** Resolves once persisted demo data has been loaded from storage. */
export function whenDatabaseReady(): Promise<void> {
  if (useMockDatabase.persist.hasHydrated()) return Promise.resolve();
  return new Promise((resolve) => {
    const unsubscribe = useMockDatabase.persist.onFinishHydration(() => {
      unsubscribe();
      resolve();
    });
  });
}
