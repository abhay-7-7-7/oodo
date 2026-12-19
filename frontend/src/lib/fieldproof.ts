import Big from 'big.js';

export const GENESIS_HASH = '0'.repeat(64);
export const ACRE_M2 = 4046.8564224;
const EARTH_RADIUS_M = 6371000;

export interface LatLngPoint {
  lat: number;
  lng: number;
}

export interface GpsReading extends LatLngPoint {
  accuracy_m?: number | null;
  captured_at?: string | null;
}

export interface EvidenceFlag {
  code: string;
  severity: 'info' | 'warn' | 'critical';
  message: string;
  message_hi?: string;
  details?: Record<string, unknown>;
}

// ---------------------------------------------------------------------------
// Synchronous SHA-256 (FIPS 180-4) so hash-chaining & Merkle work everywhere
// (browser crypto.subtle, jsdom, non-HTTPS, and MSW service worker).
// ---------------------------------------------------------------------------
const K256 = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

const H256_INIT = new Uint32Array([
  0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
  0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
]);

function rotr(x: number, n: number): number {
  return (x >>> n) | (x << (32 - n));
}

export function sha256Sync(input: Uint8Array | string): string {
  const bytes = typeof input === 'string' ? new TextEncoder().encode(input) : input;
  const bitLenHi = Math.floor((bytes.length * 8) / 0x100000000);
  const bitLenLo = (bytes.length * 8) >>> 0;
  const paddedLen = Math.ceil((bytes.length + 9) / 64) * 64;
  const buf = new Uint8Array(paddedLen);
  buf.set(bytes);
  buf[bytes.length] = 0x80;
  const view = new DataView(buf.buffer);
  view.setUint32(paddedLen - 8, bitLenHi, false);
  view.setUint32(paddedLen - 4, bitLenLo, false);

  const H = new Uint32Array(H256_INIT);
  const w = new Uint32Array(64);

  for (let offset = 0; offset < paddedLen; offset += 64) {
    for (let i = 0; i < 16; i++) {
      w[i] = view.getUint32(offset + i * 4, false);
    }
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15]!, 7) ^ rotr(w[i - 15]!, 18) ^ (w[i - 15]! >>> 3);
      const s1 = rotr(w[i - 2]!, 17) ^ rotr(w[i - 2]!, 19) ^ (w[i - 2]! >>> 10);
      w[i] = (w[i - 16]! + s0 + w[i - 7]! + s1) >>> 0;
    }

    let [a, b, c, d, e, f, g, h] = [H[0]!, H[1]!, H[2]!, H[3]!, H[4]!, H[5]!, H[6]!, H[7]!];
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const temp1 = (h + S1 + ch + K256[i]! + w[i]!) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (S0 + maj) >>> 0;

      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }
    H[0] = (H[0]! + a) >>> 0;
    H[1] = (H[1]! + b) >>> 0;
    H[2] = (H[2]! + c) >>> 0;
    H[3] = (H[3]! + d) >>> 0;
    H[4] = (H[4]! + e) >>> 0;
    H[5] = (H[5]! + f) >>> 0;
    H[6] = (H[6]! + g) >>> 0;
    H[7] = (H[7]! + h) >>> 0;
  }

  return Array.from(H)
    .map((n) => n.toString(16).padStart(8, '0'))
    .join('');
}

export async function sha256Hex(input: Uint8Array | ArrayBuffer | string): Promise<string> {
  const bytes =
    typeof input === 'string'
      ? new TextEncoder().encode(input)
      : input instanceof Uint8Array
        ? input
        : new Uint8Array(input);
  if (typeof globalThis.crypto !== 'undefined' && globalThis.crypto.subtle) {
    try {
      const digest = await globalThis.crypto.subtle.digest('SHA-256', bytes as BufferSource);
      return Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, '0'))
        .join('');
    } catch {
      return sha256Sync(bytes);
    }
  }
  return sha256Sync(bytes);
}

export function shortHash(hash: string | null | undefined, head = 4, tail = 4): string {
  if (!hash) return '—';
  if (hash.length <= head + tail + 2) return hash;
  return `${hash.slice(0, head)}..${hash.slice(-tail)}`;
}

