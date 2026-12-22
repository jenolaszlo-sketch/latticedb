# 09 — S01/G01 Reconciliation, Closure Assessment, Upstream Readiness and Findings (NCRC-D26, D27, D28, D29)

## §1 — NCRC-D26: Original S01/G01 acceptance reconciliation

### Authoritative original requirements recovered

The S01/G01 native acceptance requirement is embodied in the native repository's own qualification
instrumentation, which is authoritative and was recovered this commission:

- `scripts/qualification/g01_gate.py` — fail-closed cell receipts (`Cell`, `verify_cell`,
  `named_passes`): a cell passes only if every required command exited 0 and every required witness
  is present and passed.
- `scripts/qualification/g01_hosted.py` — the hosted recipe: per-RID Zig 0.16.0 build (pinned
  archive digests), `zig fmt --check`, managed-cdc shared build (ReleaseSafe + ReleaseFast +
  repeat-build determinism), C layout witness, export probe, CDC Zig tests `g01-t01`/`g01-h1`,
  legacy regression suites (adjudicated skips), bindings cells, mutation controls NC01–NC05, and a
  cross-attempt `aggregate` reconciliation.
- `.github/workflows/cdc-qualification.yml` — the three-platform matrix + controls + mutations +
  aggregate, triggered on the qualified branch(es).
- The qualified baseline `684fd053` satisfies this requirement (S01/G01 qualification; pinned by
  `LatticeDBSharp\native\upstream.json` with header SHA-256 `c26921a3…`).

### Obligations affected by the corrected candidate

| Affected obligation | Nature of change | Previous evidence transfers? | Required evidence | Status |
|---|---|---|---|---|
| Enroll error contract | F-03: unsupported storage configuration now UNSUPPORTED (-2) instead of PROTOCOL (-16) | No — this is the changed behaviour | Direct public C ABI witnesses for the new code + regression that no supported outcome changed | Done: `C_ABI_in_memory/no_wal/no_lock_enrollment` pass on all 3 platforms; DISABLED/READ_ONLY/etc. re-witnessed unchanged |
| Public C ABI platform coverage | C ABI suite now runs in each native job (was linux-only bindings cell) | No — coverage extended | C ABI suite executed on linux-x64, win-x64, osx-arm64 | Done: run `51017105375`, all 3 platforms, 14 witnesses each |
| Qualification recipe | `g01_hosted.py` extended (new commands/witnesses); workflow trigger added | Recipe change → new build manifest (recipe SHA-256) → new build-id | Candidate re-qualified under the extended recipe | Done: candidate build-ids bind to the extended recipe; aggregate accepted |
| All other S01/G01 behaviour | Unchanged | **Yes** — same regression suites | Candidate passes the identical suites | Done: t01/h1 + legacy suites pass on all 3 platforms |

### Qualification identities kept distinct (commission §7 WP18)

- **Original qualified baseline:** `684fd053` — remains S01/G01 qualified; **not** modified.
- **Corrected experimental native candidate:** `461d4e5` — a *new* artifact; its qualification is
  run `51017105375` (success, all 3 platforms). It is **not** retroactively "S01/G01 qualified";
  the original qualification is not transferred to it.
- **Native corrective implementer qualification:** established by this commission (the candidate is
  coherent, documented, directly verifiable through the public C ABI, regression-clean and
  ABI-compatible). This is implementer qualification, **not** independent assurance.
- **Independent native qualification:** **not** performed by this implementer commission; it is the
  proposed `LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01`.
- **Managed/native interoperability qualification:** not performed here; the managed compatibility
  implication is characterized (D19) and the experimental run is deferred (D20). It is the proposed
  `LATTICEDBSHARP-CDC-MANAGED-NATIVE-COMPATIBILITY-QUALIFICATION-01`.
- **Formal adoption authority:** not held by this commission; adoption is withheld (D32, AD-2).

The original S01/G01 qualification remains valid for its original revision and has **not** been
retroactively transferred to the changed artifact.

