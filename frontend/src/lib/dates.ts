import { formatInTimeZone, fromZonedTime } from 'date-fns-tz';
import { addDays, differenceInCalendarDays, differenceInMinutes, isValid, parseISO } from 'date-fns';

export const BUSINESS_TZ = 'Asia/Kolkata';

function toDate(value: string | Date | number | null | undefined): Date | null {
  if (value === null || value === undefined || value === '') return null;
  if (value instanceof Date) return isValid(value) ? value : null;
  if (typeof value === 'number') {
    const d = new Date(value);
    return isValid(d) ? d : null;
  }
  const parsed = parseISO(value);
  return isValid(parsed) ? parsed : null;
}

/** Format date as "19 Dec 2026" in IST. */
export function formatDateIST(value: string | Date | null | undefined): string {
  const d = toDate(value);
  if (!d) return '—';
  return formatInTimeZone(d, BUSINESS_TZ, 'dd MMM yyyy');
}

/** Format time as 12h IST, e.g. "02:30 PM". */
export function formatTimeIST(value: string | Date | null | undefined): string {
  const d = toDate(value);
  if (!d) return '—';
  return formatInTimeZone(d, BUSINESS_TZ, 'hh:mm a');
}

/** Format time as 24h IST, e.g. "14:30". */
export function formatTime24IST(value: string | Date | null | undefined): string {
  const d = toDate(value);
  if (!d) return '—';
  return formatInTimeZone(d, BUSINESS_TZ, 'HH:mm');
}

/** Format date + time in IST, e.g. "19 Dec 2026, 02:30 PM". */
export function formatDateTimeIST(value: string | Date | null | undefined): string {
  const d = toDate(value);
  if (!d) return '—';
  return formatInTimeZone(d, BUSINESS_TZ, 'dd MMM yyyy, hh:mm a');
}

/** Current YYYY-MM-DD in Asia/Kolkata. */
export function todayIST(now: Date = new Date()): string {
  return formatInTimeZone(now, BUSINESS_TZ, 'yyyy-MM-dd');
}

/** Shift a YYYY-MM-DD string by delta days. */
export function shiftDateString(dateStr: string, deltaDays: number): string {
  const d = parseISO(`${dateStr}T12:00:00Z`);
  return formatInTimeZone(addDays(d, deltaDays), 'UTC', 'yyyy-MM-dd');
}

/** Convert an IST date (YYYY-MM-DD) and HH:mm time into an ISO-8601 UTC string. */
export function istLocalToIsoUTC(dateStr: string, timeHHMM: string): string {
  const utcDate = fromZonedTime(`${dateStr}T${timeHHMM}:00`, BUSINESS_TZ);
  return utcDate.toISOString();
}

/** Convert an IST date (YYYY-MM-DD) and HH:mm time into an ISO-8601 string with +05:30 offset. */
export function istLocalToIsoWithOffset(dateStr: string, timeHHMM: string): string {
  return `${dateStr}T${timeHHMM}:00+05:30`;
}

/** Return minutes elapsed since midnight IST for a given ISO timestamp (0..1440). */
export function minutesSinceMidnightIST(value: string | Date): number {
  const d = toDate(value);
  if (!d) return 0;
  const hh = Number(formatInTimeZone(d, BUSINESS_TZ, 'HH'));
  const mm = Number(formatInTimeZone(d, BUSINESS_TZ, 'mm'));
  return hh * 60 + mm;
}

/** Convert minutes since midnight (e.g. 635) to 12h string ("10:35 AM"). */
export function minutesToTimeLabel(totalMinutes: number): string {
  const clamped = Math.max(0, Math.min(1439, Math.round(totalMinutes)));
  const hh = Math.floor(clamped / 60);
  const mm = clamped % 60;
  const suffix = hh >= 12 ? 'PM' : 'AM';
  const h12 = hh % 12 === 0 ? 12 : hh % 12;
  return `${h12}:${String(mm).padStart(2, '0')} ${suffix}`;
}

export function minutesToHHMM(totalMinutes: number): string {
  const clamped = Math.max(0, Math.min(1439, Math.round(totalMinutes)));
  const hh = Math.floor(clamped / 60);
  const mm = clamped % 60;
  return `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
}

export function minutesBetween(start: string | Date, end: string | Date): number {
  const s = toDate(start);
  const e = toDate(end);
  if (!s || !e) return 0;
  return differenceInMinutes(e, s);
}

/** Full 24h late days past due_at (matches backend tool rental late-fee rule). */
export function calculateLateDays(dueAt: string | Date, returnedAt: Date = new Date()): number {
  const due = toDate(dueAt);
  if (!due) return 0;
  const diffMs = returnedAt.getTime() - due.getTime();
  if (diffMs <= 0) return 0;
  return Math.floor(diffMs / (1000 * 60 * 60 * 24));
}

export function ageingDays(issuedAt: string | Date, now: Date = new Date()): number {
  const issued = toDate(issuedAt);
  if (!issued) return 0;
  return Math.max(0, differenceInCalendarDays(now, issued));
}

export function formatMinutes(minutes: number): string {
  const rounded = Math.round(minutes);
  if (rounded < 60) return `${rounded} min`;
  const h = Math.floor(rounded / 60);
  const m = rounded % 60;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}

/** Human-friendly relative timestamp in EN or HI using Latin digits only. */
export function formatRelativeTime(value: string | Date | null | undefined, lang: string = 'en', now: Date = new Date()): string {
  const d = toDate(value);
  if (!d) return '—';
  const diffSec = Math.max(0, Math.floor((now.getTime() - d.getTime()) / 1000));
  if (diffSec < 45) return lang === 'hi' ? 'अभी-अभी' : 'Just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return lang === 'hi' ? `${diffMin} मिनट पहले` : `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return lang === 'hi' ? `${diffHr} घंटे पहले` : `${diffHr}h ago`;
  const diffDays = Math.floor(diffHr / 24);
  if (diffDays < 7) return lang === 'hi' ? `${diffDays} दिन पहले` : `${diffDays}d ago`;
  return formatDateIST(d);
}