// ---------------------------------------------------------------------------
// Canonical JSON & Hash Chain (matches backend app/algorithms/hashchain.py)
// ---------------------------------------------------------------------------
function normalizeJson(val: unknown): unknown {
  if (val === null || val === undefined || typeof val === 'boolean' || typeof val === 'number' || typeof val === 'string') {
    return val ?? null;
  }
  if (Array.isArray(val)) {
    return val.map(normalizeJson);
  }
  if (typeof val === 'object') {
    const rec = val as Record<string, unknown>;
    const out: Record<string, unknown> = {};
    for (const k of Object.keys(rec).sort()) {
      out[k] = normalizeJson(rec[k]);
    }
    return out;
  }
  return String(val);
}

export function canonicalJson(obj: unknown): string {
  return JSON.stringify(normalizeJson(obj));
}

export function chainHashSync(prevHash: string, payload: unknown): string {
  return sha256Sync(prevHash + canonicalJson(payload));
}

export function verifyChainSync(
  entries: ReadonlyArray<{ prev_hash: string; hash: string; payload: unknown }>,
): { valid: boolean; firstBrokenIndex: number | null } {
  let expectedPrev = GENESIS_HASH;
  for (let i = 0; i < entries.length; i++) {
    const e = entries[i]!;
    if (e.prev_hash !== expectedPrev) return { valid: false, firstBrokenIndex: i };
    if (chainHashSync(e.prev_hash, e.payload) !== e.hash) return { valid: false, firstBrokenIndex: i };
    expectedPrev = e.hash;
  }
  return { valid: true, firstBrokenIndex: null };
}

// ---------------------------------------------------------------------------
// Merkle Proof Verifier (matches backend app/algorithms/merkle.py)
// ---------------------------------------------------------------------------
function concatWithPrefix(prefixByte: number, a: string, b?: string): Uint8Array {
  const enc = new TextEncoder();
  const aBytes = enc.encode(a);
  const bBytes = b !== undefined ? enc.encode(b) : new Uint8Array(0);
  const out = new Uint8Array(1 + aBytes.length + bBytes.length);
  out[0] = prefixByte;
  out.set(aBytes, 1);
  out.set(bBytes, 1 + aBytes.length);
  return out;
}

export function buildMerkleTreeSync(leaves: ReadonlyArray<string>): {
  root: string;
  proof: (index: number) => Array<[string, 'left' | 'right']>;
} {
  if (leaves.length === 0) {
    return { root: GENESIS_HASH, proof: () => [] };
  }
  const levels: string[][] = [leaves.map((lf) => sha256Sync(concatWithPrefix(0x00, lf)))];
  let cur = levels[0]!;
  while (cur.length > 1) {
    const padded = [...cur];
    if (padded.length % 2 === 1) padded.push(padded[padded.length - 1]!);
    const next: string[] = [];
    for (let i = 0; i < padded.length; i += 2) {
      next.push(sha256Sync(concatWithPrefix(0x01, padded[i]!, padded[i + 1]!)));
    }
    levels.push(next);
    cur = next;
  }
  return {
    root: cur[0]!,
    proof: (index: number) => {
      const steps: Array<[string, 'left' | 'right']> = [];
      let idx = index;
      for (let lvl = 0; lvl < levels.length - 1; lvl++) {
        const row = [...levels[lvl]!];
        if (row.length % 2 === 1) row.push(row[row.length - 1]!);
        if (idx % 2 === 0) {
          steps.push([row[idx + 1]!, 'right']);
        } else {
          steps.push([row[idx - 1]!, 'left']);
        }
        idx = Math.floor(idx / 2);
      }
      return steps;
    },
  };
}

export function verifyMerkleProofSync(
  leaf: string,
  proof: ReadonlyArray<[string, string]>,
  root: string,
): boolean {
  let acc = sha256Sync(concatWithPrefix(0x00, leaf));
  for (const [siblingHash, side] of proof) {
    if (side === 'right') {
      acc = sha256Sync(concatWithPrefix(0x01, acc, siblingHash));
    } else if (side === 'left') {
      acc = sha256Sync(concatWithPrefix(0x01, siblingHash, acc));
    } else {
      return false;
    }
  }
  return acc === root;
}