## §2 — NCRC-D27: F-03 and public C ABI coverage-gap closure assessment

### §2.1 F-03 closure (commission §10.1)

| Criterion | Met? | Evidence |
|---|---|---|
| Original behaviour reproduced or conclusively established | **Yes** | Deterministic source mechanism re-derived independently (D05); predecessor executable baseline witness matrix (run `50706661225`, -16 on all 3 platforms); corrected-candidate executable witnesses (D04). Local baseline re-run gated by resource admission — recorded limitation (D04 §1.4, D23). |
| Underlying native cause identified | **Yes** | D05: `database.zig:6186-6187` precondition → `DatabaseError.InvalidArgument` → unmapped in `mapDatabaseErrorCdc` → `else => .protocol`; UNSUPPORTED (-2) declared but dead. |
| Public enrollment preconditions accurately documented | **Yes** | D10: header documents the durable-storage precondition (file-backed + WAL + lock). |
| Selected native error behaviour justified by the governing contract | **Yes** | D08: Option B (existing UNSUPPORTED (-2)) chosen as the least-disruptive semantically-correct classification. |
| Direct public C ABI witnesses establish the corrected behaviour | **Yes** | `C_ABI_in_memory_enrollment`, `C_ABI_no_wal_enrollment`, `C_ABI_no_lock_enrollment` pass through the public header + linked library on all 3 platforms (D14, D25). |
| Negative controls demonstrate discriminatory capability | **Yes** | D22 NC-A/NC-B/NC-C + hosted mutations NC01–NC05. |
| Existing supported native behaviour remains intact | **Yes** | Full regression (t01/h1 + legacy) passes on all 3 platforms; all non-storage enrollment outcomes re-witnessed unchanged (D11, D21). |
| Error-mapping regressions assessed | **Yes** | D11 §3: `mapDatabaseErrorCdc` untouched; only the enrollment-boundary `InvalidArgument` arm added; other categories unchanged and witnessed. |
| Consumer compatibility implications documented | **Yes** | D18/D19/D20: -16 → -2 for unsupported enrollment; managed mapper handles -2; managed witness expectation is an adoption obligation (AD-2). |

**F-03 disposition: CLOSED.** Both components are resolved — the undocumented preconditions are
now documented, and the error specificity is corrected (not documentation-only). The residual
managed-adaptation obligation (D19/D32) is an *adoption* consequence, not an F-03 native defect.

### §2.2 Public CDC C ABI coverage-gap closure (commission §10.2)

| Criterion | Met? | Evidence |
|---|---|---|
| Full relevant public CDC export inventory established | **Yes** | D06: all 8 `lattice_cdc_*_v1` exports inventoried (symbol, declaration, contracts, outcomes, coverage). |
| Direct public C ABI witnesses exercise the applicable exported functions | **Yes** | All 8 exports tied to ≥1 behavioural witness through the public header + linked library (D13). |
| Positive and negative behaviours covered | **Yes** | D14 (positive), D15 (negative/boundary). |
| Required lifecycle, transactional and durability semantics exercised | **Yes** | enroll/status/anchor/audit/verify/read/trim lifecycle; `rollback_exclusion` (transactional); fresh-process recovery (durability) — D14, D16. |
| Coverage traceable to authoritative requirements | **Yes** | D13 matrix; witnesses derived from the public header contract, not implementation internals. |
| Mandatory platforms executed the applicable tests | **Yes** | linux-x64, win-x64, osx-arm64 all executed the 14-witness suite (D25, run `51017105375`). |
| Exclusions explicit and justified | **Yes** | See §2.3 exclusions. |
| Test artifacts prove which native library was loaded | **Yes** | `C_ABI_info` asserts the embedded build-id == `LATTICE_CDC_EXPECTED_BUILD_ID`; per-platform build-ids recorded (D24, D25). |

**Coverage-gap disposition: CLOSED.** Symbol existence is not counted as coverage; each export is
tied to behavioural witnesses with asserted result codes and observable state.

