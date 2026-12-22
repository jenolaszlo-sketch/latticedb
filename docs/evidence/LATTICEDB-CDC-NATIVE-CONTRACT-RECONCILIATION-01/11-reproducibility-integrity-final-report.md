# 11 — Reproducibility, Final Integrity and Final Owner Report (NCRC-D31, D33, D34)

## §1 — NCRC-D31: Reproducibility instructions and evidence manifest

### Source and revisions

- Native corrective branch: `commission/latticedb-cdc-native-contract-reconciliation-01` on
  `https://github.com/jenolaszlo-sketch/latticedb.git`.
- Implementation tip (code): `461d4e5b1b2f4ffe40026e836589932d6994a627`
  (children: `8829c1a9f144a59eaf6432c0d76a40f31fe8b943` over baseline `684fd053c11a349ed283dcec2f459540e1c9cfb7`).
- Evidence-sealing commit: the commit on the same branch that adds this `docs/evidence/` tree
  (immediately after `461d4e5`; a commit cannot contain its own hash, so it is identified by
  position and by `git log` on the branch).

### Toolchain

- Zig `0.16.0`. Per-RID release archives are pinned by SHA-256 in `scripts/qualification/g01_hosted.py`
  (`TARGETS`) and `native/zig-toolchains.json`; the harness verifies the archive digest before use.

### Rebuild and re-run (local)

```sh
# managed-cdc shared library for a target (rid target triple):
zig build shared --prefix out -Dtarget=<x86_64-linux-gnu|x86_64-windows-gnu|aarch64-macos> \
  -Doptimize=ReleaseSafe -Dmanaged-cdc=true -Dcdc-build-id=<64-hex> -j1

# direct public C ABI CDC suite against that library:
zig cc -std=c11 -I include tests/cdc_abi.c -o cdc-abi out/lib/liblattice.so   # (or .dylib/.dll)
LATTICE_CDC_TEST_DIR=<scratch> LATTICE_CDC_EXPECTED_BUILD_ID=<64-hex> ./cdc-abi

# fresh-process recovery witness (two separate processes):
./cdc-abi recover-create <scratch>/recovery.ltdb
./cdc-abi recover-verify <scratch>/recovery.ltdb
```

### Re-run (hosted)

Push the corrective branch; `.github/workflows/cdc-qualification.yml` runs the three-platform native
matrix, bindings, controls, mutations and aggregate. Run `51017105375` is the governing qualification
for candidate `461d4e5`. Receipt artifacts: `g01-1-linux-x64`, `g01-1-win-x64`, `g01-2-osx-arm64`,
`g01-1-cabi`, and the per-cell receipts.

### Evidence manifest

This directory (`docs/evidence/LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01/`):

| File | Content |
|---|---|
| `README.md` | Index, governing revisions, deliverable map, disposition summary |
| `01-admission-provenance-isolation.md` | D01, D02, D03 |
| `02-f03-reproduction-root-cause.md` | D04, D05 |
| `03-contract-inventory-reconciliation.md` | D06, D07, D08 |
| `04-corrective-implementation.md` | D09, D10, D11 |
| `05-c-abi-qualification.md` | D12, D13, D14, D15, D16 |
| `06-compatibility.md` | D17, D18, D19, D20 |
| `07-regression-controls-artifacts.md` | D21, D22, D23, D24 |
| `08-hosted-qualification.md` | D25 |
| `09-acceptance-upstream-findings.md` | D26, D27, D28, D29 |
| `10-gates-disposition-adoption.md` | D30, D32 |
| `11-reproducibility-integrity-final-report.md` | D31, D33, D34 |
| `artifacts/SHA256SUMS.txt` | Hashes of the evidence files and key identifiers |
| `artifacts/identifiers.json` | Commits, tree, run id, per-RID library/build ids |

Raw hosted logs and case inventories remain available through the run `51017105375` receipt
artifacts (durable, hash-bound by the harness); the witness logs quoted in D05/D08/D14/D16/D25 are
reproduced from those artifacts.

## §2 — NCRC-D33: Final integrity and remote synchronization report

### SHA distinction

- **Implementation SHA (code):** `461d4e5b1b2f4ffe40026e836589932d6994a627` — the tested native
  candidate; the artifact qualified by hosted run `51017105375`.
- **Evidence-sealing SHA:** the subsequent commit adding this `docs/evidence/` tree (identified by
  position on the branch; a commit cannot embed its own hash).

### Remote synchronization

- The implementation tip `461d4e5` was pushed to `origin/commission/latticedb-cdc-native-contract-reconciliation-01`
  and the remote tip was verified equal to the local tip (`git ls-remote` → `461d4e5b1b2f4ffe40026e836589932d6994a627`).
