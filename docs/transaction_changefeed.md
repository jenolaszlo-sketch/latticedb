# Experimental transaction changefeed reads

`Database.enableChangeTransactions()` enrolls a writable, quiescent database in complete graph-transaction reads. Enrollment persists a certificate identifying whether the retained floor is an original transaction boundary. A previously trimmed prefix remains uncertified. The default event reader and retention policy keep their existing behavior.

`Database.readChangeTransaction(after, max_events)` returns one owned `StreamBatch`, null at the current end, or an explicit error. The caller must serialize access to the database through the same guard used for other reads and writes. Dispose every returned batch with `deinit()`.

| Input or result | Meaning |
|---|---|
| `after = null` | Explicitly start at the retained floor. A partial or uncertified floor returns HistoryGap. |
| `after = 0` | Require continuity from the origin of the event sequence. |
| Existing transaction's last sequence | Request the next complete transaction. |
| HistoryGap | Retention or a disabled interval prevents the requested continuity claim. |
| InvalidPosition | The supplied position lies beyond the current history or inside a transaction, or the requested event limit is zero. |
| BatchTooLarge | The complete transaction exceeds the event bound. The caller retains its cursor. |
| TrackingUnavailable | The database lacks enrollment or contains an unsupported legacy representation. |
| ChangefeedOff | CDC is disabled on this handle. |

The reader checks contiguous event sequences and the original transaction markers. It ends a batch at the next original marker or the committed tail. During retention, the writer records boundary validity before moving the floor and before the existing timestamp-transfer operation can make a surviving suffix look like a transaction start. A certificate is accepted only when its floor exactly matches the current floor.

The current internal cursor is an event sequence within the current history. Public durable cursors still require store identity, lineage rules and a consistent snapshot handoff. Independently restoring an authentic older store or WAL remains part of the separate historical-recovery investigation. The event reader provides complete retained logical batches within its stated history.

Local Windows Debug qualification at the v0.19.0 base passed 1,087 unit/library tests, 591 integration tests and 71 crash tests. The suites reported 34 skips. The added coverage includes the two indistinguishable retained event histories, all 255 partitions through eight events, enrollment, CDC off/on transitions, committed/aborted WAL replay and every recorded process-kill cut during the tested retention operations. The qualification harness temporarily relocated absolute test fixtures into its disposable D: directories and restored the source afterward.

The retention-cut regression requires successful complete reads before trimming and after a fully completed trim that preserves a whole transaction. Intermediate cuts may report a history gap. Every successful read must match an entire issued transaction. Power-loss sector permutations, allocation faults, concurrent access, read-only recovery, historical writer compatibility and public bindings need further qualification.

AI-assisted source and regression preparation formed part of this experimental development. Maintainer review and owner acceptance remain pending.
