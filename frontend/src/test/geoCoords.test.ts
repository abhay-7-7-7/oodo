import { describe, expect, it } from 'vitest';
import snapshot from '@/mocks/snapshot.json';
import { toLeafletLatLng } from '@/lib/geo';

function haversineKm(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLng = ((lng2 - lng1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

describe('GeoJSON [lng, lat] -> Leaflet [lat, lng] conversion', () => {
  it('places every seeded village and depot within 1 km of source coordinates', () => {
    expect(snapshot.villages.length).toBe(8);
    const nonDepot = snapshot.villages.filter((v) => !v.is_depot);
    expect(nonDepot.length).toBe(7);

    for (const v of snapshot.villages) {
      const geoJsonCoords: [number, number] = [v.lng, v.lat];
      const [leafletLat, leafletLng] = toLeafletLatLng(geoJsonCoords);
      const distKm = haversineKm(v.lat, v.lng, leafletLat, leafletLng);
      expect(distKm).toBeLessThan(1);
      expect(leafletLat).toBeGreaterThanOrEqual(22.4);
      expect(leafletLat).toBeLessThanOrEqual(23.1);
      expect(leafletLng).toBeGreaterThanOrEqual(75.4);
      expect(leafletLng).toBeLessThanOrEqual(76.0);
    }
  });
});
