/** Pure AgriPulse client helpers (no DOM/React/Leaflet imports so unit tests stay isolated). */

export type AgriPulseDataSource = 'simulated' | 'manual' | 'open_meteo' | 'open_meteo_archive' | string;
export type RainStatus = 'dry' | 'building' | 'warning' | 'crossed' | string;

export const OPEN_METEO_ATTRIBUTION = 'Weather data by Open-Meteo.com (CC BY 4.0)';

export function computeGaugePercent(cumulativeMm: number | string, thresholdMm: number | string | null | undefined): number {
  const cum = Math.max(0, Number(cumulativeMm) || 0);
  const thresh = Number(thresholdMm) || 100;
  if (thresh <= 0) return 0;
  return Math.min(100, Math.round((cum / thresh) * 1000) / 10);
}

/** Binary search on monotonically non-decreasing cumulative rainfall series. Complexity: O(log n). */
export function binarySearchCrossingIndex(cumulativeSeries: number[], threshold: number): number | null {
  if (cumulativeSeries.length === 0) return null;
  if (cumulativeSeries[cumulativeSeries.length - 1]! < threshold) return null;
  let lo = 0;
  let hi = cumulativeSeries.length - 1;
  let ans: number | null = null;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (cumulativeSeries[mid]! >= threshold) {
      ans = mid;
      hi = mid - 1;
    } else {
      lo = mid + 1;
    }
  }
  return ans;
}

/** Renormalize daily profile weights so they stay >= 0 and sum to 1.0000 cleanly. */
export function renormalizeDailyProfile(values: number[], fixedIndex?: number): number[] {
  if (values.length === 0) return [];
  const clamped = values.map((v) => Math.max(0, Math.min(1, Number.isFinite(v) ? v : 0)));
  if (clamped.length === 1) return [1.0];

  if (fixedIndex != null && fixedIndex >= 0 && fixedIndex < clamped.length) {
    const fixedVal = clamped[fixedIndex]!;
    const remainingTarget = Math.max(0, 1 - fixedVal);
    const othersSum = clamped.reduce((acc, v, i) => (i === fixedIndex ? acc : acc + v), 0);
    const next = clamped.map((v, i) => {
      if (i === fixedIndex) return fixedVal;
      if (othersSum <= 0) return remainingTarget / (clamped.length - 1);
      return (v / othersSum) * remainingTarget;
    });
    const rounded = next.map((v) => Math.round(v * 1000) / 1000);
    const drift = Math.round((1 - rounded.reduce((a, b) => a + b, 0)) * 1000) / 1000;
    const adjustIdx = fixedIndex === 0 ? 1 : 0;
    rounded[adjustIdx] = Math.max(0, Math.round((rounded[adjustIdx]! + drift) * 1000) / 1000);
    return rounded;
  }

  const total = clamped.reduce((a, b) => a + b, 0);
  if (total <= 0) {
    const eq = Math.round((1 / clamped.length) * 1000) / 1000;
    const arr = clamped.map(() => eq);
    arr[0] = Math.round((1 - eq * (clamped.length - 1)) * 1000) / 1000;
    return arr;
  }
  const scaled = clamped.map((v) => Math.round((v / total) * 1000) / 1000);
  const drift = Math.round((1 - scaled.reduce((a, b) => a + b, 0)) * 1000) / 1000;
  scaled[0] = Math.max(0, Math.round((scaled[0]! + drift) * 1000) / 1000);
  return scaled;
}

export function dataSourceBadgeMeta(source: AgriPulseDataSource): {
  label: string;
  variant: 'warning' | 'secondary' | 'primary';
  isSimulated: boolean;
  attribution: string | null;
} {
  const norm = String(source || 'simulated').toLowerCase();
  if (norm === 'simulated') {
    return { label: 'SIMULATED', variant: 'warning', isSimulated: true, attribution: null };
  }
  if (norm === 'manual') {
    return { label: 'MANUAL', variant: 'secondary', isSimulated: false, attribution: null };
  }
  if (norm === 'open_meteo_archive') {
    return {
      label: 'OPEN-METEO ARCHIVE',
      variant: 'primary',
      isSimulated: false,
      attribution: OPEN_METEO_ATTRIBUTION,
    };
  }
  return {
    label: 'OPEN-METEO',
    variant: 'primary',
    isSimulated: false,
    attribution: OPEN_METEO_ATTRIBUTION,
  };
}

export function formatPoolBottleneckSentence(
  serviceName: string,
  bottleneck: string | null | undefined,
  pools: Record<string, number>,
): string {
  const entries = Object.entries(pools);
  if (entries.length === 0) return `No capacity pool data for ${serviceName}.`;
  const parts = entries.map(([k, v]) => `${v} ${k}`);
  const limitLabel = bottleneck ? `${bottleneck} limit ${serviceName} capacity` : `${serviceName} capacity`;
  return `${limitLabel}: ${parts.join(' vs ')}.`;
}
