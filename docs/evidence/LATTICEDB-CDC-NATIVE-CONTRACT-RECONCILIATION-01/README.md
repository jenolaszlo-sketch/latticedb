# LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01 — Evidence Index

Commission: **Native LatticeDB CDC public contract reconciliation** (F-03 error-contract
correction + direct public C ABI CDC qualification), executed on an isolated native
corrective candidate that preserves the qualified native S01/G01 baseline and the
corrected managed candidate.

## Governing revisions (independently verified)

| Artifact | Full SHA / identity | Verification |
|---|---|---|
| Native S01/G01 qualified baseline | `684fd053c11a349ed283dcec2f459540e1c9cfb7` | `git rev-parse` in native fork checkout; tree `f5391c63927a89e053d38cba3e4dee8dff7cb26b`; header SHA-256 `c26921a3c0a7c73172b12ef60989b9fe5f8971802ca6d84a89f4db424298e1db` (matches `native/upstream.json`) |
| Native corrective candidate — implementation | `461d4e5b1b2f4ffe40026e836589932d6994a627` (tip; children of `8829c1a9f144a59eaf6432c0d76a40f31fe8b943` over baseline `684fd053`) | pushed to `origin/commission/latticedb-cdc-native-contract-reconciliation-01`; remote tip verified == local |
| Managed S02/G02 qualified baseline | `9425c53e1e9907855e2ad1b0340f8350cea29f2e` | `git rev-parse` (read-only) |
| Original terminal managed S03/G03 candidate | `a6c05af7b7220398dea3398492adad975658f904` | preserved on `cdc/v3-managed-implementation-s03` |
| Native-boundary root-cause investigation | `47ab79bc5303eaf5c3efaa67ac83f6792789701f` | investigation branch; not imported |
| Corrected managed implementation | `e68fcf7ba21226bb241489d447d01447b3c16aa5` | read-only inspection |
| Managed evidence-sealing revision | `9db0218df593ebce9cdc565b6a32dcb59c8d5e2a` | full SHA recovered (`9db0218` = this) |
| Hosted native qualification run | `51017105375` (workflow `cdc-qualification.yml`, candidate `461d4e5`) | see `08-hosted-qualification.md` |

## Repository identity

- **Native corrective candidate repository:** `https://github.com/jenolaszlo-sketch/latticedb.git`
  (owner fork; registered workstation checkout `latticedb-cdc-fork` at
  `D:\temp\LATTICEDB-CDC-READINESS-01T\checkout` was used as the provenance source and was
  **not** modified). Upstream maintainer remote `https://github.com/jeffhajewski/latticedb.git`
  was **not** pushed to.
- **Corrective branch:** `commission/latticedb-cdc-native-contract-reconciliation-01`.
- **Isolated working clone:** `D:\temp\LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01\native`
  (registered workstation workspace `LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01`, type
  Clone). No Git worktree was created.

## Evidence location rationale

The commission record lives on the **native corrective candidate branch** alongside the code
it qualifies. The shared `LatticeDBSharp` canonical checkout is concurrently in use by the
parallel managed independent-assurance commission; creating the evidence there would require
disturbing that checkout or an additional clone, both disallowed by the isolation rules. The
native fork is the registered public repository for the native engine and its workflow already
ignores `docs/evidence/**` for build triggering, so sealing evidence here does not perturb
qualification runs. The managed-compatibility assessment (WP13) is recorded here as a
read-only assessment of `LatticeDBSharp` at `e68fcf7`.

## Deliverable map (NCRC-D01 … NCRC-D34)

| Deliverable | Location |
|---|---|
| D01 Commission admission and scope register | `01-admission-provenance-isolation.md` §1 |
| D02 Repository and governing revision provenance | `01-admission-provenance-isolation.md` §2 |
| D03 Protected baseline and parallel isolation report | `01-admission-provenance-isolation.md` §3 |
| D04 F-03 reproduction evidence | `02-f03-reproduction-root-cause.md` §1 |
| D05 Native root-cause and error-propagation analysis | `02-f03-reproduction-root-cause.md` §2 |
| D06 Complete public CDC C ABI contract inventory | `03-contract-inventory-reconciliation.md` §1 |
| D07 Contract discrepancy and requirements register | `03-contract-inventory-reconciliation.md` §2 |
| D08 Contract reconciliation options and decision record | `03-contract-inventory-reconciliation.md` §3 |
| D09 Corrective implementation change register | `04-corrective-implementation.md` §1 |
| D10 Public header and documentation change report | `04-corrective-implementation.md` §2 |
| D11 Native error classification witness matrix | `04-corrective-implementation.md` §3 |
| D12 Direct C ABI CDC test infrastructure | `05-c-abi-qualification.md` §1 |
| D13 Public CDC export-to-witness coverage matrix | `05-c-abi-qualification.md` §2 |
| D14 Positive behavioural witness evidence | `05-c-abi-qualification.md` §3 |
| D15 Negative and configuration-boundary evidence | `05-c-abi-qualification.md` §4 |
| D16 Native durability and recovery evidence | `05-c-abi-qualification.md` §5 |
| D17 Public ABI compatibility analysis | `06-compatibility.md` §1 |
| D18 Behavioural compatibility analysis | `06-compatibility.md` §2 |
| D19 Managed boundary impact assessment | `06-compatibility.md` §3 |
| D20 Experimental managed compatibility execution | `06-compatibility.md` §4 |
| D21 Native baseline regression results | `07-regression-controls-artifacts.md` §1 |
| D22 Negative-control discrimination report | `07-regression-controls-artifacts.md` §2 |
| D23 Local execution and resource-admission record | `07-regression-controls-artifacts.md` §3 |
| D24 Native artifact provenance and hash inventory | `07-regression-controls-artifacts.md` §4 |
| D25 Hosted cross-platform qualification evidence | `08-hosted-qualification.md` |
| D26 Original S01/G01 acceptance reconciliation | `09-acceptance-upstream-findings.md` §1 |
| D27 F-03 and public C ABI coverage-gap closure assessment | `09-acceptance-upstream-findings.md` §2 |
| D28 Upstream contribution readiness proposal | `09-acceptance-upstream-findings.md` §3 |
| D29 Findings and residual obligations register | `09-acceptance-upstream-findings.md` §4 |
| D30 Gate disposition matrix (NCRC-G01…G28) | `10-gates-disposition-adoption.md` §1 |
| D31 Reproducibility instructions and evidence manifest | `11-reproducibility-integrity-final-report.md` §1 |
| D32 Managed/native adoption and follow-up recommendation | `10-gates-disposition-adoption.md` §2 |
| D33 Final integrity and remote synchronization report | `11-reproducibility-integrity-final-report.md` §2 |
| D34 Final owner report | `11-reproducibility-integrity-final-report.md` §3 |

## Terminal disposition (summary — see D30/D34 for the full matrix)

To be finalized upon hosted-run completion. See `10-gates-disposition-adoption.md` and
`11-reproducibility-integrity-final-report.md`.
