import { File } from 'expo-file-system';
import * as ImagePicker from 'expo-image-picker';

import { PHOTO_QUALITY } from '@/constants/evidence';
import type { EvidencePhoto, PhotoSource } from '@/types/evidence';
import { resolvePhotoMimeType, validatePhoto } from '@/utils/photoValidation';

export type PhotoPickResult =
  | { status: 'ok'; photos: EvidencePhoto[]; rejected: string[] }
  | { status: 'cancelled' }
  | { status: 'permission_denied'; canAskAgain: boolean }
  | { status: 'error'; message: string };

const createId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

function readFileSize(asset: ImagePicker.ImagePickerAsset): number | null {
  if (typeof asset.fileSize === 'number') return asset.fileSize;
  try {
    return new File(asset.uri).info().size ?? null;
  } catch {
    return null;
  }
}

function toEvidencePhotos(assets: ImagePicker.ImagePickerAsset[], source: PhotoSource) {
  const photos: EvidencePhoto[] = [];
  const rejected: string[] = [];
  const capturedAt = new Date().toISOString();

  assets.forEach((asset, index) => {
    const mimeType = resolvePhotoMimeType(asset.mimeType, asset.fileName ?? asset.uri);
    const fileSize = readFileSize(asset);
    const validation = validatePhoto(mimeType, fileSize);

    if (!validation.ok || !mimeType) {
      const name = asset.fileName ?? `Image ${index + 1}`;
      rejected.push(`${name}: ${validation.ok ? 'Unsupported image format.' : validation.message}`);
      return;
    }

    photos.push({
      id: createId(),
      uri: asset.uri,
      width: asset.width,
      height: asset.height,
      mimeType,
      fileSize,
      source,
      capturedAt,
    });
  });

  return { photos, rejected };
}

const baseOptions: ImagePicker.ImagePickerOptions = {
  mediaTypes: ['images'],
  quality: PHOTO_QUALITY,
  exif: false,
};

export async function capturePhoto(): Promise<PhotoPickResult> {
  try {
    const permission = await ImagePicker.requestCameraPermissionsAsync();
    if (!permission.granted) {
      return { status: 'permission_denied', canAskAgain: permission.canAskAgain };
    }

    const result = await ImagePicker.launchCameraAsync(baseOptions);
    if (result.canceled) return { status: 'cancelled' };
    return { status: 'ok', ...toEvidencePhotos(result.assets, 'camera') };
  } catch {
    return { status: 'error', message: 'The camera is not available on this device.' };
  }
}

/** Opens the system photo picker. No permission prompt is needed on current Android and iOS. */
export async function pickPhotos(limit: number): Promise<PhotoPickResult> {
  try {
    const result = await ImagePicker.launchImageLibraryAsync({
      ...baseOptions,
      allowsMultipleSelection: limit > 1,
      selectionLimit: limit,
      orderedSelection: true,
    });
    if (result.canceled) return { status: 'cancelled' };

    // Some pickers ignore selectionLimit; enforce it here as well.
    const converted = toEvidencePhotos(result.assets, 'library');
    const overLimit = converted.photos.length - limit;
    if (overLimit > 0) {
      converted.photos = converted.photos.slice(0, limit);
      converted.rejected.push(`${overLimit} image(s) not added: photo limit reached.`);
    }
    return { status: 'ok', ...converted };
  } catch {
    return { status: 'error', message: 'The photo gallery could not be opened.' };
  }
}
