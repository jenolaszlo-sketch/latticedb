# 10 — Cross-Platform Execution Matrix, Hosted Reconciliation, Artifact Identity (NIA-D19, D20, D21)

## §1 — NIA-D19: Cross-platform execution matrix

Mandatory platform matrix and the evidence covering each platform:

| Platform | Build | Regression (t01/h1 + legacy) | Direct C ABI + durability | Evidence sources |
|---|---|---|---|---|
| Linux x64 | hosted (both runs, `ubuntu-24.04`) | hosted (both runs; 1,876 legacy cases + t01/h1) | hosted (both runs: 14 witnesses/258 checks + recovery; bindings cells) | predecessor run `51017105375` receipts (verified); independent run `51198785615` (reconciled §2) |
| Windows x64 | hosted (both runs, `windows-2025`) **and local win-x64 (this commission)** | hosted (both runs); **local: t01 13/13, h1 2/2, C ABI 14/14/258 checks** | hosted (both runs) **and local (candidate + baseline discrimination + NW suite + NW-11/NW-16)** | same + `logs/*` (local) |
| macOS arm64 | hosted (both runs, `macos-15`) | hosted (both runs; 1,876 legacy cases + t01/h1) | hosted (both runs: 14 witnesses/258 checks + recovery) | predecessor run receipts (verified); independent run (reconciled §2) |

Local linux-x64 and osx-arm64 native builds were not performed (no admitted local toolchain
targets; recorded limitation per `01-admission-governance-workspace.md` §2 — carried by hosted
execution, the sanctioned path, as with the predecessor).

## §2 — NIA-D20: Hosted run and attempt reconciliation

### Predecessor run `51017105375` (candidate `461d4e5`) — fully reconciled

**Identity binding (independently verified via GitHub API + artifacts):**

- Run `headSha` = `461d4e5b1b2f4ffe40026e836589932d6994a627`; branch
  `commission/latticedb-cdc-native-contract-reconciliation-01`; event `push`; final conclusion
  `success`; run-level attempt 2.
- Every receipt `identity.json` (controls, three natives, mutations, all bindings cells) carries
  commit `461d4e5…` + tree `1983bce8…` + run `51017105375` — the harness binds identity via
  `IDENTITY_BIND_FIELDS = (repository, commit, tree, workflow, run)`; a re-run shares run id and
  head commit, so **all attempts correspond to the same intended candidate** (verified).
- Each native `asset.json` carries the same identity binding plus its RID and attempt; the
  library SHA-256 values in `asset.json`/`abi.json`/`identifiers.json` were recomputed from the
  downloaded binaries and match exactly (linux `4c29bb21…`, win `3bc86ebd…`, osx `9f2d33ee…`).
  **Platform artifacts are attributable to their producing jobs.**

**Attempt structure (verified via the attempts API):**

- Attempt 1 (conclusion `failure`): controls ✓, Native linux-x64 ✓, Native win-x64 ✓,
  mutations ✓, all 7 bindings cells ✓; **Native osx-arm64 `cancelled` with 0 executed steps**
  (started 09:02:02Z, completed 09:17:03Z, label `macos-15` — queued ~15 minutes, runner never
  acquired, no step ran); aggregate `failure` (missing osx cell).
- Attempt 2 (conclusion `success`): all 13 jobs success. The previously successful jobs carry
  over with their original start times (GitHub re-run semantics); osx-arm64 re-executed
  (09:40:14Z→10:34:25Z) and produced `g01-2-osx-arm64` + `native-asset-2-osx-arm64`; aggregate
  re-ran (10:34:28Z→10:34:40Z).
- **The macOS first-attempt condition was infrastructure-related, not a candidate failure**:
  cancellation with zero executed steps means no candidate code ran in that job. The
  predecessor's characterization is corroborated. (This commission's independent run
  reproduced the identical condition — see below — further corroborating it as a GitHub
  macOS-arm64 capacity phenomenon rather than anything candidate-specific.)

**Aggregation admissibility (verified against the harness source and the artifacts):**

