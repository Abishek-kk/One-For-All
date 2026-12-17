import { Camera, ImageIcon, ImagePlus, X } from 'lucide-react-native';
import { Image, Linking, Pressable, StyleSheet, View } from 'react-native';

import { AppButton, AppText, FormField } from '@/components/ui';
import { ALLOWED_PHOTO_TYPES, MAX_PHOTO_BYTES } from '@/constants/evidence';
import type { PhotoPermissionIssue } from '@/hooks/usePhotoCapture';
import { theme } from '@/theme';
import type { EvidencePhoto } from '@/types/evidence';
import { formatFileSize } from '@/utils/photoValidation';

export interface PhotoCaptureSectionProps {
  photos: EvidencePhoto[];
  maxPhotos: number;
  required: boolean;
  busy: boolean;
  /** Validation error from the step (e.g. a photo is required). */
  error?: string;
  /** Non-blocking feedback from the last capture, e.g. rejected files. */
  message: string | null;
  cameraPermission: PhotoPermissionIssue;
  onTakePhoto: () => void;
  onPickFromLibrary: () => void;
  onOpenPhoto: (photo: EvidencePhoto) => void;
  onRemovePhoto: (id: string) => void;
}

const formats = Object.values(ALLOWED_PHOTO_TYPES).join(', ');

export function PhotoCaptureSection({
  photos,
  maxPhotos,
  required,
  busy,
  error,
  message,
  cameraPermission,
  onTakePhoto,
  onPickFromLibrary,
  onOpenPhoto,
  onRemovePhoto,
}: PhotoCaptureSectionProps) {
  const full = photos.length >= maxPhotos;

  return (
    <FormField
      label={`Photos (${photos.length}/${maxPhotos})`}
      optional={!required}
      error={error}
      helperText={`${formats} up to ${formatFileSize(MAX_PHOTO_BYTES)} each.`}
    >
      <View style={styles.buttons}>
        <AppButton
          title="Take Photo"
          icon={Camera}
          variant="secondary"
          style={styles.button}
          disabled={busy || full}
          onPress={onTakePhoto}
        />
        <AppButton
          title="Gallery"
          icon={ImagePlus}
          variant="outline"
          style={styles.button}
          disabled={busy || full}
          onPress={onPickFromLibrary}
        />
      </View>

      {cameraPermission ? (
        <View style={styles.notice} accessibilityRole="alert">
          <AppText variant="label" color="textSecondary">
            Camera access is turned off. You can still add photos from the gallery.
          </AppText>
          {!cameraPermission.canAskAgain ? (
            <AppButton
              title="Open Settings"
              variant="ghost"
              size="sm"
              style={styles.noticeAction}
              onPress={() => void Linking.openSettings()}
            />
          ) : null}
        </View>
      ) : null}

      {message ? (
        <View style={[styles.notice, styles.noticeWarning]} accessibilityLiveRegion="polite">
          <AppText variant="label" color="warning">
            {message}
          </AppText>
        </View>
      ) : null}

      {photos.length === 0 ? (
        <View style={styles.empty}>
          <ImageIcon size={theme.sizes.icon.lg} color={theme.colors.textMuted} strokeWidth={1.5} />
          <AppText variant="label" color="textMuted" align="center">
            No photos added yet.
          </AppText>
        </View>
      ) : (
        <View style={styles.grid}>
          {photos.map((photo, index) => (
            <View key={photo.id} style={styles.cell}>
              <Pressable
                accessibilityRole="imagebutton"
                accessibilityLabel={`Photo ${index + 1}. Open preview`}
                onPress={() => onOpenPhoto(photo)}
                style={styles.thumbPressable}
              >
                <Image source={{ uri: photo.uri }} style={styles.thumb} resizeMode="cover" />
              </Pressable>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Remove photo ${index + 1}`}
                onPress={() => onRemovePhoto(photo.id)}
                hitSlop={theme.spacing.md}
                style={styles.remove}
              >
                <X size={theme.sizes.icon.sm} color={theme.colors.textInverse} strokeWidth={2.5} />
              </Pressable>
            </View>
          ))}
        </View>
      )}
    </FormField>
  );
}

const REMOVE_SIZE = 28;

const styles = StyleSheet.create({
  buttons: {
    flexDirection: 'row',
    gap: theme.spacing.md,
  },
  button: {
    flex: 1,
    paddingHorizontal: theme.spacing.md,
  },
  notice: {
    gap: theme.spacing.xs,
    padding: theme.spacing.md,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surfaceMuted,
  },
  noticeWarning: {
    backgroundColor: theme.colors.warningSubtle,
  },
  noticeAction: {
    alignSelf: 'flex-start',
    paddingHorizontal: 0,
  },
  empty: {
    alignItems: 'center',
    gap: theme.spacing.sm,
    paddingVertical: theme.spacing.xl,
    borderRadius: theme.radius.md,
    borderWidth: theme.sizes.borderWidth,
    borderStyle: 'dashed',
    borderColor: theme.colors.borderStrong,
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: theme.spacing.sm,
  },
  cell: {
    width: '31.5%',
    aspectRatio: 1,
  },
  thumbPressable: {
    flex: 1,
    borderRadius: theme.radius.md,
    overflow: 'hidden',
    backgroundColor: theme.colors.surfaceMuted,
  },
  thumb: {
    width: '100%',
    height: '100%',
  },
  remove: {
    position: 'absolute',
    top: theme.spacing.xs,
    right: theme.spacing.xs,
    width: REMOVE_SIZE,
    height: REMOVE_SIZE,
    borderRadius: REMOVE_SIZE / 2,
    backgroundColor: 'rgba(17, 24, 39, 0.72)',
    alignItems: 'center',
    justifyContent: 'center',
  },
});
