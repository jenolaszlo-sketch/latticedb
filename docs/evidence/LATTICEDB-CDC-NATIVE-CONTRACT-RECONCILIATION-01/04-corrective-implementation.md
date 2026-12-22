# 04 — Corrective Implementation, Header/Documentation Changes and Error-Classification Matrix (NCRC-D09, D10, D11)

## §1 — NCRC-D09: Corrective implementation change register

Every change on the corrective branch is mapped to a confirmed finding or governing obligation.
Production changes (native library behaviour / public contract) are separated from qualification
-infrastructure changes (tests, harness, workflow).

### Production changes (native library)

| # | File | Change | Maps to | Commit |
|---|---|---|---|---|
| P1 | `src/api/c_api.zig` | `lattice_cdc_enroll_v1`: added explicit `error.InvalidArgument => return CdcResult.unsupported.code()` arm before the `else => mapDatabaseErrorCdc` fallthrough, with a comment recording that `InvalidArgument` is the storage-layer precondition and its only source in this path. | F-03 / DISC-2 / DISC-3 (root cause D05 §2.3) | `8829c1a` |
| P2 | `src/api/c_api.zig` | `lattice_cdc_enroll_v1` doc comment: documented the durable-storage enrollment precondition and the UNSUPPORTED reporting. | F-03 / DISC-1 | `8829c1a` |
| P3 | `include/lattice.h` | CDC result-code block: added the UNSUPPORTED (-2) vs PROTOCOL (-16) distinction ("a known precondition refusal is never reported as PROTOCOL"). | F-03 / DISC-2 | `8829c1a` |
| P4 | `include/lattice.h` | `lattice_cdc_enroll_v1` doc comment: documented the durable-storage precondition (file-backed + WAL + lock) and the UNSUPPORTED (-2) refusal for unsupported configurations. | F-03 / DISC-1 | `8829c1a` |

