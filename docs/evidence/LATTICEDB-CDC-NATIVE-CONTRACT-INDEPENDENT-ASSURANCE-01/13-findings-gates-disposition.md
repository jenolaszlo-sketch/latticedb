# 13 — Findings Register, Gate Ledger and Terminal Qualification Decision (NIA-D25, D26, D27)

## §1 — NIA-D25: Independent findings register

Classification per the commission's findings taxonomy (Critical / Major / Minor / Observation),
by actual impact.

### Critical findings

**None.** No incorrect candidate identity; no fabricated or materially misleading qualification
evidence; no undetected incompatible ABI change; no corruption or fundamental
transaction/durability contract failure. Every predecessor qualification claim that this
commission could re-execute was re-executed and confirmed; the claims that could not be
re-executed from sealed artifacts are recorded as unrecoverable citations (F-IA-02), not as
false evidence — the predecessor's report was transparent about the underlying limitation.

### Major findings

**None.** Error classification is correct and precisely scoped; public ABI coverage is
complete; all mandatory platforms are qualified; the oracles are discriminating; the native
correctness claim is supported by executable evidence.

### Minor findings

| ID | Finding | Severity basis | Disposition |
|---|---|---|---|
| F-IA-01 | The predecessor's `SHA256SUMS.txt` seals CRLF working-tree bytes from the predecessor's Windows checkout; 12 of 13 listed hashes do not reproduce from the committed LF blobs on a clean checkout. Content equivalence verified modulo EOL for all 14 files (14/14). | Bounded evidence integrity/portability defect; does not invalidate the underlying evidence (content verified equivalent); an independent verifier on a clean checkout cannot reproduce the manifest. | Recorded. Recommended practice for future evidence seals: manifest the committed blob bytes (or pin `eol` attributes for evidence trees), not working-tree bytes. Not a qualification blocker. |
| F-IA-02 | The predecessor's evidence cites investigation run `50706661225` (baseline executable witness matrix) and investigation commit `47ab79bc…` (root-cause investigation) **without repository attribution**. An initial native-fork-scoped search could not recover them (HTTP 404; absent from the fork's 58-run history and from the predecessor's native clone) and this commission provisionally classified them unrecoverable. **Subsequent verification corrected that classification: both citations are recoverable — in the managed repository.** Commit `47ab79bc5303eaf5c3efaa67ac83f6792789701f` ("Investigation: seal hosted witness matrix evidence (run 50706661225)") exists on `commission/latticedbsharp-cdc-s03-g03-native-boundary-root-cause-investigation-01` in `jenolaszlo-sketch/lattice-db-sharp` and seals the hosted witness logs; run `50706661225` exists in that repository's Actions history (workflow "CDC enrollment boundary investigation witness"; jobs witness-linux-x64, witness-macos-arm64, witness-windows-x64 — all success; push event; head `a69bf077…`). The sealed logs were read and verified: `W2 cdc_enroll(:memory:) rc=-16 <-- F-01 observation` on **all three platforms**, 0 failures — the predecessor's baseline (-16) witness matrix is genuine and recoverable. | The citations were incomplete (no repository attribution), causing verification friction — including a provisional misclassification by this commission, recorded and corrected here in the interest of symmetric accuracy. The underlying evidence is intact and was independently verified; it is also independently superseded by this commission's own executable baseline reproduction (independent baseline build + public-ABI execution: -16/-16/-16/0). | Recorded as a **bounded evidence-citation/attribution defect** (Minor): citations should carry repository attribution so independent verifiers can recover them without inference. The predecessor's NCRC-G03 evidence chain is verified complete: source mechanism + investigation witness matrix (recovered, -16 on all 3 platforms) + candidate witnesses (-2 on all 3 platforms) + this commission's executable reproduction. Not a qualification blocker. |
| F-IA-03 | `include/lattice.h` comment for `lattice_cdc_trim_v1` says the `removed` output "may be NULL", but the CDC-domain implementation returns ARGUMENT (-1) for NULL (the referenced `lattice_changefeed_trim` genuinely accepts NULL). The comment is byte-identical at the baseline — **pre-existing; not introduced by this candidate**; outside the F-03 corrective scope. A C consumer following the comment literally receives ARGUMENT. | Bounded documentation inconsistency in the public contract; witnessed executably (NW-15 records `trim_null_removed_code=-1`); does not affect the F-03 correction or any witnessed behaviour. | Recorded, not repaired (commission boundary: no production/header modification in this commission). Recommended for the next contract-touching commission: align the comment with the CDC-domain contract (or the implementation with the comment). |

