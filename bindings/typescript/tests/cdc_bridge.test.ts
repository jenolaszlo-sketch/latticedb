/**
 * The versioned CDC bridge: probing it, its result-code domain, and one
 * complete committed transaction read after a verified boundary.
 *
 * The bridge's eight calls live in src/ffi/bindings.ts and pass the C ABI
 * through unchanged, so the guarded tests below call those declarations
 * directly: the high-level Database has no bridge API yet.
 */

import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import { Database } from '../src/database';
import { getBindings } from '../src/ffi/bindings';
import type { LatticeBindings } from '../src/ffi/bindings';
import { getLibraryPath, isLibraryAvailable } from '../src/ffi/library';
import {
  CDC_ANCHOR_SIZE,
  CDC_BUILD_ID_SIZE,
  CDC_HISTORY_SIZE,
  CDC_STATUS_SIZE,
  CDC_TOKEN_SIZE,
  CdcCapability,
  CdcResultCode,
  CdcTokenKind,
} from '../src/ffi/types';

const describeIfNative = isLibraryAvailable() ? describe : describe.skip;

/** The 106-byte token fields, at the offsets the C ABI fixes. */
const CDC_TOKEN_KIND_OFFSET = 16;
const CDC_TOKEN_ANCHOR_OFFSET = 17;

/** A 16-byte history identity. All zeros is not one: enroll refuses it. */
const IDENTITY = Uint8Array.from({ length: CDC_HISTORY_SIZE }, (_, i) => i + 1);

interface CdcBindings {
  lattice_cdc_info_v1?: (bits: Buffer, buildId: Buffer) => number;
  lattice_cdc_enroll_v1?: (db: unknown, history: Buffer) => number;
  lattice_cdc_status_v1?: (db: unknown, status: Buffer) => number;
  lattice_cdc_anchor_v1?: (db: unknown, atOrBefore: bigint, anchor: Buffer) => number;
  lattice_cdc_audit_v1?: (db: unknown) => number;
  lattice_cdc_verify_v1?: (db: unknown, token: Buffer) => number;
  lattice_cdc_read_v1?: (
    db: unknown,
    token: Buffer,
    maxEvents: bigint,
    dst: Buffer,
    capacity: bigint,
    used: Buffer
  ) => number;
  lattice_cdc_trim_v1?: (db: unknown, removed: Buffer) => number;
}

/** The loaded bindings, narrowed to the eight bridge entry points. */
function cdc(): LatticeBindings {
  return getBindings();
}

/** Whether the loaded library offers every v1 entry point. */
function hasCdc(): boolean {
  const b = cdc() as unknown as CdcBindings;
  return Boolean(
    b.lattice_cdc_info_v1 &&
      b.lattice_cdc_enroll_v1 &&
      b.lattice_cdc_status_v1 &&
      b.lattice_cdc_anchor_v1 &&
      b.lattice_cdc_audit_v1 &&
      b.lattice_cdc_verify_v1 &&
      b.lattice_cdc_read_v1 &&
      b.lattice_cdc_trim_v1
  );
}

/** Open a database and reach for its handle, as the bridge takes it. */
async function openHandle(dir: string, name: string): Promise<{ db: Database; handle: unknown }> {
  const db = new Database(path.join(dir, name), { create: true, changefeedRetention: 'all' });
  await db.open();
  const handle = (db as unknown as { dbHandle: unknown }).dbHandle;
  return { db, handle };
}

/** Commit `count` transactions of one labelled node: two events each. */
async function commitNodes(db: Database, count: number): Promise<void> {
  for (let i = 0; i < count; i++) {
    await db.write(async (txn) => {
      await txn.createNode({ labels: ['N'] });
    });
  }
}

function originToken(): Buffer {
  const token = Buffer.alloc(CDC_TOKEN_SIZE);
  Buffer.from(IDENTITY).copy(token, 0);
  token[CDC_TOKEN_KIND_OFFSET] = CdcTokenKind.Origin;
  return token;
}

