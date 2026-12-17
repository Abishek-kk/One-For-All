import { useRef, useState } from 'react';

import { MAX_PHOTOS } from '@/constants/evidence';
import { capturePhoto, pickPhotos, type PhotoPickResult } from '@/services/photoService';
import type { EvidencePhoto } from '@/types/evidence';

export type PhotoPermissionIssue = { canAskAgain: boolean } | null;

/** Photo evidence state: capture, gallery import, removal and retake. */
export function usePhotoCapture(maxPhotos: number = MAX_PHOTOS) {
  const [photos, setPhotos] = useState<EvidencePhoto[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [cameraPermission, setCameraPermission] = useState<PhotoPermissionIssue>(null);
  // The native picker can be opened twice by a fast double-tap; block re-entry.
  const inFlight = useRef(false);

  const remaining = maxPhotos - photos.length;

  const run = async (
    action: () => Promise<PhotoPickResult>,
    apply: (added: EvidencePhoto[]) => void,
  ) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setMessage(null);
    try {
      const result = await action();
      switch (result.status) {
        case 'ok':
          setCameraPermission(null);
          if (result.photos.length > 0) apply(result.photos);
          if (result.rejected.length > 0) setMessage(result.rejected.join('\n'));
          break;
        case 'permission_denied':
          setCameraPermission({ canAskAgain: result.canAskAgain });
          break;
        case 'error':
          setMessage(result.message);
          break;
        case 'cancelled':
          break;
      }
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  };

  const takePhoto = () => {
    if (remaining <= 0) return;
    return run(capturePhoto, (added) => setPhotos((current) => [...current, ...added]));
  };

  const pickFromLibrary = () => {
    if (remaining <= 0) return;
    return run(
      () => pickPhotos(remaining),
      (added) => setPhotos((current) => [...current, ...added].slice(0, maxPhotos)),
    );
  };

  const removePhoto = (id: string) => {
    setPhotos((current) => current.filter((photo) => photo.id !== id));
    setMessage(null);
  };

  /** Replace a photo in place with a new camera capture. Keeps the original if cancelled. */
  const retakePhoto = (id: string) =>
    run(capturePhoto, ([replacement]) => {
      if (!replacement) return;
      setPhotos((current) => current.map((photo) => (photo.id === id ? replacement : photo)));
    });

  const reset = () => {
    setPhotos([]);
    setMessage(null);
    setCameraPermission(null);
  };

  return {
    photos,
    busy,
    message,
    cameraPermission,
    remaining,
    maxPhotos,
    takePhoto,
    pickFromLibrary,
    removePhoto,
    retakePhoto,
    reset,
  };
}