### Observations (improvement opportunities, not qualification defects)

| ID | Observation |
|---|---|
| OBS-IA-1 | The hosted win-x64 library is not byte-reproducible across hosts (this commission's independent win-x64 build: same size 3,680,256, same build inputs, same embedded build-id `a7f2566b…`, different binary hash `ba36cc6c…` vs hosted `3bc86ebd…`). Cross-host hash identity is not required for ABI compatibility (commission §9.2); the build-id binds identical build inputs, and each binary carries its own runtime artifact-identity assertion. The predecessor's repeat-build determinism check was same-machine; cross-machine reproducibility, if ever desired, would need build-path/timestamp neutralization. |
| OBS-IA-2 | The hosted build-input manifest field `archiveSha256` carries the archive *extension* string (`"zip"`) rather than the digest, due to the harness's `TARGETS` tuple indexing (`build_input` uses `TARGETS[rid][5]`, the extension; the digest is `[6]`). The actual per-platform archive digests **are** enforced at toolchain installation (`install_zig` requires the digest match, verified for win-x64 here against `68659eb5…`). Consistent across all platforms and both runs; no qualification impact. Recommended: correct the field to carry the digest. |
| OBS-IA-3 | The new mapping arm's exactness depends on `DatabaseError.InvalidArgument` remaining the sole InvalidArgument source within the enrollment path. This is statically verified true at the candidate (complete reachability enumeration, `04` §1) and recorded in the in-code comment. Future changes to `enrollChangefeedCdc` or its helpers that introduce new InvalidArgument sources would silently broaden the arm's effect; such changes should re-validate the exclusivity (the predecessor's OBS-2 makes the same point for `mapDatabaseErrorCdc`'s `else => .protocol` catch-all). |

### Managed adoption obligations (not native defects — carried, not reclassified)

- **MGT-1** (confirmed + extended): managed witness `Enroll_cdc_rejected_on_in_memory_database`
  (assertions + XML doc) and the version-conditional `EnrollCdc` doc surface require adaptation
  when the corrected native is adopted. Owner: the managed adaptation commission.
- **MGT-2** (open): exact revised-native + managed pairing compatibility qualification,
  including the deferred G18 experimental execution. Owner: the consolidated compatibility/
  final-qualification commission.
- **MGT-3** (honored): the currently qualified managed/native combination remains intact.

## §2 — NIA-D26: Gate ledger

The full gate ledger (IA-G01…IA-G31) is maintained in human-readable form in this report's
companion table and machine-readable form in `artifacts/gate-ledger.json`. Each gate records:
requirement, evidence references, execution/inspection method, candidate identity
(`461d4e5b1b2f4ffe40026e836589932d6994a627` throughout, plus the local baseline
`684fd053…` where applicable), platform where applicable, outcome, limitations and finding
references.

| Gate | Requirement | Status | Key evidence / limitation |
|---|---|---|---|
| IA-G01 | Governance and workspace admission | **PASS** | registered isolated Clone workspace; preflight allowed; governance recovered and obeyed (`01`) |
| IA-G02 | Protected baseline verification | **PASS** | baseline branch tip unchanged; registered fork checkout clean; managed baselines intact at admission and closure (`02`, `14`) |
| IA-G03 | Candidate identity and ancestry | **PASS** | full anchors, trees, ancestry, implementation/evidence boundaries verified in a fresh clone; tested candidate == declared implementation candidate (`02`) |
| IA-G04 | Predecessor evidence integrity | **PASS** (with F-IA-01; F-IA-02 corrected) | package complete and content-verified; manifest portability defect recorded; cited investigation artifacts recovered and verified in the managed repository (`02`) |
| IA-G05 | Governance exception reconciliation | **PASS** | predecessor exception documented, not reused; this commission's pushes passed the unmodified hook (`02`) |
| IA-G06 | Original defect reproduction | **PASS** | independent baseline build + public C ABI execution: -16/-16/-16/0 (`03`) |
| IA-G07 | Corrected behaviour reproduction | **PASS** | -2/-2/-2/0 on the candidate; 258-check + 269-check suites pass (`03`, `07`) |
| IA-G08 | Independent root-cause confirmation | **PASS** | five-link chain confirmed; dead-UNSUPPORTED grep; bounded differential (`03`) |
| IA-G09 | Corrective delta scope | **PASS** | one switch arm + header docs (production); qualification delta verified (`04`) |
| IA-G10 | Error-mapper reachability and classification | **PASS** | InvalidArgument exclusivity proven by complete reachability enumeration; no reclassification (`04`) |
| IA-G11 | Public contract documentation consistency | **PASS** (with F-IA-03) | contract explicit for independent consumers; one pre-existing trim-comment inconsistency recorded (`04`) |
| IA-G12 | Static ABI compatibility | **PASS** | comment-stripped headers byte-identical; declaration sets identical (`05`) |
| IA-G13 | Binary export compatibility | **PASS** | 8/8 CDC exports in all platform binaries; baseline==candidate export sets (`05`) |
| IA-G14 | Complete public CDC export inventory | **PASS** | eight exports inventoried from the verified header + symbol tables (`06`) |
| IA-G15 | Independent positive C ABI witnesses | **PASS** | 269 checks 0 failures on the candidate (`07`) |
| IA-G16 | Independent negative C ABI witnesses | **PASS** | negative witnesses pass on candidate; exactly the 8 F-03 identity checks fail on baseline (`07`, `09`) |
| IA-G17 | Lifecycle and rejected-state semantics | **PASS** | rejection/no-state/coherence/lifecycle witnesses (`07`) |
| IA-G18 | Commit visibility and rollback exclusion | **PASS** | ledger visibility; rollback exclusion with vacuity guard; unchanged on both libraries (`08`) |
| IA-G19 | Fresh-process durability recovery | **PASS** | NW-11 process-boundary recovery; NW-16 abrupt-termination observation (bounded); hosted recovery on 3 platforms (`08`) |
| IA-G20 | Regression replay | **PASS** | local win-x64 replay (t01/h1/CABI/NW) + hosted legacy replay verified (1,876 cases/platform × 3); local heavy full-suite replay not admitted — recorded limitation, hosted carried (`09`) |
| IA-G21 | Oracle discrimination and negative controls | **PASS** | NC01–NC05 verified; baseline-as-incorrect-mapping executed; further-direction controls covered (`09`) |
| IA-G22 | Linux x64 qualification | **PASS** | predecessor hosted run verified + this commission's independent run linux-x64 cell green (`10`) |
| IA-G23 | Windows x64 qualification | **PASS** | predecessor hosted + independent hosted win-x64 cell green + comprehensive local win-x64 execution (`10`, `07`) |
| IA-G24 | macOS arm64 qualification | **PASS** | predecessor hosted run osx cell verified (attempt 2 success; attempt 1 = 0-step runner non-acquisition) + this commission's independent run osx cell: runner-non-acquisition-blocked in every attempt (0 executed steps; recorded as an environmental constraint on the independent re-execution, not a platform gap) (`10`) |
| IA-G25 | Runtime artifact identity and provenance | **PASS** | embedded build-id assertions in every execution; artifact hashes recomputed; container architecture checks (`10`) |
| IA-G26 | Hosted attempt and aggregation reconciliation | **PASS** | predecessor run fully reconciled (attempts, provenance, aggregation admissibility); independent run attempt structure reconciled (12/13 cells green; osx capacity-blocked, honestly recorded) (`10`) |
| IA-G27 | Managed consumer-impact characterization | **PASS** | AD-2 independently confirmed; full adaptation surface mapped; no managed production behavior change required (`11`) |
| IA-G28 | MGT-1/MGT-2 adoption obligation reconciliation | **PASS** | MGT-1 confirmed + extended; MGT-2 open, owned by the consolidated subsequent commission; MGT-3 honored (`11`) |
| IA-G29 | Predecessor G18/G21 reconciliation | **PASS** | G18 = deferred managed-adoption obligation; G21 = local-resource limitation with verified admissible hosted coverage; no artificial closure (`12`) |
| IA-G30 | Protected repository and workspace integrity | **PASS** | closure verification: all protected state intact; no worktrees created; production untouched (`14`) |
| IA-G31 | Final evidence integrity and disposition derivation | **PASS** | SHA256SUMS generated from committed-blob-verified bytes (F-IA-01 remediation); disposition derived from this ledger (`13` §3, `artifacts/`) |

**Summary: 31 PASS, 0 FAIL, 0 BLOCKED, 0 PARTIAL, 0 N/A** — with three Minor findings
(F-IA-01/02/03) and three observations recorded, none qualification-blocking, and two
recorded limitations (local heavy full-suite replay not admitted — hosted carried; independent
osx re-execution runner-blocked — predecessor verified hosted evidence carries the platform).

## §3 — NIA-D27: Terminal qualification decision

### Disposition

**A — Independent native qualification established.**

### Derivation against the charter's disposition-A criteria

| Criterion | Status | Basis |
|---|---|---|
| Candidate provenance and integrity established | **Met** | IA-G02/G03/G04: full anchors, ancestry, boundaries, remote tips, evidence content verified in a fresh independent clone |
| F-03 independently verified as resolved | **Met** | IA-G06/G07/G08: original defect reproduced executably on the protected baseline (-16/-16/-16/0); corrected behaviour reproduced on the candidate (-2/-2/-2/0); mechanism confirmed link-by-link; change precisely bounded (8 identity checks differ, 261 identical) |
| Native ABI compatibility established | **Met** | IA-G12/G13: static identity (comment-stripped headers byte-identical) + binary export identity across baseline/candidate and local/hosted builds on all three platform formats |
| Error taxonomy correctness independently supported | **Met** | IA-G10/G11: InvalidArgument exclusivity proven; taxonomy discrimination witnessed; PROTOCOL retains fail-closed meaning; contract documentation consistent (one pre-existing trim-comment inconsistency recorded, F-IA-03) |
| All eight public CDC exports receive adequate behavioural coverage | **Met** | IA-G14/G15/G16/G17: independent suite covers all eight exports across positive, negative, lifecycle, error-handling, ownership, transactional and durability dimensions; predecessor suite reconciled |
| Transactional and durability obligations adequately witnessed | **Met** | IA-G18/G19: commit visibility, rollback exclusion (with vacuity guard), fresh-process recovery on a genuine process boundary, abrupt-termination crash-consistency observed and bounded |
| Mandatory platform qualification established | **Met** | IA-G22/G23/G24: linux-x64 and win-x64 independently re-executed (predecessor run verified + this commission's independent run + local win-x64 execution); macOS arm64 qualified by the verified predecessor hosted run (receipts, hashes, build-ids independently re-verified) — this commission's independent osx re-execution was runner-non-acquisition-blocked in every attempt (0 executed steps; environmental constraint recorded, platform obligation carried by the verified admissible evidence) |
| No unresolved Critical or qualification-blocking Major findings | **Met** | §1: zero Critical, zero Major; three Minor findings recorded (none qualification-blocking); three observations |
| Residual limitations demonstrably outside the mandatory native qualification scope | **Met** | (1) local heavy full-suite replay not RAM-admitted — the identical suites were executed on all three platforms in two hosted runs (predecessor verified + independent run's green cells); (2) independent osx re-execution capacity-blocked — platform qualification carried by verified admissible hosted evidence; (3) predecessor citations F-IA-02 unrecoverable — substantively superseded by executable reproduction; (4) managed adoption obligations MGT-1/MGT-2 — adoption-scope, not native-correctness |

### Consequences

1. The corrected native candidate `461d4e5` (verified on the assurance branch at base `3912699`,
   production source byte-identical) **may proceed to managed contract adaptation**
   (`LATTICEDBSHARP-CDC-NATIVE-CONTRACT-ADAPTATION-01`, per the consolidated handoff).
2. Disposition A **does not** authorize: managed adoption (withheld — AD-2, exact-pair
   compatibility qualification MGT-2/G18 precedes it), canonical integration, upstream
   submission, package publication, release, or formal S03/G03 acceptance. These remain
   subsequent owner decisions.
3. The currently qualified managed/native combination (native `684fd053` + corrected managed,
   terminal `4a27c29`) remains intact and undisturbed (MGT-3 honored; closure-verified).

### Decision quality statement

This disposition is evidence-derived, not inherited: every predecessor qualification claim
material to the decision was re-executed or re-verified independently (or, where
unrecoverable, recorded as such and substantively substituted). The decision is bounded:
limitations are explicit, owned, and outside native-correctness scope. The objective —
independently defensible qualification, not an A disposition at any cost — is met: the
evidence supports A on its own terms, and the recorded Minor findings and limitations are
disclosed without minimization.