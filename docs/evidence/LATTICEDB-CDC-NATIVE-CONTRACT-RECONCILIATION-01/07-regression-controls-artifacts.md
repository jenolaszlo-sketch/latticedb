# 07 — Native Regression, Negative Controls, Local Execution and Artifact Provenance (NCRC-D21, D22, D23, D24)

## §1 — NCRC-D21: Native baseline regression results

### Hosted regression (authoritative, run `51017105375`, candidate `461d4e5`)

Each native job (`linux-x64`, `win-x64`, `osx-arm64`) runs the full G01 native qualification
recipe, which includes the regression suites. The fail-closed harness rejects any incomplete or
failing result, so a **success** conclusion means every required command and witness passed:

| Suite | linux-x64 | win-x64 | osx-arm64 |
|---|---|---|---|
| `zig fmt --check .` (format) | passed | passed | passed |
| CDC bridge Zig tests `g01-t01` (G01_T01_LEDGER, STALE_ANCHOR, TRIM_CUTS, MIXED_NET_EFFECTS, H1_ALLOCATIONS, H1_METADATA_SIZE, H1_EXACT_AND_OVER_CAPACITY) | passed | passed | passed |
| CDC history Zig tests `g01-h1` (G01_H1_ENROLLMENT_SYNC_CUTS, H1_ACKNOWLEDGED_COMMIT_REOPEN) | passed | passed | passed |
| Direct public C ABI suite (14 witnesses) | passed | passed | passed |
| Legacy `unit`, `library-unit`, `cli-args`, `cli-keys`, `cli-main`, `integration`, `crash`, `fuzz` | passed (adjudicated skips) | passed (adjudicated skips) | passed (adjudicated skips) |
| Mutation controls NC01–NC05 | passed (separate `mutations` job) | — | — |

The legacy regression logs and case inventories are sealed in the receipt artifacts
(`g01-1-linux-x64`, `g01-1-win-x64`): e.g. linux `integration.log` (59.5 KB) +
`integration-cases.json` (52.5 KB), `unit.log`/`unit-cases.json`, `crash.log`/`crash-cases.json`,
`fuzz.log`/`fuzz-cases.json`, `library-unit`, `cli-*`. Skips are bounded by the sealed adjudication
manifest `scripts/qualification/g01_legacy_skip_adjudication.json` and re-validated at aggregation.

### Baseline vs. corrected comparison

The baseline `684fd053` was qualified in S01/G01 against these same suites. The corrected candidate
passes the identical suites in run `51017105375` (linux-x64 and win-x64 completed success; the only
 behavioural delta is the documented F-03 enrollment result code, which no legacy or Zig CDC test
asserts as -16). **No regression of previously qualified native behaviour is detected.** Every
unexpected difference would have failed the closed recipe; none occurred on any of the three
platforms.

### Local regression (limitation)

A local re-execution of the native regression suite against both baseline and candidate was gated
by workstation resource admission (D23) and is therefore carried by the hosted runs above. This is
recorded as a limitation, not a PASS: no local regression claim is made.

## §2 — NCRC-D22: Negative-control discrimination report

The new qualification suite detects relevant defects. Controls and their discrimination:

