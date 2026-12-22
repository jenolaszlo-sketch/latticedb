# 08 — Hosted Cross-Platform Qualification Evidence (NCRC-D25)

## Run identity

- **Workflow:** `.github/workflows/cdc-qualification.yml` ("Native G01 corrective qualification").
- **Run:** `51017105375` on `jenolaszlo-sketch/latticedb`, branch
  `commission/latticedb-cdc-native-contract-reconciliation-01`.
- **Candidate:** `461d4e5b1b2f4ffe40026e836589932d6994a627`, tree
  `1983bce870ea76ad6019f943fd866dfc21c8333d`.
- **Trigger:** push (the corrective branch was added to the workflow's push triggers by this
  commission; `workflow_dispatch` was also added). The qualified baseline branch triggers are
  unchanged.
- **Final verdict:** `status=completed`, `conclusion=success`. **All 13 jobs succeeded.**

## Job matrix (all success)

| Job | Cell / RID | Attempt | Conclusion |
|---|---|---|---|
| controls | gate + resumable-aggregation controls | 1 | success |
| Native linux-x64 | linux-x64 | 1 | success |
| Native win-x64 | win-x64 | 1 | success |
| Native osx-arm64 | osx-arm64 | 1 cancelled → **2 success** | success |
| G01 cabi | C ABI bindings cell (linux asset) | 1 | success |
| G01 python-3.9 / 3.11 / 3.12 | Python CDC + regression | 1 | success |
| G01 typescript | TS CDC + regression | 1 | success |
| G01 go | Go binding + managed-cdc build-id link | 1 | success |
| G01 java | Java binding | 1 | success |
| mutations | NC01–NC05 CDC wire/anchor defect injection | 1 | success |
| aggregate | cross-attempt evidence reconciliation | 2 | **success** |

### osx-arm64 runner-acquisition limitation (recorded, not hidden)

The osx-arm64 job in **attempt 1 was cancelled** by GitHub with
"The job was not acquired by Runner of type hosted even after multiple attempts … Due to capacity
constraints, jobs targeting macOS arm64 runners may experience longer queue times" — **0 executed
steps**, i.e. no code ran. This is an infrastructure capacity limitation, not a candidate defect.
The failed job was re-run (`gh run rerun --failed`); **attempt 2 acquired a macos-15 runner and
succeeded**, producing the osx receipt. The `aggregate` job (attempt 2) performed the harness's
cross-attempt reconciliation: it accepted the attempt-1 linux-x64/win-x64/bindings receipts and the
attempt-2 osx-arm64 receipt, verifying each receipt's producing job and runner class via the
provider API. The aggregate verdict is **success**, so all mandatory cells are accepted.

No platform was substituted for a missing mandatory cell: linux-x64, win-x64 and osx-arm64 each
ran their own native recipe on their own runner class.

## Per-platform evidence (build + regression + direct public C ABI)

Each native job builds the managed-cdc shared library, runs the Zig CDC tests and the legacy
regression suites, and runs the direct public C ABI CDC suite against that job's own asset.

| Obligation | linux-x64 | win-x64 | osx-arm64 |
|---|---|---|---|
| `zig fmt --check .` | passed | passed | passed |
| managed-cdc build (ReleaseSafe + ReleaseFast + repeat-build determinism) | passed | passed | passed |
| C layout witness `g01_abi_layout.c` | passed | passed | passed |
| Export probe (all header symbols incl. 8 CDC; capabilities 127) | passed | passed | passed |
| CDC bridge Zig tests `g01-t01` (7 witnesses) | passed | passed | passed |
| CDC history Zig tests `g01-h1` (2 witnesses) | passed | passed | passed |
| **Direct public C ABI suite — 14 witnesses, 258 checks, 0 failures** | **passed** | **passed** | **passed** |
| — incl. `C_ABI_in_memory_enrollment`, `C_ABI_no_wal_enrollment`, `C_ABI_no_lock_enrollment`, `C_ABI_rollback_exclusion` | passed | passed | passed |
| **Fresh-process recovery** (`CDC_RECOVERY_CREATE_OK` + `CDC_RECOVERY_VERIFY_OK`) | passed | passed | passed |
| Legacy `unit`, `library-unit`, `cli-args`, `cli-keys`, `cli-main`, `integration`, `crash`, `fuzz` | passed (adjudicated skips) | passed (adjudicated skips) | passed (adjudicated skips) |
| Mutation controls NC01–NC05 | passed (mutations job) | — | — |

