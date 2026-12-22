# 10 — Gate Disposition Matrix and Adoption / Follow-up Recommendation (NCRC-D30, D32)

## §1 — NCRC-D30: Gate disposition matrix (NCRC-G01 … NCRC-G28)

Each gate receives exactly one evidence-supported disposition. `PARTIAL` gates carry an explicit,
bounded justification; none is silently upgraded.

| Gate | Obligation | Disposition | Evidence / justification |
|---|---|---|---|
| NCRC-G01 | Repository, baseline and candidate admission | **PASS** | D01/D02: native fork identity, baseline `684fd053` (tree `f5391c63…`), candidate `461d4e5` (tree `1983bce8…`), isolated clone, verified toolchain. |
| NCRC-G02 | Protected baseline and parallel commission isolation | **PASS** | D03: baselines unmodified; separate native candidate; no shared build outputs; evidence kept out of the in-use managed checkout. |
| NCRC-G03 | Independent F-03 reproduction | **PASS** | D04/D05: mechanism independently re-derived from source (not copied); UNSUPPORTED verified dead; candidate-side executable witnesses (all 3 platforms). Baseline (-16) executable evidence is the predecessor's run `50706661225`; a local baseline re-run was admission-gated (recorded limitation, not a reproduction gap). |
| NCRC-G04 | Native root-cause and error-propagation analysis | **PASS** | D05: full ABI→origin trace; PROTOCOL cause classified as generic-fallback + loss-of-specificity. |
| NCRC-G05 | Public CDC C ABI contract inventory | **PASS** | D06: all 8 exports inventoried with contracts and coverage. |
| NCRC-G06 | Contract reconciliation and design justification | **PASS** | D08: Option B (+A) selected against the WP05 criteria; least-disruptive sufficient solution. |
| NCRC-G07 | Corrective implementation integrity | **PASS** | D09: narrowly scoped; production change is one switch arm + docs; no unrelated refactoring. |
| NCRC-G08 | Public header and documentation reconciliation | **PASS** | D10: preconditions + UNSUPPORTED/PROTOCOL documented; ASCII-clean; declaration surface unchanged. |
| NCRC-G09 | Native error classification correctness | **PASS** | D11: UNSUPPORTED (-2) for the storage-mode precondition; other categories unchanged and witnessed. |
| NCRC-G10 | Direct public C ABI CDC test infrastructure | **PASS** | D12 §1: includes public header, links intended library, exercises exports, no internal bypass, proves loaded artifact, reproducible across the matrix. |
| NCRC-G11 | Public CDC export coverage reconciliation | **PASS** | D13: every export tied to ≥1 behavioural witness; existence not counted as coverage. |
| NCRC-G12 | Positive public C ABI behavioural witnesses | **PASS** | D14: lifecycle, capture, ordering, iteration, checkpoint/resumption, rollback, reopen — 14 witnesses pass on all 3 platforms. |
| NCRC-G13 | Negative and configuration-boundary witnesses | **PASS** | D15: in-memory/no-WAL/no-lock → UNSUPPORTED; DISABLED/READ_ONLY/ARGUMENT/CORRUPT/SIZE/MISMATCH; predictable outcomes, no UB-as-witness. |
| NCRC-G14 | Native durable CDC and recovery semantics | **PASS** | D16: fresh-process two-phase recovery (create=false reopen), committed-state persistence, rollback exclusion; artefact-explanation safeguards. |
| NCRC-G15 | ABI compatibility | **PASS** | D17 §1: symbols/signatures/calling conventions/layouts/error constants/handle semantics/storage format/reopen preserved; c-layout witness passed. |
| NCRC-G16 | Behavioural compatibility characterization | **PASS** | D18 §2: the single -16→-2 change for unsupported enrollment explicitly characterized; all supported outcomes unchanged; no false "fully compatible" claim. |
| NCRC-G17 | Managed boundary impact assessment | **PASS** | D19 §3: mapper recognises -2; public exception catchable; NativeCode/Operation preserved; witness expectation identified as the adaptation point. Characterization complete. |
| NCRC-G18 | Experimental managed compatibility evidence | **PARTIAL** | D20 §4: native-side behaviour executed (-2, all 3 platforms) and managed mapper/witness analysed source-exact; the full unchanged-managed-suite experimental run was deferred — shared managed checkout in use by the parallel commission (isolation), cross-repo artifact pairing, and local resource admission. Characterization (G17) is complete; the experimental run is an adoption-blocker carried by the proposed adaptation/compatibility commissions. |
| NCRC-G19 | Native baseline regression qualification | **PASS** | D21 §1: corrected candidate passes t01/h1 + full legacy suites on all 3 platforms (hosted); identical suites qualified the baseline in S01/G01; no regression detected. Local re-execution of both sides was admission-gated (hosted is the sanctioned path). |
| NCRC-G20 | Discriminating negative controls | **PASS** | D22 §2: hosted mutations NC01–NC05 passed; new witnesses assert corrected behaviour (regression controls); baseline(-16)/candidate(-2) discrimination; artifact-selection control. A single-commission local F-03 defect injection was admission-gated (recorded limitation); discrimination rests on executable evidence from both sides. |
| NCRC-G21 | Local execution and resource-admission reconciliation | **PARTIAL** | D23 §3: workspace registered, preflight enforced, lightweight local checks performed (zig fmt, C compile, harness consistency, link mechanism). Heavy local native/.NET execution was blocked by physical-RAM admission throughout the window; hosted qualification used as the sanctioned fallback. Per commission §16 this admission denial is recorded as a limitation, not a PASS. |
| NCRC-G22 | Linux x64 hosted qualification | **PASS** | D25: run `51017105375`, Native linux-x64 success (build + regression + 14-witness C ABI + recovery). |
| NCRC-G23 | Windows x64 hosted qualification | **PASS** | D25: Native win-x64 success (same obligations; Windows recovery path confirmed). |
| NCRC-G24 | macOS ARM64 hosted qualification | **PASS** | D25: Native osx-arm64 success. Attempt 1 was cancelled by GitHub runner non-acquisition (0 steps, capacity); attempt 2 acquired macos-15 and passed; aggregate accepted cross-attempt. No platform substituted. |
| NCRC-G25 | Original S01/G01 acceptance reconciliation | **PASS** | D26 §1: requirements recovered; affected obligations identified; original qualification not retroactively transferred; candidate independently qualified. |
| NCRC-G26 | Upstream contribution readiness assessment | **PASS** | D28 §3: overlap with #25/#26 analysed (none — upstream has no C bridge); proposal prepared; **not submitted**; no upstream issue/PR touched. |
| NCRC-G27 | Findings, evidence and disposition consistency | **PASS** | D29 §4 + this matrix: no Critical; Majors closed; findings, evidence and dispositions consistent. |
| NCRC-G28 | Final integrity, synchronization and scope compliance | **PASS** | D33: implementation SHA distinguished from evidence-sealing SHA; remote tip verified == local; working tree clean; prohibited activities confirmed not performed. |

