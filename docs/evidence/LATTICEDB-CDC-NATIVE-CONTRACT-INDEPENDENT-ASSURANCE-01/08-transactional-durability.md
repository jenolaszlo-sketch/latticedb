# 08 — Transactional Semantics and Durability Assessment (NIA-D15, NIA-D16)

## §1 — NIA-D15: Transactional semantics assessment

The correction and the accompanying qualification changes do not weaken existing CDC
transactional semantics. Established executably (independent suite, candidate library;
`logs/nw-suite-candidate.log`, `logs/pred-suite-candidate.log`):

### Successful committed transactions (NW-07)

- Ledger scripted independently of any read: transaction A = 1 node insert (1 event, sequence
  1); transaction B = 3 inserts + 1 label add (4 events, sequences 2-5, label event carries
  the text "Person").
- Reads return exactly one complete committed transaction per call: anchor ranges (first/last/
  count) match the ledger; frames decode with consecutive sequences; op codes and text fields
  match the scripted operations; the tail reads EMPTY with `used=0`.
- The cursor advances only by the returned anchor — never by internal knowledge.

### Rolled-back transactions (NW-08)

- **Vacuity guard first:** an enrolled database with nothing ever committed reads EMPTY at
  origin — so a later rollback-exclusion PASS cannot be explained by a fixture that produced
  no committed changes in the first place.
- One committed transaction, then a rolled-back transaction creating 2 nodes: the read captures
  **only** the committed transaction (1 event, sequence 1..1); the rolled-back nodes consumed
  **no sequence** (`last=1`, not 3).
- The next commit continues the sequence at 2 — the rollback left no gap and no consumed
  position.
- The predecessor's `rollback_exclusion` witness passes identically against the baseline and
  the candidate (it is not an F-03 witness): rollback exclusion is unchanged by the correction.

### Transaction boundaries, visibility, ordering, empty transactions, repetition

- Boundaries: exact-boundary anchors verify (NW-14); reads from an exact boundary return the
  next transaction; a position inside a transaction resolves to the preceding complete
  boundary (predecessor suite, unchanged).
- Visibility/ordering: consecutive sequences across transactions (NW-07); sequences are
  consecutive within a transaction.
- Empty transactions: an enrolled empty history reads EMPTY at origin (NW-08 guard); the
  predecessor's empty-read witnesses pass.
- Repeated operations: idempotent re-enrollment (NW-01); repeated rejection is deterministic
  (NW-06 ×3); reads at the validated tail return EMPTY repeatedly (NW-07/NW-15).
- Cursor/consumption lifecycle: the returned anchor is the only cursor advance; SIZE
  rejections leave `used=0` and the cursor unchanged (NW-13).

### BUSY/quiescence interaction (NW-09)

An open write transaction makes enrollment report BUSY (-12); after the transaction ends, the
same identity enrolls idempotently (OK). Trim during an open writer reports BUSY with the
output zeroed (NW-15). The quiescence contract is intact.

**Conclusion:** committed visibility and rollback exclusion are independently established
through the public CDC interface, with a vacuity guard against false PASS, and unchanged by
the correction (baseline-identical behaviour on every transactional witness).

## §2 — NIA-D16: Fresh-process durability assessment

### Orderly process-boundary recovery (NW-11) — the primary durability witness

1. Process A: create a supported durable database (file-backed, WAL, lock, retention ALL);
   enroll; commit 2 node events; close (sync + checkpoint); exit 0 (`NW_RECOVERY_CREATE_OK`).
2. Process B (**separate OS process**, fresh): reopen with `create=false` — a database that
   was not persisted fails the open rather than being silently recreated; verify **without
   re-enrolling**: status reports tracking=1, anchors=1; the durable history identity matches;
   the committed transaction reads back as exactly 2 events (sequences 1..2); the tail reads
   EMPTY (`NW_RECOVERY_VERIFY_OK`).

Artifact-explanation safeguards (each closes an alternative explanation):

| Alternative explanation | Why excluded |
|---|---|
| Accidental recreation | phase B opens `create=false`; a missing/empty file fails the open |
| Retained process memory | phase B is a separate OS process; nothing phase A allocated is reachable |
| Reuse of an open handle | phase A closes (sync + checkpoint) before exit; separate process anyway |
| Re-enrollment masking persistence failure | phase B never calls enroll; it asserts the enrollment flags and identity are already present |
| Shared fixture contamination | unique path under owned scratch; removed afterwards |

This matches the predecessor's recovery-witness design (replayed locally and verified in the
hosted receipts on all three platforms) and the charter's requirement that a reopened handle
in the original process is not sufficient — here the reopening happens in a different process.

### Abrupt termination (NW-16) — exercised crash-consistency observation

Process A: enroll + commit 2 events, then `TerminateProcess` (exit code 3) with no close, no
checkpoint, no CRT cleanup — whatever the operating system left on disk is all process B gets.
Process B (fresh): reopen `create=false`; enrollment flags, identity and both committed events
survive (WAL replay). Recorded as an **exercised observation** of crash-consistent behaviour,
explicitly **not** as a blanket crash-recovery or power-loss guarantee (the charter's
distinction: orderly restart vs abrupt termination are separately witnessed here; power-loss
durability is not claimed and remains outside the qualified contract, consistent with the
predecessor's scope limit and the native `tests/crash/` suite lineage).

### Hosted durability evidence (all three mandatory platforms)

- Predecessor run `51017105375`: `CDC_RECOVERY_CREATE_OK` + `CDC_RECOVERY_VERIFY_OK` on
  linux-x64, win-x64 and osx-arm64 (receipt logs verified from downloaded artifacts; see
  `10-cross-platform-hosted.md`).
- This commission's independent run `51198785615`: same obligations per platform (reconciled
  in `10-cross-platform-hosted.md`).
- Local win-x64: NW-11 and NW-16 pass (§2 above); predecessor recovery witness passes.

### Durable-state coherence across the correction

The correction changes no persistence format, no page/WAL/record layout, no enrollment storage
path (the precondition check precedes any mutation; the new mapping arm only changes the
returned code). A database enrolled on the baseline reopens on the candidate with identity and
anchors intact (no format change; the NW-06 corrected-reopen path enrolls and reads on the
same file the rejected configurations touched). The currently qualified managed/native pairing
(native baseline `684fd053` + corrected managed) is unaffected by any of this.

**Conclusion:** transactional and durability obligations are adequately witnessed for the
independent native qualification, with the fresh-process recovery established on a genuine
process boundary and the abrupt-termination behaviour observed and bounded as required.