**Production-change scope discipline:** no other production file was modified. No export,
signature, structure layout, numeric error constant or persistence-format change. The only
behavioural change is the externally observable result code for an unsupported enrollment storage
configuration (-16 → -2), which is the intent of F-03. `mapDatabaseErrorCdc` was deliberately
**not** changed (that would have altered other CDC functions' mapping); the fix is scoped to the
enrollment boundary where `InvalidArgument` is unambiguous.

### Qualification-infrastructure changes

| # | File | Change | Maps to | Commit |
|---|---|---|---|---|
| Q1 | `tests/cdc_abi.c` | Added `test_in_memory_enrollment`, `test_no_wal_enrollment`, `test_no_lock_enrollment` (UNSUPPORTED witnesses). | F-03 closure / WP09-WP10 | `461d4e5` |
| Q2 | `tests/cdc_abi.c` | Added `test_rollback_exclusion` (rolled-back transaction contributes no event/sequence). | WP09 transactional semantics | `461d4e5` |
| Q3 | `tests/cdc_abi.c` | Added fresh-process recovery witness (`recover-create` / `recover-verify` two-phase modes). | WP11 durability/recovery | `461d4e5` |
| Q4 | `tests/cdc_abi.c` | Portable scratch directory (`LATTICE_CDC_TEST_DIR` / `%TEMP%` / `/tmp`). | DISC-5 / WP08 platform matrix | `461d4e5` |
| Q5 | `scripts/qualification/g01_hosted.py` | `C_CASES` extended with the 4 new witnesses. | WP08 / DISC-6 | `461d4e5` |
| Q6 | `scripts/qualification/g01_hosted.py` | `run_native`: added `cabi-compile`, `cabi-run`, `cabi-recovery-create`, `cabi-recovery-verify` so the C ABI suite runs inside each native job against that job's own managed asset. | DISC-4 / WP08 / WP16 | `461d4e5` |
| Q7 | `scripts/qualification/g01_hosted.py` | `NATIVE_COMMANDS`, `expectations` (native witnesses), `replay_primary` extended consistently for the new commands/witnesses. | WP08 fail-closed integrity | `461d4e5` |
| Q8 | `.github/workflows/cdc-qualification.yml` | Added the corrective branch to the push triggers and `workflow_dispatch`, so qualification runs on the isolated candidate without touching the baseline branch triggers. | WP16 | `461d4e5` |

**No unrelated refactoring** was performed. The existing 10 C ABI witnesses, the Zig CDC tests
(`g01-t01`, `g01-h1`), the legacy regression suites, the bindings cells and the mutation controls
(NC01–NC05) are unchanged.

## §2 — NCRC-D10: Public header and documentation change report

### `include/lattice.h` (the authoritative public contract)

Two documentation-only additions; **no declaration, parameter, return type, structure layout or
numeric constant was changed**:

1. **Result-code block** — added after the code table:
   > UNSUPPORTED (-2) reports a configuration or option this operation does not support (for
   > enrollment, a database storage mode the bridge cannot host), so a caller can correct it.
   > PROTOCOL (-16) is reserved for a condition the library cannot otherwise classify; it fails
   > closed and carries no configuration guidance. A known precondition refusal is never reported
   > as PROTOCOL.

2. **`lattice_cdc_enroll_v1` comment** — added:
   > Enrollment also requires a durable storage configuration: the database must be file-backed,
   > its write-ahead log must exist, and its page manager must hold the file lock. An in-memory
   > database, one opened without a WAL, or one whose lock is not held cannot host the bridge, and
   > enrollment reports UNSUPPORTED (-2) for such a configuration. That is a configuration refusal,
   > not a protocol failure and not a silent no-op: the database is left unenrolled and no output
   > is consumed.

### Consistency verification

- **Public header ↔ implementation:** the header now documents the durable-storage precondition
  that `database.zig:6186-6187` enforces, and the UNSUPPORTED (-2) result that `c_api.zig` now
  returns. The previously dead UNSUPPORTED classification is now live and documented.
- **Header encoding:** the candidate header remains pure ASCII (verified; the baseline was ASCII
  and the additions introduce no non-ASCII bytes).
- **Header ABI neutrality:** the additions are inside `/* ... */` comment blocks. No `typedef`,
  function declaration, macro, enum value or struct field was altered. The `lattice.h` declaration
  surface (function signatures, `lattice_open_options_v5`, `LATTICE_OPEN_OPTIONS_V5_DEFAULT`,
  result-code numeric values) is byte-for-byte equivalent in meaning; only comment text changed.
  This is confirmed by the ABI compatibility analysis (D17) and by the unchanged C layout witness
  (`tests/g01_abi_layout.c`, compiled in every native job — `c-layout: passed`).
- **README / examples / native tests:** the changefeed/CDC design note
  (`docs/transaction_changefeed.md`) and release notes describe the Zig-level changefeed and the
  CDC bridge lineage; the enrollment storage precondition is a C-bridge contract detail now
  documented in the authoritative public header. No example or test asserted the old PROTOCOL (-16)
  behaviour for an unsupported enrollment configuration, so no example/test documentation update
  was required beyond the witnesses added (Q1–Q4). The managed-side documentation consequence is
  recorded in D19 (the managed XML doc and witness expectation reference PROTOCOL (-16)).

### What is deliberately NOT claimed

Per commission §6.1/§7 WP07, the documentation does **not** imply: in-memory CDC support (none
exists); stronger ordering guarantees than implemented; exactly-once delivery without evidence;
power-loss durability without qualification; or unsupported concurrency guarantees. It documents
only the durable-storage requirement, the UNSUPPORTED refusal, and the existing documented
guarantees.

## §3 — NCRC-D11: Native error classification witness matrix

The corrected enrollment error classification, with the witness that establishes each outcome
(direct public C ABI, `tests/cdc_abi.c`):

| Enrollment condition | Result code | Meaning | Witness | Baseline (pre-fix) | Candidate (post-fix) |
|---|---|---|---|---|---|
| Valid file-backed, WAL, lock, retention on, unenrolled | `0 OK` | enrolled | `C_ABI_enroll_and_identity` | `0` | `0` (unchanged) |
| Same identity re-enrolled | `0 OK` | idempotent | `C_ABI_enroll_and_identity` | `0` | `0` (unchanged) |
| **In-memory database** | **`-2 UNSUPPORTED`** | storage mode not hostable | `C_ABI_in_memory_enrollment` | `-16 PROTOCOL` | **`-2`** |
| **File-backed, WAL disabled** | **`-2 UNSUPPORTED`** | no durable log | `C_ABI_no_wal_enrollment` | `-16 PROTOCOL` | **`-2`** |
| **File-backed, lock not held** | **`-2 UNSUPPORTED`** | no exclusivity | `C_ABI_no_lock_enrollment` | `-16 PROTOCOL` | **`-2`** |
| Retention OFF | `-3 DISABLED` | feed disabled | `C_ABI_disabled_feed` | `-3` | `-3` (unchanged) |
| Read-only handle | `-13 READ_ONLY` | not writable | `C_ABI_read_only_handle` | `-13` | `-13` (unchanged) |
| Null database / null history | `-1 ARGUMENT` | bad argument | `C_ABI_null_arguments` | `-1` | `-1` (unchanged) |
| All-zero history identity | `-11 CORRUPT` | zero refused | `C_ABI_enroll_and_identity` | `-11` | `-11` (unchanged) |
| Foreign identity | refused (non-OK) | not replaced | `C_ABI_enroll_and_identity` | non-OK | non-OK (unchanged) |

**Reclassification-safety check (commission WP10):** the fix adds a single enumerated arm for
`DatabaseError.InvalidArgument` at the enrollment boundary. It does **not** touch
`mapDatabaseErrorCdc`, so no *other* failure category is reclassified. The other enrollment
outcomes (DISABLED, READ_ONLY, ARGUMENT, CORRUPT, BUSY, GAP, MISMATCH, IO, MEMORY) are produced by
different internal errors and different mapping arms, all unchanged and all re-witnessed above.
The negative controls (D22) include a defect-injection control that reverts the fix and confirms
the witness discriminates (-16 reappears), and a misclassification control that confirms an
unsupported configuration is not folded into ARGUMENT or PROTOCOL.