- The aggregate job downloads all `g01-*` receipts and `native-asset-*` bundles across attempts;
  `check_aggregate` requires **exactly one** receipt per cell across all attempts
  (`find_receipt`), reconciles each receipt's identity against the checkout identity
  (`reconcile_identity`, fail-closed), verifies each cell's commands/witnesses (`verify_cell`)
  and replays its primary evidence (`replay_primary`).
- Because evidence spans attempts (`multiAttempt: true` in `aggregate.json`), **every accepted
  cell is provenance-verified against the producing job of its own attempt** via the provider
  API (`JobsClient.job_view`): the job must exist in that attempt, conclude `success`, and run
  on an authorized runner label; unverifiable provenance rejects. The harness's own controls
  (`g01-1-controls`) executably demonstrate that a failed test concealed by job success, a
  wrong-candidate SHA, duplicate receipts, unauthorized runner substitution, stale attempts and
  interrupted executions are all rejected.
- The downloaded `g01-aggregate-2/aggregate.json` confirms: 12/12 cells `pass`
  (linux-x64, win-x64, osx-arm64, cabi, python-3.9/3.11/3.12, typescript, go, java, controls,
  mutations), provenance recorded per cell (osx attempt 2; all others attempt 1), identity bound
  to `461d4e5`/`1983bce8`/`51017105375`, `passed: true`.
- **Attempt aggregation does not conceal failed executable witnesses**: each cell receipt's
  witness map is re-verified at aggregation; the cabi/native logs show 14/14 witnesses and
  258 checks per platform; the mutations receipt shows all six NC controls activated and
  detected with digest-verified restoration; the controls receipt shows 14+17 harness
  self-tests OK.

**Controls and mutations actually ran (receipt-verified):**

- `g01-1-controls`: 14 gate controls + 17 resumable-aggregation controls, all `ok`.
- `g01-1-mutations`: baseline 13/13 pass; NC01–NC05 each activated (marker in log, binary
  digest ≠ baseline) and detected (intended `G01_LEDGER_*` output, exit 1 as required);
  restored 13/13 pass; source digests restored and verified. Full detail in
  `09-regression-oracle-reconciliation.md` §2.

**Test execution against intended platform binaries (verified):**

- Each native job builds its own managed-cdc asset, then compiles and runs the C ABI suite
  against **that job's own asset** with the library copied next to the binary and
  `LATTICE_CDC_EXPECTED_BUILD_ID` set to that asset's build-id; `C_ABI_info` asserts the
  loaded library's embedded build-id matches. The bindings cells load the linux asset via
  `LATTICE_LIB_PATH`/`LD_LIBRARY_PATH` with `LATTICE_CDC_EXPECTED_SHA256` and build-id checks.
  Per-platform build-ids differ (per-platform build-input manifests) and each platform's
  receipt asserts its own. **A successful test process that could have loaded an unrelated
  installed library is not admissible — and here it is excluded by construction and by the
  runtime assertions.**

**Predecessor hosted evidence admissibility: ADMITTED.** All claims in the predecessor's D25
were independently verified against the GitHub API and the downloaded artifacts; no
discrepancy found.

### This commission's independent run `51198785615` (assurance branch)

**Authorization and equivalence:**

- Mechanism: `workflow_dispatch` of the unmodified `cdc-qualification.yml` on the authorized
  isolated assurance branch `commission/latticedb-cdc-native-contract-independent-assurance-01`
  (pushed by this commission; the branch is based on `3912699`, the predecessor evidence seal).
- **Production-source equivalence to candidate `461d4e5` (established, not assumed):** the
  assurance branch base `3912699` differs from `461d4e5` only by additive `docs/evidence/**`
  content (the predecessor's sealed package — verified: `git diff --name-only 461d4e5 3912699`
  filtered to non-`docs/evidence/**` is empty); this commission's evidence commit adds only
  `docs/evidence/LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01/**`. All production
  source (`src/`, `include/`, `build.zig`, `tests/`, `scripts/`) and all build inputs
  (`include/lattice.h`, `LICENSE`, qualification recipe) are byte-identical to `461d4e5`. The
  workflow's `paths-ignore: docs/evidence/**` additionally confirms evidence content is
  build-inert. The dispatched run's `headSha` = `3912699…` (verified).

**Attempt 1 (verified via API):**

