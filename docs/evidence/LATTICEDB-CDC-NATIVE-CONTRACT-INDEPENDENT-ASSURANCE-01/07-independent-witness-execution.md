# 07 — Independent Witness Source and Execution Evidence (NIA-D14)

## §1 — The suite and its independence properties

Source: `witness/nw_cdc_abi.c` (committed with this package). Build (external-consumer style,
exactly as a third-party C consumer would):

```sh
zig cc -std=c11 -I include witness/nw_cdc_abi.c -o nw-cdc-abi <lattice-library>
```

Compiled clean against both the baseline and the candidate libraries (Zig 0.16.0 bundled
clang, `-std=c11`, public header only). The suite:

- calls the public C ABI directly (header declarations only);
- derives expected results from the documented contract and independently scripted ledgers,
  never from candidate output;
- establishes fixture states through explicit options + checked open results + public
  contract observations;
- records raw observations (`NW_F03_OBS`, `NW_OBS`) for every header-silent corner;
- carries discriminating negative controls (the F-03 witnesses fail the baseline — §3);
- never replaces or modifies the production candidate.

## §2 — Execution evidence (candidate `461d4e5`, win-x64 local, independent build)

Artifact identities for this execution:

- Source: candidate tree `1983bce8…` (detached checkout in the isolated clone; working tree
  line-ending normalization verified — `git ls-files --eol` clean; header blob
  `DFCD9B1F…`, LICENSE blob `9da5f0a8…`, recipe blob `8110ffd8…`, compiler `086ce9d4…` all
  match the predecessor's hosted win-x64 build-input manifest field-for-field).
- Build manifest: the predecessor's hosted win-x64 `build-input.json` reproduced byte-for-byte;
  build-id `a7f2566b1471db4f149c7df1658292eb7601da5aa31dade858d7a84f4d099e54` (its SHA-256).
- Local library: `lattice.dll`, SHA-256
  `ba36cc6c5aa4aab5b1d67410b7a5c2a9604ab42d568620d6220f09174e80b139` (size 3,680,256 —
  identical size to the hosted win-x64 artifact; binary hash differs across hosts, recorded
  as OBS-IA-1; the embedded build-id binds it to the same verified build inputs).

### In-process suite result (`logs/nw-suite-candidate.log`)

```
nw_cdc_abi: independent public C ABI witnesses
NW_OBS foreign_identity_code=-11
NW_PASS NW-01 (16 checks)
NW_F03_OBS in_memory code=-2
NW_PASS NW-02 (6 checks)
NW_F03_OBS no_wal code=-2
NW_PASS NW-03 (4 checks)
NW_F03_OBS no_lock code=-2
NW_PASS NW-04 (4 checks)
NW_PASS NW-05 (18 checks)
NW_PASS NW-06 (9 checks)
NW_PASS NW-07 (21 checks)
NW_PASS NW-08 (10 checks)
NW_OBS busy_enroll_code=-12
NW_PASS NW-09 (116 checks)
NW_OBS zero_identity_code=-11
NW_PASS NW-10 (10 checks)
NW_OBS build_id=a7f2566b1471db4f149c7df1658292eb7601da5aa31dade858d7a84f4d099e54
NW_PASS NW-12 (6 checks)
NW_PASS NW-13 (14 checks)
NW_OBS forged_anchor_code=-6
NW_OBS foreign_anchor_version_code=-6
NW_PASS NW-14 (17 checks)
NW_OBS trim_null_removed_code=-1
NW_PASS NW-15 (18 checks)
nw_cdc_abi: 269 checks, 0 failures
nw_cdc_abi: PASS
```

**269 checks, 0 failures, 14/14 in-process witnesses.** Recorded observations (all consistent
with the predecessor's witness matrix and the implementation's documented taxonomy): foreign
identity → CORRUPT (-11); busy enrollment → BUSY (-12); zero identity → CORRUPT (-11);
mislabelled anchor → POSITION (-6); foreign anchor version → POSITION (-6); null removed →
ARGUMENT (-1). The artifact-load proof passed: the running process's embedded build-id equals
the expected build-id.

### Process-boundary durability witnesses

NW-11 (orderly fresh-process recovery — `logs/nw11-recover-create.log`,
`logs/nw11-recover-verify.log`):

```
NW_RECOVERY_CREATE_OK <scratch>/nw11_recovery.ltdb      (process A, exit 0)
NW_RECOVERY_VERIFY_OK                                    (process B, fresh, exit 0)
```

NW-16 (abrupt termination — `logs/nw16-crash-create.log`, `logs/nw16-crash-verify.log`):

```
NW_CRASH_CREATE_ARMED <scratch>/nw16_crash.ltdb          (process A arms, then TerminateProcess)
crash-create exit code: 3                                 (abrupt kill, no close/checkpoint)
NW_CRASH_VERIFY_OK                                        (process B, fresh, reopen create=false)
```

The abrupt-termination witness demonstrates that the committed transaction and the enrollment
state survived a hard process kill via WAL replay on reopen. It is recorded as an **exercised
crash-consistency observation**, not as a blanket crash- or power-loss-recovery guarantee;
power-loss durability remains outside the qualified contract (consistent with the predecessor's
scope limit and the native `tests/crash/` suite lineage).

## §3 — Discrimination execution (baseline `684fd053`, win-x64 local, independent build)

The identical suite binary pattern was compiled against the baseline library
(SHA-256 `131438ceb71003e9b2592da3cc41bf1c2c7c5727e10524e5f9be525fde53fe30`, build-id
`e8238a7d…`) and executed (`logs/nw-suite-baseline.log`):

```
NW_F03_OBS in_memory code=-16
NW_F03_OBS no_wal code=-16
NW_F03_OBS no_lock code=-16
NW_F03_OBS supported code=0
...
NW_FAIL NW-02 (6 checks, 1 new failures)     got -16, expected -2
NW_FAIL NW-03 (4 checks, 1 new failures)     got -16, expected -2
NW_FAIL NW-04 (4 checks, 1 new failures)     got -16, expected -2
NW_FAIL NW-05 (18 checks, 2 new failures)    identity assertions
NW_FAIL NW-06 (9 checks, 3 new failures)     identity assertions
...
nw_cdc_abi: 269 checks, 8 failures
```

**Exactly 8 failures, every one an F-03 error-identity assertion; 261 checks identical to the
candidate run.** The baseline's NW-12 artifact-identity check passed with the baseline build-id
(`e8238a7d…`), proving the baseline process loaded the baseline library. The suite therefore
demonstrates both directions of discrimination: it accepts the corrected behaviour and rejects
the predecessor's incorrect behaviour.

## §4 — Predecessor suite replay (local, both libraries)

| Suite | Library | Result | Log |
|---|---|---|---|
| `tests/cdc_abi.c` (14 witnesses) | candidate | **14/14 pass, 258 checks, 0 failures** | `logs/pred-suite-candidate.log` |
| `tests/cdc_abi.c` (14 witnesses) | baseline | 11/14 pass, 3 failures — exactly the three storage witnesses, each "(got -16, expected -2)" | `logs/pred-suite-baseline.log` |
| `g01-t01` (CDC bridge Zig tests) | candidate | **13/13 pass** | `logs/t01-candidate.log` |
| `g01-h1` (CDC history/crash Zig tests) | candidate | **2/2 pass** (enrollment sync cuts; acknowledged-commit reopen) | `logs/h1-candidate.log` |

The predecessor suite's recovery witness was also replayed as two separate processes against
the candidate (CREATE_OK + VERIFY_OK) as part of the captured logs.

## §5 — Independence attestations

- The suite source was authored in this commission's workspace; it shares no code, fixture
  identity or expected-value derivation with the predecessor's suite (own history bytes
  `4e 49 41 2d 30 31 a1 b2 …`, own ledger, own decoder written from the published wire layout,
  own scratch handling, own env-var contract `NW_*`).
- Expected values trace to: the public header contract (result-code table, per-call docs),
  the independently scripted operation ledger (node-create/label-add event counts), and the
  record-don't-assume pattern for header-silent corners.
- The suite was executed against two independently built libraries (baseline and candidate)
  whose source revisions were verified before building; both executions carry artifact-load
  proof (embedded build-id assertions).