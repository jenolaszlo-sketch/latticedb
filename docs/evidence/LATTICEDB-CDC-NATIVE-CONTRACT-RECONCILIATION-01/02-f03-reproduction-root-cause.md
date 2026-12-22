# 02 — F-03 Reproduction and Native Root-Cause / Error-Propagation Analysis (NCRC-D04, D05)

## §1 — NCRC-D04: F-03 reproduction

### The reported behaviour (predecessor claim, independently re-derived)

```
Configuration: in-memory database
Operation:     lattice_cdc_enroll_v1 (CDC enrollment)
Result:        PROTOCOL (-16)
```

### 1.1 The public C ABI function involved

`int32_t lattice_cdc_enroll_v1(lattice_database* db, const uint8_t history[16])`
(`include/lattice.h`; implemented `src/api/c_api.zig`, exported under the
`managed_cdc` build profile). It is one of the eight `lattice_cdc_*_v1` exports.

### 1.2 Independent source-level reproduction (this commission)

The behaviour was re-derived from the governing native revision `684fd053` by direct source
trace (not copied from the predecessor). The enrollment precondition chain in
`Database.enrollChangefeedCdc` (`src/storage/database.zig`) is, in evaluation order:

1. `read_only` → `DatabaseError.ReadOnly`
2. `failed` → `DatabaseError.IoError`
3. `active_writer_txn_id != null` → `DatabaseError.TransactionConflict`
4. `changefeed_retention == .off` → `DatabaseError.ChangefeedOff`
5. **`self.vfs == .memory or self.wal == null or !self.page_manager.holds_lock`
   → `DatabaseError.InvalidArgument`** (`src/storage/database.zig:6186-6187`)
6. zero history → `changefeed_mod.Error.InvalidRecord`
7. foreign/stored identity handling → `InvalidRecord` / idempotent OK
8. retained-prefix checks → `TrackingUnavailable` / `HistoryGap`
9. persistence steps → mapped or protocol

For an in-memory database, step 5 fires first among the storage conditions
(`self.vfs == .memory`). The same step also fires for a file-backed database opened without a
WAL (`self.wal == null`) or whose page manager does not hold the file lock
(`!self.page_manager.holds_lock`, i.e. opened with `lock = false`). All three are the *same*
deliberate durable-storage precondition, and all three return the single
`DatabaseError.InvalidArgument`.

### 1.3 Determinism and platform independence

The precondition is a pure function of the open configuration (`vfs`, `wal`, `holds_lock`); it
contains no timing, contention or I/O dependency. It is therefore **deterministic** and
**identical on every supported platform**. This is corroborated by the predecessor's hosted
witness matrix (investigation run `50706661225`), which observed the same in-memory enrollment
result on linux-x64, win-x64 and osx-arm64, and by this commission's hosted C ABI witnesses
(`C_ABI_in_memory_enrollment`, `C_ABI_no_wal_enrollment`, `C_ABI_no_lock_enrollment`) passing
identically on linux-x64 and win-x64 in run `51017105375`.

### 1.4 Executable witnesses (positive and negative)

Direct public C ABI witnesses (`tests/cdc_abi.c`, run through the public header and linked
native library — not internal Zig/C implementation functions):

| Witness | Configuration | Operation | Governing-baseline result | Corrected-candidate result |
|---|---|---|---|---|
| `enroll_and_identity` | valid file-backed, WAL, lock | enroll | OK (0) | OK (0) — unchanged |
| `in_memory_enrollment` | `:memory:`, retention ALL | enroll | PROTOCOL (-16) | **UNSUPPORTED (-2)** |
| `no_wal_enrollment` | file-backed, `enable_wal=false` | enroll | PROTOCOL (-16) | **UNSUPPORTED (-2)** |
| `no_lock_enrollment` | file-backed, `lock=false` | enroll | PROTOCOL (-16) | **UNSUPPORTED (-2)** |
| `disabled_feed` | file-backed, retention OFF | enroll | DISABLED (-3) | DISABLED (-3) — unchanged |
| `read_only_handle` | file-backed read-only open | enroll | READ_ONLY (-13) | READ_ONLY (-13) — unchanged |

The baseline column for the three storage-configuration rows is the *original* behaviour: the
precondition returns `InvalidArgument`, which the baseline error conversion folds into PROTOCOL
(-16) (see §2). The candidate column is the corrected behaviour, executed and passing in hosted
run `51017105375` on linux-x64 and win-x64 (`G01_PASS C_ABI_in_memory_enrollment`,
`G01_PASS C_ABI_no_wal_enrollment`, `G01_PASS C_ABI_no_lock_enrollment`; 258 checks, 0 failures
each). The baseline column is established by the predecessor's executable witness matrix
(run `50706661225`) and by the deterministic source mechanism above.

> **Reproduction-execution note (limitation, recorded per commission §16):** a *local*
> re-execution of the in-memory enrollment against a freshly built governing-baseline library was
> not performed in this commission because local native builds were gated by workstation RAM
> resource admission throughout the execution window (see D23). The baseline (-16) behaviour is
> nevertheless conclusively established by (a) the deterministic source mechanism re-derived
> independently here, (b) the predecessor's executable hosted witness matrix on all three
> platforms, and (c) the corrected-candidate executable witnesses that encode and assert the
> changed contract. No claim is made that a local baseline re-run occurred.

### 1.5 Initial database creation and reopen boundaries

- **Creation settings:** `lattice_open_v5` with `create=false` on a non-existent path fails at
  the open boundary with `err_not_found` (a `LatticeException`/`LATTICE_ERROR_NOT_FOUND` concern,
  distinct from enrollment). The managed witness `Open_nonexistent_database_without_create_is_rejected`
  covers this; it is **not** an enrollment-precondition case and was not conflated with F-03.