### §2.3 Explicit exclusions (justified)

- **In-memory CDC support:** not implemented and not claimed; the contract *requires* durable
  storage and refuses unsupported configurations (commission §6.1).
- **Power-loss / crash durability:** not claimed; the recovery witness covers close→new-process→
  reopen durability, not power loss (D16). The native `tests/crash/` suite covers
  process-interruption recovery for the changefeed, which is outside this commission's change.
- **Exactly-once delivery, store lineage, snapshot coordination, replication:** outside the CDC
  bridge v1 contract (consistent with upstream issue #25 scope notes).
- **Local re-execution of the full native suite and a dedicated local F-03 defect injection:**
  gated by workstation resource admission; carried by hosted qualification (recorded limitations,
  D21/D22/D23), not silently omitted.

## §3 — NCRC-D28: Upstream contribution readiness proposal (prepared, NOT submitted)

### Overlap analysis with existing upstream contributions

- **Issue #25** (open, owner-authored): "Proposal: transaction-consistent changefeed batches and
  durable resume anchors" — a Zig-level reader/anchor design proposal.
- **PR #26** (open, base `main`, head `contrib/durable-changefeed-anchors`): "stream: add
  transaction-aware changefeed reads and durable anchors" — implements the **Zig-level** API
  (`enableChangeTransactions`, `enableChangefeedAnchors`, `readChangeTransaction`,
  `readChangefeedAnchor`, `changefeedAnchorStatus`). Its changed files are `docs/
  transaction_changefeed.md`, `src/storage/database.zig`, `src/storage/recovery.zig`,
  `src/stream/changefeed.zig`, `src/transaction/wal_payload.zig` and Zig tests. It explicitly
  states it keeps "the C and language binding surfaces unchanged."
- **Upstream `include/lattice.h` contains zero `lattice_cdc` references** (verified this
  commission against `jeffhajewski/latticedb` default branch). The versioned C CDC bridge
  (`lattice_cdc_*_v1`) is a **fork-only** addition on `cdc/v1-*` branches, built for the managed
  LatticeDBSharp product.
- No other open upstream CDC PR exists (the only other open upstream PR is #10, Java API docs).

**Conclusion:** this commission's work does **not** overlap PR #26's content. PR #26 is the Zig-level
anchor API; this commission corrects and qualifies the **C** CDC bridge's enrollment error contract
and adds direct C ABI tests. They are related by feature lineage (the C bridge sits on the
changefeed/anchor foundation PR #26 proposes) but touch disjoint surfaces.

### The blocking dependency for upstream contribution

The F-03 correction (`src/api/c_api.zig` enrollment mapping + `include/lattice.h` documentation) and
the C ABI test extension (`tests/cdc_abi.c`) apply to the **C CDC bridge**, which does not exist
upstream. They therefore cannot be submitted as a standalone upstream contribution against the
current upstream `main`; they presuppose the C CDC bridge being contributed upstream first.

### Proposed contribution boundary and recommendation

- **Recommendation:** prepare a **single, narrowly scoped combined contribution** —
  "CDC bridge: report unsupported enrollment storage configuration as UNSUPPORTED and qualify the
  public C ABI" — comprising (a) the `c_api.zig` enrollment mapping correction, (b) the
  `lattice.h` documentation, and (c) the `cdc_abi.c` witness extension. Submit it **as part of, or
  immediately after,** a contribution of the C CDC bridge itself, and **only if** the upstream
  maintainer accepts the C bridge surface (PR #26 currently keeps C surfaces unchanged, so the
  maintainer's direction on a C bridge is a prerequisite).
- **Do not** submit now; **do not** open or modify any upstream issue or PR (commission §5.2/§15).
- **Minimal reproduction / problem statement** for a future submission: in-memory (or WAL-less /
  unlocked) `lattice_cdc_enroll_v1` returns PROTOCOL (-16) "unknown or impossible; fail closed"
  for a known, deliberate, classifiable storage-mode precondition, while the taxonomy's
  UNSUPPORTED (-2) exists but is unused; the public header omits the durable-storage precondition.
- **Residual limitations to carry into any submission:** the upstream C bridge does not yet exist;
  the managed product's expectation (PROTOCOL/-16 witness) would need the corresponding managed
  adaptation if/when the corrected bridge is adopted downstream.

Contribution readiness is **not** upstream acceptance; no submission is made or authorized here.

## §4 — NCRC-D29: Findings and residual obligations register

### Critical findings

**None.** No CDC data loss/corruption, no incorrect transactional semantics, no material ABI
breakage, no provenance failure, no materially false qualification evidence, no protected-baseline
contamination.

### Major findings

| ID | Finding | Disposition |
|---|---|---|
| MAJ-1 | F-03: undocumented enrollment preconditions + PROTOCOL (-16) masking of a known storage-mode refusal | **Closed** by this commission (D04–D11, D27 §2.1) |
| MAJ-2 | Public CDC C ABI coverage gap: storage-configuration/rollback/durability uncovered; C ABI not run on win/osx | **Closed** by this commission (D12–D16, D25, D27 §2.2) |

### Minor findings

| ID | Finding | Disposition |
|---|---|---|
| MIN-1 | C ABI suite hard-coded `/tmp` fixtures (non-portable to Windows runners) | **Fixed** (portable scratch via `LATTICE_CDC_TEST_DIR`/`%TEMP%`/`/tmp`, D09 Q4) |
| MIN-2 | UNSUPPORTED (-2) declared but dead (no code path returned it) | **Resolved** by the F-03 fix (now returned for the storage-mode precondition) |

### Observations (engineering improvement opportunities, not defects)

- OBS-1: The G01 `mutations` job injects defects into the CDC wire/anchor Zig logic and runs the
  Zig `g01-t01` suite; it does not currently mutate the C-bridge error mapping or run the C ABI
  suite. A future C-bridge mutation control (e.g., revert the UNSUPPORTED mapping and assert the C
  ABI witness fails) would harden the C-bridge contract in CI.
- OBS-2: `mapDatabaseErrorCdc`'s `else => .protocol` remain a catch-all for unmapped
  `DatabaseError` members; future `DatabaseError` additions should be explicitly mapped to the CDC
  domain rather than relying on the fail-closed default.
- OBS-3: The osx-arm64 hosted runner experienced a capacity-driven non-acquisition in attempt 1;
  retry succeeded. Hosted macOS qualification can require reruns under GitHub capacity pressure.

### Managed adoption obligations register (separate from native defects)

| ID | Obligation | Type | Status |
|---|---|---|---|
| MGT-1 | Managed witness `Enroll_cdc_rejected_on_in_memory_database` asserts `Protocol`/`-16`; the corrected native returns `Unsupported`/`-2`. The witness assertions (CdcBehavioralTests.cs:466-467) and its XML doc (lines 447-453) require adaptation. | **Adoption blocker** (not a native defect, not a managed production defect) | Open — owned by proposed `LATTICEDBSHARP-CDC-NATIVE-CONTRACT-ADAPTATION-01` |
| MGT-2 | Exact revised-native + managed pairing must be compatibility-qualified before the corrected native is adopted beneath the managed implementation. | **Adoption blocker** | Open — owned by proposed `LATTICEDBSHARP-CDC-MANAGED-NATIVE-COMPATIBILITY-QUALIFICATION-01` |
| MGT-3 | The currently qualified managed/native combination (baseline `684fd053` + corrected managed `e68fcf7`) must remain intact and undisturbed until MGT-1/MGT-2 complete. | **Constraint** | Honored (D03) |

A valid native error-contract correction that requires corresponding managed changes is **not** a
native implementation defect; it is, however, a blocker to transparent replacement of the currently
qualified native artifact (commission §11). MGT-1/MGT-2 record that blocker.
