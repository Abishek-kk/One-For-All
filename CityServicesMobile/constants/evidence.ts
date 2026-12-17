export const MAX_PHOTOS = 5;

/** Per-image limit, applied after the picker's compression. */
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024;

/** JPEG quality used for camera and gallery images (0–1). Keeps uploads small. */
export const PHOTO_QUALITY = 0.7;

export const ALLOWED_PHOTO_TYPES: Record<string, string> = {
  'image/jpeg': 'JPEG',
  'image/png': 'PNG',
  'image/heic': 'HEIC',
  'image/heif': 'HEIF',
  'image/webp': 'WebP',
};

/** Give up on a GPS fix after this long and tell the worker why. */
export const LOCATION_TIMEOUT_MS = 20_000;

/** Fixes less accurate than this are flagged so the worker can refresh. */
export const LOCATION_ACCURACY_WARNING_M = 50;
