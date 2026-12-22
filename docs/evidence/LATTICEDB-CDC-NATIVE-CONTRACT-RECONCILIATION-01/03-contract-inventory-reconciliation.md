# 03 — Public CDC C ABI Contract Inventory, Discrepancies and Reconciliation Decision (NCRC-D06, D07, D08)

## §1 — NCRC-D06: Complete public CDC C ABI contract inventory

Authority for symbol identity: the public header `include/lattice.h` (the candidate copy; the
baseline copy is identical except for the documentation additions described in D10). The eight
versioned CDC exports are declared at `lattice.h` and gated behind the `managed_cdc` build
profile in `src/api/c_api.zig` (`@export` under `if (cdc_profile.managed_cdc)`).

### Result-code domain (CDC-specific, distinct from `lattice_error`)

`0 OK · 1 EMPTY · 2 NONE · -1 ARGUMENT · -2 UNSUPPORTED · -3 DISABLED · -4 UNENROLLED · -5 GAP ·
-6 POSITION · -7 SIZE · -8 MISSING_ANCHOR · -9 MISMATCH · -10 HISTORY · -11 CORRUPT · -12 BUSY ·
-13 READ_ONLY · -14 IO · -15 MEMORY · -16 PROTOCOL`.

Internal enum: `CdcResult` (`src/api/c_api.zig`), `enum(i32)`, identical numeric values.

### Per-export inventory

| # | Symbol (exact) | Declaration (abridged) | Prior state / config | Documented outcomes | Observed outcomes (candidate) | C ABI coverage |
|---|---|---|---|---|---|---|
| 1 | `lattice_cdc_info_v1` | `(uint64_t* bits, uint8_t build_id[32]) -> int32` | none (library-level, no db) | always `0 OK`; bits 0..6 = v1 capability set; build_id = SHA-256 of archived build-input manifest | `0`, bits `0x7f`, non-zero build_id matching `LATTICE_CDC_EXPECTED_BUILD_ID` | `C_ABI_info` (positive + artifact-load proof) |
| 2 | `lattice_cdc_enroll_v1` | `(lattice_database* db, const uint8_t history[16]) -> int32` | writable, quiescent, unenrolled, no retained events; **durable storage (file-backed + WAL + lock)** | `0 OK`; `-1 ARGUMENT`; `-2 UNSUPPORTED`; `-3 DISABLED`; `-5 GAP`; `-9 MISMATCH`; `-11 CORRUPT`; `-12 BUSY`; `-13 READ_ONLY`; `-14 IO`; `-15 MEMORY` | `0` (file-backed); `-2` (in-memory / no-WAL / no-lock); `-3` (retention off); `-11` (zero/foreign identity); `-13` (read-only) | `C_ABI_enroll_and_identity`, `C_ABI_in_memory_enrollment`, `C_ABI_no_wal_enrollment`, `C_ABI_no_lock_enrollment`, `C_ABI_disabled_feed`, `C_ABI_read_only_handle`, `C_ABI_null_arguments` |
| 3 | `lattice_cdc_status_v1` | `(lattice_database* db, uint8_t status[56]) -> int32` | any open db (describes off/unenrolled as a success) | `0 OK`; `-1 ARGUMENT`; `-11 CORRUPT`; `-14 IO` | `0` with retention/tracking/anchors/floor/oldest/last/identity fields | `C_ABI_enroll_and_identity`, `C_ABI_in_memory_enrollment`, `C_ABI_audit_and_trim`, `C_ABI_null_arguments` |
| 4 | `lattice_cdc_anchor_v1` | `(lattice_database* db, uint64_t at_or_before, uint8_t anchor[89]) -> int32` | enrolled, retention on | `0 OK`; `2 NONE`; `-5 GAP`; `-3 DISABLED`; `-4 UNENROLLED`; `-9 MISMATCH`; `-11 CORRUPT` | `0` (exact/latest), `2 NONE` (below floor) | `C_ABI_anchor_and_verify`, `C_ABI_audit_and_trim`, `C_ABI_null_arguments` |
| 5 | `lattice_cdc_audit_v1` | `(lattice_database* db) -> int32` | enrolled, retention on | `0 OK`; `-5 GAP`; `-11 CORRUPT`; `-3 DISABLED`; `-4 UNENROLLED`; `-7 SIZE` (quota) | `0` (intact), `-5 GAP` (retention cut) | `C_ABI_audit_and_trim`, `C_ABI_null_arguments` |
| 6 | `lattice_cdc_verify_v1` | `(lattice_database* db, const uint8_t token[106]) -> int32` | enrolled | `0 OK`; `-9 MISMATCH`; `-10 HISTORY`; `-6 POSITION`; `-5 GAP`; `-3 DISABLED`; `-4 UNENROLLED`; `-1 ARGUMENT` | `0` (valid tail/boundary), `-10 HISTORY` (foreign), `-9 MISMATCH` (flipped digest), `-5 GAP` (cut origin) | `C_ABI_enroll_and_identity`, `C_ABI_anchor_and_verify`, `C_ABI_audit_and_trim`, `C_ABI_null_arguments` |
| 7 | `lattice_cdc_read_v1` | `(lattice_database* db, const uint8_t token[106], uint64_t max_events, uint8_t* dst, uint64_t capacity, uint64_t* used) -> int32` | enrolled | `0 OK`; `1 EMPTY`; `-7 SIZE`; `-9 MISMATCH`; `-10 HISTORY`; `-6 POSITION`; `-5 GAP`; `-3 DISABLED`; `-4 UNENROLLED`; `-1 ARGUMENT`; `-11 CORRUPT`; `-15 MEMORY` | `0` (one committed txn), `1 EMPTY` (validated tail), `-7 SIZE` (bounds/ceiling) | `C_ABI_read_against_a_ledger`, `C_ABI_limits`, `C_ABI_enroll_and_identity`, `C_ABI_anchor_and_verify`, `C_ABI_null_arguments` |
| 8 | `lattice_cdc_trim_v1` | `(lattice_database* db, uint64_t* removed) -> int32` | writable, quiescent, retention on | `0 OK`; `-12 BUSY` (open writer); `-13 READ_ONLY`; `-1 ARGUMENT` | `0` (removed N), `-12 BUSY` (python witness), `-13 READ_ONLY` | `C_ABI_audit_and_trim`, `C_ABI_read_only_handle`, `C_ABI_null_arguments` |