function anchorToken(anchor: Buffer): Buffer {
  const token = Buffer.alloc(CDC_TOKEN_SIZE);
  Buffer.from(IDENTITY).copy(token, 0);
  token[CDC_TOKEN_KIND_OFFSET] = CdcTokenKind.ExactAnchor;
  anchor.copy(token, CDC_TOKEN_ANCHOR_OFFSET);
  return token;
}

/** The v2 anchor record as its 89 bytes lay it out. */
function decodeAnchor(anchor: Buffer): {
  version: number;
  first: bigint;
  last: bigint;
  count: bigint;
  digest: Buffer;
} {
  return {
    version: anchor.readUInt8(0),
    first: anchor.readBigUInt64LE(1),
    last: anchor.readBigUInt64LE(9),
    count: anchor.readBigUInt64LE(17),
    digest: anchor.subarray(57, 89),
  };
}

describe('the CDC bridge contract, without a native library', () => {
  test('every result code is its own number and its own name', () => {
    const expected: Array<[CdcResultCode, keyof typeof CdcResultCode]> = [
      [CdcResultCode.Ok, 'Ok'],
      [CdcResultCode.Empty, 'Empty'],
      [CdcResultCode.None, 'None'],
      [CdcResultCode.Argument, 'Argument'],
      [CdcResultCode.Unsupported, 'Unsupported'],
      [CdcResultCode.Disabled, 'Disabled'],
      [CdcResultCode.Unenrolled, 'Unenrolled'],
      [CdcResultCode.Gap, 'Gap'],
      [CdcResultCode.Position, 'Position'],
      [CdcResultCode.Size, 'Size'],
      [CdcResultCode.MissingAnchor, 'MissingAnchor'],
      [CdcResultCode.Mismatch, 'Mismatch'],
      [CdcResultCode.History, 'History'],
      [CdcResultCode.Corrupt, 'Corrupt'],
      [CdcResultCode.Busy, 'Busy'],
      [CdcResultCode.ReadOnly, 'ReadOnly'],
      [CdcResultCode.Io, 'Io'],
      [CdcResultCode.Memory, 'Memory'],
      [CdcResultCode.Protocol, 'Protocol'],
    ];
    for (const [code, name] of expected) {
      expect(CdcResultCode[code]).toBe(name);
      expect(CdcResultCode[name]).toBe(code);
    }
    // One name per code, and none of them shares a number.
    const numbers = expected.map(([code]) => code);
    expect(new Set(numbers).size).toBe(numbers.length);
  });

  test('the capability word names each of the seven v1 features', () => {
    const all =
      CdcCapability.EnrollmentAndIdentity |
      CdcCapability.Status |
      CdcCapability.AnchorLookup |
      CdcCapability.AuditAndVerify |
      CdcCapability.VerifiedRead |
      CdcCapability.Trim |
      CdcCapability.AnchorDigestV2;
    expect(all).toBe(CdcCapability.AllV1);
  });

  test('every wire buffer is the size the C ABI fixes', () => {
    // 1 + 8 + 8 + 8 + 32 + 32
    expect(CDC_ANCHOR_SIZE).toBe(89);
    // 16 identity + 1 kind + 89 anchor
    expect(CDC_TOKEN_SIZE).toBe(CDC_HISTORY_SIZE + 1 + CDC_ANCHOR_SIZE);
    // mode and three flags, four u64s, then the identity
    expect(CDC_STATUS_SIZE).toBe(40 + CDC_HISTORY_SIZE);
    expect(CDC_BUILD_ID_SIZE).toBe(32);
  });
});

