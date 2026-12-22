# 05 — Direct Public C ABI CDC Test Infrastructure, Coverage and Witnesses (NCRC-D12, D13, D14, D15, D16)

## §1 — NCRC-D12: Direct C ABI CDC test infrastructure

### The suite

`tests/cdc_abi.c` is a C11 consumer program that:

1. **Includes the public native header** (`#include "lattice.h"`) — it consumes only the public
   contract.
2. **Compiles against the public interface** with `-std=c11 -I include`.
3. **Links to the intended native library** — in each native qualification job it is linked
   against that job's own managed-cdc shared asset (`zig cc ... tests/cdc_abi.c -o cdc-abi
   <library>`), and the library is copied next to the test binary so the runtime resolves the
   exact artifact built for that platform.
4. **Exercises the exported CDC symbols directly** — all eight `lattice_cdc_*_v1` functions are
   called through their public declarations.
5. **Does not bypass the public boundary** — no internal Zig or C implementation function is
   called; the suite uses only `lattice.h` declarations plus the graph/open/transaction calls a
   real consumer needs to produce committed data.
6. **Verifies actual return codes and observable state** — each witness asserts the CDC result
   code and the resulting observable state (status fields, anchor bytes, decoded event frames).
   The wire layout is decoded independently of the encoder that produced it.
7. **Identifies the native artifact actually loaded** — `test_info` asserts the running library's
   embedded build id equals `LATTICE_CDC_EXPECTED_BUILD_ID` (the SHA-256 of the build-input
   manifest), and the harness additionally sets `LATTICE_CDC_EXPECTED_SHA256`. A mismatch fails
   the suite, so the receipt proves which artifact was loaded.
8. **Supports reproducible execution across the platform matrix** — fixtures honour
   `LATTICE_CDC_TEST_DIR` (set by the harness to the runner's owned scratch), falling back to
   `%TEMP%`/`TEMP` on Windows and `/tmp` on POSIX; every fixture is removed afterwards.

### Integration into the existing native test infrastructure

The suite is integrated into the existing G01 native qualification harness
(`scripts/qualification/g01_hosted.py`), not a parallel system:

- **Before:** the suite ran only in the `cabi` *bindings* cell (linux-x64, against the linux
  asset), with 10 witnesses.
- **After:** each **native** job (`linux-x64`, `win-x64`, `osx-arm64`) compiles and runs the suite
  against **its own** managed asset via new commands `cabi-compile`, `cabi-run`,
  `cabi-recovery-create`, `cabi-recovery-verify`; the `cabi` bindings cell is retained unchanged.
  `NATIVE_COMMANDS`, `expectations` and `replay_primary` were extended consistently so the
  fail-closed receipt verification requires the new commands and witnesses.

This closes the platform gap (DISC-4): the C ABI suite now executes on every mandatory platform
against the artifact that platform produced, rather than only on linux.

### Existing coverage verified, not duplicated

The 10 pre-existing witnesses (`info`, `managed_fresh_default`, `null_arguments`,
`enroll_and_identity`, `read_against_a_ledger`, `limits`, `anchor_and_verify`, `audit_and_trim`,
`disabled_feed`, `read_only_handle`) were independently verified (they pass unchanged) and
extended rather than replaced. The new witnesses add the obligations that were not covered.

## §2 — NCRC-D13: Public CDC export-to-witness coverage matrix

| Export | Positive witness | Negative / boundary witness | Covered on |
|---|---|---|---|
| `lattice_cdc_info_v1` | `C_ABI_info` (capability bits, build id) | (library-level; absent-bridge refusal covered by python witness `test_a_library_without_the_bridge_is_refused`) | linux, win, osx-arm64 |
| `lattice_cdc_enroll_v1` | `C_ABI_enroll_and_identity` | `C_ABI_in_memory_enrollment`, `C_ABI_no_wal_enrollment`, `C_ABI_no_lock_enrollment`, `C_ABI_disabled_feed`, `C_ABI_read_only_handle`, `C_ABI_null_arguments` | linux, win, osx-arm64 |
| `lattice_cdc_status_v1` | `C_ABI_enroll_and_identity` (post-enroll fields) | `C_ABI_in_memory_enrollment` (unenrolled after refusal), `C_ABI_null_arguments` | linux, win, osx-arm64 |
| `lattice_cdc_anchor_v1` | `C_ABI_anchor_and_verify` | `C_ABI_null_arguments` (NONE below floor) | linux, win, osx-arm64 |
| `lattice_cdc_audit_v1` | `C_ABI_audit_and_trim` (intact OK) | `C_ABI_audit_and_trim` (GAP after cut), `C_ABI_null_arguments` | linux, win, osx-arm64 |
| `lattice_cdc_verify_v1` | `C_ABI_anchor_and_verify` (valid boundary) | `C_ABI_enroll_and_identity` (foreign history), `C_ABI_anchor_and_verify` (flipped digest, foreign version), `C_ABI_null_arguments` | linux, win, osx-arm64 |
| `lattice_cdc_read_v1` | `C_ABI_read_against_a_ledger` (one committed txn) | `C_ABI_limits` (SIZE bounds), `C_ABI_enroll_and_identity` (EMPTY tail), `C_ABI_null_arguments` | linux, win, osx-arm64 |
| `lattice_cdc_trim_v1` | `C_ABI_audit_and_trim` (removed N) | `C_ABI_read_only_handle` (READ_ONLY), `C_ABI_null_arguments` (zeroed output) | linux, win, osx-arm64 |

Every export is tied to at least one behavioural witness. Symbol existence is not counted as
coverage; a function invoked once without asserting its contract is not counted (each witness
asserts result code **and** observable state).

## §3 — NCRC-D14: Positive behavioural witness evidence

Executed in hosted run `51017105375` (candidate `461d4e5`) on **all three mandatory platforms**.
Receipt logs captured from the `g01-1-linux-x64`, `g01-1-win-x64` and `g01-2-osx-arm64` artifacts
(full matrix in D25). The `cabi-run.log` is substantively identical on linux-x64, win-x64 and
osx-arm64:

```
cdc_abi: exercising the v1 C ABI against isolated fixtures
G01_PASS C_ABI_info
G01_PASS C_ABI_managed_fresh_default
G01_PASS C_ABI_null_arguments
G01_PASS C_ABI_enroll_and_identity
G01_PASS C_ABI_read_against_a_ledger
G01_PASS C_ABI_limits
G01_PASS C_ABI_anchor_and_verify
G01_PASS C_ABI_audit_and_trim
G01_PASS C_ABI_disabled_feed
G01_PASS C_ABI_read_only_handle
G01_PASS C_ABI_in_memory_enrollment
G01_PASS C_ABI_no_wal_enrollment
G01_PASS C_ABI_no_lock_enrollment
G01_PASS C_ABI_rollback_exclusion
cdc_abi: 258 checks, 0 failures
cdc_abi: PASS
```

The `result.json` witness map for the linux cell records `ABI = passed`,
`C_ABI_RECOVERY = passed`, and all fourteen `C_ABI_*` witnesses `= passed`.

**Positive obligations covered** (commission WP09): valid file-backed creation/initialisation
(`enroll_and_identity`, `managed_fresh_default`); successful enrollment; committed change capture
(`read_against_a_ledger` — one complete committed transaction per read, ledger-predicted event
counts); event contents and ordering (independent wire decode, consecutive sequences, anchor
ranges); subscription/consumer operations (origin and exact-anchor tokens); event iteration /
retrieval (cursor advanced by the returned anchor, never by internal knowledge); checkpoint
creation/persistence and consumer resumption (audit/trim + recover-verify); transaction rollback
semantics (`rollback_exclusion`); resource release and database closure/reopening
(`enroll_and_identity` reopen); continued CDC availability after reopening (recovery witness);
lifecycle operations.

Expected results were specified independently of the implementation: the ledger witness predicts
event counts from the operations it performs and decodes the wire format from the public header
layout, not from the encoder.

## §4 — NCRC-D15: Negative and configuration-boundary witness evidence

| Witness | Condition | Asserted | Result |
|---|---|---|---|
| `C_ABI_in_memory_enrollment` | `:memory:` + retention ALL | enroll → `-2 UNSUPPORTED`; status still readable; tracking/anchors remain off | pass (linux, win) |
| `C_ABI_no_wal_enrollment` | file-backed, `enable_wal=false` | enroll → `-2 UNSUPPORTED` | pass (linux, win) |
| `C_ABI_no_lock_enrollment` | file-backed, `lock=false` | enroll → `-2 UNSUPPORTED` | pass (linux, win) |
| `C_ABI_disabled_feed` | retention OFF | enroll → `-3 DISABLED`; status reports OFF; verify/audit → DISABLED | pass |
| `C_ABI_read_only_handle` | read-only open | enroll → `-13 READ_ONLY`; trim → `-13`, output zeroed | pass |
| `C_ABI_null_arguments` | null db/token across all 8 exports | `-1 ARGUMENT`; rejected status/anchor preserve caller buffers; rejected read/trim zero scalar outputs | pass |
| `C_ABI_limits` | read bounds | `max_events` 0 / 65537, `capacity` 127 / 67108865, ceiling below txn count → `-7 SIZE`, `used` zero, cursor unchanged; ceiling at count → OK | pass |
| `C_ABI_enroll_and_identity` | all-zero identity; foreign identity | zero → `-11 CORRUPT`; foreign → refused (non-OK) | pass |
| `C_ABI_anchor_and_verify` | flipped digest; foreign anchor version; mislabelled anchor | `-9 MISMATCH` / non-OK | pass |

No witness deliberately invokes undefined behaviour and treats a process failure as a valid API
result: every negative witness asserts a **predictable** result code established by the reconciled
public contract. The corrected UNSUPPORTED classification is confirmed not to reclassify unrelated
failures (D11 §3): DISABLED, READ_ONLY, ARGUMENT, CORRUPT, SIZE, MISMATCH are unchanged and
independently witnessed.

## §5 — NCRC-D16: Native durability and recovery evidence

### Fresh-process recovery witness (two-phase, separate processes)

`tests/cdc_abi.c` exposes `recover-create <path>` and `recover-verify <path>` modes, invoked by
the harness as **two separate process executions**:

- **Phase 1 (`cabi-recovery-create`):** creates and enrolls a file-backed database (retention
  ALL), commits one transaction of two node events, and closes (sync + checkpoint). Prints
  `CDC_RECOVERY_CREATE_OK <path>`.
- **Phase 2 (`cabi-recovery-verify`, a fresh process):** reopens with **`create=false`** — so a
  database that was not persisted fails the open rather than being silently recreated — and
  verifies, **without re-enrolling**: status reports boundary tracking + anchors enrolled; the
  durable history identity matches; the committed transaction reads back as exactly 2 events; the
  tail reads EMPTY. Prints `CDC_RECOVERY_VERIFY_OK`.

### Executed evidence (hosted run `51017105375`)

- linux-x64 `cabi-recovery-create.log`: `CDC_RECOVERY_CREATE_OK /home/runner/work/_temp/g01-51017105375-1/work/cabi/cdc_abi_recovery.ltdb`
- linux-x64 `cabi-recovery-verify.log`: `CDC_RECOVERY_VERIFY_OK`
- win-x64 `cabi-recovery-create.log`: `CDC_RECOVERY_CREATE_OK D:\a\_temp\g01-51017105375-1\work\cabi\cdc_abi_recovery.ltdb` (Windows path — confirms portable scratch)
- win-x64 `cabi-recovery-verify.log`: `CDC_RECOVERY_VERIFY_OK`
- osx-arm64 `cabi-recovery-create.log`: `CDC_RECOVERY_CREATE_OK /Users/runner/work/_temp/g01-51017105375-2/work/cabi/cdc_abi_recovery.ltdb` (macOS path)
- osx-arm64 `cabi-recovery-verify.log`: `CDC_RECOVERY_VERIFY_OK`
- Receipt witness `C_ABI_RECOVERY = passed` on the linux-x64, win-x64 and osx-arm64 cells.

### Why the recovery evidence cannot be explained by an artefact

- **No fixture reseeding / accidental creation:** phase 2 opens with `create=false`; a missing or
  empty file fails the open.
- **No retained process memory:** phase 2 is a separate OS process; nothing phase 1 allocated is
  reachable.
- **No reuse of an open handle:** phase 1 closes the database (sync + checkpoint WAL truncate)
  before the process exits.
- **No re-enrollment masking a persistence failure:** phase 2 never calls enroll; it asserts the
  enrollment flags and durable identity are already present after reopen.
- **Isolated path + deterministic cleanup:** the fixture uses a unique path under the runner's
  owned scratch and removes `<path>`, `<path>-wal`, `<path>-journal` afterwards.

### Scope limit

This witness proves **process-interruption-style** durability (close, new process, reopen). It does
**not** claim crash or power-loss durability, which the governing requirements do not qualify here
and which would require dedicated crash/power-loss evidence (the native `tests/crash/` suite covers
process-interruption recovery for the changefeed, not power loss).

### Rollback exclusion (transactional durability)

`C_ABI_rollback_exclusion` (pass, linux/win): a committed transaction is captured whole; a
subsequent rolled-back transaction contributes **no** event and consumes **no** sequence; the next
commit continues the sequence. This establishes that rolled-back changes are correctly excluded
from durable CDC state.
