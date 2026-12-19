import { describe, expect, it } from 'vitest';
import {
  GENESIS_HASH,
  buildMerkleTreeSync,
  chainHashSync,
  computeIndicativeBill,
  computePolygonAreaAcres,
  formatFlagMessage,
  gpsAccuracyTier,
  isSimplePolygon,
  projectToLocalXY,
  sha256Hex,
  sha256Sync,
  shoelaceAreaM2,
  verifyChainSync,
  verifyMerkleProofSync,
} from '@/lib/fieldproof';

describe('FieldProof pure helpers', () => {
  it('computes SHA-256 and detects chain tampering', async () => {
    const h1 = sha256Sync('hello-dharti');
    const h2 = await sha256Hex('hello-dharti');
    expect(h1).toHaveLength(64);
    expect(h1).toBe(h2);

    const p1 = { seq: 1, meter: '1250.00' };
    const e1Hash = chainHashSync(GENESIS_HASH, p1);
    const p2 = { seq: 2, meter: '1254.40' };
    const e2Hash = chainHashSync(e1Hash, p2);

    expect(
      verifyChainSync([
        { prev_hash: GENESIS_HASH, hash: e1Hash, payload: p1 },
        { prev_hash: e1Hash, hash: e2Hash, payload: p2 },
      ]),
    ).toEqual({ valid: true, firstBrokenIndex: null });

    expect(
      verifyChainSync([
        { prev_hash: GENESIS_HASH, hash: e1Hash, payload: p1 },
        { prev_hash: e1Hash, hash: e2Hash, payload: { seq: 2, meter: '1299.00' } },
      ]),
    ).toEqual({ valid: false, firstBrokenIndex: 1 });
  });

  it('verifies Merkle proofs and rejects tampered leaves/roots', () => {
    const leaves = ['a', 'b', 'c', 'd', 'e'];
    const tree = buildMerkleTreeSync(leaves);
    const proof = tree.proof(2);
    expect(verifyMerkleProofSync('c', proof, tree.root)).toBe(true);
    expect(verifyMerkleProofSync('tampered', proof, tree.root)).toBe(false);
    expect(verifyMerkleProofSync('c', proof, '0'.repeat(64))).toBe(false);
  });

  it('computes Shoelace polygon area and rejects self-intersections', () => {
    const square = [
      { lat: 22.85, lng: 75.55 },
      { lat: 22.85, lng: 75.551 },
      { lat: 22.851, lng: 75.551 },
      { lat: 22.851, lng: 75.55 },
    ];
    const xy = projectToLocalXY(square);
    expect(isSimplePolygon(xy)).toBe(true);
    expect(shoelaceAreaM2(xy)).toBeGreaterThan(10000);
    const res = computePolygonAreaAcres(square);
    expect(res.valid).toBe(true);
    if (res.valid) expect(res.acres).toBeGreaterThan(2.5);

    const bowtie = [
      { lat: 22.85, lng: 75.55 },
      { lat: 22.851, lng: 75.551 },
      { lat: 22.851, lng: 75.55 },
      { lat: 22.85, lng: 75.551 },
    ];
    const bad = computePolygonAreaAcres(bowtie);
    expect(bad.valid).toBe(false);
  });

  it('calculates indicative bill via big.js and formats flags/GPS tiers', () => {
    const bill = computeIndicativeBill({
      billingBasis: 'hour',
      startMeter: '1250.00',
      endMeter: '1254.40',
      areaAcres: '4.00',
      rate: '1000.00',
      unbillableDowntimeHours: '0.50',
    });
    expect(bill.qty).toBe('3.90');
    expect(bill.total).toBe('3900.00');

    expect(gpsAccuracyTier(12)).toBe('good');
    expect(gpsAccuracyTier(35)).toBe('ok');
    expect(gpsAccuracyTier(75)).toBe('poor');

    const msgHi = formatFlagMessage(
      { code: 'METER_GAP', severity: 'warn', message: 'English', message_hi: 'हिन्दी' },
      'hi',
    );
    expect(msgHi).toBe('हिन्दी');
  });
});
