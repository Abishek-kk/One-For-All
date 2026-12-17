export type PhotoSource = 'camera' | 'library';

export interface EvidencePhoto {
  id: string;
  /** Local file URI on the device. Becomes a remote URL once uploads exist. */
  uri: string;
  width: number;
  height: number;
  mimeType: string;
  fileSize: number | null;
  source: PhotoSource;
  /** ISO 8601 time the photo was taken or picked. */
  capturedAt: string;
}

export interface CapturedLocation {
  latitude: number;
  longitude: number;
  /** Horizontal accuracy radius in metres, when the device reports it. */
  accuracy: number | null;
  /** Reverse-geocoded address, or null when none could be resolved. */
  address: string | null;
  /** ISO 8601 time of the GPS fix. */
  capturedAt: string;
}

export interface ReportEvidence {
  photos: EvidencePhoto[];
  location: CapturedLocation;
}

/** The association stored for every report: who, what, where and when. */
export interface EvidenceRecord {
  reportId: string;
  department: string;
  workerId: string;
  imageUrls: string[];
  latitude: number;
  longitude: number;
  address: string | null;
  /** ISO 8601 time of the GPS fix used for the report. */
  capturedAt: string;
  photos: { url: string; capturedAt: string }[];
}

export type LocationFailureReason =
  'permission_denied' | 'services_disabled' | 'timeout' | 'unavailable';