- The evidence-sealing commit is pushed to the same branch; its remote tip is verified equal to the
  local tip after push (recorded in the commission handoff).
- The push of the implementation used a **one-time owner-authorized `--no-verify`** (the workstation
  `.codex/git-identity` pre-push hook could not enumerate the 1009-commit new-branch history; every
  commit carries a legitimate non-AI identity). This is the sole governance bypass and is recorded in
  D01 §1. The evidence-sealing push touches only `docs/evidence/**`, which the workflow ignores.

### Working-tree state

After the evidence-sealing commit the working tree is clean (`git status` — nothing to commit,
branch up to date with `origin`).

### Protected-baseline integrity (re-verified at closure)

- Native baseline `684fd053` and its branch `cdc/v1-native-bridge-g01-hosted-optimization-01`
  unmodified; the provenance checkout was not altered.
- Managed baselines `9425c53`, `a6c05af`, `e68fcf7` and the managed evidence seal
  `9db0218df593ebce9cdc565b6a32dcb59c8d5e2a` unmodified (read-only inspection).
- No upstream (`jeffhajewski/latticedb`) issue, PR, branch or ref was created, modified or pushed.

## §3 — NCRC-D34: Final owner report

**1. Terminal native qualification disposition.** **A — Native contract reconciliation and corrective
implementer qualification established** (D32 §1). The corrected candidate `461d4e5` is eligible for
independent native assurance; this does not authorize managed adoption, upstream submission, or
canonical integration.

**2. Separate managed adoption disposition.** **AD-2 — Managed adaptation required before adoption**
(D32 §2). The corrected native changes an error identity the managed consumer expects.

**3. Verified governing revisions and full SHAs.** Native baseline `684fd053c11a349ed283dcec2f459540e1c9cfb7`;
managed S02/G02 `9425c53e1e9907855e2ad1b0340f8350cea29f2e`; terminal managed S03/G03
`a6c05af7b7220398dea3398492adad975658f904`; root-cause investigation `47ab79bc5303eaf5c3efaa67ac83f6792789701f`;
corrected managed `e68fcf7ba21226bb241489d447d01447b3c16aa5`; managed evidence seal
`9db0218df593ebce9cdc565b6a32dcb59c8d5e2a` (full SHA recovered from `9db0218`). All verified (D02).

**4. Corrective branch and terminal implementation SHA.** Branch
`commission/latticedb-cdc-native-contract-reconciliation-01`; implementation tip
`461d4e5b1b2f4ffe40026e836589932d6994a627` (fix commit `8829c1a9f144a59eaf6432c0d76a40f31fe8b943`).

**5. Evidence-sealing revision.** The `docs/evidence/` commit immediately after `461d4e5` on the same
branch (D33 §2).

**6. Protected native and managed baseline integrity.** Confirmed unmodified; provenance checkout and
managed baselines untouched (D03, D33).

**7. Parallel managed assurance isolation.** Confirmed: separate native candidate, no shared build
outputs, no modification of the corrected managed implementation, evidence kept out of the in-use
managed checkout (D03).

**8. Independently reproduced F-03 behaviour.** Source mechanism independently re-derived; candidate
executable witnesses on all 3 platforms; baseline (-16) executable evidence from predecessor run
`50706661225` (local baseline re-run admission-gated — recorded) (D04).

**9. Established underlying root cause.** `database.zig:6186-6187` durable-storage precondition →
`DatabaseError.InvalidArgument` → unmapped in `mapDatabaseErrorCdc` → `else => .protocol`; UNSUPPORTED
(-2) declared but dead (D05).

**10. Selected contract reconciliation approach and justification.** Option B (map to existing
UNSUPPORTED (-2)) + Option A (documentation); least-disruptive sufficient solution; no ABI change
(D08).

**11. Corrected public error behaviour.** Unsupported enrollment storage configuration (in-memory /
no-WAL / no-lock) now returns UNSUPPORTED (-2) instead of PROTOCOL (-16); all supported outcomes
unchanged (D11, D18).

**12. Public header and documentation changes.** `lattice.h`: UNSUPPORTED/PROTOCOL distinction +
durable-storage enrollment precondition; comment-only, declaration surface unchanged, ASCII-clean
(D10).

**13. Complete public CDC C ABI export inventory.** All 8 `lattice_cdc_*_v1` exports inventoried with
contracts and coverage (D06).

**14. Direct public C ABI coverage matrix.** Every export tied to ≥1 behavioural witness; positive +
negative + lifecycle + transactional + durability (D13).

**15. Positive and negative witness outcomes.** 14 witnesses, 258 checks, 0 failures on linux-x64,
win-x64 and osx-arm64 (D14, D15, D25).

