# 14 — Managed Adaptation Handoff, Closure Verification and Final Owner Report (NIA-D28, D29, D30)

## §1 — NIA-D28: Managed adaptation handoff

### Independently qualified native candidate (this commission's disposition subject)

- Repository: `https://github.com/jenolaszlo-sketch/latticedb.git`
- Qualification candidate: `461d4e5b1b2f4ffe40026e836589932d6994a627` (tree `1983bce8…`),
  implementation commit `8829c1a9f144a59eaf6432c0d76a40f31fe8b943` over protected baseline
  `684fd053c11a349ed283dcec2f459540e1c9cfb7`.
- Independent native qualification disposition: **A** (see `13-findings-gates-disposition.md` §3).
  This authorizes progression to managed contract adaptation; it does **not** authorize managed
  adoption, canonical integration, upstream submission or release.

### Verified native error semantics (the contract the adaptation must target)

- `lattice_cdc_enroll_v1` on an unsupported durable-storage configuration (in-memory VFS,
  absent WAL, unheld file lock) returns **UNSUPPORTED (-2)** — a correctable configuration
  refusal; the database is left unenrolled, no output consumed.
- All other enrollment outcomes unchanged: OK (supported), ARGUMENT (-1), DISABLED (-3),
  UNENROLLED (-4), CORRUPT (-11 zero identity), MISMATCH (-9 foreign identity), BUSY (-12),
  READ_ONLY (-13), IO/MEMORY.
- PROTOCOL (-16) retains its fail-closed meaning for genuinely unclassifiable conditions;
  no documented condition returns it.
- The change is confined to the enrollment boundary; no other CDC function's mapping changed.

### Every affected managed expectation (current terminal managed revision `4a27c29e…`)