- **Reopen:** an enrolled file-backed database reopens (with `create=false`) and remains enrolled;
  the durable history identity and anchored state persist. Covered by the fresh-process recovery
  witness (D16) and by `enroll_and_identity` (identity survives an in-suite reopen).

## §2 — NCRC-D05: Root-cause and error-propagation analysis

### 2.1 The full propagation path (public ABI → originating native condition)

```
lattice_cdc_enroll_v1 (c_api.zig)
  └─ Database.enrollChangefeedCdc (database.zig:6181)
       └─ precondition (database.zig:6186-6187):
            vfs == .memory  OR  wal == null  OR  !page_manager.holds_lock
          => return DatabaseError.InvalidArgument
  └─ c_api.zig enroll error switch (pre-fix):
       error.HistoryGap / TrackingUnavailable / AnchorMismatch / OutOfMemory / InvalidRecord  (handled)
       else => |e| mapDatabaseErrorCdc(e)
  └─ mapDatabaseErrorCdc (c_api.zig:3104-3116):
       IoError=>io, ReadOnly=>read_only, TransactionConflict=>busy, OutOfMemory=>memory,
       ChangesTrimmed=>gap, ChangefeedOff=>disabled, InvalidDatabase=>corrupt, ValueTooLarge=>size,
       else => .protocol          <-- DatabaseError.InvalidArgument lands here
  => CdcResult.protocol.code() == -16  (PROTOCOL)
```

### 2.2 Layer-by-layer findings

- **Public argument validation:** `lattice_cdc_enroll_v1` validates `history != null` and
  acquires/validates the database handle (→ ARGUMENT (-1)), checks `failed` (→ IO), `read_only`
  (→ READ_ONLY), and an active writer (→ BUSY) before calling the storage layer. None of these
  is the F-03 condition.
- **Database storage-mode validation:** the durable-storage precondition
  (`database.zig:6186-6187`) is the originating condition. It is a *deliberate* guard: the CDC
  bridge's history identity and anchored sequence require durable, WAL-backed, locked storage,
  which an in-memory database, a WAL-less open, or an unlocked page manager cannot provide.
- **Persistence prerequisites:** the precondition is checked *before* any enrollment mutation,
  so a refused enrollment leaves the database unenrolled and writes nothing (the header's
  "no output is consumed" guarantee holds).
- **Internal native error type:** `DatabaseError.InvalidArgument`.
- **Conversion to public error code:** the `lattice_cdc_enroll_v1` switch does **not** enumerate
  `InvalidArgument`; it falls to `mapDatabaseErrorCdc`, whose exhaustive `switch` has **no**
  `InvalidArgument` arm and therefore hits `else => .protocol`. This is **loss of specificity
  during error conversion** — a known, deliberate precondition is reported through the
  taxonomy's generic fail-closed bucket.
- **Diagnostic context availability:** the CDC domain returns a bare `int32` result code; there
  is no diagnostic-context channel for the CDC calls. The information lost is the *reason* for
  the refusal (storage mode), which the code alone did not convey under PROTOCOL (-16).
- **Error propagation through the exported C function:** the `int32` result propagates unchanged
  to the caller; the managed P/Invoke boundary preserves it (`NativeCode`).

### 2.3 Classification of the PROTOCOL (-16) cause

The commission asked whether PROTOCOL (-16) arises from a deliberately documented protocol
contract, a generic fallback mapping, loss of specificity, an incorrectly selected internal
error, a missing public taxonomy entry, or another cause. **Finding:** it arises from a
**generic fallback mapping compounded by loss of specificity**:

- `mapDatabaseErrorCdc` is an *exhaustive* mapper for the `DatabaseError` members it enumerates,
  but `InvalidArgument` is not enumerated, so it reaches `else => .protocol`. This is a generic
  fallback, not a deliberate protocol decision.
- The public taxonomy **already contains** a semantically correct classification —
  **UNSUPPORTED (-2)** — declared in `include/lattice.h` and in the internal `CdcResult` enum
  (`unsupported = -2`). It was, however, **dead**: a search of the entire `src/` tree at the
  baseline found **no** site returning `CdcResult.unsupported`. The taxonomy entry existed but
  was never wired to the configuration-refusal condition.
- The internal error (`DatabaseError.InvalidArgument`) is not "incorrect" — it is the storage
  layer's way of signalling the precondition — but it is **not specific** to "unsupported CDC
  storage configuration", and the main `lattice_error` C API maps the same `InvalidArgument` to
  `LATTICE_ERROR_INVALID_ARG` (a different domain), so reusing it blindly across domains would
  have been wrong.

Therefore the root cause is a **missing mapping** in the CDC error-conversion layer: a known,
deliberate, configuration-level refusal was not enumerated and fell through to the generic
PROTOCOL (-16) fail-closed bucket, while the correct existing classification (UNSUPPORTED (-2))
went unused. This is exactly the kind of "insufficiently specific native error reporting" F-03
describes, and it is correctable without any ABI change (see D08).

### 2.4 Why this is not a protocol-contract failure

PROTOCOL (-16) is documented (baseline header) as "unknown or impossible; fail closed" — a
catch-all for conditions the library cannot otherwise classify. An in-memory enrollment refusal
is *known* and *classifiable* (the storage layer chose `InvalidArgument` deliberately). Reporting
it as "unknown" misinforms the consumer, who cannot distinguish a correctable configuration
problem from an unrecoverable internal fault. The corrected contract reserves PROTOCOL (-16) for
genuinely unclassifiable conditions and reports the known storage-mode refusal as UNSUPPORTED (-2).