### Ownership / lifetime / threading (documented contract)

- **No handle types, no callbacks, no heap handles** are introduced by the bridge; every output
  is written into a caller-owned buffer and nothing is retained after the call returns (header
  block comment).
- **Buffer contracts:** `status[56]`, `anchor[89]`, `token[106]`, `history[16]`, `build_id[32]`;
  `read` `dst`/`capacity` bounded (`max_events` 1..65536, `capacity` 128..67108864). On any
  result other than OK, no output is consumed and `used`/`removed` are zero.
- **Concurrency:** every CDC call pins the database handle for its duration and holds the handle
  mutex across the whole critical section, so no caller can close the database underneath a call
  and no CDC call observes a half-applied commit (`c_api.zig` bridge comment). Enroll/trim require
  a quiescent database (BUSY if a writer is open).
- **Invalid/expired handles:** a null or stale `lattice_database*` is rejected by `acquireDb`
  (→ ARGUMENT (-1)); the handle registry unpins/frees safely (witnessed by `C_ABI_null_arguments`).

### Coverage reconciliation (implementation vs. direct public C ABI)

All eight exports are exercised **directly through the public header and linked native library**
by `tests/cdc_abi.c` (14 witnesses, 258 checks). Before this commission the suite existed and
ran on linux-x64 only (the `cabi` bindings cell) with 10 witnesses; the storage-configuration
precondition (F-03), rolled-back-transaction exclusion, and fresh-process durability were not
covered, and win-x64/osx-arm64 did not run the C ABI suite at all. This commission closes those
gaps (D12–D16, D25). Symbol existence alone is not claimed as behavioural coverage: each export
above is tied to at least one positive or negative behavioural witness.

## §2 — NCRC-D07: Contract discrepancy and requirements register

| ID | Discrepancy | Authority | Severity (pre-fix) |
|---|---|---|---|
| DISC-1 | Enrollment durable-storage precondition (file-backed + WAL + lock) enforced by `database.zig:6186-6187` but **not documented** in the public header; the header documented only "writable, quiescent, unenrolled, no retained events". | header vs. implementation | Major (F-03 component) |
| DISC-2 | The storage-mode refusal was reported as PROTOCOL (-16) ("unknown or impossible; fail closed") although it is a known, deliberate, classifiable configuration refusal. | implementation vs. taxonomy intent | Major (F-03 component) |
| DISC-3 | UNSUPPORTED (-2) was declared in the public taxonomy and internal enum but **never returned** by any code path (dead classification). | header/enum vs. implementation | Major (enabled the F-03 fix) |
| DISC-4 | Direct public C ABI CDC qualification ran on linux-x64 only; win-x64/osx-arm64 built and ran the Zig/legacy suites but not the C ABI suite. | workflow vs. commission WP16 | Major (coverage-gap component) |
| DISC-5 | The C ABI suite hard-coded `/tmp` fixture paths, which are not portable to Windows runners. | test vs. platform matrix | Minor |
| DISC-6 | No witness covered rolled-back-transaction exclusion or fresh-process durability/recovery. | test vs. obligations WP09/WP11 | Major (coverage-gap component) |

