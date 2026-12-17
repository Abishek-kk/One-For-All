import { View } from 'react-native';

import type { useCurrentLocation } from '@/hooks/useCurrentLocation';
import type { usePhotoCapture } from '@/hooks/usePhotoCapture';
import type { EvidencePhoto } from '@/types/evidence';
import type { EvidenceField, EvidenceFieldErrors } from '@/utils/validation';

import { LocationCaptureSection } from './LocationCaptureSection';
import { PhotoCaptureSection } from './PhotoCaptureSection';

export interface EvidenceStepProps {
  photoCapture: ReturnType<typeof usePhotoCapture>;
  currentLocation: ReturnType<typeof useCurrentLocation>;
  photosRequired: boolean;
  locationRequired: boolean;
  locationLabel?: string;
  locationHelperText?: string;
  errors: EvidenceFieldErrors;
  onOpenPhoto: (photo: EvidencePhoto) => void;
  onFieldLayout: (fields: EvidenceField[], y: number) => void;
}

/**
 * Photo evidence and GPS location sections. Rendered as a fragment so each section's
 * layout y is relative to the scroll content (used to scroll to errors).
 */
export function EvidenceStep({
  photoCapture,
  currentLocation,
  photosRequired,
  locationRequired,
  locationLabel,
  locationHelperText,
  errors,
  onOpenPhoto,
  onFieldLayout,
}: EvidenceStepProps) {
  return (
    <>
      <View onLayout={(event) => onFieldLayout(['photos'], event.nativeEvent.layout.y)}>
        <PhotoCaptureSection
          photos={photoCapture.photos}
          maxPhotos={photoCapture.maxPhotos}
          required={photosRequired}
          busy={photoCapture.busy}
          error={errors.photos}
          message={photoCapture.message}
          cameraPermission={photoCapture.cameraPermission}
          onTakePhoto={() => void photoCapture.takePhoto()}
          onPickFromLibrary={() => void photoCapture.pickFromLibrary()}
          onOpenPhoto={onOpenPhoto}
          onRemovePhoto={photoCapture.removePhoto}
        />
      </View>

      <View onLayout={(event) => onFieldLayout(['location'], event.nativeEvent.layout.y)}>
        <LocationCaptureSection
          status={currentLocation.status}
          location={currentLocation.location}
          addressStatus={currentLocation.addressStatus}
          locationError={currentLocation.error}
          verified={currentLocation.verified}
          onVerifiedChange={currentLocation.setVerified}
          onRefresh={() => void currentLocation.refresh()}
          onEnableServices={() => void currentLocation.enableServices()}
          error={errors.location}
          label={locationLabel}
          optional={!locationRequired}
          helperText={locationHelperText}
        />
      </View>
    </>
  );
}
