# 03 — Independent Root-Cause Reproduction and Corrective-Scope Assessment (NIA-D06, D07, D08)

## §1 — NIA-D06: Independent original-defect reproduction

### Executable reproduction against the protected baseline (new in this commission)

The predecessor's baseline (-16) executable evidence cited run `50706661225` and investigation
commit `47ab79bc…` without repository attribution; an initial native-fork-scoped search missed
them, and this commission provisionally classified them unrecoverable. **Subsequent verification
recovered and verified both in the managed repository** (investigation branch
`commission/latticedbsharp-cdc-s03-g03-native-boundary-root-cause-investigation-01`; run =
workflow "CDC enrollment boundary investigation witness", three successful jobs; the sealed
logs show `W2 cdc_enroll(:memory:) rc=-16 <-- F-01 observation` on all three platforms,
0 failures). The predecessor's local baseline re-execution was admission-gated (transparently
recorded). Independently of the recovered citation, this commission also re-established the
baseline behaviour executably:

1. The protected baseline tree `684fd053` was extracted and built **independently** in this
   commission's workspace (verified toolchain, faithful build-input manifest, build-id
   `e8238a7d25c86df59bc2020c060a9db6de5e050a867281cce0ab4efe8c94f340`, library SHA-256
   `131438ceb71003e9b2592da3cc41bf1c2c7c5727e10524e5f9be525fde53fe30`).
2. The baseline library was exercised **through the public C ABI only** by:
   - this commission's independent witness suite in `f03-probe` observation mode
     (`logs/f03-probe-baseline.log`);
   - the predecessor's `tests/cdc_abi.c` suite compiled against the baseline library
     (`logs/pred-suite-baseline.log`);
   - this commission's NW suite in full mode (`logs/nw-suite-baseline.log`).

### Observed baseline behaviour (raw observations, public ABI)

```
NW_F03_OBS in_memory code=-16
NW_F03_OBS no_wal  code=-16
NW_F03_OBS no_lock code=-16
NW_F03_OBS supported code=0
```

The predecessor suite, run against the baseline library, failed **exactly** the three
storage-configuration witnesses with the observed-versus-expected identity:

```
FAIL: in-memory enrollment reports UNSUPPORTED, not PROTOCOL (got -16, expected -2)
FAIL: enrollment without a WAL reports UNSUPPORTED (got -16, expected -2)
FAIL: enrollment without the file lock reports UNSUPPORTED (got -16, expected -2)
cdc_abi: 258 checks, 3 failures
```

All 11 non-F-03 witnesses passed against the baseline (including lifecycle, ledger, limits,
anchor/verify, audit/trim, disabled feed, read-only handle, rollback exclusion).

### Fixture reachability and precondition isolation (commission §7.1)

Each configuration was verified genuinely reachable and isolated:

| Configuration | Fixture construction | Open result | Isolation |
|---|---|---|---|
| In-memory | `lattice_open_v5(":memory:", …)` with WAL+lock+retention ALL | `LATTICE_OK` | the only non-durable aspect is the memory VFS; every other option matches the supported configuration |
| No WAL | file-backed, `enable_wal=false`, lock+retention ALL | `LATTICE_OK` | single deviating option |
| No lock | file-backed, `enable_wal=true`, `lock=false`, retention ALL | `LATTICE_OK` | single deviating option |
| Supported | file-backed, WAL+lock, retention ALL | `LATTICE_OK` | baseline control |

Handle/output state on rejection: the enrollment calls returned the code with no output
consumed (enrollment has no output buffer); the database remained open and usable; status
after each rejection reported tracking=0, anchors=0, identity zeros (observed, and asserted
by the NW suite); no persistent side effect was observed on the database files.

**Conclusion:** the original F-03 defect is **independently reproduced** executably on the
protected baseline through the public C ABI: all three unsupported durable-storage
configurations return PROTOCOL (-16).

## §2 — NIA-D07: Corrected behaviour reproduction

The identical fixtures and suites were replayed against the corrected candidate
(`461d4e5`, independently built: build-id `a7f2566b1471db4f149c7df1658292eb7601da5aa31dade858d7a84f4d099e54`
reproducing the predecessor's hosted win-x64 build-input manifest exactly; local library
SHA-256 `ba36cc6c5aa4aab5b1d67410b7a5c2a9604ab42d568620d6220f09174e80b139`):

```
NW_F03_OBS in_memory code=-2
NW_F03_OBS no_wal  code=-2
NW_F03_OBS no_lock code=-2
NW_F03_OBS supported code=0
```

- Predecessor suite against the candidate library: **14/14 witnesses, 258 checks, 0 failures**
  (`logs/pred-suite-candidate.log`), including the three UNSUPPORTED witnesses and
  `rollback_exclusion`.
- This commission's NW suite against the candidate library: **269 checks, 0 failures** across
  14 in-process witnesses (`logs/nw-suite-candidate.log`), plus the two process-boundary
  durability witnesses (`logs/nw11-*`, `logs/nw16-*`).
