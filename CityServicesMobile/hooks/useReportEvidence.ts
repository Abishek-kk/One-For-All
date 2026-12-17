import { useState } from 'react';

import type { EvidencePhoto, ReportEvidence } from '@/types/evidence';
import { validateEvidence, type EvidenceFieldErrors } from '@/utils/validation';

import { useCurrentLocation } from './useCurrentLocation';
import { usePhotoCapture } from './usePhotoCapture';

interface ReportEvidenceOptions {
  photosRequired: boolean;
  locationRequired: boolean;
}

/**
 * Photo and GPS evidence for a report form. Errors are shown only after the
 * first submit attempt and then update live as the technician fixes them.
 */
export function useReportEvidence({ photosRequired, locationRequired }: ReportEvidenceOptions) {
  const photoCapture = usePhotoCapture();
  const currentLocation = useCurrentLocation();
  const [previewPhoto, setPreviewPhoto] = useState<EvidencePhoto | null>(null);
  const [attempted, setAttempted] = useState(false);

  const validate = (): EvidenceFieldErrors =>
    validateEvidence({
      photosRequired,
      locationRequired,
      photoCount: photoCapture.photos.length,
      hasLocation: currentLocation.location !== null,
      locationVerified: currentLocation.verified,
    });

  const errors: EvidenceFieldErrors = attempted ? validate() : {};

  /** Marks the form as submitted and returns the current evidence errors. */
  const check = (): EvidenceFieldErrors => {
    setAttempted(true);
    return validate();
  };

  const evidence = (): ReportEvidence => ({
    photos: photoCapture.photos,
    location: currentLocation.verified ? currentLocation.location : null,
  });

  const hasContent = photoCapture.photos.length > 0 || currentLocation.location !== null;

  const reset = () => {
    photoCapture.reset();
    currentLocation.reset();
    setPreviewPhoto(null);
    setAttempted(false);
  };

  return {
    photoCapture,
    currentLocation,
    previewPhoto,
    setPreviewPhoto,
    errors,
    check,
    evidence,
    hasContent,
    reset,
  };
}
