import Big from 'big.js';

export type DecimalLike = string | number | Big | null | undefined;

const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const inrCompactFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

/** Parse any decimal-like value into a Big instance, defaulting invalid/empty input to 0. */
export function toBig(value: DecimalLike): Big {
  if (value instanceof Big) return value;
  if (value === null || value === undefined || value === '') return new Big(0);
  try {
    return new Big(String(value).trim());
  } catch {
    return new Big(0);
  }
}

export function addMoney(...values: DecimalLike[]): string {
  return values.reduce<Big>((acc, v) => acc.plus(toBig(v)), new Big(0)).toFixed(2);
}

export function subMoney(a: DecimalLike, b: DecimalLike): string {
  return toBig(a).minus(toBig(b)).toFixed(2);
}

export function mulMoney(a: DecimalLike, b: DecimalLike): string {
  return toBig(a).times(toBig(b)).toFixed(2);
}

export function divMoney(a: DecimalLike, b: DecimalLike): string {
  const divisor = toBig(b);
  if (divisor.eq(0)) return '0.00';
  return toBig(a).div(divisor).toFixed(2);
}

export function cmpMoney(a: DecimalLike, b: DecimalLike): -1 | 0 | 1 {
  return toBig(a).cmp(toBig(b)) as -1 | 0 | 1;
}

export function maxMoney(a: DecimalLike, b: DecimalLike): string {
  const ba = toBig(a);
  const bb = toBig(b);
  return (ba.gte(bb) ? ba : bb).toFixed(2);
}

export function minMoney(a: DecimalLike, b: DecimalLike): string {
  const ba = toBig(a);
  const bb = toBig(b);
  return (ba.lte(bb) ? ba : bb).toFixed(2);
}

export function isPositiveMoney(value: DecimalLike): boolean {
  return toBig(value).gt(0);
}

export function isZeroMoney(value: DecimalLike): boolean {
  return toBig(value).eq(0);
}

export function toMoneyString(value: DecimalLike): string {
  return toBig(value).toFixed(2);
}

/**
 * Format a decimal string as Indian Rupees, e.g. "123456.50" -> "₹1,23,456.50".
 * Formats integer and fractional parts directly from Big to avoid float drift.
 */
export function formatINR(value: DecimalLike, opts?: { stripZeroDecimals?: boolean }): string {
  const big = toBig(value);
  const isNeg = big.lt(0);
  const abs = big.abs();
  const [intPart = '0', decPart = '00'] = abs.toFixed(2).split('.');

  // Group digits in Indian numbering system (last 3, then pairs of 2).
  let grouped = intPart;
  if (intPart.length > 3) {
    const lastThree = intPart.slice(-3);
    const rest = intPart.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',');
    grouped = `${rest},${lastThree}`;
  }

  const sign = isNeg ? '-' : '';
  if (opts?.stripZeroDecimals && decPart === '00') {
    return `${sign}₹${grouped}`;
  }
  return `${sign}₹${grouped}.${decPart}`;
}

export function formatINRCompact(value: DecimalLike): string {
  const big = toBig(value);
  const abs = big.abs();
  const sign = big.lt(0) ? '-' : '';
  if (abs.gte(10000000)) {
    return `${sign}₹${abs.div(10000000).toFixed(2)}Cr`;
  }
  if (abs.gte(100000)) {
    return `${sign}₹${abs.div(100000).toFixed(2)}L`;
  }
  if (abs.gte(1000)) {
    return `${sign}₹${abs.div(1000).toFixed(1)}k`;
  }
  return inrCompactFormatter.format(Number(big.toFixed(0)));
}

/** Reference Intl formatter kept exported for locale checks. */
export { inrFormatter };

/** Convert bigha to acres using village-specific conversion factor (default 0.625). */
export function bighaToAcres(bigha: DecimalLike, bighaToAcreFactor: DecimalLike = '0.625'): string {
  return toBig(bigha).times(toBig(bighaToAcreFactor)).toFixed(4);
}

/** Convert acres to bigha using village-specific conversion factor (default 0.625). */
export function acresToBigha(acres: DecimalLike, bighaToAcreFactor: DecimalLike = '0.625'): string {
  const factor = toBig(bighaToAcreFactor);
  if (factor.eq(0)) return '0.0000';
  return toBig(acres).div(factor).toFixed(4);
}

/** Format area in acres: e.g. "12.5 ac" */
export function formatAcres(value: DecimalLike, decimals = 2): string {
  const big = toBig(value);
  const fixed = big.toFixed(decimals).replace(/\.?0+$/, '');
  return `${fixed === '' ? '0' : fixed} ac`;
}

/** Format duration in hours: e.g. "3.5 h" */
export function formatHours(value: DecimalLike, decimals = 2): string {
  const big = toBig(value);
  const fixed = big.toFixed(decimals).replace(/\.?0+$/, '');
  return `${fixed === '' ? '0' : fixed} h`;
}

/**
 * Preview FIFO payment allocation across invoices sorted oldest-first.
 * Pure client preview; server remains authoritative on POST /farmers/{id}/payments.
 */
export function previewFifoAllocation(
  amount: DecimalLike,
  invoices: Array<{ id: string; invoice_number: string; balance: string; issued_at: string }>,
): {
  allocations: Array<{
    invoice_id: string;
    invoice_number: string;
    applied: string;
    remaining_after: string;
    clears: boolean;
  }>;
  unallocated: string;
} {
  let remaining = toBig(amount);
  const sorted = [...invoices]
    .filter((inv) => toBig(inv.balance).gt(0))
    .sort((a, b) => new Date(a.issued_at).getTime() - new Date(b.issued_at).getTime());

  const allocations: Array<{
    invoice_id: string;
    invoice_number: string;
    applied: string;
    remaining_after: string;
    clears: boolean;
  }> = [];

  for (const inv of sorted) {
    if (remaining.lte(0)) break;
    const due = toBig(inv.balance);
    const applied = remaining.gte(due) ? due : remaining;
    const after = due.minus(applied);
    remaining = remaining.minus(applied);
    allocations.push({
      invoice_id: inv.id,
      invoice_number: inv.invoice_number,
      applied: applied.toFixed(2),
      remaining_after: after.toFixed(2),
      clears: after.eq(0),
    });
  }

  return {
    allocations,
    unallocated: remaining.gt(0) ? remaining.toFixed(2) : '0.00',
  };
}
