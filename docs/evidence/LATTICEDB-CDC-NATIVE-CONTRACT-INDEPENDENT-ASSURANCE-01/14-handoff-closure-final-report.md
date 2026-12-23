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
commission listed: sealed terminal disposition (**A**, this package); disposition compatible
with final S03/G03 scope (native-correctness scope; adoption withheld); exact terminal revision
identified and remotely available (`461d4e5`, reachable on the candidate branch); remote tips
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

<!-- SECT-CLOSURE-AT-SEAL -->

## §3 — NIA-D30: Final owner report

<!-- SECT-FINAL-REPORT-AT-SEAL -->