| # | Control (commission WP15) | Defect-disabled expectation | Defect-enabled expectation | Evidence |
|---|---|---|---|---|
| NC-A | Original generic PROTOCOL (-16) masking | candidate returns UNSUPPORTED (-2); `C_ABI_in_memory_enrollment` passes | baseline returns PROTOCOL (-16); the same witness would fail | Baseline -16: predecessor executable witness matrix (run `50706661225`, all 3 platforms) + deterministic source mechanism (D05). Candidate -2: hosted `C_ABI_in_memory_enrollment`/`no_wal`/`no_lock` pass (run `51017105375`). |
| NC-B | Acceptance of an unsupported configuration | enroll refuses with -2 | if the precondition were removed, enroll would proceed (OK/corrupt) and the witness would fail | `C_ABI_in_memory_enrollment` asserts -2 **and** that tracking/anchors remain off after refusal; `C_ABI_no_wal_enrollment`, `C_ABI_no_lock_enrollment` likewise. |
| NC-C | Incorrect classification for another failure category | DISABLED/READ_ONLY/ARGUMENT/CORRUPT/SIZE/MISMATCH unchanged | a wrong mapping would fail the corresponding witness | `C_ABI_disabled_feed` (-3), `C_ABI_read_only_handle` (-13), `C_ABI_null_arguments` (-1), `C_ABI_enroll_and_identity` (-11), `C_ABI_limits` (-7), `C_ABI_anchor_and_verify` (-9) all pass unchanged. `mapDatabaseErrorCdc` was not modified. |
| NC-D | Missing CDC export / incorrect symbol availability | all 8 exports present, link + probe succeed | a missing export fails the link or the harness `probe()` | Harness `verify_asset`/`probe()` enumerate every header declaration and require each in the built library; `c-layout` witness compiled in every native job. |
| NC-E | Loss of a committed CDC event | ledger reads predict event counts | a lost event fails the ledger/recovery witnesses | `C_ABI_read_against_a_ledger` (independent wire decode + predicted counts), `C_ABI_RECOVERY` (committed transaction reads back after reopen). |
| NC-F | Incorrect capture of rolled-back changes | rolled-back txn contributes nothing | capturing it fails the rollback witness | `C_ABI_rollback_exclusion` (only the committed txn captured; rolled-back node consumes no sequence). |
| NC-G | Checkpoint / durable-state loss | committed state persists across close+reopen | loss fails the recovery witness | `C_ABI_RECOVERY` phase 2 reopens `create=false` and reads the committed transaction + EMPTY tail. |
| NC-H | Database recreation masquerading as recovery | reopen fails if the file was not persisted | silent recreation would not be caught by a `create=true` reopen | Recovery phase 2 opens with **`create=false`**; a missing/empty file fails the open rather than passing. |
| NC-I | Unintended native artifact selection | running library build-id == expected | a mismatched artifact fails `test_info` | `LATTICE_CDC_EXPECTED_BUILD_ID` asserted in `C_ABI_info`; harness also sets `LATTICE_CDC_EXPECTED_SHA256`. |
| NC-J | CDC wire/anchor logic defects (existing G01 controls) | mutated build fails the intended oracle | baseline build passes | Hosted `mutations` job NC01–NC05 (event drop, duplicate, anchor swap, boundary merge/split, stale accept) — **passed** in run `51017105375`. |

**Discrimination summary:** the F-03 correction is discriminated by NC-A/NC-B/NC-C (baseline -16 vs
candidate -2, with the unsupported-configuration and misclassification controls), the new
transactional and durability obligations by NC-E/NC-F/NC-G/NC-H, artifact binding by NC-I, and the
underlying CDC wire logic by the existing hosted mutation controls NC-J (NC01–NC05, passed).

> **Recorded limitation:** a single-commission *local* defect-injection re-run of the F-03 witness
> (revert the fix in a disposable copy, rebuild, observe -16) was not executed because local native
> builds were gated by workstation resource admission (D23). The discrimination rests on executable
> evidence from both sides — the predecessor's baseline (-16) witness matrix and this commission's
> candidate (-2) hosted witnesses — plus the deterministic source mechanism. This is recorded as a
> limitation, not silently omitted.

## §3 — NCRC-D23: Local execution and resource-admission record

### Workstation registration

- Workspace `LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01` registered with the workstation
  toolkit (type `Clone`, `canonicalRepository = D:\temp\LATTICEDB-CDC-READINESS-01T\checkout`,
  class `Ordinary`, budget: peakC 3 GiB, peakD 12 GiB, physical 1.5 GiB, commit 2 GiB,
  maxProcesses 8, timeout 7200 s, workers 4). State: Registered → Prepared.
- Toolkit health sampled before work: C: ~19.9 GiB free (policy `Restrict`), D: ~136 GiB free,
  physical RAM ~2.7–2.9 GiB free.

### Resource-admission outcome

