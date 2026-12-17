import { ALLOWED_PHOTO_TYPES, MAX_PHOTO_BYTES } from '@/constants/evidence';

const EXTENSION_TYPES: Record<string, string> = {
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  png: 'image/png',
  heic: 'image/heic',
  heif: 'image/heif',
  webp: 'image/webp',
};

/** Determine the MIME type from what the picker reports, falling back to the file extension. */
export function resolvePhotoMimeType(
  mimeType: string | null | undefined,
  fileNameOrUri: string,
): string | null {
  if (mimeType) return mimeType.toLowerCase();
  const extension = fileNameOrUri.split('?')[0]?.split('.').pop()?.toLowerCase();
  return extension ? (EXTENSION_TYPES[extension] ?? null) : null;
}

export const formatFileSize = (bytes: number): string =>
  bytes >= 1024 * 1024
    ? `${(bytes / (1024 * 1024)).toFixed(1)} MB`
    : `${Math.ceil(bytes / 1024)} KB`;

export type PhotoValidationResult = { ok: true } | { ok: false; message: string };

export function validatePhoto(
  mimeType: string | null,
  fileSize: number | null,
): PhotoValidationResult {
  if (!mimeType || !ALLOWED_PHOTO_TYPES[mimeType]) {
    const allowed = Object.values(ALLOWED_PHOTO_TYPES).join(', ');
    return { ok: false, message: `Unsupported image format. Use ${allowed}.` };
  }
  if (fileSize !== null && fileSize > MAX_PHOTO_BYTES) {
    return {
      ok: false,
      message: `Image is too large (${formatFileSize(fileSize)}). Maximum is ${formatFileSize(MAX_PHOTO_BYTES)}.`,
    };
  }
  return { ok: true };
}
