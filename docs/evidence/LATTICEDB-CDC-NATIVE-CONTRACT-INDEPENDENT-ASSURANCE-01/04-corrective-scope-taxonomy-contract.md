# 04 — Corrective Delta Scope, Error Taxonomy, Reachability and Contract Consistency (NIA-D09, D10)

## §1 — NIA-D09: Error taxonomy and reachability analysis

### The complete candidate delta (verified, not assumed)

From the protected baseline `684fd053` to the qualification candidate `461d4e5`:

- **Production delta (one commit, `8829c1a`, two files):**
  - `src/api/c_api.zig`: inside `lattice_cdc_enroll_v1`'s error catch, one new arm
    `error.InvalidArgument => return CdcResult.unsupported.code()` placed before the
    `else => mapDatabaseErrorCdc(e)` fallthrough, plus an explanatory comment and a doc-comment
    addition. No other function, mapper, enum or signature touched.
  - `include/lattice.h`: two comment-block additions (UNSUPPORTED/PROTOCOL distinction;
    durable-storage enrollment precondition). No declaration, structure, constant or macro
    change (proved in `05-abi-compatibility.md`: comment-stripped headers byte-identical).
- **Qualification-infrastructure delta (one commit, `461d4e5`, three files):** workflow
  trigger, harness extension, C suite extension — no production source.

The predecessor's claim of "one precisely scoped error-mapping switch arm plus public-header
documentation" is **verified exactly**.

### Call paths into the CDC error mapping (enumerated)

`lattice_cdc_enroll_v1` is the only CDC export whose catch received the new arm. The mapping
surface reachable from it:

```
lattice_cdc_enroll_v1
  ├─ argument/handle checks (acquireDb, ensureActiveDbLocked, failed, read_only, hasActiveWriter)
  │     → ARGUMENT / IO / READ_ONLY / BUSY   (unchanged)
  └─ Database.enrollChangefeedCdc  (union error set: DatabaseError || changefeed_mod.Error)
       ├─ explicit arms: HistoryGap→GAP, TrackingUnavailable→UNENROLLED, AnchorMismatch→MISMATCH,
       │                 OutOfMemory→MEMORY, InvalidRecord→CORRUPT        (unchanged)
       ├─ NEW: InvalidArgument → UNSUPPORTED (-2)
       └─ else → mapDatabaseErrorCdc (UNCHANGED: IoError→IO, ReadOnly→READ_ONLY,
                    TransactionConflict→BUSY, OutOfMemory→MEMORY, ChangesTrimmed→GAP,
                    ChangefeedOff→DISABLED, InvalidDatabase→CORRUPT, ValueTooLarge→SIZE,
                    else→PROTOCOL)
```

### InvalidArgument exclusivity within the mapper's reachable scope

The new arm's correctness depends on `DatabaseError.InvalidArgument` having **exactly one
source** reachable from `lattice_cdc_enroll_v1`. Full static reachability enumeration of
`enrollChangefeedCdc` and every helper it calls:

| Helper / callee | Error sources reachable | InvalidArgument? |
|---|---|---|
| Direct precondition checks (`database.zig:6182-6189`) | ReadOnly, IoError, TransactionConflict, ChangefeedOff, **InvalidArgument (line 6187 — the durable-storage precondition)**, changefeed InvalidRecord | the one source |
| `changefeedHistory()` → `streamTrees()` + `changefeed_mod.cdcHistory` | changefeed_mod.Error only (set: InvalidRecord, OutOfMemory, IoError, ValueTooLarge, TrackingUnavailable, HistoryGap, AnchorMismatch — **no InvalidArgument member**, verified at `src/stream/changefeed.zig:70-83`) | no |
| `streamTreesForWrite()` → `ensureStreamTreesForWrite()` | ReadOnly, TreeInitFailed, IoError | no |
| `changefeed_mod.transactionFloor/anchorsEnabled/lastSequence/setCdcHistory` | changefeed_mod.Error only | no |
| `enableChangeTransactions()` | ReadOnly, IoError, TransactionConflict, streamTreesForWrite sources, `mapChangefeedError` (OutOfMemory, ValueTooLarge, InvalidDatabase, IoError — no InvalidArgument), sync sources, IoError | no |
| `enableChangefeedAnchors()` | ReadOnly, IoError, TransactionConflict, streamTreesForWrite sources, changefeed errors, sync sources, IoError | no |
| `mapChangefeedError` | OutOfMemory, ValueTooLarge, InvalidDatabase, IoError | no |
| `sync()` → `applyChangefeedRetentionWithoutLog()` + `flushPages()` | IoError (failed); `applyChangefeedRetentionWithoutLog` early-returns when `wal != null` — guaranteed after the precondition passes; `flushPages` → `persistHnswIndex` (IoError), `saveTreeRoots` catch (IoError), `wal.sync` catch (IoError), `buffer_pool.close` catch (IoError) | no |
| `page_manager.sync()` (caught → IoError) | IoError | no |

Every other `DatabaseError.InvalidArgument` production site in the tree (open/config
validation, savepoint/FTS/HNSW mappings, `readStream` limit, FTS scope validation, vector
validation) lies **outside** the enrollment call graph — none is reachable from
`enrollChangefeedCdc` or any helper it invokes (each site's enclosing function was located
and excluded by call-graph position).

