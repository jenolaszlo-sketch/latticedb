# 06 — Public CDC Export Coverage Matrix and Independent Witness Specification (NIA-D12, D13)

## §1 — NIA-D12: Public CDC export coverage matrix (independent)

Coverage is established by this commission's independent suite (`witness/nw_cdc_abi.c`) and
reconciled with the predecessor suite; every export receives positive, negative, lifecycle,
error-handling, ownership/cleanup, transactional and durability coverage as applicable.
"Covered" means a behavioural witness asserts result codes **and** observable state — symbol
existence is not counted.

| Export | Positive | Negative / boundary | Lifecycle / state | Transactional / durability | Independent witnesses |
|---|---|---|---|---|---|
| `lattice_cdc_info_v1` | NW-12 (bits 0x7f, build id) | null bits / null build_id → ARGUMENT | library-level probe-before-use | — | NW-12 |
| `lattice_cdc_enroll_v1` | NW-01 (supported durable enroll; idempotent re-enroll) | NW-02/03/04 (three unsupported configs → -2); NW-09 (null db/history → -1; zero identity → non-OK, recorded -11; read-only → -13; retention OFF → -3; open writer → -12) | NW-01 (unenrolled → enrolled status transitions); NW-05/06 (rejected-state surface; rejection-then-valid coherence); NW-09 (BUSY → quiescent → idempotent OK) | NW-07/08 (enrollment enables capture; rollback exclusion) | NW-01…NW-06, NW-09 |
| `lattice_cdc_status_v1` | NW-01 (post-enroll fields: tracking/anchors/certified/retention/identity/last-seq) | NW-09 (null db → -1, buffer preserved); NW-02/03/04/05 (refused/unenrolled surfaces: OK, flags 0, identity zeros) | NW-01 (off/unenrolled described, not failed); NW-15 (post-trim floor/oldest/last) | NW-11/NW-16 (enrollment state persists across process boundary) | NW-01…NW-06, NW-09, NW-11, NW-15, NW-16 |
| `lattice_cdc_anchor_v1` | NW-14 (latest anchor; exact boundaries) | NW-14 (position below floor → NONE); NW-09 (null db → -1, buffer preserved) | NW-15 (retained boundary after trim) | NW-14 (anchor bytes feed verification) | NW-09, NW-14, NW-15 |
| `lattice_cdc_audit_v1` | NW-15 (intact chain → OK) | NW-15 (retention cut → GAP); NW-09 (null db → -1); NW-05 (unenrolled → UNENROLLED); NW-09 (retention OFF → DISABLED) | NW-15 (audit after trim) | — | NW-05, NW-09, NW-15 |
| `lattice_cdc_verify_v1` | NW-14 (valid boundaries, origin on intact history) | NW-14 (foreign history → HISTORY; flipped digest → MISMATCH; mislabelled anchor → non-OK recorded -6; foreign version → non-OK recorded -6); NW-09 (null db/token → -1); NW-05 (unenrolled → UNENROLLED); NW-09 (retention OFF → DISABLED); NW-15 (origin past a cut → GAP) | NW-14 (token lifecycle: origin → exact anchors) | NW-08 (boundary after rollback = committed position) | NW-05, NW-09, NW-14, NW-15 |
| `lattice_cdc_read_v1` | NW-07 (one committed transaction per read; ledger-predicted counts/sequences; label text) | NW-13 (max_events 0/65537, capacity 127/67108865/88, ceiling below count → SIZE, used=0, cursor unchanged); NW-09 (null db/token/dst/used → -1) | NW-07 (tail → EMPTY); NW-15 (retained tail → EMPTY) | NW-07 (committed visibility); NW-08 (rollback exclusion + vacuity guard); NW-11/NW-16 (durability across process boundary) | NW-05, NW-07, NW-08, NW-09, NW-11, NW-13, NW-15, NW-16 |
| `lattice_cdc_trim_v1` | NW-15 (LAST-4 trim removes the ledgered 2; removed reported) | NW-15 (open writer → BUSY, output zeroed; null removed → non-OK recorded -1, header-comment discrepancy F-IA-03); NW-09 (null db → -1, output zeroed; read-only → -13, output zeroed) | NW-15 (floor/oldest/last after trim) | NW-15 (durable trim + status coherence) | NW-09, NW-15 |