describeIfNative('the versioned CDC bridge', () => {
  let dir: string;

  beforeEach(() => {
    dir = fs.mkdtempSync(path.join(os.tmpdir(), 'lattice_cdc_'));
  });

  afterEach(() => {
    fs.rmSync(dir, { recursive: true, force: true });
  });

  test('info reports every v1 capability bit and no reserved bit', async () => {
    const available = hasCdc();
    if (process.env.LATTICE_REQUIRE_CDC === '1') expect(available).toBe(true);
    if (!available) return;
    const bindings = cdc();
    const bits = Buffer.alloc(8);
    const buildId = Buffer.alloc(CDC_BUILD_ID_SIZE);
    expect(bindings.lattice_cdc_info_v1?.(bits, buildId)).toBe(CdcResultCode.Ok);
    // Read as a bigint: a u64 transported as a number would lose its high bits.
    const word = bits.readBigUInt64LE();
    expect(word & BigInt(CdcCapability.AllV1)).toBe(BigInt(CdcCapability.AllV1));
    expect(word >> BigInt(7)).toBe(BigInt(0));
    expect(buildId).toHaveLength(CDC_BUILD_ID_SIZE);
    if (process.env.LATTICE_CDC_EXPECTED_BUILD_ID) {
      expect(buildId.toString('hex')).toBe(process.env.LATTICE_CDC_EXPECTED_BUILD_ID);
      expect(getLibraryPath()).toBe(process.env.LATTICE_LIB_PATH);
    }
  });

  test('enroll describes a fresh history, then reads one transaction', async () => {
    const available = hasCdc();
    if (process.env.LATTICE_REQUIRE_CDC === '1') expect(available).toBe(true);
    if (!available) return;
    const bindings = cdc();
    const { db, handle } = await openHandle(dir, 'read.db');
    try {
      expect(bindings.lattice_cdc_enroll_v1?.(handle, Buffer.from(IDENTITY))).toBe(
        CdcResultCode.Ok
      );
      await commitNodes(db, 2);

      const status = Buffer.alloc(CDC_STATUS_SIZE);
      expect(bindings.lattice_cdc_status_v1?.(handle, status)).toBe(CdcResultCode.Ok);
      expect(status.readUInt8(0)).toBeGreaterThanOrEqual(1);
      expect(status.readUInt8(0)).toBeLessThanOrEqual(4);
      expect(status.readUInt8(1)).toBe(1); // boundary tracking enrolled
      expect(status.readUInt8(2)).toBe(1); // anchors enrolled
      expect(status.readBigUInt64LE(32)).toBe(BigInt(4)); // last sequence
      expect(status.subarray(40, 56)).toEqual(Buffer.from(IDENTITY));

      // One complete committed transaction after the origin boundary.
      const dst = Buffer.alloc(4096);
      const used = Buffer.alloc(8);
      const read = bindings.lattice_cdc_read_v1?.(
        handle,
        originToken(),
        BigInt(64),
        dst,
        BigInt(4096),
        used
      );
      expect(read).toBe(CdcResultCode.Ok);
      const written = used.readBigUInt64LE();
      expect(written).toBeGreaterThan(BigInt(CDC_ANCHOR_SIZE));
      expect(written).toBeLessThanOrEqual(BigInt(4096));

      // The first frame is the anchor, then sequence u64 LE and op u8.
      const anchor = dst.subarray(0, CDC_ANCHOR_SIZE);
      const record = decodeAnchor(anchor);
      expect(record.version).toBe(2);
      expect(record.first).toBe(BigInt(1));
      expect(record.last).toBe(BigInt(2));
      expect(record.count).toBe(BigInt(2));
      expect(dst.readBigUInt64LE(CDC_ANCHOR_SIZE)).toBe(record.first);
      expect(dst.readUInt8(CDC_ANCHOR_SIZE + 8)).toBe(1); // node_insert, no text

      // The anchor just read is the next boundary: the second transaction.
      const second = bindings.lattice_cdc_read_v1?.(
        handle,
        anchorToken(anchor),
        BigInt(64),
        dst,
        BigInt(4096),
        used
      );
      expect(second).toBe(CdcResultCode.Ok);
      expect(used.readBigUInt64LE()).toBeGreaterThan(BigInt(CDC_ANCHOR_SIZE));

      // And after that is the validated tail, with no output consumed.
      const tail = bindings.lattice_cdc_read_v1?.(
        handle,
        anchorToken(dst.subarray(0, CDC_ANCHOR_SIZE)),
        BigInt(64),
        dst,
        BigInt(4096),
        used
      );
      expect(tail).toBe(CdcResultCode.Empty);
      expect(used.readBigUInt64LE()).toBe(BigInt(0));

      // The retained chain audits intact and the boundaries verify.
      expect(bindings.lattice_cdc_audit_v1?.(handle)).toBe(CdcResultCode.Ok);
      expect(bindings.lattice_cdc_verify_v1?.(handle, originToken())).toBe(CdcResultCode.Ok);
      expect(bindings.lattice_cdc_verify_v1?.(handle, anchorToken(anchor))).toBe(
        CdcResultCode.Ok
      );
      expect(bindings.lattice_cdc_anchor_v1?.(handle, BigInt('0xffffffffffffffff'), anchor)).toBe(
        CdcResultCode.Ok
      );
    } finally {
      await db.close();
    }
  });

  test('read bounds outside the contract report SIZE, not a failure', async () => {
    const available = hasCdc();
    if (process.env.LATTICE_REQUIRE_CDC === '1') expect(available).toBe(true);
    if (!available) return;
    const bindings = cdc();
    const { db, handle } = await openHandle(dir, 'bounds.db');
    try {
      expect(bindings.lattice_cdc_enroll_v1?.(handle, Buffer.from(IDENTITY))).toBe(
        CdcResultCode.Ok
      );
      await commitNodes(db, 1);
      const dst = Buffer.alloc(4096);
      const used = Buffer.alloc(8);
      // 0 events is outside 1..65536, and 8 bytes below the 128-byte floor.
      expect(
        bindings.lattice_cdc_read_v1?.(handle, originToken(), BigInt(0), dst, BigInt(4096), used)
      ).toBe(CdcResultCode.Size);
      expect(
        bindings.lattice_cdc_read_v1?.(handle, originToken(), BigInt(64), dst, BigInt(8), used)
      ).toBe(CdcResultCode.Size);
      expect(used.readBigUInt64LE()).toBe(BigInt(0));
    } finally {
      await db.close();
    }
  });

  test('a trimmed prefix is a gap, and trim is busy during a write', async () => {
    const available = hasCdc();
    if (process.env.LATTICE_REQUIRE_CDC === '1') expect(available).toBe(true);
    if (!available) return;
    const bindings = cdc();
    const db = new Database(path.join(dir, 'gap.db'), {
      create: true,
      changefeedRetention: 'last:2',
    });
    await db.open();
    const handle = (db as unknown as { dbHandle: unknown }).dbHandle;
    try {
      expect(bindings.lattice_cdc_enroll_v1?.(handle, Buffer.from(IDENTITY))).toBe(
        CdcResultCode.Ok
      );
      await commitNodes(db, 4);
      const removed = Buffer.alloc(8);
      expect(bindings.lattice_cdc_trim_v1?.(handle, removed)).toBe(CdcResultCode.Ok);
      expect(removed.readBigUInt64LE()).toBeGreaterThan(BigInt(0));
      // The floor has moved past sequence 1, so the origin is no longer a
      // boundary this history can certify.
      expect(bindings.lattice_cdc_verify_v1?.(handle, originToken())).toBe(CdcResultCode.Gap);

      // Trim is refused while a write transaction is open.
      await db.write(async () => {
        const busy = Buffer.alloc(8);
        expect(bindings.lattice_cdc_trim_v1?.(handle, busy)).toBe(CdcResultCode.Busy);
      });
    } finally {
      await db.close();
    }
  });
});