**Requirements established by the governing contract (not invented):** the durable-storage
precondition is derived from the implementation's own deliberate guard and from the CDC bridge's
durable-identity design (the history identity "is what an anchor means across a reopen, a restore
or a clone", header). No in-memory CDC support is claimed or added; the contract is documented as
*requiring* durable storage and *refusing* unsupported configurations with a specific code.

## §3 — NCRC-D08: Contract reconciliation options and decision record

### Options considered (commission WP05)

| Option | Description | Assessment |
|---|---|---|
| **A** | Documentation-only clarification of the existing result | Necessary but **not sufficient**: PROTOCOL (-16) would remain the observable code for a correctable configuration problem, so consumer diagnosability — a core F-03 obligation — would stay unresolved. Cannot receive full F-03 closure credit alone. |
| **B** | Map to an existing, more appropriate public error classification | **Selected (combined with A).** UNSUPPORTED (-2) already exists in the public taxonomy and internal enum, is semantically correct ("a configuration this operation does not support"), and is currently dead. Wiring the storage-mode refusal to it requires **no new constant, no signature change, no layout change** — minimal ABI/behavioural surface. |
| **C** | Additive public error-taxonomy extension (e.g. a new `-17 UNSUPPORTED_STORAGE`) | Rejected: unnecessary because a suitable classification already exists (commission: "Prefer an existing semantically appropriate public error classification where one exists"). A new constant would enlarge the public ABI surface and the managed error map for no gain. |
| **D** | Additional diagnostic context without changing result codes | Rejected as the primary fix: the CDC domain has no diagnostic-context channel (bare `int32` returns); adding one would be a new export (ABI addition) and still would not fix the misleading -16. |
| **E** | Broader contract/implementation change (e.g. in-memory CDC support) | Rejected: out of authorized scope and contrary to commission §6.1 ("Do not introduce in-memory CDC support unless the authoritative native requirements explicitly establish that such support is already required"). The authoritative requirements describe durable-identity CDC; in-memory hosting is not required. |

### Decision

**Option B (primary) + Option A (complementary documentation).**

- `lattice_cdc_enroll_v1` maps the durable-storage precondition (`DatabaseError.InvalidArgument`,
  its only source in that path) to **UNSUPPORTED (-2)**.
- The public header documents (1) the durable-storage enrollment precondition and (2) the
  UNSUPPORTED vs. PROTOCOL distinction, reserving PROTOCOL (-16) for genuinely unclassifiable
  conditions.

### Justification against the WP05 criteria

- **Semantic correctness:** UNSUPPORTED (-2) means "configuration this operation does not
  support" — exactly the storage-mode refusal. PROTOCOL (-16) means "unknown; fail closed" —
  wrong for a known precondition.
- **Consumer diagnosability:** a consumer can now distinguish a correctable configuration problem
  (UNSUPPORTED) from an unrecoverable internal fault (PROTOCOL) and act (use file-backed storage).
- **Public ABI stability:** unchanged — no new/removed exports, no signature/layout/constant
  changes. Binary compatibility preserved.
- **Behavioural compatibility:** the externally observable result for an *unsupported enrollment
  configuration* changes from -16 to -2. This is an intentional, documented behavioural change,
  characterized in D18 and assessed for managed impact in D19/D20. All *supported* behaviours
  (file-backed enrollment, DISABLED, READ_ONLY, BUSY, GAP, etc.) are unchanged.
- **Existing managed error handling:** the managed mapper already recognises -2
  (`NativeCdcErrorMap.Map(-2) => Unsupported`); see D19/D20 for the consequence.
- **Implementation complexity:** minimal — one switch arm plus documentation.
- **Upstream suitability:** small, well-justified, uses an existing classification; suitable as a
  focused native error-contract correction (D28).
- **Existing S01/G01 qualification:** the qualified baseline is preserved; the change is on an
  isolated candidate and does not retroactively alter the baseline qualification (D26).
- **Original F-03 closure criteria:** documentation corrected **and** error specificity corrected
  (not documentation-only), satisfying the commission's requirement that a documentation-only
  change not receive full F-03 closure while diagnostic ambiguity remains.

### Least-disruptive-solution check

Option B is the least disruptive solution that actually satisfies the governing requirements:
it reuses an existing public classification, changes no ABI surface, and corrects both the
diagnosability and the documentation dimensions of F-03. Options C/D/E are more disruptive;
option A alone is insufficient.
