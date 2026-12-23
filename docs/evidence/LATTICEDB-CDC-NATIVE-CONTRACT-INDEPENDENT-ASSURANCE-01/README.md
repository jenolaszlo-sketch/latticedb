# LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01 — Evidence Index

Commission: **Independent, evidence-driven assurance of the corrected LatticeDB native CDC
public C ABI contract**, established by LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01.
This commission is the independent assurance authority; it is not the corrective implementer
and treats every predecessor conclusion as a claim requiring verification.

## Governing revisions (independently verified in this commission)

| Artifact | Full SHA / identity | Verification performed here |
|---|---|---|
| Native repository | `https://github.com/jenolaszlo-sketch/latticedb.git` | fresh isolated clone from this remote; registered checkout `latticedb-cdc-fork` untouched |
| Protected native baseline | `684fd053c11a349ed283dcec2f459540e1c9cfb7` | `git rev-parse`; tree `f5391c63927a89e053d38cba3e4dee8dff7cb26b`; remote branch `cdc/v1-native-bridge-g01-hosted-optimization-01` tip == baseline; header SHA-256 `c26921a3c0a7c73172b12ef60989b9fe5f8971802ca6d84a89f4db424298e1db` recomputed from the blob |
| Corrective implementation commit | `8829c1a9f144a59eaf6432c0d76a40f31fe8b943` | `git rev-parse`; tree `0e87596b75b8e729674fb636bd3b1526a9cb0ec1`; diff scoped to `include/lattice.h` + `src/api/c_api.zig` only |
| Qualification candidate | `461d4e5b1b2f4ffe40026e836589932d6994a627` | `git rev-parse`; tree `1983bce870ea76ad6019f943fd866dfc21c8333d`; delta over the implementation commit touches only `.github/workflows/cdc-qualification.yml`, `scripts/qualification/g01_hosted.py`, `tests/cdc_abi.c`; header SHA-256 `DFCD9B1FBF3B43B368A681B6FD9C10B246C2C61BD857812BFD4DEED7207A9F67` recomputed from the blob |
| Predecessor evidence seal | `3912699d6bb4d3be13326a5324c6fb9a2eddce6e` | `git rev-parse`; tree `534894f57b3ee4be82e4b28803f33efd8192b809`; delta over the candidate touches only `docs/evidence/**` (14 files) |
| Ancestry | `684fd053 → 8829c1a → 461d4e5 → 3912699` | `git merge-base --is-ancestor` exit 0 for each consecutive pair |
| Managed S02/G02 baseline | `9425c53e1e9907855e2ad1b0340f8350cea29f2e` | `git rev-parse` (read-only) in the managed checkout; ancestor of the managed terminal revision |
| Terminal managed S03 candidate | `a6c05af7b7220398dea3398492adad975658f904` | `git rev-parse` (read-only); ancestor of the managed terminal revision |
| Corrected managed implementation | `e68fcf7ba21226bb241489d447d01447b3c16aa5` | `git rev-parse` (read-only); ancestor of the managed terminal revision |
| Managed evidence seal (remediation commission) | `9db0218df593ebce9cdc565b6a32dcb59c8d5e2a` | `git rev-parse` (read-only); exists on `commission/latticedbsharp-cdc-s03-g03-managed-boundary-corrective-remediation-01` |
| Managed acceptance terminal revision | `4a27c29e97965f084fef665f76f892463f221db6` | `git rev-parse` (read-only); current managed checkout HEAD, clean tree |
| Predecessor hosted qualification | run `51017105375`, candidate `461d4e5` | reconciled against GitHub API + downloaded receipt artifacts (see `10-cross-platform-hosted.md`) |
| This commission's independent hosted execution | run `51198785615`, branch `commission/latticedb-cdc-native-contract-independent-assurance-01`, head `3912699` | dispatched via `workflow_dispatch`; reconciled in `10-cross-platform-hosted.md` |
| Native toolchain | Zig `0.16.0`; win-x64 archive SHA-256 `68659eb5f1e4eb1437a722f1dd889c5a322c9954607f5edcf337bc3684a75a7e` | archive digest recomputed before use; `zig.exe` SHA-256 `086ce9d47ba42f33a514e1a6e04eb1d4a8fa1d75e0868e0213caad447c91e864` matches the compiler identity recorded in the predecessor's hosted build manifest |

Note on the predecessor's cited investigation revision `47ab79bc5303eaf5c3efaa67ac83f6792789701f`
and cited investigation run `50706661225`: the predecessor cited them without repository
attribution; an initial native-fork-scoped search missed them and this commission provisionally
classified them unrecoverable. **Subsequent verification recovered and verified both in the
managed repository** `jenolaszlo-sketch/lattice-db-sharp` (investigation branch; the sealed
witness logs show the baseline `rc=-16` observation on all three platforms). See finding
F-IA-02 (`13-findings-gates-disposition.md`, corrected classification) — and the substantive
baseline behaviour is additionally re-established executably in this commission
(`03-root-cause-reproduction.md`).

## Repository identity and isolation

