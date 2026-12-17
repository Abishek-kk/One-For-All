export interface AddressParts {
  name?: string | null;
  streetNumber?: string | null;
  street?: string | null;
  district?: string | null;
  city?: string | null;
  subregion?: string | null;
  region?: string | null;
  postalCode?: string | null;
  country?: string | null;
  formattedAddress?: string | null;
}

/**
 * Build a readable one-line address from reverse-geocoding output.
 * Returns null when nothing usable was returned; never invents a value.
 */
export function formatAddress(parts: AddressParts): string | null {
  if (parts.formattedAddress?.trim()) return parts.formattedAddress.trim();

  const street = [parts.streetNumber, parts.street].filter(Boolean).join(' ');
  const candidates = [
    parts.name && parts.name !== parts.streetNumber && parts.name !== street ? parts.name : null,
    street || null,
    parts.district,
    parts.city ?? parts.subregion,
    [parts.region, parts.postalCode].filter(Boolean).join(' ') || null,
    parts.country,
  ];

  const unique = candidates
    .map((value) => value?.trim())
    .filter((value): value is string => Boolean(value))
    .filter((value, index, all) => all.indexOf(value) === index);

  return unique.length > 0 ? unique.join(', ') : null;
}

/** e.g. 12.971599, 77.594566 -> "12.97160° N, 77.59457° E" */
export function formatCoordinates(latitude: number, longitude: number): string {
  const lat = `${Math.abs(latitude).toFixed(5)}° ${latitude >= 0 ? 'N' : 'S'}`;
  const lng = `${Math.abs(longitude).toFixed(5)}° ${longitude >= 0 ? 'E' : 'W'}`;
  return `${lat}, ${lng}`;
}

export const formatAccuracy = (metres: number): string =>
  metres >= 1000 ? `±${(metres / 1000).toFixed(1)} km` : `±${Math.round(metres)} m`;
