import { useEffect, useRef, useState } from 'react';

import {
  getCurrentPosition,
  requestLocationServices,
  reverseGeocode,
} from '@/services/locationService';
import type { CapturedLocation, LocationFailureReason } from '@/types/evidence';

export type LocationStatus = 'idle' | 'locating' | 'ready' | 'error';
export type AddressStatus = 'idle' | 'loading' | 'resolved' | 'unavailable';

export interface LocationError {
  reason: LocationFailureReason;
  canAskAgain: boolean;
}

/**
 * Current-location capture with reverse geocoding and worker verification.
 * Coordinates are shown as soon as the fix arrives; the address follows.
 */
export function useCurrentLocation() {
  const [status, setStatus] = useState<LocationStatus>('idle');
  const [location, setLocation] = useState<CapturedLocation | null>(null);
  const [addressStatus, setAddressStatus] = useState<AddressStatus>('idle');
  const [error, setError] = useState<LocationError | null>(null);
  const [verified, setVerified] = useState(false);

  // Each request gets an id so a slow, older request cannot overwrite a newer one.
  const requestId = useRef(0);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const isCurrent = (id: number) => mounted.current && id === requestId.current;

  const refresh = async () => {
    const id = ++requestId.current;
    setStatus('locating');
    setError(null);
    setVerified(false);

    const result = await getCurrentPosition();
    if (!isCurrent(id)) return;

    if (!result.ok) {
      setStatus('error');
      setError({ reason: result.reason, canAskAgain: result.canAskAgain });
      return;
    }

    setLocation({ ...result.fix, address: null });
    setStatus('ready');
    setAddressStatus('loading');

    const address = await reverseGeocode(result.fix.latitude, result.fix.longitude);
    if (!isCurrent(id)) return;
    setLocation((current) => (current ? { ...current, address } : current));
    setAddressStatus(address ? 'resolved' : 'unavailable');
  };

  /** Android: show the system "turn on location" dialog, then retry if it was enabled. */
  const enableServices = async () => {
    if (await requestLocationServices()) await refresh();
  };

  const reset = () => {
    requestId.current += 1;
    setStatus('idle');
    setLocation(null);
    setAddressStatus('idle');
    setError(null);
    setVerified(false);
  };

  return {
    status,
    location,
    addressStatus,
    error,
    verified,
    setVerified,
    refresh,
    enableServices,
    reset,
  };
}
