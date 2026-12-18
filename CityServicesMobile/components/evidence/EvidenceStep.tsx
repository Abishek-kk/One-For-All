import { View } from 'react-native';

import { CityLocationSection } from '@/components/cityMap';
import type { usePhotoCapture } from '@/hooks/usePhotoCapture';
import type { CityLocationSelection } from '@/types/cityBlueprint';
import type { Department } from '@/types/department';
import type { EvidencePhoto } from '@/types/evidence';
import type { EvidenceField, EvidenceFieldErrors } from '@/utils/validation';

import { PhotoCaptureSection } from './PhotoCaptureSection';

export interface EvidenceStepProps {
  photoCapture: ReturnType<typeof usePhotoCapture>;
  cityLocation: CityLocationSelection | null;
  onCityLocationChange: (selection: CityLocationSelection | null) => void;
  /** The report's department: its network is drawn on the map to help place the point. */
  department: Department | null;
  photosRequired: boolean;
  locationRequired: boolean;
  locationLabel?: string;
  locationHelperText?: string;
  pickerTitle?: string;
  errors: EvidenceFieldErrors;
  onOpenPhoto: (photo: EvidencePhoto) => void;
  onFieldLayout: (fields: EvidenceField[], y: number) => void;
}

/**
 * Photo evidence and the City Blueprint location. Rendered as a fragment so each section's
 * layout y is relative to the scroll content (used to scroll to errors).
 */
export function EvidenceStep({
  photoCapture,
  cityLocation,
  onCityLocationChange,
  department,
  photosRequired,
  locationRequired,
  locationLabel,
  locationHelperText,
  pickerTitle,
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
        <CityLocationSection
          selection={cityLocation}
          onChange={onCityLocationChange}
          department={department}
          error={errors.location}
          label={locationLabel}
          optional={!locationRequired}
          helperText={locationHelperText}
          pickerTitle={pickerTitle}
        />
      </View>
    </>
  );
}
