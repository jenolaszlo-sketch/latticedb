# 09 — Regression Evidence Reconciliation and Oracle Qualification (NIA-D17, NIA-D18)

## §1 — NIA-D17: Regression evidence reconciliation

### What the predecessor's regression coverage establishes (recovered and verified)

| Suite | What it establishes | Hosted execution verified here |
|---|---|---|
| `g01-t01` (`tests/integration/cdc_bridge_test.zig`, 13 tests) | CDC bridge ledger semantics: event ledger, stale-anchor refusal, trim cuts, mixed net effects, allocations, metadata size, exact/over capacity, enrollment order/idempotency, disabled feed, read-only handle, limits | receipts in all three platform artifacts; locally replayed against the candidate build (13/13, `logs/t01-candidate.log`) |
| `g01-h1` (`tests/crash/cdc_history_test.zig`, 2 tests) | crash-lineage durability: enrollment sync cuts (reordered/everything styles), acknowledged-commit reopen | receipts in all three platform artifacts; locally replayed (2/2, `logs/h1-candidate.log`) |
| Direct C ABI suite (`tests/cdc_abi.c`, 14 witnesses / 258 checks) | public C ABI contract: lifecycle, ledger, limits, anchor/verify, audit/trim, disabled, read-only, the three F-03 storage witnesses, rollback exclusion, fresh-process recovery | receipts (14/14, 258 checks, 0 failures + recovery OK) on all three platforms; locally replayed against candidate and baseline (`logs/pred-suite-*.log`) |
| Legacy suites (`unit` 446, `library-unit` 573, `cli-args` 21, `cli-keys` 9, `cli-main` 48, `integration` 620, `crash` 92, `fuzz` 67 — 1,876 cases/platform) | no regression of previously qualified native behaviour outside the CDC surface | case inventories + logs verified in all three platform receipt artifacts (linux: skips 5; win: skips 34; osx: skips 5 — all within the sealed adjudication manifest `g01_legacy_skip_adjudication.json`, re-validated at aggregation) |
| Bindings matrix (cabi, python-3.9/3.11/3.12, typescript, go, java) | the bridge through each language binding against the linux asset | 7 cell receipts verified (attempt 1, run `51017105375`) |
| Controls (14 gate controls + 17 resumable-aggregation controls) | the qualification harness itself fails closed: wrong commit, stale attempt, concealed test failure, duplicate receipts, unauthorized runner, missing cell, interrupted execution, invalid digest, malformed result — all rejected | `g01-1-controls` receipt verified (both control suites OK) |
| Mutations NC01–NC05 | CDC wire/anchor oracle discrimination (§2) | `g01-1-mutations` receipt verified in detail (§2) |

### Regression replay in this commission (admitted environments only)

| Execution | Environment | Commands | Outcome |
|---|---|---|---|
| Candidate t01/h1/CABI suites | local win-x64 (admitted: Ordinary budget, `-j1` builds) | `zig build g01-t01 g01-h1 …`; `zig cc … cdc_abi.c`; suite + recovery modes | **all pass** (13/13, 2/2, 14/14, 258 checks, 0 failures, recovery OK) |
| Baseline CABI suite | local win-x64 | same pattern against the baseline library | 11/14 — exactly the 3 F-03 identity failures (expected; discrimination) |
| Independent NW suite | local win-x64, both libraries | `nw-cdc-abi` full mode + process modes | candidate 269/0; baseline 8 identity failures (expected) |
| Full legacy replay (1,876 cases × 3 platforms) | **not run locally** (RAM admission); carried by hosted execution | — | predecessor run `51017105375` receipts verified; this commission's independent run `51198785615` (reconciled in `10-cross-platform-hosted.md`) |

Deviations investigated, none suppressive:

- The predecessor receipts' platform skips (win 34, linux 5, osx 5) are bounded by the sealed
  adjudication manifest and re-validated by the harness at aggregation (`zig_regression_report`
  requires complete inventories; the adjudication manifest is schema-checked); they are
  pre-adjudicated platform conditions (e.g. the order-dependent missing-library test), not
  candidate failures.
- The local candidate build's binary hash differs from the hosted win-x64 artifact (same size,
  same build inputs, different host) — cross-host non-reproducibility recorded as OBS-IA-1;
  the build-id (build-input identity) matches exactly and each binary carries its own runtime
  artifact-identity assertion.
- No skip, failure or deviation was observed in any candidate regression execution.