// ---------------------------------------------------------------------------
// Polygon Projection, Shoelace Area & Self-Intersection (mirrors backend)
// ---------------------------------------------------------------------------
export function projectToLocalXY(points: ReadonlyArray<LatLngPoint>): Array<[number, number]> {
  if (points.length === 0) return [];
  const meanLat = points.reduce((s, p) => s + p.lat, 0) / points.length;
  const meanLng = points.reduce((s, p) => s + p.lng, 0) / points.length;
  const cosLat = Math.cos((meanLat * Math.PI) / 180);
  return points.map((p) => {
    const x = EARTH_RADIUS_M * (((p.lng - meanLng) * Math.PI) / 180) * cosLat;
    const y = EARTH_RADIUS_M * (((p.lat - meanLat) * Math.PI) / 180);
    return [x, y];
  });
}

export function shoelaceAreaM2(xy: ReadonlyArray<[number, number]>): number {
  if (xy.length < 3) return 0;
  let total = 0;
  for (let i = 0; i < xy.length; i++) {
    const [x1, y1] = xy[i]!;
    const [x2, y2] = xy[(i + 1) % xy.length]!;
    total += x1 * y2 - x2 * y1;
  }
  return Math.abs(total) * 0.5;
}

function orient(a: [number, number], b: [number, number], c: [number, number]): number {
  return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}

function onSegment(a: [number, number], b: [number, number], p: [number, number]): boolean {
  const eps = 1e-9;
  return (
    Math.min(a[0], b[0]) - eps <= p[0] &&
    p[0] <= Math.max(a[0], b[0]) + eps &&
    Math.min(a[1], b[1]) - eps <= p[1] &&
    p[1] <= Math.max(a[1], b[1]) + eps
  );
}

function segmentsIntersect(
  a1: [number, number],
  a2: [number, number],
  b1: [number, number],
  b2: [number, number],
): boolean {
  const o1 = orient(a1, a2, b1);
  const o2 = orient(a1, a2, b2);
  const o3 = orient(b1, b2, a1);
  const o4 = orient(b1, b2, a2);
  const eps = 1e-9;
  if (((o1 > eps && o2 < -eps) || (o1 < -eps && o2 > eps)) && ((o3 > eps && o4 < -eps) || (o3 < -eps && o4 > eps))) {
    return true;
  }
  if (Math.abs(o1) <= eps && onSegment(a1, a2, b1)) return true;
  if (Math.abs(o2) <= eps && onSegment(a1, a2, b2)) return true;
  if (Math.abs(o3) <= eps && onSegment(b1, b2, a1)) return true;
  if (Math.abs(o4) <= eps && onSegment(b1, b2, a2)) return true;
  return false;
}

export function isSimplePolygon(xy: ReadonlyArray<[number, number]>): boolean {
  const n = xy.length;
  if (n < 3 || n > 300) return false;
  for (let i = 0; i < n; i++) {
    const a1 = xy[i]!;
    const a2 = xy[(i + 1) % n]!;
    if (Math.hypot(a2[0] - a1[0], a2[1] - a1[1]) <= 1e-6) return false;
    for (let j = i + 1; j < n; j++) {
      if (j === (i + 1) % n || i === (j + 1) % n) continue;
      if (segmentsIntersect(a1, a2, xy[j]!, xy[(j + 1) % n]!)) return false;
    }
  }
  return true;
}

