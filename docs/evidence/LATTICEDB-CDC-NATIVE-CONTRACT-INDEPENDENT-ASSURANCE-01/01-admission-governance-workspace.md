# 01 — Commission Admission, Governance and Workspace (NIA-D01, NIA-D02)

## §1 — NIA-D01: Commission charter and governance admission

**Commission:** LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01.

**Mandate:** independent, evidence-driven assurance of the corrected LatticeDB native CDC
contract established by LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01 (candidate `461d4e5`):
candidate provenance, predecessor evidence integrity, independent root-cause reproduction,
corrective-implementation inspection, public C ABI contract verification, error taxonomy,
independent witnesses and negative controls, transactional/durability verification,
cross-platform reconciliation and independent execution, managed consumer-impact
characterization, predecessor partial-gate reconciliation, and the terminal independent
native qualification disposition.

**Independence posture:** every predecessor conclusion was treated as a claim requiring
verification; no qualification disposition was inherited from sealed documentation. The
predecessor implementation environment was used read-only for provenance inspection; all
builds, executions and artifacts were produced in this commission's isolated workspace.

**Governance recovered and obeyed:**

- `AGENTS.md` (workstation) — workstation engineering standards, repository lifecycle
  governance, test-quality policy (mutation/negative-control expectations informed the
  witness and negative-control design; no production code was modified by this commission,
  so the mutation-score gates for production changes do not apply here).
- `AGENTS.md` (LatticeDBSharp repository) — one canonical repository per product, no
  standalone evidence repositories, no worktrees/clones without exceptional authorization,
  publishable evidence layout, restricted-evidence custody. This commission's evidence lives
  in the native fork (where the predecessor's evidence and the qualified native history live);
  the managed checkout was used read-only only.
- `WORKSTATION-REPOSITORY-LIFECYCLE-STANDARD-v1.0.0` — isolated clone (not a worktree),
  registered material execution, no destructive Git operations, checkpoint/preservation
  verification at boundaries, no worktree creation.
- Toolkit operating guide (`D:\workstation-ops\workstation-toolkit\USAGE.md`) — Health check,
  Register/Preflight/Prepare admission, scoped execution, receipt sealing, reconciliation.
- Git identity requirements — the workstation `.codex/git-identity` hook suite (author,
  committer, trailers, historical exceptions) applied to every commit and push made by this
  commission; no bypass was used or needed (see `02-candidate-identity-integrity.md` §3).

**Authorized-scope compliance (commission §2.2):** no modification of the canonical native
branch, the canonical LatticeDBSharp branch, or any production implementation; no managed
implementation/test adaptation; no adoption of the corrected candidate beneath the managed
product; no package/release publication; no upstream issue/PR activity; no canonical
integration; no S03/G03 acceptance declaration; no S04/G04 initiation; no Git worktree
creation; no disturbance of unrelated or parallel commissions; no governance-hook bypass.

## §2 — NIA-D02: Workspace and resource admission report

### Workstation health at admission (sampled before any work)

| Measurement | Value | Assessment |
|---|---|---|
| Policy | `Restrict` | bounded execution only |
| C: free | ~29.7 GiB | below the 50 GiB sustainable target and below heavy-qualification headroom; above the 15 GiB ordinary floor |
| D: free | ~121.9 GiB | ample (80 GiB reserve satisfied) |
| Physical RAM free | ~1.93 GiB (of 15.52 GiB) | **below the 4 GiB heavy-work admission floor** |
| Commit | ~6.4 GiB | headroom recorded |
| Active heavyweight workloads | multiple external `dotnet` development processes (not owned by this commission) | not terminated; not contended |
| Hosted execution availability | GitHub Actions on `jenolaszlo-sketch/latticedb` (gh CLI authenticated, `repo`+`workflow` scopes) | available |
| Toolchain | Zig 0.16.0 (pinned win-x64 archive, digest verified below) | available |

### Registration and admission

- Workspace registered: `LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01`,
  type `Clone`, `canonicalRepository = D:\temp\LATTICEDB-CDC-READINESS-01T\checkout`
  (registered `latticedb-cdc-fork`; canonical identity resolved from Git facts — common
  directory + remote `https://github.com/jenolaszlo-sketch/latticedb.git`).
- Manifest budget (class `Ordinary`): peak C: 2 GiB, peak D: 12 GiB, physical 1.5 GiB,
  commit 2 GiB, max processes 6, timeout 7200 s, workers 4. Build and zig caches were kept
  on D: (`ZIG_GLOBAL_CACHE_DIR`/`ZIG_LOCAL_CACHE_DIR` inside the workspace); no C:-resident
  build output was produced.
- `Preflight`: **allowed = true** (sample: C: 31.9 GiB, D: 130.8 GiB, physical 2.9 GiB,
  commit 7.8 GiB; C floor 15 GiB satisfied; no active registered contention).
- `Prepare`: completed; workspace state `Prepared`.

### Resource-admission consequences (recorded, not silently absorbed)

1. **Local heavy execution was not admitted by the RAM headroom.** Free physical RAM stayed
   between ~1.9 GiB and ~2.9 GiB during the window, below the 4 GiB heavy-work floor and at
   the edge of the Ordinary admission projection used by the predecessor (whose window was
   equally RAM-gated). Consequently:
   - Bounded local native builds and witness executions **were** performed (single-threaded
     `-j1` Zig builds, small C suites) and stayed within the registered budget.
   - The full legacy regression replay on all three platforms was **not** run locally; it is
     carried by the sanctioned hosted executions (predecessor run `51017105375`, reconciled in
     `10-cross-platform-hosted.md`, and this commission's independent run `51198785615`).
   - Linux-x64 and macOS-arm64 native builds/witnesses were **not** run locally (no such
     local toolchain targets were admitted or available); they are carried by hosted
     execution. This mirrors the predecessor's G21 limitation and is recorded here as a
     limitation, not a PASS.
2. **Hosted execution was used as the sanctioned cross-platform path**, on an authorized
   isolated assurance branch via `workflow_dispatch` (no production change; assurance-only
   revision equivalence established in `10-cross-platform-hosted.md` §2).
3. No foreign processes were terminated; no unauthorized system cleanup was performed; the
   external `dotnet` workloads were left untouched throughout.

### Toolchain admission

- Zig release archive `zig-x86_64-windows-0.16.0.zip` SHA-256 recomputed:
  `68659eb5f1e4eb1437a722f1dd889c5a322c9954607f5edcf337bc3684a75a7e` — matches the digest
  pinned in `scripts/qualification/g01_hosted.py` (`TARGETS["win-x64"]`) and recorded in the
  predecessor's identifiers. The archive was copied into this commission's workspace and
  extracted there; `zig.exe` reports `0.16.0` and hashes to
  `086ce9d47ba42f33a514e1a6e04eb1d4a8fa1d75e0868e0213caad447c91e864`, which equals the
  `compilerSha256` recorded in the predecessor's hosted win-x64 build-input manifest — the
  local compiler identity is therefore bit-identical to the hosted one.
- Python 3.14 (local) used only for the independent binary-export verifier (no qualification
  role).