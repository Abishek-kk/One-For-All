import * as Location from 'expo-location';

import { LOCATION_TIMEOUT_MS } from '@/constants/evidence';
import type { LocationFailureReason } from '@/types/evidence';
import { formatAddress } from '@/utils/location';

export interface PositionFix {
  latitude: number;
  longitude: number;
  accuracy: number | null;
  capturedAt: string;
}

export type PositionResult =
  | { ok: true; fix: PositionFix }
  | { ok: false; reason: LocationFailureReason; canAskAgain: boolean };

class TimeoutError extends Error {}

function withTimeout<T>(promise: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new TimeoutError()), ms);
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error: unknown) => {
        clearTimeout(timer);
        reject(error);
      },
    );
  });
}

/**
 * Ask for permission if needed, then read a fresh, high-accuracy GPS fix.
 * Only real device readings are returned; there is no fallback position.
 */
export async function getCurrentPosition(): Promise<PositionResult> {
  try {
    let permission = await Location.getForegroundPermissionsAsync();
    if (!permission.granted && permission.canAskAgain) {
      permission = await Location.requestForegroundPermissionsAsync();
    }
    if (!permission.granted) {
      return { ok: false, reason: 'permission_denied', canAskAgain: permission.canAskAgain };
    }

    if (!(await Location.hasServicesEnabledAsync())) {
      return { ok: false, reason: 'services_disabled', canAskAgain: true };
    }

    const position = await withTimeout(
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High }),
      LOCATION_TIMEOUT_MS,
    );

    return {
      ok: true,
      fix: {
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracy: position.coords.accuracy ?? null,
        capturedAt: new Date(position.timestamp).toISOString(),
      },
    };
  } catch (error) {
    return {
      ok: false,
      reason: error instanceof TimeoutError ? 'timeout' : 'unavailable',
      canAskAgain: true,
    };
  }
}

/** Resolve a human-readable address. Returns null if the lookup fails or finds nothing. */
export async function reverseGeocode(latitude: number, longitude: number): Promise<string | null> {
  try {
    const [first] = await Location.reverseGeocodeAsync({ latitude, longitude });
    return first ? formatAddress(first) : null;
  } catch {
    return null;
  }
}

/**
 * Android only: shows the system dialog to switch location on.
 * Resolves true if location services are enabled afterwards.
 */
export async function requestLocationServices(): Promise<boolean> {
  try {
    await Location.enableNetworkProviderAsync();
    return await Location.hasServicesEnabledAsync();
  } catch {
    return false;
  }
}