### Concrete C ABI witness logs (sealed in receipt artifacts)

`g01-1-linux-x64/cabi-run.log`, `g01-1-win-x64/cabi-run.log`, `g01-2-osx-arm64/cabi-run.log` are
identical in substance:

```
cdc_abi: exercising the v1 C ABI against isolated fixtures
G01_PASS C_ABI_info
G01_PASS C_ABI_managed_fresh_default
G01_PASS C_ABI_null_arguments
G01_PASS C_ABI_enroll_and_identity
G01_PASS C_ABI_read_against_a_ledger
G01_PASS C_ABI_limits
G01_PASS C_ABI_anchor_and_verify
G01_PASS C_ABI_audit_and_trim
G01_PASS C_ABI_disabled_feed
G01_PASS C_ABI_read_only_handle
G01_PASS C_ABI_in_memory_enrollment
G01_PASS C_ABI_no_wal_enrollment
G01_PASS C_ABI_no_lock_enrollment
G01_PASS C_ABI_rollback_exclusion
cdc_abi: 258 checks, 0 failures
cdc_abi: PASS
```

Recovery create/verify logs confirm the fresh-process path on each OS:
linux `/home/runner/work/_temp/g01-51017105375-1/work/cabi/...`,
win `D:\a\_temp\g01-51017105375-1\work\cabi\...`,
osx `/Users/runner/work/_temp/g01-51017105375-2/work/cabi/...`, each followed by
`CDC_RECOVERY_VERIFY_OK`.

## Toolchain and artifact provenance per platform

Zig `0.16.0` on every platform; each job downloads the pinned per-RID archive and verifies its
SHA-256 before use (`install_zig` requires the digest match):

| RID | Runner | Zig archive SHA-256 (pinned, verified) | Library (ReleaseSafe) SHA-256 | Build-id (build-input manifest SHA-256) |
|---|---|---|---|---|
| linux-x64 | ubuntu-24.04 | `70e49664a74374b48b51e6f3fdfbf437f6395d42509050588bd49abe52ba3d00` | `4c29bb21758df5e4aeb28c4cb11bcc4148b640dc49084dce3f6b5a9de33d795e` | `66abdbb0f37eccb396fc42b3dfc319687488f0cdeb458c38d18fa4c6ca090181` |
| win-x64 | windows-2025 | `68659eb5f1e4eb1437a722f1dd889c5a322c9954607f5edcf337bc3684a75a7e` | `3bc86ebd988ac79a8cf28ff3181970c72c8fd53a7b125b2457160f2c5c9169a5` | `a7f2566b1471db4f149c7df1658292eb7601da5aa31dade858d7a84f4d099e54` |
| osx-arm64 | macos-15 | `b23d70deaa879b5c2d486ed3316f7eaa53e84acf6fc9cc747de152450d401489` | `9f2d33ee5218ce89cfc5ca31865092a76c00c35b1f621fcb03c53f92e65874e8` | `3701c6f56242be3a43df77f35a75157ef453490a3b79f2fee23c10470f9e3d8a` |

Each library reports capabilities `127` (all seven v1 bits) and `cLayout: passed`. Each library
embeds its build-id, which the C ABI suite asserts at run time against
`LATTICE_CDC_EXPECTED_BUILD_ID` — so the receipts prove **which** artifact each platform loaded,
not merely that a build succeeded.

## Compiler versions

The C ABI suite is compiled in each native job with the same pinned Zig toolchain (`zig cc`,
Zig 0.16.0's bundled clang) used to build the library, on the job's own runner. The `cabi` bindings
cell (linux) additionally compiles with the runner system C compiler (`cc`), and the Python/TypeScript/
Go/Java binding cells exercise the bridge through their respective runtimes against the linux asset.

## Qualification conclusion

The corrected native candidate `461d4e5` is **hosted-qualified on all three mandatory platforms**
(linux-x64, win-x64, osx-arm64) for: build, format, ABI layout, export probe, Zig CDC regression
(t01/h1), legacy regression suites, the direct public C ABI CDC suite (14 witnesses including the
F-03 storage-configuration and rollback witnesses), and the fresh-process durability recovery
witness — with the aggregate cross-attempt reconciliation accepting all cells. This satisfies
commission WP16 and gates NCRC-G22, NCRC-G23 and NCRC-G24.
