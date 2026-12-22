# 01 — Commission Admission, Provenance and Isolation (NCRC-D01, D02, D03)

## §1 — NCRC-D01: Commission admission and scope register

**Commission:** LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01.

**Governing question:** can the native LatticeDB CDC public contract be made explicit,
internally consistent, predictably diagnosable and directly verifiable through the public
C ABI, while preserving supported CDC behavioural semantics, compatibility and the integrity
of the qualified native S01/G01 baseline?

**Two unresolved native obligations addressed:**

1. **F-03 — Native CDC contract inconsistency.** Undocumented enrollment preconditions and
   insufficiently specific native error reporting through PROTOCOL (-16).
2. **Public CDC C ABI coverage gap.** The native public C ABI qualification did not, on every
   mandatory platform, directly exercise the `lattice_cdc_*_v1` entry points with the new
   behavioural obligations this commission introduces.

**Authorized scope exercised (see §5.1 of the commission):** investigation, F-03 reproduction,
header/contract reconciliation, narrowly scoped native corrective implementation, native public
C ABI CDC tests, native test-workflow extension, isolated native artifact construction and
qualification, read-only managed compatibility assessment, a dedicated corrective branch and
sealed evidence, and an upstream contribution proposal prepared but **not** submitted.

**Prohibited activities confirmed NOT performed (commission §15):** no modification of the
qualified native S01/G01 baseline; no modification of the qualified managed S02/G02 baseline;
no modification of the original terminal managed S03/G03 candidate; no modification of the
corrected managed implementation; no interference with the concurrent managed independent
assurance; no importation of experimental native artifacts into managed assurance; no
unauthorized public ABI change; no persistence-format change; no unrelated native refactoring;
no Git worktree creation; no canonical integration or merge; no package publication; no release
creation or tagging; no upstream issue/pull-request creation or modification; no formal G03
acceptance; no S04/G04 commencement.

**One owner authorization obtained during execution:** the workstation `.codex/git-identity`
pre-push hook could not enumerate a 1009-commit new-branch push (a technical failure during
full-history verification, not an identity-policy violation — every commit carries a legitimate
non-AI identity). The owner authorized a **one-time `git push --no-verify`** for the corrective
branch only. This is recorded as the sole governance bypass; all other governance controls were
respected.

## §2 — NCRC-D02: Repository and governing revision provenance

### Native repository identity

- **Corrective candidate repository (owner fork):** `https://github.com/jenolaszlo-sketch/latticedb.git`
  — registered in the workstation governance registry as `latticedb-cdc-fork`.
- **Provenance source checkout (read-only, unmodified):** `D:\temp\LATTICEDB-CDC-READINESS-01T\checkout`
  (the registered `latticedb-cdc-fork` canonical checkout), verified at HEAD
  `684fd053c11a349ed283dcec2f459540e1c9cfb7` with a clean working tree.
- **Upstream maintainer remote:** `https://github.com/jeffhajewski/latticedb.git` — added as
  `upstream` for read-only ancestry reference. **Never pushed to.**
- **Isolated working clone:** `D:\temp\LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01\native`,
  created inside the registered workstation workspace
  `LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01` (type `Clone`,
  `canonicalRepository = D:\temp\LATTICEDB-CDC-READINESS-01T\checkout`). The clone's tree for
  the baseline commit was verified byte-identical to the provenance source:
  `git rev-parse 684fd053...^{tree}` = `f5391c63927a89e053d38cba3e4dee8dff7cb26b` in both.
  **No Git worktree was created.**

### Governing revisions (all independently verified this commission)