- **Preflight repeatedly blocked local heavy execution** by physical-RAM headroom: the Ordinary
  admission floor requires `freeRAM ≥ physicalBytes + 1 GiB` (≈2.5 GiB). Free physical RAM sampled
  between ~1.1 GiB and ~2.25 GiB during the window (shared with the user's desktop and the
  parallel managed-assurance commission's processes). A transient C: projected-reserve block also
  occurred while a sibling workstation inspection run was active; it cleared when that run
  completed.
- **Consequence (per commission §14/§16):** local native builds and the full local regression suite
  were **not** executed; hosted qualification was used as the sanctioned fallback. This is recorded
  as a **limitation**, not a PASS. No local build/test success is claimed.

### Local checks that were performed (lightweight, within admission)

- `zig fmt --check` on the whole candidate tree: **passed** (exit 0).
- `zig cc -std=c11 -c -I include tests/cdc_abi.c`: **compiled to object** (validates the C suite
  and modified header compile; no library link).
- `python -m py_compile g01_hosted.py g01_gate.py`: **passed**; plus an internal-consistency check
  of `C_CASES`/`NATIVE_COMMANDS`/`expectations` (14 C cases, 25 native witnesses, consistent).
- Windows `zig cc` → DLL link/run mechanism validated on a minimal dynamic library (import-lib and
  direct-DLL link both resolved and ran), de-risking the hosted C ABI step.
- Zig toolchain archive `zig-x86_64-windows-0.16.0.zip` downloaded and verified against pinned
  SHA-256 `68659eb5...` before use.

### Parallel-commission resource coordination

No concurrent heavy native and managed workload was forced. The native candidate was built only in
the hosted runners; the shared workstation was not contended for a heavy local build that admission
would have blocked.

## §4 — NCRC-D24: Native artifact provenance and hash inventory

Candidate `461d4e5b1b2f4ffe40026e836589932d6994a627`, tree `1983bce870ea76ad6019f943fd866dfc21c8333d`,
repository `jenolaszlo-sketch/latticedb`, run `51017105375` (managed-cdc profile, `-Dmanaged-cdc=true`).

| RID | Profile | Library SHA-256 | Build-id (SHA-256 of build-input manifest) | Capabilities | C layout |
|---|---|---|---|---|---|
| linux-x64 | ReleaseSafe (managed-safe) | `4c29bb21758df5e4aeb28c4cb11bcc4148b640dc49084dce3f6b5a9de33d795e` | `66abdbb0f37eccb396fc42b3dfc319687488f0cdeb458c38d18fa4c6ca090181` | 127 (all 7 v1 bits) | passed |
| win-x64 | ReleaseSafe (managed-safe) | `3bc86ebd988ac79a8cf28ff3181970c72c8fd53a7b125b2457160f2c5c9169a5` | `a7f2566b1471db4f149c7df1658292eb7601da5aa31dade858d7a84f4d099e54` | 127 | passed |
| osx-arm64 | ReleaseSafe (managed-safe) | `9f2d33ee5218ce89cfc5ca31865092a76c00c35b1f621fcb03c53f92e65874e8` | `3701c6f56242be3a43df77f35a75157ef453490a3b79f2fee23c10470f9e3d8a` | 127 (all 7 v1 bits) | passed |

- **Baseline header SHA-256** `684fd053`: `c26921a3c0a7c73172b12ef60989b9fe5f8971802ca6d84a89f4db424298e1db`.
- **Candidate header SHA-256** `461d4e5`: `DFCD9B1FBF3B43B368A681B6FD9C10B246C2C61BD857812BFD4DEED7207A9F67`
  (comment-only change; declaration surface identical).
- **Build manifest binding:** each library's `build-input.json` records the commit, tree, Zig
  version (0.16.0), target, flags (`-Dmanaged-cdc=true`), header/license SHA-256, compiler SHA-256,
  archive digest and recipe SHA-256; the build-id is the SHA-256 of that manifest, and the library
  embeds it (asserted at run time by `test_info` against `LATTICE_CDC_EXPECTED_BUILD_ID`). This
  binds each tested artifact to the exact source revision and build inputs.
- **Runtime loading proof:** the C ABI suite's `C_ABI_info` witness asserts the loaded library's
  embedded build-id equals the expected build-id, so the receipt proves which artifact each
  platform executed (not merely that a build succeeded).
