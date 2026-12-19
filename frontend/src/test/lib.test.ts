import { describe, expect, it } from 'vitest';
import {
  acresToBigha,
  addMoney,
  bighaToAcres,
  formatAcres,
  formatHours,
  formatINR,
  mulMoney,
  previewFifoAllocation,
  subMoney,
} from '@/lib/money';
import { haversineKm, interpolateLineString, toGeoJsonPosition, toLeafletLatLng } from '@/lib/geo';
import { parseApiError } from '@/lib/api/errors';

describe('money helpers (big.js)', () => {
  it('avoids floating-point drift on decimal strings', () => {
    expect(addMoney('0.10', '0.20')).toBe('0.30');
    expect(subMoney('1000.00', '333.33')).toBe('666.67');
    expect(mulMoney('1250.50', '2.5')).toBe('3126.25');
  });

  it('formats Indian Rupee grouping properly', () => {
    expect(formatINR('123456.50')).toBe('₹1,23,456.50');
    expect(formatINR('1000.00', { stripZeroDecimals: true })).toBe('₹1,000');
    expect(formatINR('-500.25')).toBe('-₹500.25');
  });

  it('converts bigha and acres accurately', () => {
    expect(bighaToAcres('4', '0.6250')).toBe('2.5000');
    expect(acresToBigha('2.5', '0.6250')).toBe('4.0000');
    expect(formatAcres('12.50')).toBe('12.5 ac');
    expect(formatHours('3.50')).toBe('3.5 h');
  });

  it('computes FIFO invoice allocation oldest-first', () => {
    const result = previewFifoAllocation('2500.00', [
      { id: '2', invoice_number: 'DH-2', balance: '2000.00', issued_at: '2026-12-10T00:00:00Z' },
      { id: '1', invoice_number: 'DH-1', balance: '1500.00', issued_at: '2026-12-01T00:00:00Z' },
    ]);
    expect(result.allocations).toHaveLength(2);
    expect(result.allocations[0]?.invoice_number).toBe('DH-1');
    expect(result.allocations[0]?.clears).toBe(true);
    expect(result.allocations[1]?.invoice_number).toBe('DH-2');
    expect(result.allocations[1]?.applied).toBe('1000.00');
    expect(result.allocations[1]?.remaining_after).toBe('1000.00');
    expect(result.unallocated).toBe('0.00');
  });
});

describe('geo helpers', () => {
  it('converts GeoJSON [lng, lat] to Leaflet [lat, lng] and back', () => {
    const geoJson: [number, number] = [75.8292, 22.9776];
    const leaflet = toLeafletLatLng(geoJson);
    expect(leaflet).toEqual([22.9776, 75.8292]);
    expect(toGeoJsonPosition(leaflet)).toEqual(geoJson);
  });

  it('computes haversine distance and line interpolation', () => {
    const dist = haversineKm([22.9776, 75.8292], [22.8511, 75.5453]);
    expect(dist).toBeGreaterThan(25);
    expect(dist).toBeLessThan(40);

    const mid = interpolateLineString(
      [
        [75.0, 22.0],
        [76.0, 23.0],
      ],
      0.5,
    );
    expect(mid[0]).toBeCloseTo(22.5, 1);
    expect(mid[1]).toBeCloseTo(75.5, 1);
  });
});

describe('API error mapper', () => {
  it('maps TRAVEL_INFEASIBLE envelope with typed details', () => {
    const err = parseApiError(409, {
      error: {
        code: 'TRAVEL_INFEASIBLE',
        message: 'Needs 35 min travel, only 15 min available',
        details: {
          needed_minutes: 35,
          available_minutes: 15,
          earliest_feasible_start: '2026-12-22T05:05:00Z',
          alternatives: [
            { kind: 'later_time', start: '2026-12-22T05:05:00Z', end: '2026-12-22T06:05:00Z' },
          ],
        },
      },
    });
    expect(err.status).toBe(409);
    expect(err.isTravelInfeasible()).toBe(true);
    expect(err.getTravelDetails()?.needed_minutes).toBe(35);
    expect(err.getTravelDetails()?.alternatives).toHaveLength(1);
  });

  it('maps FastAPI detail fallback on 422', () => {
    const err = parseApiError(422, { detail: [{ msg: 'Field required' }] });
    expect(err.code).toBe('VALIDATION_ERROR');
    expect(err.message).toBe('Field required');
  });
});