**Conclusion:** within `lattice_cdc_enroll_v1`'s reachable scope, `DatabaseError.InvalidArgument`
arises **only** from the durable-storage precondition (`vfs == .memory or wal == null or
!page_manager.holds_lock`). The new mapping is therefore exact and cannot reclassify unrelated
invalid-input conditions — caller input errors (ARGUMENT), invalid lifecycle transitions
(BUSY/READ_ONLY), protocol violations (unchanged else-arm routing) and internal consistency
failures (CORRUPT/IO) all keep their existing codes, as re-witnessed executably
(`logs/nw-suite-candidate.log`, NW-09/NW-10; predecessor suite, unchanged witnesses).

### Specificity checks (commission §8.2)

| Requirement | Result | Evidence |
|---|---|---|
| Known unsupported configurations produce UNSUPPORTED (-2) | **Yes** | executable: -2 observed for all three configurations (baseline: -16) |
| Valid supported configurations retain successful behaviour | **Yes** | executable: 0 observed on both; NW-01/NW-06/NW-07 positive paths pass on both |
| Other established error categories remain distinguishable | **Yes** | executable: DISABLED (-3), READ_ONLY (-13), ARGUMENT (-1), CORRUPT (-11 zero identity), BUSY (-12), UNENROLLED (-4), SIZE (-7), GAP (-5), MISMATCH (-9), HISTORY (-10), NONE (2), EMPTY (1), POSITION (-6) all observed with their documented identities; NW-10 asserts the full numeric taxonomy |
| PROTOCOL (-16) retains its intended fail-closed meaning | **Yes** | the mapper's `else => .protocol` is untouched; no documented condition in the witness matrix returned -16 (NW-10); PROTOCOL remains the unclassifiable-condition bucket |
| Unexpected failures are not converted into benign unsupported configurations | **Yes, by construction** | the new arm matches one specific error member; every other error keeps its previous routing; the executable baseline/candidate differential shows no reclassification beyond the three F-03 identities |
| Existing error-code numeric identities unchanged | **Yes** | `CdcResult` enum untouched (diff-verified); header table untouched except comments; NW-10 asserts the documented numeric identities at run time |

### Negative-control discrimination for the mapping (commission §8.2)

The required discriminating controls were executed (details in
`09-regression-oracle-reconciliation.md` §2):

- **Incorrect error mapping (the predecessor's behaviour):** the baseline library *is* the
  pre-correction artifact; the error-identity witnesses (NW-02/03/04, predecessor suite's three
  storage witnesses) fail against it with observed -16. The oracles reject the old behaviour.
- **Overly broad error reclassification:** discriminated executably — the baseline/candidate
  differential is exactly 8 checks (all F-03 identities); if the new arm had broadened beyond
  the precondition, other error categories would have shifted in the differential or in the
  NW-09/NW-10 matrices. None did. (A source-level injected mutation of the arm was not
  performed in this commission: mutations must remain isolated experimental artifacts and the
  executable baseline/candidate pair already provides both discrimination directions — the
  hosted mutations job NC01–NC05 additionally covers the CDC wire/anchor oracles.)

## §2 — NIA-D10: Public contract documentation assessment

### Reconciliation of the four surfaces

| Surface | State | Consistency |
|---|---|---|
| Public header comments (`include/lattice.h`) | Documents the result-code table including UNSUPPORTED (-2) and PROTOCOL (-16) with the explicit rule "A known precondition refusal is never reported as PROTOCOL"; documents the durable-storage enrollment precondition (file-backed + WAL + lock) and the UNSUPPORTED refusal semantics ("left unenrolled and no output is consumed") | matches implementation behaviour exactly (executably verified on all points) |
| Error constants | Numeric identities 0,1,2,-1…-16 unchanged; no constant added, removed or renumbered | consistent with header and `CdcResult` |
| Native implementation behaviour | -2 for the three storage-mode refusals; all other outcomes as documented | consistent (this commission's executable matrix) |
| Enrollment preconditions | Header: writable + quiescent + unenrolled + no retained events + durable storage. Implementation: exactly these checks in `lattice_cdc_enroll_v1` and `enrollChangefeedCdc` | consistent |

### Independent-consumer adequacy

An independent C consumer reading only the corrected public header can: probe capability
(`lattice_cdc_info_v1` before any other call), know every documented result code and its
meaning, know the enrollment preconditions including the durable-storage requirement, know
that a configuration refusal is UNSUPPORTED and correctable while PROTOCOL is reserved for
unclassifiable fail-closed conditions, and implement correct handling (branch on -2 to correct
configuration; treat -16 as an unrecoverable internal fault) without knowledge of internal Zig
implementation details. **The corrected contract is explicit enough** for this purpose.

### One pre-existing documentation inconsistency (finding F-IA-03)

The header comment for `lattice_cdc_trim_v1` says the `removed` output "may be NULL", but the
CDC-domain implementation returns ARGUMENT (-1) for a NULL `removed`
(`src/api/c_api.zig:3443-3444`: `removed orelse return CdcResult.argument.code()`), while the
referenced `lattice_changefeed_trim` (lattice_error domain) genuinely accepts NULL. The
comment is byte-identical at the baseline — **pre-existing, not introduced by this candidate**,
and outside the F-03 corrective scope. A C consumer following the comment literally would
receive ARGUMENT. Executable observation recorded (NW-15: `trim_null_removed_code=-1`).
Classified **Minor (F-IA-03)**; per this commission's boundaries it is recorded, not repaired.

### ASCII and encoding check

The candidate header remains pure ASCII (the additions introduce no non-ASCII bytes); the
comment-stripped comparison in `05-abi-compatibility.md` additionally proves the additions are
comment-only.