import { describe, expect, it } from 'vitest';
import {
  OPEN_METEO_ATTRIBUTION,
  binarySearchCrossingIndex,
  computeGaugePercent,
  dataSourceBadgeMeta,
  formatPoolBottleneckSentence,
  renormalizeDailyProfile,
} from '@/lib/agripulse';

describe('AgriPulse pure client helpers', () => {
  it('computes clamped gauge percentage safely', () => {
    expect(computeGaugePercent(0, 100)).toBe(0);
    expect(computeGaugePercent(45.5, 100)).toBe(45.5);
    expect(computeGaugePercent(145, 100)).toBe(100);
    expect(computeGaugePercent(50, 0)).toBe(50);
    expect(computeGaugePercent(50, -10)).toBe(0);
  });

  it('finds first crossing index by binary search', () => {
    expect(binarySearchCrossingIndex([], 100)).toBeNull();
    expect(binarySearchCrossingIndex([10, 35, 80, 99.9], 100)).toBeNull();
    expect(binarySearchCrossingIndex([105, 120, 130], 100)).toBe(0);
    expect(binarySearchCrossingIndex([10, 42, 88, 102, 140], 100)).toBe(3);
    expect(binarySearchCrossingIndex([10, 42, 88, 99, 100], 100)).toBe(4);
  });

  it('renormalizes 5-day profile weights to sum to 1.0 while holding fixed index', () => {
    const res1 = renormalizeDailyProfile([0.5, 0.3, 0.2, 0.12, 0.08], 0);
    expect(res1[0]).toBeCloseTo(0.5, 2);
    expect(res1.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 3);

    const res2 = renormalizeDailyProfile([0, 0, 0, 0, 0]);
    expect(res2.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 3);
  });

  it('returns honest data-source metadata & attribution', () => {
    const sim = dataSourceBadgeMeta('simulated');
    expect(sim.label).toBe('SIMULATED');
    expect(sim.isSimulated).toBe(true);
    expect(sim.attribution).toBeNull();

    const man = dataSourceBadgeMeta('manual');
    expect(man.label).toBe('MANUAL');
    expect(man.isSimulated).toBe(false);

    const om = dataSourceBadgeMeta('open_meteo');
    expect(om.label).toBe('OPEN-METEO');
    expect(om.attribution).toBe(OPEN_METEO_ATTRIBUTION);

    const oma = dataSourceBadgeMeta('open_meteo_archive');
    expect(oma.label).toBe('OPEN-METEO ARCHIVE');
    expect(oma.attribution).toBe(OPEN_METEO_ATTRIBUTION);
  });

  it('formats plain-English pool bottleneck sentence', () => {
    const msg = formatPoolBottleneckSentence('Seed Drill', 'operators', {
      tractors: 8,
      seed_drill: 5,
      operators: 4,
    });
    expect(msg).toContain('operators limit Seed Drill capacity');
    expect(msg).toContain('4 operators');
  });
});