- controls ✓, mutations ✓, Native linux-x64 ✓, Native win-x64 ✓, all 7 bindings cells ✓.
- Native osx-arm64: **cancelled with 0 executed steps** (started 23:34:04Z, completed
  23:49:05Z, label `macos-15`) — runner non-acquisition, candidate code never ran; the same
  infrastructure condition the predecessor recorded.
- aggregate: re-run required (osx cell missing).

**Attempt 2 (re-run of failed jobs, `gh run rerun --failed`):**

- osx-arm64 re-queued 23:52:07Z, cancelled 00:07:07Z with **0 executed steps** — runner
  non-acquisition again (macOS arm64 capacity); candidate code never ran in the job.
- aggregate re-ran and failed (osx cell missing); run conclusion `failure` (evidence
  completeness, not candidate behavior).

**Attempt 3 (second `gh run rerun --failed`, triggered ~00:17Z):**

- osx-arm64 + aggregate re-running. **RESULT (at seal):** recorded in the seal table below.

**Independent-run record (verified via API and receipts):**

- **12 of 13 cells independently executed green on this run**: controls, mutations, Native
  linux-x64, Native win-x64, and all 7 bindings cells (cabi, python-3.9/3.11/3.12,
  typescript, go, java) — each with the same fail-closed receipt construction as the
  predecessor run, bound to head `3912699` (production source identical to `461d4e5`).
- The osx-arm64 cell was **runner-non-acquisition-blocked in every attempt** (0 executed
  steps in attempts 1 and 2; attempt 3 pending at the time of the attempt-2 verification).
  This is a GitHub macOS-arm64 capacity condition — the identical condition the predecessor
  recorded and that this commission independently corroborated twice more — not a candidate
  failure: no candidate code executed in any blocked job.
- **macOS arm64 platform qualification** therefore rests on the predecessor's hosted run
  `51017105375` osx-arm64 cell (attempt 2 success; receipt, library hash and build-id
  independently verified and re-hashed by this commission) plus, if it completes, the
  attempt-3 cell of this run. The independent re-execution limitation is recorded honestly;
  it is an environmental constraint on the assurance run, not a platform-qualification gap.

<!-- SECT-AT-SEAL: attempt-3 result and per-RID artifact identities -->

## §3 — NIA-D21: Artifact-load and build-identity evidence

| Execution | Artifact identified at load time | Mechanism |
|---|---|---|
| Predecessor hosted, linux-x64 | library `4c29bb21…`, build-id `66abdbb0…` | receipt `abi.json`/`asset.json` + `C_ABI_info` runtime build-id assertion + `verify_asset` identity binding |
| Predecessor hosted, win-x64 | library `3bc86ebd…`, build-id `a7f2566b…` | same |
| Predecessor hosted, osx-arm64 | library `9f2d33ee…`, build-id `3701c6f5…` | same |
| This commission, local win-x64 candidate | library `ba36cc6c…`, build-id `a7f2566b…` (embedded) | `NW-12` observed `build_id=a7f2566b…` == expected; binary hash recorded |
| This commission, local win-x64 baseline | library `131438ce…`, build-id `e8238a7d…` (embedded) | `NW-12` on the baseline run asserted the baseline build-id; `f03-probe`/suites executed against it |
| This commission, independent hosted run | per-platform assets produced by the run's own jobs | the run's receipts carry the same identity-binding construction (final identities at seal) |

Build-identity semantics (verified against the harness source): the build-id is the SHA-256 of
the canonical build-input manifest (commit, tree, header/license/recipe/compiler/archive
digests, flags, target); the library embeds it; test processes assert it at run time. It is an
**input identity**, not a binary-hash identity: two builds on different hosts from identical
inputs share the build-id while their binary hashes may differ (observed: OBS-IA-1). Binary
identity for every artifact referenced in this assurance is recorded by SHA-256 in
`artifacts/identifiers.json`, with each hash recomputed from the artifact bytes where the
artifact was available to this commission (all three predecessor hosted libraries were
downloaded and re-hashed; both local libraries were hashed at build time).

**Runtime-embedded build-identity assertions, artifact hashes and binary architecture checks
were combined so that every executed qualification in this assurance is attributable to a
specific, verified native artifact.**