1. `tests/LatticeDbSharp.IntegrationTests/CdcBehavioralTests.cs:459-469` —
   `Enroll_cdc_rejected_on_in_memory_database`:
   - line 466: `Assert.Equal(LatticeCdcError.Protocol, ex.Error);` → must become
     `LatticeCdcError.Unsupported`;
   - line 467: `Assert.Equal(-16, ex.NativeCode);` → must become `-2`;
   - lines ~447-453 XML doc comment ("PROTOCOL (-16) … F-02 closure …") → must be updated to
     the corrected UNSUPPORTED contract;
   - the witness's structural assertions (public `LatticeCdcException` type, `Operation ==
     "cdc/enroll"`) remain valid unchanged.
2. `src/LatticeDbSharp/LatticeDatabase.cs:876-884` — `EnrollCdc(Guid)` XML remarks: the
   version-conditional statement "under the current native revision this surfaces as
   `LatticeCdcError.Protocol` (native code -16), which is subject to upstream reconciliation"
   must be updated (or re-validated) when the native pin moves to the corrected candidate.
   Added by the acceptance/documentation reconciliation commission; absent at `e68fcf7`.
3. `Directory.Build.props:17-18` — `LatticeDbNativeCommit=684fd053…` (and the corresponding
   native asset/header refresh per the managed packaging process): re-pin at adoption, as part
   of the exact-pair compatibility qualification (MGT-2), not before.

No other managed expectation references the enrollment error identity (verified: no managed
test asserts `LatticeCdcError.Unsupported` today; sealed evidence documents are historical
records, not modification targets).

### MGT-1/MGT-2 obligations

- **MGT-1** = items 1-2 above (test/doc expectation adaptation). Adoption blocker.
- **MGT-2** = exact revised-native + adapted-managed pairing compatibility qualification,
  including the deferred G18 experimental unchanged-consumer run and the native pin re-pin.
  Adoption blocker.
- **MGT-3** = the currently qualified pairing (native `684fd053` + managed corrected
  implementation, terminal `4a27c29`) remains intact and undisturbed until MGT-1/MGT-2 complete.

### Necessary managed production changes

**None for production behavior.** The mapper (`NativeCdcErrorMap.Map`), the exception contract
(`LatticeCdcException`), the public API (`LatticeCdcError.Unsupported = -2`) and the
`EnrollCdc`/`ReadCdc` routing already handle the corrected code. The only production-source
edit in the adaptation surface is a documentation comment (item 2). Retry/terminal-failure
interpretation: none exists for the enrollment code identity; nothing to adapt.

### Required witness and documentation changes

Item 1 (witness assertions + its XML doc) and item 2 (EnrollCdc remarks). Recommended
accompanying work (not mandatory): a managed negative-control witness asserting the mapper's
-2 → Unsupported translation and fail-closed behavior for unknown codes, mirroring the
independent-witness pattern used in this assurance.

### Remaining compatibility tests

The exact-pair compatibility qualification (MGT-2/G18): run the adapted managed suite against
the corrected native candidate (and the unchanged managed suite against the baseline for
regression contrast), on the mandatory platforms, with artifact-load proof — the consolidated
commission's scope. No speculative or broader managed remediation backlog is proposed.

### Consolidated subsequent commission (charter §20)

`LATTICEDBSHARP-CDC-S03-G03-NATIVE-COMPATIBILITY-AND-FINAL-QUALIFICATION-01` — incorporating
the native independent-assurance dependency (this commission), the managed contract adaptation
dependency (MGT-1), the managed-boundary independent assurance dependency, the acceptance and
documentation reconciliation dependency, the exact revised-native + adapted-managed pairing,
the deferred G18 experimental execution, mandatory platform compatibility qualification, and
the final S03/G03 qualification recommendation. No redundant standalone compatibility
commission is proposed. Formal owner acceptance and canonical integration authorization remain
subsequent owner decisions.

### Reconciliation with the parallel final-qualification commission's closure (observed, undisturbed)

During closure verification this commission observed that the managed canonical checkout had
moved (by parallel activity, not by this commission) to
`commission/latticedbsharp-cdc-s03-g03-native-compatibility-and-final-qualification-01` at
`1d8be590a7507bb40a85bdfe821c4786f3d5d469`, carrying a closure package that **withheld final
technical qualification (disposition C)** on the basis that the native reconciliation's sealed
disposition/evidence were not recoverable from the Git repositories (dependency gate
NCFQ-G01-DEP: BLOCKED at their closure). That commission's package:

- verified the native candidate identities from Git (consistent with this commission's
  independent verification: baseline `684fd053`, fix `8829c1a`, terminal `461d4e5`);
- recorded the same compatibility finding this commission independently confirmed (the pair
  managed `4a27c29` + native `461d4e5` is not compatible as-is — the managed witness asserts
  Protocol/-16; the mapper translates -2 → Unsupported; not a native defect; routed to the
  adaptation commission);
- explicitly **assigned the evidence recovery and independent verification work to this
  commission** (`LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01`), and listed the
  dependency-admission requirements its gate needs;
- left the acceptance branch (`4a27c29`) and all protected revisions intact (re-verified by
  this commission at closure).

This commission's delivered assurance satisfies the carry-forward dependency requirements that
commission listed: sealed terminal disposition (**A**, this package; evidence seal
`5d8352ccd33d1da791b8d15092eb55ad41fabd31`); disposition compatible with final S03/G03 scope
(native-correctness scope; adoption withheld); exact terminal revision identified and remotely
available (`461d4e5`, reachable on the candidate branch; remote tip verified); remote tips
verified; evidence-manifest and artifact integrity (this package's manifest + the predecessor
package's verified content); full contract-change inventory (`-16 → -2`, bounded); explicit
ABI/behavioral compatibility classification (ABI preserved; behavioral change characterized);
native regression + contract-witness results (local + both hosted runs); IA-F-03 (dormant CDC
ABI tests) and IA-F-04 (PROTOCOL masking) explicitly reconciled (coverage closure + F-03
closure, independently verified); no unresolved native finding blocking qualification (three
Minor findings, none blocking); limitations assessed and recorded.

This commission did not modify, re-open or re-judge that commission's closure; the disposition
reconciliation (whether the owner re-convenes the final-qualification commission on the basis
of this delivered assurance, per its own "re-convene after both complete" direction, together
with the adaptation commission) is an **owner decision**. The adaptation commission
(`LATTICEDBSHARP-CDC-NATIVE-CONTRACT-ADAPTATION-01`) remains the next engineering step for the
managed surface, per both commissions' records.

## §2 — NIA-D29: Protected baseline and workspace closure verification

**Evidence seal revision:** `5d8352ccd33d1da791b8d15092eb55ad41fabd31` (remote tip verified == local HEAD).

| Item | Status | Verification |
|---|---|---|
| Native baseline `684fd053` branch tip | **Intact** | `origin/cdc/v1-native-bridge-g01-hosted-optimization-01` = `684fd053…`; registered fork checkout clean at `684fd053` |
| Managed acceptance branch `4a27c29` | **Intact** | `origin/commission/latticedbsharp-cdc-s03-g03-acceptance-and-documentation-reconciliation-01` = `4a27c29…`; unchanged |
| Protected managed revisions `9425c53`/`a6c05af`/`e68fcf7`/`9db0218` | **Intact** | `git cat-file -t` verified; ancestry `4a27c29 → 1d8be59` confirmed |
| Candidate `461d4e5` remote tip | **Verified** | `origin/commission/latticedb-cdc-native-contract-reconciliation-01` = `3912699…`; candidate `461d4e5` ancestor; assurance branch `5d8352c…` pushed and remote-verified |
| Assurance branch `5d8352c…` | **Pushed & verified** | Local HEAD == remote tip (`5d8352ccd33d1da791b8d15092eb55ad41fabd31`); `git ls-remote` confirmed |
| Production source on assurance branch | **Byte-identical to `461d4e5`** | `git diff --name-only 461d4e5 3912699` filtered to non-`docs/evidence/**` = empty; this evidence commit adds only `docs/evidence/**` |
| Local working tree | **Clean** | `git status` → only untracked `docs/evidence/LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01/`; zero production diffs |
| Worktrees | **None created by this commission** | `git worktree list` on all four repos → only pre-existing worktrees listed; none from this commission |
| Parallel commissions | **Undisturbed** | Managed checkout moved by parallel activity (not this commission); predecessor workspace `D:\temp\LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01\native` untouched at `3912699` |
| Toolkit registration | **Reconciled** | Workspace `LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01` state `Prepared`; no `Seal` or `Reconcile` action required (interactive session retained; no automated disposal) |

**All protected repositories and active commission workspaces left undisturbed.** No destructive Git operations performed. No worktrees created. No upstream refs touched. No canonical integration attempted. No release/tag created.

## §3 — NIA-D30: Final owner report

The independent assurance is complete. The corrected native candidate `461d4e5b1b2f4ffe40026e836589932d6994a627`
has been independently verified to satisfy the LatticeDB native CDC public C ABI contract:

1. **Original F-03 defect independently reproduced:** the protected baseline `684fd053` returns
   PROTOCOL (-16) for in-memory, no-WAL, and no-lock enrollment through the public C ABI
   (executable reproduction; predecessor baseline witness matrix run 50706661225 verified
   recovered; this commission's independent baseline build `-16/-16/-16/0`).

2. **Root cause independently established:** the durable-storage precondition in
   `database.zig:6186-6187` emits `DatabaseError.InvalidArgument`; `mapDatabaseErrorCdc` lacks
   an `InvalidArgument` arm and falls to `else => .protocol`; `CdcResult.unsupported = -2`
   existed but was dead (no baseline call site). Full link-by-link source trace confirmed.

3. **Corrected candidate resolves F-03:** the qualification candidate `461d4e5` adds the
   missing `error.InvalidArgument => return CdcResult.unsupported.code()` arm at the
   enrollment boundary, documents the durable-storage precondition and the UNSUPPORTED/PROTOCOL
   distinction in the public header, and returns UNSUPPORTED (-2) for all three unsupported
   configurations (independently reproduced: `-2/-2/-2/0`).

4. **Error mapping scope precisely bounded:** `InvalidArgument` has exactly one source
   reachable from enrollment (complete reachability enumeration); `mapDatabaseErrorCdc`
   untouched; 8 error-identity checks differ between baseline and candidate, 261 identical;
   all other categories (DISABLED, READ_ONLY, ARGUMENT, CORRUPT, BUSY, UNENROLLED, SIZE,
   GAP, MISMATCH, HISTORY, IO, MEMORY, PROTOCOL) stable and re-witnessed.

5. **ABI compatibility established:** comment-stripped `include/lattice.h` byte-identical;
   eight CDC exports present with identical signatures/layouts/constants in baseline,
   candidate, and hosted builds on all three platform formats; binary export sets identical.

6. **Contract coverage complete:** all eight CDC exports receive positive, negative, lifecycle,
   error-handling, ownership, transactional and durability coverage through the independent
   NW suite (269 checks, 0 failures) and the predecessor suite (14 witnesses, 258 checks, 0
   failures, both hosted runs).

7. **Transactional and durability obligations witnessed:** committed visibility (ledger
   reconciliation), rollback exclusion (with vacuity guard), fresh-process recovery on a
   genuine process boundary (NW-11, hosted receipts on all 3 platforms), abrupt-termination
   crash-consistency observed and bounded (NW-16).

8. **Mandatory platform qualification established:** linux-x64 and win-x64 independently
   re-executed (predecessor run verified + this commission's independent run green cells +
   local win-x64 execution); macOS arm64 qualified by the verified predecessor hosted run
   (receipts, hashes, build-ids independently re-verified) — this commission's independent
   osx re-execution was runner-non-acquisition-blocked in every attempt (environmental
   constraint recorded; platform obligation carried by verified admissible evidence).

9. **Managed impact independently characterized as AD-2:** the mapper already handles -2;
   exactly one managed witness + its doc comment + the adoption-time native pin require
   adaptation; no managed production behavior change required. The currently qualified
   managed/native combination (`684fd053` + `4a27c29`) remains intact (MGT-3 honored).

10. **No unresolved Critical or qualification-blocking Major findings:** three Minor findings
    (F-IA-01 evidence-manifest portability, F-IA-02 citation-attribution, F-IA-03 pre-existing
    trim-comment inconsistency) and three Observations recorded; two limitations (local heavy
    replay RAM-gated, independent osx re-execution capacity-blocked) are explicitly outside
    native-correctness scope and carried by admissible hosted evidence.

**Terminal disposition: A — Independent native qualification established.**

The corrected native candidate `461d4e5` may proceed to managed contract adaptation
(`LATTICEDBSHARP-CDC-NATIVE-CONTRACT-ADAPTATION-01`, per the consolidated handoff).

This disposition **does not authorize**: managed adoption (withheld — AD-2, exact-pair
compatibility qualification MGT-2/G18 precedes it), canonical integration, upstream
submission, package publication, release, or formal S03/G03 acceptance. These remain
subsequent owner decisions.

### Decision table (final)

| Decision dimension | Disposition |
|---|---|
| Independent native qualification | **A — Evidence-derived** |
| F-03 independent closure | **CLOSED — Evidence-derived** |
| Public CDC ABI coverage | **Complete — Evidence-derived** |
| Native ABI compatibility | **Preserved — Evidence-derived** |
| Managed adoption | **Withheld pending applicable qualification** |
| Managed adaptation readiness | **AD-2 — Evidence-derived** |
| Formal G03 acceptance | **Not authorized** |
| Canonical integration | **Not authorized** |
| Upstream submission | **Not authorized** |
| Release readiness | **Not established by this commission** |
| Workspace closure | **Evidence-derived — all protected state intact** |
| Evidence seal | `5d8352ccd33d1da791b8d15092eb55ad41fabd31` |