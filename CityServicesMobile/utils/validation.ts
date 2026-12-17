/** Evidence rules that sit outside the Zod schemas because photos and GPS come from hooks. */

export const hasErrors = (errors: object): boolean => Object.keys(errors).length > 0;

export type EvidenceField = 'photos' | 'location';
export type EvidenceFieldErrors = Partial<Record<EvidenceField, string>>;

interface EvidenceInput {
  photosRequired: boolean;
  locationRequired: boolean;
  photoCount: number;
  hasLocation: boolean;
  locationVerified: boolean;
}

/** Photos and a verified location, as required by the report type. */
export function validateEvidence({
  photosRequired,
  locationRequired,
  photoCount,
  hasLocation,
  locationVerified,
}: EvidenceInput): EvidenceFieldErrors {
  const errors: EvidenceFieldErrors = {};

  if (photosRequired && photoCount === 0) {
    errors.photos = 'Add at least one photo.';
  }
  if (!hasLocation) {
    if (locationRequired) errors.location = 'Capture your current location.';
  } else if (!locationVerified) {
    errors.location = 'Confirm that the location on the map is correct.';
  }

  return errors;
}