- The candidate's embedded build identity was asserted at run time
  (`NW-12: the loaded library is the selected build` — observed
  `build_id=a7f2566b…` == expected), so the process demonstrably loaded the intended artifact.

The corrected suite does not merely change an expected constant: the NW fixtures were written
independently (own history bytes, own ledger, own decoder, own scratch handling), each
configuration's open is verified before the enrollment call, and the post-rejection state is
asserted through the documented status/verify/read/audit surfaces (`NW-05`: tracking=0,
anchors=0, identity zeros, verify/read/audit → UNENROLLED (-4), used=0).

## §3 — NIA-D08: Root-cause and corrective-scope assessment

### Every link of the predecessor's claimed chain — independently verified

| # | Claimed link | Verification performed | Result |
|---|---|---|---|
| 1 | `lattice_cdc_enroll_v1` rejects certain non-durable or unlocked configurations | Source inspection at the baseline (`684fd053`): `Database.enrollChangefeedCdc` (`src/storage/database.zig:6181`) evaluates `self.vfs == .memory or self.wal == null or !self.page_manager.holds_lock → return DatabaseError.InvalidArgument` (lines 6186-6187) **before any mutation**; the same code exists at the candidate. Executable reproduction (§1) confirms the rejection occurs for all three configurations. | **Confirmed** |
| 2 | The database layer emits `DatabaseError.InvalidArgument` | Same line; the error set member is declared in `src/core/types.zig:215`. | **Confirmed** |
| 3 | The CDC error mapper does not explicitly handle that error (at the baseline) | `mapDatabaseErrorCdc` (`src/api/c_api.zig:3104-3116` at baseline and candidate — **unmodified by the fix**) enumerates IoError, ReadOnly, TransactionConflict, OutOfMemory, ChangesTrimmed, ChangefeedOff, InvalidDatabase, ValueTooLarge; `InvalidArgument` is not enumerated. The baseline `lattice_cdc_enroll_v1` catch enumerated HistoryGap, TrackingUnavailable, AnchorMismatch, OutOfMemory, InvalidRecord and fell to `else => mapDatabaseErrorCdc(e)` — verified by reading the baseline source directly. | **Confirmed** |
| 4 | The fallback maps it to PROTOCOL (-16) | `mapDatabaseErrorCdc`'s `else => .protocol`; `CdcResult.protocol = -16`. Executably observed: -16 on all three configurations (§1). | **Confirmed** |
| 5 | The public taxonomy contains UNSUPPORTED (-2), but no applicable path returned it | `CdcResult.unsupported = -2` exists at the baseline (`src/api/c_api.zig:3059`) and in the public header table. `git grep 'CdcResult\.unsupported\|\.unsupported\.code()' 684fd053 -- src/` → **zero matches**; at the candidate, exactly one: `src/api/c_api.zig:3212` (the new arm). The classification was dead at the baseline and is now wired at precisely one site. | **Confirmed** |

### Does the correction address the established mechanism?

Yes. The correction adds the missing mapping arm at the exact boundary where the mechanism
operates, using the already-declared, semantically correct classification; it documents the
precondition and the UNSUPPORTED/PROTOCOL distinction in the public header; and it changes no
other mapping. The observable change is exactly the one the mechanism predicted:
-16 → -2 for the three storage-mode refusals, with the supported configuration unchanged (0
on both sides, observed).

### Is the behavioural change precisely bounded?

Yes — established three independent ways:

1. **Static scope:** the new arm exists only inside `lattice_cdc_enroll_v1`'s catch. The
   shared `mapDatabaseErrorCdc` (used by the other six database-taking CDC calls) was not
   modified, so no other CDC function's mapping changed. Within the enrollment function's
   reachable scope, `InvalidArgument` has exactly one source (the durable-storage
   precondition) — see `04-corrective-scope-taxonomy-contract.md` §1 for the full
   reachability enumeration.
2. **Executable discrimination:** the NW suite run against baseline and candidate differs in
   **exactly 8 checks**, all of them F-03 error-identity assertions (NW-02/03/04 ×1 each,
   NW-05 ×2, NW-06 ×3); every other witness — 261 of 269 checks — behaves identically on both
   libraries, covering transactions, rollback exclusion, lifecycle, taxonomy, boundaries,
   anchors, audit/trim and durability semantics. The predecessor suite likewise differs in
   exactly the 3 storage witnesses (255 identical checks).
3. **Hosted regression:** the full legacy suite (1,876 cases per platform) and the Zig CDC
   witnesses pass on the candidate on all three mandatory platforms (predecessor run
   `51017105375`, reconciled; this commission's independent run `51198785615`, reconciled) —
   no previously qualified behaviour regressed.

### F-03 closure basis

F-03 is independently verified as resolved on an executable basis: original defect reproduced
on the protected baseline (§1), corrected behaviour reproduced on the candidate (§2),
mechanism confirmed link-by-link (§3), change precisely bounded (§3). This does not depend on
the unrecoverable predecessor citation (F-IA-02); it stands on this commission's own
executions plus the deterministic source mechanism.