**Conclusion:** the corrected candidate passes the identical regression suites that qualified
the baseline, on all three mandatory platforms (hosted, both runs) and locally where admitted
(win-x64 CDC surface). No regression of previously qualified native behaviour is detected.

## §2 — NIA-D18: Oracle and negative-control qualification

### Predecessor mutation controls NC01–NC05 (recovered, receipts verified in detail)

The hosted `mutations` job injects defects into the CDC wire/anchor Zig logic and runs the Zig
`g01-t01` oracle. Each control: patches one production source site (digest-checked before and
after; injection site required to be unique), builds `g01-t01`, runs it requiring the
activation marker **and** the intended detection output, then restores and re-verifies the
source digest, and finally rebuilds/restores to prove the unmutated oracle passes again.

| Control | Injected defect | Oracle detection | Receipt verification |
|---|---|---|---|
| NC01 | drop the event frame at sequence 2 (`cdc_wire.zig` encode path) | `G01_LEDGER_FRAME_COUNT_MISMATCH` | activated + detected; 3 t01 tests failed as expected; binary digest ≠ baseline |
| NC02 | duplicate the frame at sequence 2 | `G01_LEDGER_FRAME_COUNT_MISMATCH` | activated + detected |
| NC03 | swap two event frames in the 2-event transaction | `G01_LEDGER_EVENT_MISMATCH` | activated + detected |
| NC04-merge | merge transaction boundaries (sequence-3 exemption) | `G01_LEDGER_BOUNDARY_MISMATCH` | activated + detected |
| NC04-split | split transaction boundaries (sequence-2 exemption) | `G01_LEDGER_BOUNDARY_MISMATCH` | activated + detected |
| NC05 | remove the anchor-mismatch guard (stale acceptance) | `G01_LEDGER_STALE_ACCEPTED` | activated + detected; 1 t01 test failed as expected |

Baseline run: 13/13 pass. Restored run: 13/13 pass (source restoration digest-verified).
The controls are independent of the candidate's own assumptions: each mutation is a deliberate
defect in production wire/anchor logic, and the oracle's expected detection is specified
beforehand (`MUTATIONS` table in the harness).

### The error-identity discrimination the predecessor left open — executed here

The predecessor's D22 recorded that a *local* defect-injection re-run of the F-03 witness
(revert the fix, observe -16) was admission-gated. This commission executed exactly that
discrimination with an isolated artifact pair:

- **The baseline library is the pre-correction artifact** (built from the protected baseline
  tree `684fd053`, verified, independent build) — the "incorrect error mapping" control.
- The error-identity witnesses (NW-02/03/04 + dependents NW-05/06; predecessor suite's three
  storage witnesses) **fail against it with observed -16** and pass against the candidate with
  observed -2 (`logs/nw-suite-*.log`, `logs/pred-suite-*.log`).
- The differential is exactly the 8 F-03 identity checks; 261 checks are identical — the
  witnesses do not fire on anything else (no over-broad oracle).

### Controls discriminating the further required directions (commission §12.2)

| Required direction | Control | Result |
|---|---|---|
| Incorrect error mapping | baseline library vs error-identity witnesses | **executed** — witnesses reject the predecessor's -16 behaviour |
| Overly broad error reclassification | baseline/candidate differential (8 identity checks only) + NW-09/NW-10 matrices (all other categories stable on both) | **executed** — no reclassification beyond the precondition |
| Rollback leakage | NW-08 (vacuity guard + committed-only capture + sequence continuation); predecessor `rollback_exclusion` | **executed** — leakage would fail the ledger/sequence assertions |
| Wrong native artifact loading | NW-12 embedded-build-id assertion (both local runs assert their own build-ids); predecessor `C_ABI_info` + harness `LATTICE_CDC_EXPECTED_BUILD_ID`/`SHA256` on all hosted cells; per-artifact hash verification in this commission | **executed** — a mismatched artifact cannot pass |
| Invalid durability recovery assumptions | NW-11 `create=false` reopen (no silent recreation); NW-16 abrupt kill (no close); recovery phase asserts enrollment without re-enrolling | **executed** — recreation/re-enrollment explanations excluded |

### Isolation of mutations

No mutation touched the qualification candidate or protected repository state: the NC controls
ran inside the hosted runner's ephemeral working copy with digest-verified restoration; this
commission's discrimination used a separately built baseline artifact, never a modification of
the candidate. The candidate tree was verified unchanged at closure (`14-handoff-closure-final-report.md` §2).