| Artifact | Full SHA | How verified |
|---|---|---|
| Native S01/G01 qualified baseline | `684fd053c11a349ed283dcec2f459540e1c9cfb7` | `git rev-parse` in the provenance checkout and the isolated clone; tree hash matched; `native/upstream.json` pins this commit with header SHA-256 `c26921a3c0a7c73172b12ef60989b9fe5f8971802ca6d84a89f4db424298e1db` (verified) |
| Native corrective implementation (F-03 fix + header) | `8829c1a9f144a59eaf6432c0d76a40f31fe8b943` | commit on the corrective branch over the baseline |
| Native corrective candidate tip (qualification infra) | `461d4e5b1b2f4ffe40026e836589932d6994a627` | commit on the corrective branch; pushed; remote tip verified == local |
| Managed S02/G02 qualified baseline | `9425c53e1e9907855e2ad1b0340f8350cea29f2e` | `git rev-parse` (read-only) |
| Original terminal managed S03/G03 candidate | `a6c05af7b7220398dea3398492adad975658f904` | preserved on `cdc/v3-managed-implementation-s03` |
| Native-boundary root-cause investigation | `47ab79bc5303eaf5c3efaa67ac83f6792789701f` | investigation branch; not imported |
| Corrected managed implementation | `e68fcf7ba21226bb241489d447d01447b3c16aa5` | read-only inspection |
| Managed evidence-sealing revision | `9db0218df593ebce9cdc565b6a32dcb59c8d5e2a` | full SHA recovered from `9db0218` |

### Candidate header identity

- Baseline `include/lattice.h` SHA-256: `c26921a3c0a7c73172b12ef60989b9fe5f8971802ca6d84a89f4db424298e1db`
  (61384 bytes; matches `native/upstream.json` and the `LatticeDBSharp\native\include\lattice.h`
  pinned copy — the two were verified byte-identical at admission).
- Corrective candidate `include/lattice.h` SHA-256: `DFCD9B1FBF3B43B368A681B6FD9C10B246C2C61BD857812BFD4DEED7207A9F67`
  (documentation-only additions; no declaration, layout, constant or signature change — see D10/D17).

### Toolchain

- Zig `0.16.0` (pinned by `native/upstream.json` and `native/zig-toolchains.json`).
- win-x64 toolchain archive `zig-x86_64-windows-0.16.0.zip` downloaded this commission and
  verified against the pinned SHA-256
  `68659eb5f1e4eb1437a722f1dd889c5a322c9954607f5edcf337bc3684a75a7e` before use.
- Hosted builds use the same pinned Zig and per-RID archive digests recorded in
  `scripts/qualification/g01_hosted.py` (`TARGETS`), verified by the harness at run time.

## §3 — NCRC-D03: Protected baseline and parallel isolation report

### Protected baselines — integrity confirmed

- **Native S01/G01 (`684fd053`):** the provenance checkout remains on
  `cdc/v1-native-bridge-g01-hosted-optimization-01` at `684fd053` with a clean tree; the
  isolated clone was branched from it and the baseline branch/commit were never modified,
  force-pushed, or rewritten. The qualified native artifact consumed by managed assurance was
  not replaced.
- **Managed S02/G02 (`9425c53`), terminal S03/G03 (`a6c05af`), corrected managed
  (`e68fcf7`):** inspected read-only; no commit, branch, tag or file in the `LatticeDBSharp`
  repository was created or modified by this commission.

### Parallel commission isolation

The concurrent commission `LATTICEDBSHARP-CDC-S03-G03-MANAGED-BOUNDARY-INDEPENDENT-ASSURANCE-01`
operates in the shared `LatticeDBSharp` canonical checkout
(`C:\Users\Laszlos\source\repos\LatticeDBSharp`) on branch
`commission/latticedbsharp-cdc-s03-g03-managed-boundary-independent-assurance-01`. Isolation was
preserved by:

1. **Separate native candidate.** All native engineering occurred in the isolated clone under
   the registered workstation workspace on `D:`, never in the provenance checkout and never in
   the shared `LatticeDBSharp` checkout.
2. **No shared mutable build outputs or native library paths.** The native candidate was built
   only inside the isolated clone/workspace; no artifact path is shared with managed assurance.
3. **No modification of the corrected managed implementation** and no importation of experimental
   native artifacts into managed assurance.
4. **No shared-environment change** that would alter managed native library selection
   (`LatticeDBSharp\native\upstream.json` still pins `684fd053`).
5. **Evidence kept out of the shared checkout.** The commission record is committed on the native
   corrective branch (see README "Evidence location rationale"), avoiding any branch switch or
   additional clone of the in-use `LatticeDBSharp` checkout.
6. **Resource coordination.** Local native builds were subject to workstation resource admission;
   when RAM admission was unavailable the commission relied on hosted qualification rather than
   contending for the shared workstation (see D23).

Neither commission treated the other's concurrent success as evidence that its own candidate was
qualified. The native corrective candidate produced here is **not** consumed by, and does not
alter, the managed independent-assurance track.