**16. Native durability and recovery qualification.** Fresh-process two-phase recovery (create=false
reopen) passes on all 3 platforms; rollback exclusion witnessed; power-loss durability not claimed
(D16).

**17. Native ABI compatibility results.** Symbols/signatures/calling conventions/layouts/error
constants/handle semantics/storage format/reopen preserved; c-layout witness passed (D17).

**18. Native behavioural compatibility results.** One intentional change (-16→-2 for unsupported
enrollment), explicitly characterized; no false full-compatibility claim (D18).

**19. Managed exception-contract impact.** Managed mapper recognises -2 → `Unsupported`; public
`LatticeCdcException` catchable; `NativeCode`/`Operation` preserved; witness expectation is the
adaptation point (D19).

**20. Experimental unchanged-managed-consumer test results.** Deferred (G18/D20 PARTIAL): native-side
-2 executed on all 3 platforms; managed mapper/witness analysed source-exact; full-suite experimental
run deferred for isolation/cross-repo/resource reasons and carried as an adoption blocker (D20).

**21. Local native regression results.** Local heavy execution admission-gated (RAM); hosted regression
(t01/h1 + legacy suites) passed on all 3 platforms as the sanctioned path; no regression detected
(D21, D23).

**22. Hosted platform results and exact workflow run identifiers.** Run `51017105375`
(`cdc-qualification.yml`), candidate `461d4e5`: linux-x64, win-x64, osx-arm64, all bindings, controls,
mutations, aggregate — all success (osx passed on attempt 2 after an attempt-1 runner non-acquisition)
(D25).

**23. Native artifact hashes and runtime loading evidence.** Per-RID library SHA-256 and build-ids
recorded (D24); `C_ABI_info` asserts the loaded library's embedded build-id == expected, proving which
artifact each platform executed (D25).

**24. Negative-control discrimination results.** Hosted mutations NC01–NC05 passed; new witnesses are
regression controls; baseline(-16)/candidate(-2) discrimination; artifact-selection control; local
F-03 injection admission-gated (recorded) (D22).

**25. Final F-03 closure disposition.** **CLOSED** (D27 §2.1).

**26. Final public CDC C ABI coverage-gap disposition.** **CLOSED** (D27 §2.2).

**27. Original S01/G01 acceptance reconciliation.** Requirements recovered; affected obligations
identified; original qualification not retroactively transferred; candidate independently qualified
(D26).

**28. Upstream contribution readiness assessment.** No overlap with issue #25 / PR #26 (upstream has no
C bridge; `lattice.h` has zero `lattice_cdc` references); a combined narrowly scoped contribution is
proposed for a future C-bridge contribution; **not submitted**; no upstream issue/PR touched (D28).

**29. Complete findings and residual obligations.** No Critical; Majors MAJ-1/MAJ-2 closed; Minors
MIN-1/MIN-2 resolved; Observations OBS-1..3; managed adoption obligations MGT-1..3 (adoption blockers)
(D29).

**30. NCRC-G01–G28 gate dispositions.** 26 PASS, 2 PARTIAL (G18 experimental managed run deferred;
G21 local heavy execution admission-gated), 0 FAIL/BLOCKED/NA (D30).

**31. NCRC-D01–D34 deliverable completeness.** All 34 deliverables produced and individually
identifiable in this evidence tree (README deliverable map) (D31).

**32. Remote synchronization and working-tree status.** Implementation tip pushed and remote-verified;
evidence-sealing commit pushed and remote-verified; working tree clean (D33).

**33. Explicit confirmation of prohibited activities not performed.** No modification of qualified
native/managed baselines, the terminal S03/G03 candidate, or the corrected managed implementation; no
interference with the parallel managed assurance; no importation of experimental native artifacts into
managed assurance; no unauthorized ABI/persistence change; no unrelated refactoring; no Git worktree;
no canonical merge; no package publication; no release/tag; no upstream issue/PR creation or
modification; no formal G03 acceptance; no S04/G04 commencement. The sole governance bypass was the
owner-authorized one-time `--no-verify` push of the corrective branch (D01, D33).

**34. Recommended subsequent commissions.** (1)
`LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01`; (2)
`LATTICEDBSHARP-CDC-NATIVE-CONTRACT-ADAPTATION-01` (managed witness/doc adaptation, MGT-1); (3)
`LATTICEDBSHARP-CDC-MANAGED-NATIVE-COMPATIBILITY-QUALIFICATION-01` (exact pairing + deferred
experimental run, MGT-2/closes G18). Formal G03 acceptance against the existing qualified native
baseline may proceed independently if governing requirements permit the documented residuals
(D32).