**Summary:** 26 PASS, 2 PARTIAL (NCRC-G18, NCRC-G21), 0 FAIL, 0 BLOCKED, 0 NOT APPLICABLE.
Both PARTIAL gates are bounded, explicitly justified, and are *managed-adoption* / *local-resource*
limitations respectively — neither is a native correctness, ABI, regression or platform-qualification
gap.

## §2 — NCRC-D32: Managed/native adoption and follow-up recommendation

### Terminal native qualification disposition

**Disposition A — Native contract reconciliation and corrective implementer qualification
established.**

Basis (commission §12 disposition A criteria):

- F-03 is conclusively reconciled (D27 §2.1): preconditions documented and the error specificity
  corrected to UNSUPPORTED (-2), with direct public C ABI witnesses on all three platforms.
- The public contract documentation accurately reflects supported behaviour (D10).
- Native error semantics satisfy the governing contract (D08/D11).
- The direct public CDC C ABI coverage gap is closed (D27 §2.2): full inventory, direct witnesses,
  positive/negative/lifecycle/transactional/durability coverage, traceability, all mandatory
  platforms executed, explicit exclusions, artifact-load proof.
- Independent expected outcomes and discriminating controls support the new native tests (D14, D22).
- Mandatory native regression and platform qualification evidence is complete (D21, D25 — hosted,
  all 3 platforms, aggregate success).
- Public ABI compatibility obligations are satisfied (D17).
- No unresolved Critical or material Major native finding remains (D29 §4).
- The original affected S01/G01 requirements are satisfactorily reconciled (D26).
- Managed compatibility implications are fully characterized (D19).

**Consequence:** the corrected native candidate `461d4e5` is eligible for **independent native
assurance**. This does **not** authorize managed adoption, upstream submission, or canonical
integration.

### Managed adoption disposition

**AD-2 — Managed adaptation required before adoption.**

The corrected native changes an error identity the managed consumer currently expects: the managed
witness `Enroll_cdc_rejected_on_in_memory_database` asserts `Protocol`/`-16`, but the corrected
native returns `Unsupported`/`-2`. The managed mapper already handles `-2` correctly (no managed
production change is required), but the witness assertions and its XML doc comment must be adapted,
and the exact revised-native + managed pairing must be compatibility-qualified, before the corrected
native is adopted beneath the managed implementation. The experimental unchanged-consumer run
(G18/D20) is deferred and is an adoption blocker, not a native defect.

The currently qualified managed/native combination (native baseline `684fd053` + corrected managed
`e68fcf7`) remains intact and undisturbed (D03, MGT-3).

### Recommended subsequent commissions (proposed, not authorized by this commission)

1. `LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01` — independent native assurance of the
   corrected candidate `461d4e5` (implementer qualification is not independent assurance).
2. `LATTICEDBSHARP-CDC-NATIVE-CONTRACT-ADAPTATION-01` — managed test/doc expectation adaptation
   (MGT-1): update `Enroll_cdc_rejected_on_in_memory_database` to the corrected `Unsupported`/`-2`
   contract and its XML doc.
3. `LATTICEDBSHARP-CDC-MANAGED-NATIVE-COMPATIBILITY-QUALIFICATION-01` — exact revised-native +
   managed pairing compatibility qualification, including the deferred experimental unchanged-consumer
   run (MGT-2, closes G18).

Formal G03 acceptance against the existing qualified native baseline may proceed independently if the
governing acceptance requirements permit the documented native residuals. Adoption of the revised
native baseline is a separate decision and does not retroactively alter the identity of the originally
qualified managed/native combination.