- **Isolated commission workspace:** `D:\temp\LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01`
  (registered workstation workspace, type Clone, canonical repository
  `D:\temp\LATTICEDB-CDC-READINESS-01T\checkout` = registered `latticedb-cdc-fork`).
- **Isolated clone:** `...\native` — a fresh `git clone` of the native fork remote created by
  this commission. **No Git worktree was created.** The predecessor implementation environment
  was used read-only for provenance inspection only; all builds and executions happened here.
- **Assurance branch:** `commission/latticedb-cdc-native-contract-independent-assurance-01`,
  based on `3912699` (predecessor evidence seal). Production source on this branch is
  byte-identical to qualification candidate `461d4e5`: the only deltas are additive
  `docs/evidence/**` content (the predecessor's sealed package and this package).
- **Shared checkouts untouched:** the registered native fork checkout
  (`D:\temp\LATTICEDB-CDC-READINESS-01T\checkout`, HEAD `684fd05`, clean) and the managed
  canonical checkout (`C:\Users\Laszlos\source\repos\LatticeDBSharp`, HEAD `4a27c29`, clean)
  were inspected read-only and not modified. The predecessor workspace
  (`D:\temp\LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01`) was not disturbed.

## Deliverable map (NIA-D01 … NIA-D30)

| Deliverable | Location |
|---|---|
| D01 Commission charter and governance admission | `01-admission-governance-workspace.md` §1 |
| D02 Workspace and resource admission report | `01-admission-governance-workspace.md` §2 |
| D03 Candidate identity and ancestry manifest | `02-candidate-identity-integrity.md` §1 |
| D04 Predecessor evidence integrity report | `02-candidate-identity-integrity.md` §2 |
| D05 Governance exception reconciliation | `02-candidate-identity-integrity.md` §3 |
| D06 Independent original-defect reproduction | `03-root-cause-reproduction.md` §1 |
| D07 Corrected behaviour reproduction | `03-root-cause-reproduction.md` §2 |
| D08 Root-cause and corrective-scope assessment | `03-root-cause-reproduction.md` §3 |
| D09 Error taxonomy and reachability analysis | `04-corrective-scope-taxonomy-contract.md` §1 |
| D10 Public contract documentation assessment | `04-corrective-scope-taxonomy-contract.md` §2 |
| D11 Static and binary ABI compatibility report | `05-abi-compatibility.md` |
| D12 Public CDC export coverage matrix | `06-export-coverage-witness-spec.md` §1 |
| D13 Independent witness specification | `06-export-coverage-witness-spec.md` §2 |
| D14 Independent witness source and execution evidence | `07-independent-witness-execution.md` + `witness/` + `logs/` |
| D15 Transactional semantics assessment | `08-transactional-durability.md` §1 |
| D16 Fresh-process durability assessment | `08-transactional-durability.md` §2 |
| D17 Regression evidence reconciliation | `09-regression-oracle-reconciliation.md` §1 |
| D18 Oracle and negative-control qualification | `09-regression-oracle-reconciliation.md` §2 |
| D19 Cross-platform execution matrix | `10-cross-platform-hosted.md` §1 |
| D20 Hosted run and attempt reconciliation | `10-cross-platform-hosted.md` §2 |
| D21 Artifact-load and build-identity evidence | `10-cross-platform-hosted.md` §3 |
| D22 Managed consumer-impact assessment | `11-managed-impact-adoption.md` §1 |
| D23 MGT-1/MGT-2 reconciliation | `11-managed-impact-adoption.md` §2 |
| D24 Predecessor G18/G21 reconciliation | `12-predecessor-gates-reconciliation.md` |
| D25 Independent findings register | `13-findings-gates-disposition.md` §1 |
| D26 Gate ledger (machine- and human-readable) | `13-findings-gates-disposition.md` §2 + `artifacts/gate-ledger.json` |
| D27 Terminal qualification decision | `13-findings-gates-disposition.md` §3 |
| D28 Managed adaptation handoff | `14-handoff-closure-final-report.md` §1 |
| D29 Protected baseline and workspace closure verification | `14-handoff-closure-final-report.md` §2 |
| D30 Final owner report | `14-handoff-closure-final-report.md` §3 |

Supporting material:

- `witness/nw_cdc_abi.c` — the independent public C ABI witness suite (source).
- `witness/verify_exports.py` — independent PE/ELF/Mach-O export verifier (source).
- `logs/` — captured execution logs of every local run (suites, witnesses, probes, recovery,
  crash witness, export verification).
- `artifacts/identifiers.json` — machine-readable candidate, build and run identifiers.
- `artifacts/gate-ledger.json` — machine-readable gate ledger.
- `artifacts/SHA256SUMS.txt` — hash manifest of this evidence directory.

## Terminal disposition (summary)

**Disposition A — Independent native qualification established**, with managed adoption
**withheld** (AD-2 characterization independently confirmed). Full derivation, gate ledger and
residual limitations: `13-findings-gates-disposition.md`. This disposition does not authorize
managed adoption, canonical integration, upstream submission or release.