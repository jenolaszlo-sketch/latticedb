/**
 * TypeScript types and constants for the FFI layer.
 *
 * Note: koffi type registrations are done in bindings.ts to avoid
 * circular dependencies and ensure proper initialization order.
 */

/**
 * Error codes from lattice.h. A plain enum, not a const one, so that the
 * package exports it as a value: JavaScript callers, and TypeScript compiled
 * with isolatedModules, cannot read a const enum.
 */
export enum LatticeErrorCode {
  Ok = 0,
  Error = -1,
  IoError = -2,
  Corruption = -3,
  NotFound = -4,
  AlreadyExists = -5,
  InvalidArg = -6,
  TxnAborted = -7,
  LockTimeout = -8,
  ReadOnly = -9,
  Full = -10,
  VersionMismatch = -11,
  Checksum = -12,
  OutOfMemory = -13,
  Unsupported = -14,
  ValueTooLarge = -15,
  DatabaseLocked = -16,
  /** A plain node delete was refused: the node still has relationships. */
  HasRelationships = -17,
  /** Open options contradict the vector index the database file records. */
  ConfigMismatch = -18,
  /**
   * The file was written by a newer release that does not let this one write
   * it. It opens with readOnly: true; a writable open writes nothing.
   */
  NeedsNewerWriter = -19,
}

/**
 * lattice_open_options_v5 enum values. 0 means "not set" for each.
 */
export const enum LatticeSyncMode {
  Default = 0,
  Full = 1,
  Normal = 2,
}

export const enum LatticeFullFsync {
  Default = 0,
  Off = 1,
  On = 2,
}

export const enum LatticeVectorMetric {
  Default = 0,
  Cosine = 1,
  Euclidean = 2,
  DotProduct = 3,
}

/**
 * lattice_open_options_v5.changefeed_retention values. 0 keeps the file's policy.
 */
export const enum LatticeChangefeedRetention {
  Default = 0,
  All = 1,
  Last = 2,
  Age = 3,
  Off = 4,
}

/**
 * lattice_checkpoint_mode values.
 */
export const enum LatticeCheckpointMode {
  Passive = 0,
  Full = 1,
  Truncate = 2,
}

/**
 * Transaction modes
 */
export const enum LatticeTxnMode {
  ReadOnly = 0,
  ReadWrite = 1,
}

/**
 * Value types for properties
 */
export const enum LatticeValueType {
  Null = 0,
  Bool = 1,
  Int = 2,
  Float = 3,
  String = 4,
  Bytes = 5,
  Vector = 6,
  List = 7,
  Map = 8,
}

/**
 * Query diagnostic stages from the C API.
 */
export enum QueryErrorStage {
  None = 0,
  Parse = 1,
  Semantic = 2,
  Plan = 3,
  Execution = 4,
}

/**
 * Result codes of the versioned CDC bridge (`lattice_cdc_*_v1`): a domain
 * separate from {@link LatticeErrorCode}. A CDC call reports what it learned
 * about the change feed, not a file error. A plain enum, not a const one, so
 * that the package exports it as a value.
 */
export enum CdcResultCode {
  Ok = 0,
  /** A read found no complete committed transaction after the boundary. */
  Empty = 1,
  /** An anchor lookup found no anchor at or before the position. */
  None = 2,
  Argument = -1,
  Unsupported = -2,
  Disabled = -3,
  Unenrolled = -4,
  Gap = -5,
  Position = -6,
  Size = -7,
  MissingAnchor = -8,
  Mismatch = -9,
  History = -10,
  Corrupt = -11,
  Busy = -12,
  ReadOnly = -13,
  Io = -14,
  Memory = -15,
  Protocol = -16,
}

/** Bits 0..6 of `lattice_cdc_info_v1`'s capability word, the v1 set. High bits
 * are reserved and never set by a conforming implementation. */
export const enum CdcCapability {
  EnrollmentAndIdentity = 1 << 0,
  Status = 1 << 1,
  AnchorLookup = 1 << 2,
  AuditAndVerify = 1 << 3,
  VerifiedRead = 1 << 4,
  Trim = 1 << 5,
  AnchorDigestV2 = 1 << 6,
  /** All seven: a library that reports fewer must not be used at all. */
  AllV1 = 0x7f,
}

