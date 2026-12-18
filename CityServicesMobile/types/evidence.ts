import type { CityLocationSelection } from './cityBlueprint';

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
  /** Place description: the City Blueprint location (or, on older reports, a geocoded address). */
  address: string | null;
  /** ISO 8601 time the location was confirmed. */
  capturedAt: string;
  /** The City Blueprint selection, for reports located on the city map. */
  city?: CityLocationSelection;
}

export interface ReportEvidence {
  photos: EvidencePhoto[];
  /** Required for incidents; optional for planned work reported away from the site. */
  location: CapturedLocation | null;
}

/** The association stored for every report: who, what, where and when. */
export interface EvidenceRecord {
  reportId: string;
  department: string;
  workerId: string;
  imageUrls: string[];
  latitude: number | null;
  longitude: number | null;
  address: string | null;
  /** ISO 8601 time of the GPS fix used for the report, or null without a fix. */
  capturedAt: string | null;
  photos: { url: string; capturedAt: string }[];
}

export type LocationFailureReason =
  'permission_denied' | 'services_disabled' | 'timeout' | 'unavailable';