All eight exports receive adequate behavioural coverage. The predecessor suite's coverage
(14 witnesses / 258 checks) is reconciled in `09-regression-oracle-reconciliation.md` §1; the
independent suite adds: the vacuity guard for rollback exclusion (NW-08), the
rejection-then-valid coherence path (NW-06), the unenrolled-surface triple (NW-05), the
taxonomy-distinctness witness (NW-10), the abrupt-termination durability witness (NW-16), and
raw observation channels for every corner where the header is deliberately silent.

## §2 — NIA-D13: Independent witness specification

### Design rules (enforced by construction)

1. **Public ABI only.** The suite includes `lattice.h` and calls only public declarations
   (CDC exports plus the graph/open/transaction calls a real consumer needs to produce
   committed data). No internal Zig API, type or error set is referenced.
2. **Independent expectations.** Expected results are derived from the documented public
   contract (header result-code table, per-call documentation) and from independently scripted
   operation ledgers — never from the candidate's output. Where the header is silent on a
   corner (zero-identity code, mislabelled-anchor code, foreign-version code, null-removed
   trim), the suite asserts the minimally documented exclusion ("not OK", "not PROTOCOL") and
   **records the observed code** in an `NW_OBS` channel instead of inventing a promise.
3. **Independently established fixture states.** Every open carries explicit options and its
   return code is checked; post-conditions are observed through the public contract itself
   (status bytes, token verification, ledger reads). The NW-08 vacuity guard proves a
   rollback-exclusion PASS cannot result from a fixture that never committed anything.
4. **Discriminating negative controls.** The F-03 witnesses encode the corrected contract;
   executed against the pre-correction baseline library they fail with observed -16
   (`logs/nw-suite-baseline.log`: exactly 8 identity failures, 261 checks identical).
5. **No replacement of the production candidate.** The suite is an external consumer; it
   links against a built library and never modifies it.

### Witness inventory