/** Byte 16 of a CDC token: what the 89 anchor bytes after it mean. */
export const enum CdcTokenKind {
  /** From the beginning of retained history; the anchor bytes are zeros. */
  Origin = 0,
  /** An exact anchor returned by `lattice_cdc_anchor_v1`. */
  ExactAnchor = 1,
}

/** A `lattice_cdc_status_v1` retention mode byte. */
export const enum CdcRetentionMode {
  All = 1,
  Last = 2,
  Age = 3,
  Off = 4,
}

/** Wire sizes the C ABI fixes, in bytes. */
export const CDC_HISTORY_SIZE = 16;
export const CDC_BUILD_ID_SIZE = 32;
export const CDC_STATUS_SIZE = 56;
export const CDC_ANCHOR_SIZE = 89;
export const CDC_TOKEN_SIZE = 106;

/**
 * `lattice_cdc_read_v1`'s documented bounds. A transaction that does not fit,
 * or a bound outside these ranges, is reported as `CdcResultCode.Size` with the
 * cursor unchanged, never truncated.
 */
export const CDC_MAX_EVENTS_MIN = 1;
export const CDC_MAX_EVENTS_MAX = 65536;
export const CDC_CAPACITY_MIN = 128;
export const CDC_CAPACITY_MAX = 67108864;

/**
 * A 106-byte CDC token: a 16-byte history identity, one kind byte and the
 * 89-byte anchor record (zeros for an origin token). A native boundary only:
 * `lattice_cdc_verify_v1` checks identity, enrollment, retention and position
 * against it, and a nonzero position must match the stored anchor exactly.
 */
export interface CdcToken {
  /** The 16-byte history identity. */
  readonly history: Uint8Array;
  readonly kind: CdcTokenKind;
  /** The 89-byte anchor record, zeros for {@link CdcTokenKind.Origin}. */
  readonly anchor: Uint8Array;
}

/**
 * The v2 anchor record as `lattice_cdc_anchor_v1` returns it, in the 89 bytes
 * of the read result and of a token.
 */
export interface CdcAnchor {
  version: number;
  first: bigint;
  last: bigint;
  count: bigint;
  /** 32 bytes. */
  previousDigest: Uint8Array;
  /** 32 bytes. */
  digest: Uint8Array;
}

/** The bridge's view of a history, decoded from the 56-byte status record. */
export interface CdcStatus {
  /** Retention mode: 1 all, 2 last, 3 age, 4 off. */
  retentionMode: number;
  boundaryTracking: boolean;
  anchors: boolean;
  certifiedWhole: boolean;
  /** The events, or the milliseconds, the mode keeps. */
  retentionValue: bigint;
  /** Logical floor of the retained history. */
  floor: bigint;
  /** Oldest event held, or 0n. */
  oldestEvent: bigint;
  /** Last sequence assigned, or 0n. */
  lastSequence: bigint;
  /** The 16-byte history identity, zeros when unenrolled. */
  identity: Uint8Array;
}

/** What a verified read wrote into its caller-owned buffer. */
export interface CdcReadResult {
  /** 0 (Ok) or 1 (Empty); any other code throws instead. */
  code: CdcResultCode;
  /** The 89-byte anchor record, empty unless {@link code} is Ok. */
  anchor: Uint8Array;
  /** The frames of one complete committed transaction, empty unless Ok. */
  events: Uint8Array;
  /** The exact byte count the C call wrote. */
  used: bigint;
}

/**
 * Default open options matching LATTICE_OPEN_OPTIONS_DEFAULT
 */
export function defaultOpenOptions(): {
  create: boolean;
  read_only: boolean;
  cache_size_mb: number;
  page_size: number;
  enable_vector: boolean;
  vector_dimensions: number;
  enable_wal: boolean;
} {
  return {
    create: false,
    read_only: false,
    cache_size_mb: 100,
    page_size: 4096,
    enable_vector: false,
    vector_dimensions: 128,
    enable_wal: true,
  };
}
