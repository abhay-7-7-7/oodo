/**
 * Geo coordinate conversion helpers.
 * Backend GeoJSON ALWAYS uses [lng, lat] (RFC 7946).
 * Leaflet ALWAYS uses [lat, lng].
 * Convert once here — never manually flip coordinates inside UI components.
 */

export type GeoJsonPosition = [number, number]; // [lng, lat]
export type LeafletLatLng = [number, number]; // [lat, lng]

/** Convert a GeoJSON [lng, lat] position to Leaflet [lat, lng]. */
export function toLeafletLatLng(position: GeoJsonPosition): LeafletLatLng {
  const [lng, lat] = position;
  return [lat, lng];
}

/** Convert an array of GeoJSON [lng, lat] positions to Leaflet [lat, lng] tuples. */
export function toLeafletPath(positions: ReadonlyArray<GeoJsonPosition>): LeafletLatLng[] {
  return positions.map(toLeafletLatLng);
}

/** Convert a Leaflet [lat, lng] tuple to GeoJSON [lng, lat]. */
export function toGeoJsonPosition(latLng: LeafletLatLng): GeoJsonPosition {
  const [lat, lng] = latLng;
  return [lng, lat];
}

/** Convert plain { lat, lng } object to Leaflet tuple. */
export function coordsToLeaflet(coords: { lat: number | string; lng: number | string }): LeafletLatLng {
  return [Number(coords.lat), Number(coords.lng)];
}

/** Compute Haversine distance in km between two [lat, lng] points. */
export function haversineKm(a: LeafletLatLng, b: LeafletLatLng): number {
  const R = 6371;
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(b[0] - a[0]);
  const dLng = toRad(b[1] - a[1]);
  const lat1 = toRad(a[0]);
  const lat2 = toRad(b[0]);
  const s =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) * Math.sin(dLng / 2);
  return 2 * R * Math.atan2(Math.sqrt(s), Math.sqrt(1 - s));
}

/**
 * Linearly interpolate a position along a GeoJSON LineString given progress t in [0, 1].
 * Returns Leaflet [lat, lng].
 */
export function interpolateLineString(
  coords: ReadonlyArray<GeoJsonPosition>,
  t: number,
): LeafletLatLng {
  if (coords.length === 0) return [22.7196, 75.8577]; // Indore fallback
  const first = coords[0]!;
  if (coords.length === 1 || t <= 0) return toLeafletLatLng(first);
  const last = coords[coords.length - 1]!;
  if (t >= 1) return toLeafletLatLng(last);

  const leafletPts = toLeafletPath(coords);
  const segLengths: number[] = [];
  let total = 0;
  for (let i = 0; i < leafletPts.length - 1; i++) {
    const len = haversineKm(leafletPts[i]!, leafletPts[i + 1]!);
    segLengths.push(len);
    total += len;
  }

  if (total === 0) return leafletPts[0]!;

  const target = t * total;
  let acc = 0;
  for (let i = 0; i < segLengths.length; i++) {
    const seg = segLengths[i]!;
    if (acc + seg >= target && seg > 0) {
      const localT = (target - acc) / seg;
      const p1 = leafletPts[i]!;
      const p2 = leafletPts[i + 1]!;
      return [p1[0] + (p2[0] - p1[0]) * localT, p1[1] + (p2[1] - p1[1]) * localT];
    }
    acc += seg;
  }
  return leafletPts[leafletPts.length - 1]!;
}

/** Default map center: Indore, MP */
export const INDORE_CENTER: LeafletLatLng = [22.75, 75.82];
export const INDORE_DEFAULT_ZOOM = 10;

/** Travel-minute bucket colour semantics for Reachability mode. */
export function reachColor(minutes: number): { color: string; label: 'near' | 'mid' | 'far' } {
  if (minutes <= 30) return { color: '#2d6a4f', label: 'near' };
  if (minutes <= 60) return { color: '#b7791f', label: 'mid' };
  return { color: '#b84a39', label: 'far' };
}