export function computePolygonAreaAcres(
  points: ReadonlyArray<LatLngPoint>,
): { valid: true; acres: number } | { valid: false; error: string } {
  if (points.length < 4) {
    return { valid: false, error: 'At least 4 boundary points are required' };
  }
  const first = points[0]!;
  const last = points[points.length - 1]!;
  const ring =
    first.lat === last.lat && first.lng === last.lng ? points.slice(0, -1) : [...points];
  if (ring.length < 3) {
    return { valid: false, error: 'Polygon must have at least 3 distinct points' };
  }
  const xy = projectToLocalXY(ring);
  if (!isSimplePolygon(xy)) {
    return { valid: false, error: 'Boundary cannot cross itself (self-intersection detected)' };
  }
  const m2 = shoelaceAreaM2(xy);
  if (m2 <= 0) {
    return { valid: false, error: 'Polygon area must be greater than zero' };
  }
  return { valid: true, acres: Number((m2 / ACRE_M2).toFixed(4)) };
}

// ---------------------------------------------------------------------------
// GPS, Image Resize, Money Preview & Flag Formatting
// ---------------------------------------------------------------------------
export function gpsAccuracyTier(accuracyM: number | null | undefined): 'good' | 'ok' | 'poor' {
  if (accuracyM === null || accuracyM === undefined) return 'poor';
  if (accuracyM < 20) return 'good';
  if (accuracyM < 50) return 'ok';
  return 'poor';
}

export function formatFlagMessage(flag: EvidenceFlag, lang: string): string {
  if (lang.startsWith('hi') && flag.message_hi) return flag.message_hi;
  return flag.message;
}

export function computeIndicativeBill(params: {
  billingBasis: 'hour' | 'acre' | 'day' | string;
  startMeter: string | number;
  endMeter: string | number;
  areaAcres: string | number;
  rate: string | number;
  unbillableDowntimeHours?: string | number;
}): { qty: string; unit: string; total: string; formula: string } {
  const rate = new Big(params.rate || 0);
  if (params.billingBasis === 'hour') {
    const rawH = new Big(params.endMeter || 0).minus(new Big(params.startMeter || 0));
    const dt = new Big(params.unbillableDowntimeHours || 0);
    const net = rawH.minus(dt);
    const qty = (net.lt(0) ? new Big(0) : net).round(2, Big.roundHalfUp);
    const total = qty.times(rate).round(2, Big.roundHalfUp);
    return {
      qty: qty.toFixed(2),
      unit: 'h',
      total: total.toFixed(2),
      formula: `${qty.toFixed(2)} h × ₹${rate.toFixed(2)}`,
    };
  }
  if (params.billingBasis === 'acre') {
    const qty = new Big(params.areaAcres || 0).round(2, Big.roundHalfUp);
    const total = qty.times(rate).round(2, Big.roundHalfUp);
    return {
      qty: qty.toFixed(2),
      unit: 'ac',
      total: total.toFixed(2),
      formula: `${qty.toFixed(2)} ac × ₹${rate.toFixed(2)}`,
    };
  }
  const total = rate.round(2, Big.roundHalfUp);
  return {
    qty: '1.00',
    unit: 'day',
    total: total.toFixed(2),
    formula: `1.00 day × ₹${rate.toFixed(2)}`,
  };
}

export async function resizeImageFile(
  file: File,
  maxDim = 1600,
  quality = 0.8,
): Promise<{ blob: Blob; sha256: string; previewUrl: string }> {
  let outBlob: Blob = file;
  if (typeof document !== 'undefined' && file.type.startsWith('image/')) {
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      const img = await new Promise<HTMLImageElement>((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = reject;
        el.src = dataUrl;
      });
      const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1));
      const w = Math.max(1, Math.round(img.width * scale));
      const h = Math.max(1, Math.round(img.height * scale));
      const canvas = document.createElement('canvas');
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.drawImage(img, 0, 0, w, h);
        const compressed = await new Promise<Blob | null>((res) =>
          canvas.toBlob((b) => res(b), 'image/jpeg', quality),
        );
        if (compressed && compressed.size > 0) {
          outBlob = compressed;
        }
      }
    } catch {
      outBlob = file;
    }
  }
  const buf = await outBlob.arrayBuffer();
  const sha256 = await sha256Hex(buf);
  const previewUrl =
    typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function'
      ? URL.createObjectURL(outBlob)
      : '';
  return { blob: outBlob, sha256, previewUrl };
}