| ID | Independent witness | Expected basis | Execution result (candidate) |
|---|---|---|---|
| NW-01 | Supported durable enrollment succeeds (idempotency; foreign refusal; status transitions) | header: enrollment contract, idempotent same-identity, foreign refusal | PASS (16 checks) |
| NW-02 | In-memory enrollment returns UNSUPPORTED (-2) | header: durable-storage precondition + UNSUPPORTED/PROTOCOL rule | PASS (6 checks); baseline: FAIL (got -16) |
| NW-03 | No-WAL enrollment returns UNSUPPORTED (-2) | same | PASS (4 checks); baseline: FAIL (got -16) |
| NW-04 | Missing required locking returns UNSUPPORTED (-2) | same | PASS (4 checks); baseline: FAIL (got -16) |
| NW-05 | Rejected enrollment publishes no valid CDC state (status flags/identity zeros; verify/read/audit → UNENROLLED; used=0) | header: "left unenrolled, no output consumed"; taxonomy UNENROLLED meaning; verify/read/audit enrollment checks | PASS (18 checks); baseline: FAIL ×2 (identity) |
| NW-06 | Repeated rejection and subsequent valid operation remain coherent (×3 rejection; corrected reopen enrolls; commit/read; foreign still refused) | header: deterministic refusal; durable-state semantics | PASS (9 checks); baseline: FAIL ×3 (identity) |
| NW-07 | Committed transaction visibility (ledger: 1 event @1; then 4 events @2-5 incl. label text; tail EMPTY) | independent operation ledger + documented one-transaction-per-read | PASS (21 checks) |
| NW-08 | Rolled-back transaction exclusion (committed-only capture; no sequence consumed; next commit continues; rollback-only vacuity guard → EMPTY) | documented transaction semantics + vacuity guard | PASS (10 checks) |
| NW-09 | Lifecycle and invalid-state handling (null db ×7 → ARGUMENT with buffer preservation; null history; zero identity non-OK + not enrolled; read-only → READ_ONLY; retention OFF → DISABLED + verify/audit DISABLED; open writer → BUSY → quiescent → idempotent OK) | header: NULL/ARGUMENT, READ_ONLY, DISABLED, BUSY semantics; "no output consumed" | PASS (116 checks) |
| NW-10 | Public error taxonomy discrimination (numeric identities; UNSUPPORTED ≠ PROTOCOL; documented conditions never yield PROTOCOL) | header result-code table | PASS (10 checks) |
| NW-11 | Fresh-process durability recovery (two-phase: create+enroll+commit+close in process A; reopen create=false in process B; enrollment+identity+2 events+EMPTY tail) | header durability/reopen semantics; process boundary | PASS (`NW_RECOVERY_CREATE_OK` + `NW_RECOVERY_VERIFY_OK`) |
| NW-12 | Loaded native artifact identity (bits 0x7f; non-zero build id; expected-build-id match; observed build id recorded) | header: probe-before-use, build_id = SHA-256 of build-input manifest | PASS (6 checks; observed build_id == expected) |
| NW-13 | Read contract boundaries (max_events 0/65537; capacity 127/67108865/88; ceiling below count → SIZE, cursor unchanged; ceiling at count → OK 3 events; null used/token/dst → ARGUMENT) | header: documented read limits, "never truncated", "cursor unchanged" | PASS (14 checks) |
| NW-14 | Anchor/verify discrimination (latest/exact boundaries verify; NONE below floor; mislabelled anchor non-OK (observed -6); flipped digest → MISMATCH; foreign version non-OK (observed -6); origin verifies on intact history; foreign history → HISTORY) | header: verify recomputation rule, NONE/GAP/MISMATCH/HISTORY semantics | PASS (17 checks) |
| NW-15 | Audit/trim/retention (intact OK; LAST-4 removes 2; floor/oldest/last; origin past cut → GAP; retained boundary verifies + EMPTY; audit after cut → GAP; trim during writer → BUSY; null removed → non-OK recorded -1 [F-IA-03]) | header: trim/audit/GAP semantics; documented BUSY | PASS (18 checks) |
| NW-16 | Abrupt-termination durability (process A: enroll+commit+`TerminateProcess` (exit 3, no close/checkpoint); process B: reopen create=false; enrollment+identity+2 events survive) | exercised crash-consistency observation; native `tests/crash/` lineage; **not** a blanket crash-recovery guarantee claim | PASS (`NW_CRASH_CREATE_ARMED`, kill exit 3, `NW_CRASH_VERIFY_OK`) |

### Extension beyond the mandatory list

The charter's mandatory inventory (NW-01…NW-12) is extended with NW-13…NW-16 because the
recovered contract carries documented read-limit, anchor-verification and retention-cut
obligations that the mandatory list does not separately witness, and because the charter
requires distinguishing orderly restart from abrupt termination in the durability evidence.
No unsupported API promise was invented to increase coverage: every added witness asserts
only documented semantics, and every header-silent corner uses the record-don't-assume
pattern.

### Environment contract

- `NW_TEST_DIR` — fixture scratch directory (default: platform temp); every fixture removed
  afterwards (`.ltdb`, `-wal`, `-journal`).
- `NW_EXPECTED_BUILD_ID` — 64 hex digits; when set, NW-12 requires the loaded library's
  embedded build identity to match exactly (artifact-load proof).
- Modes: default full suite; `f03-probe` (raw observation); `recover-create/verify` (NW-11
  phases); `crash-create/verify` (NW-16 phases). Process boundaries are enforced by the
  driver invoking each phase as a separate OS process — no in-process state can substitute.