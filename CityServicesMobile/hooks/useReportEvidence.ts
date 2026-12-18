import { useState } from 'react';

import type { CityLocationSelection } from '@/types/cityBlueprint';
import type { CapturedLocation, EvidencePhoto, ReportEvidence } from '@/types/evidence';
import { validateEvidence, type EvidenceFieldErrors } from '@/utils/validation';

import { usePhotoCapture } from './usePhotoCapture';

interface ReportEvidenceOptions {
  photosRequired: boolean;
  locationRequired: boolean;
}

/** The report's location as stored with the report: the point confirmed on the city map. */
export function toCapturedLocation(selection: CityLocationSelection): CapturedLocation {
  return {
    latitude: selection.latitude,
    longitude: selection.longitude,
    accuracy: null, // chosen on the map, not measured by GPS
    address: selection.description,
    capturedAt: selection.selectedAt,
    city: selection,
  };
}

/**
 * Photo evidence and the City Blueprint location for a report form. Errors are shown only
 * after the first submit attempt and then update live as the technician fixes them.
 */
export function useReportEvidence({ photosRequired, locationRequired }: ReportEvidenceOptions) {
  const photoCapture = usePhotoCapture();
  const [cityLocation, setCityLocation] = useState<CityLocationSelection | null>(null);
  const [previewPhoto, setPreviewPhoto] = useState<EvidencePhoto | null>(null);
  const [attempted, setAttempted] = useState(false);

  const validate = (): EvidenceFieldErrors =>
    validateEvidence({
      photosRequired,
      locationRequired,
      photoCount: photoCapture.photos.length,
      hasLocation: cityLocation !== null,
      // A selection exists only after the worker confirmed it in the map picker.
      locationVerified: cityLocation !== null,
    });

  const errors: EvidenceFieldErrors = attempted ? validate() : {};

  /** Marks the form as submitted and returns the current evidence errors. */
  const check = (): EvidenceFieldErrors => {
    setAttempted(true);
    return validate();
  };

  const evidence = (): ReportEvidence => ({
    photos: photoCapture.photos,
    location: cityLocation ? toCapturedLocation(cityLocation) : null,
  });

  const hasContent = photoCapture.photos.length > 0 || cityLocation !== null;

  const reset = () => {
    photoCapture.reset();
    setCityLocation(null);
    setPreviewPhoto(null);
    setAttempted(false);
  };

  return {
    photoCapture,
    cityLocation,
    setCityLocation,
    previewPhoto,
    setPreviewPhoto,
    errors,
    check,
    evidence,
    hasContent,
    reset,
  };
}
