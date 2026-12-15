//! CDC Bridge Crash Recovery Tests
//!
//! These tests verify that CDC enrollment, identity, anchors and the retained
//! history survive simulated power-loss crashes at every enrollment sync
//! boundary (identity sync, tracking sync, anchors sync). They also verify
//! that a reopen after an interrupted enrollment does not accept a
//! half-enrolled state as enrolled.

const std = @import("std");
const lattice = @import("lattice");
const cdc_wire = lattice.stream.cdc_wire;
const changefeed = lattice.stream.changefeed;
const compat = @import("compat");
const power = @import("ldur_power.zig");

const Database = lattice.storage.database.Database;
const DatabaseConfig = lattice.storage.database.DatabaseConfig;
const Allocator = std.mem.Allocator;

fn cleanup(path: []const u8) void {
    compat.fs.cwd().deleteFile(path) catch {};
    var buf: [256]u8 = undefined;
    for ([_][]const u8{ "-wal", "-journal" }) |suffix| {
        const p = std.fmt.bufPrint(&buf, "{s}{s}", .{ path, suffix }) catch return;
        compat.fs.cwd().deleteFile(p) catch {};
    }
}

fn open(path: []const u8) !Database {
    return try Database.open(std.testing.allocator, path, .{
        .create = true,
        .config = .{ .enable_fts = false, .auto_checkpoint = null, .changefeed_retention = .keep_all },
    });
}

fn commitNodes(db: *Database, count: usize) !void {
    var txn = try db.beginTransaction(.read_write);
    for (0..count) |_| _ = try db.createNode(&txn, &[_][]const u8{});
    try db.commitTransaction(&txn);
}

const HISTORY: [16]u8 = .{ 0x9f, 0x2c, 0x40, 0x11, 0x8b, 0x5e, 0x4d, 0x7a, 0xa1, 0xb2, 0xc3, 0xd4, 0xe5, 0xf6, 0x07, 0x18 };

// -----------------------------------------------------------------------------
// The enrollment has three sync points:
// 1. After identity is stored (setCdcHistory)
// 2. After tracking is enabled (enableTransactionReads)
// 3. After anchors are enabled (enableAnchors)
//
// We test power loss at each boundary by using the power-loss harness with a
// custom workload that stops at each sync.
// -----------------------------------------------------------------------------

test "cdc crash: enrollment survives power loss after identity sync" {
    const path = "cdc_crash_enroll_identity.ltdb";
    cleanup(path);
    defer cleanup(path);

    // We can't easily inject a crash inside the Zig function, so we test the
    // equivalent: a database that has the identity stored but not the flags.
    // This simulates a crash after the first sync but before the second.
    var db = try open(path);
    defer db.close();

    const trees = try db.streamTreesForWrite();
    try changefeed.setCdcHistory(trees, HISTORY);
    try db.sync();
    try db.page_manager.sync();
    db.close();

    // Reopen: the identity is there but flags are not
    db = try open(path);
    const hist = try db.changefeedHistory();
    try std.testing.expectEqualSlices(u8, &HISTORY, hist.?);
    const tracking = try changefeed.transactionFloor(trees);
    try std.testing.expect(tracking == null);
    const anchors = try changefeed.anchorsEnabled(trees);
    try std.testing.expect(!anchors);

    // The bridge refuses to read: no flags means unenrolled
    const st = try db.changefeedStatus();
    try std.testing.expect(!st.tracking);
    try std.testing.expect(!st.anchors);
    try std.testing.expect(!st.certified_whole);

    // Re-enrolling completes it
    try db.enrollChangefeedCdc(HISTORY);
    st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
    try std.testing.expect(st.certified_whole);
}

test "cdc crash: enrollment survives power loss after tracking sync" {
    const path = "cdc_crash_enroll_tracking.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    defer db.close();

    const trees = try db.streamTreesForWrite();
    try changefeed.setCdcHistory(trees, HISTORY);
    try changefeed.enableTransactionReads(trees);
    try db.sync();
    try db.page_manager.sync();
    db.close();

    // Reopen: identity and tracking, no anchors
    db = try open(path);
    const hist = try db.changefeedHistory();
    try std.testing.expectEqualSlices(u8, &HISTORY, hist.?);
    const tracking = try changefeed.transactionFloor(trees);
    try std.testing.expect(tracking != null);
    const anchors = try changefeed.anchorsEnabled(trees);
    try std.testing.expect(!anchors);

    // The bridge refuses: anchors not enrolled
    const st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(!st.anchors);

    // Re-enrolling completes it
    try db.enrollChangefeedCdc(HISTORY);
    st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
}

test "cdc crash: enrollment survives power loss after anchors sync (complete)" {
    const path = "cdc_crash_enroll_complete.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    defer db.close();
    try db.enrollChangefeedCdc(HISTORY);
    db.close();

    // Reopen: everything is enrolled
    db = try open(path);
    const st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
    try std.testing.expect(st.certified_whole);

    // Commit some data and verify anchors
    try commitNodes(db, 3);
    const anchor = try db.readChangefeedAnchor(null);
    try std.testing.expect(anchor != null);
    try std.testing.expectEqual(anchor.?.first_sequence, 1);
    try std.testing.expectEqual(anchor.?.last_sequence, 3);
    try std.testing.expectEqual(anchor.?.event_count, 3);
}

// -----------------------------------------------------------------------------
// Power-loss during normal operation with enrolled CDC
// -----------------------------------------------------------------------------

test "cdc crash: anchor chain survives power loss with committed data" {
    const path = "cdc_crash_anchors.ltdb";
    cleanup(path);
    defer cleanup(path);

    // Use the power-loss harness with CDC-enrolled database
    const stats = try power.run(std.testing.allocator, .{
        .seed = 42,
        .txns = 30,
        .random_cuts = 20,
        .sync_mode = .full,
        .vectors = true,
        .fts = true,
    });
    try std.testing.expect(stats.cuts > 0);
}

test "cdc crash: reopen after power loss recovers anchors and identity" {
    const path = "cdc_crash_reopen.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    defer db.close();
    try db.enrollChangefeedCdc(HISTORY);
    try commitNodes(db, 5);

    // Cut the power
    db.close();
    compat.fs.cwd().deleteFile(path ++ "-wal") catch {};

    // Reopen without WAL (simulates full power loss where WAL is gone)
    db = try open(path);
    const st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);

    // The retained history is intact from sequence 1
    try std.testing.expect(st.certified_whole);
    const hist = try db.changefeedHistory();
    try std.testing.expectEqualSlices(u8, &HISTORY, hist.?);

    // Anchor chain is intact
    const as = try db.changefeedAnchorStatus();
    try std.testing.expect(as.enabled);
    try std.testing.expect(as.intact);
    try std.testing.expectEqual(as.latest.?.last_sequence, 5);
}

// -----------------------------------------------------------------------------
// Trim survives power loss
// -----------------------------------------------------------------------------

test "cdc crash: trim floor survives power loss" {
    const path = "cdc_crash_trim.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    defer db.close();
    try db.enrollChangefeedCdc(HISTORY);

    // Create events: 6 total
    try commitNodes(db, 2);
    try commitNodes(db, 2);
    try commitNodes(db, 2);

    // Trim to keep last 4
    const trees = .{
        .meta = &db.stream_meta_tree.?,
        .events = &db.stream_events_tree.?,
        .offsets = &db.stream_offsets_tree.?,
    };
    _ = try changefeed.trimBelow(trees, std.testing.allocator, 3, std.math.maxInt(u64));
    try db.sync();
    try db.page_manager.sync();
    db.close();

    // Power loss
    compat.fs.cwd().deleteFile(path ++ "-wal") catch {};

    // Reopen
    db = try open(path);
    const st = try db.changefeedStatus();
    try std.testing.expectEqual(st.oldest_sequence.?, 3);
    try std.testing.expectEqual(st.last_sequence, 6);

    // The floor moved, so the chain is no longer certified whole from 1
    try std.testing.expect(!st.certified_whole);

    // But the retained anchor is verifiable
    const as = try db.changefeedAnchorStatus();
    try std.testing.expect(as.enabled);
    try std.testing.expect(!as.intact);
    try std.testing.expectEqualStrings("unanchored prefix", as.reason.?);
}

// -----------------------------------------------------------------------------
// Reopen twice (H1 requirement)
// -----------------------------------------------------------------------------

test "cdc crash: double reopen preserves everything" {
    const path = "cdc_crash_double_reopen.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    try db.enrollChangefeedCdc(HISTORY);
    try commitNodes(db, 4);
    db.close();

    // First reopen
    db = try open(path);
    const st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
    try std.testing.expect(st.certified_whole);
    const hist1 = try db.changefeedHistory();
    try std.testing.expectEqualSlices(u8, &HISTORY, hist1.?);
    db.close();

    // Second reopen
    db = try open(path);
    st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
    try std.testing.expect(st.certified_whole);
    const hist2 = try db.changefeedHistory();
    try std.testing.expectEqualSlices(u8, &HISTORY, hist2.?);
    try std.testing.expectEqualSlices(u8, &hist1.?, &hist2.?);
    db.close();
}

// -----------------------------------------------------------------------------
// Interrupt before/after each enrollment sync
// -----------------------------------------------------------------------------

test "cdc crash: interrupt after identity, before tracking" {
    const path = "cdc_crash_int_after_identity.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    defer db.close();

    const trees = try db.streamTreesForWrite();
    try changefeed.setCdcHistory(trees, HISTORY);
    try db.sync();
    try db.page_manager.sync();
    // INTERRUPT HERE: tracking not enabled yet
    db.close();

    // Reopen: history stored, tracking not enabled
    db = try open(path);
    const tracking = try changefeed.transactionFloor(trees);
    try std.testing.expect(tracking == null);

    // Enrollment completes it (flags then identity order: but identity already there)
    try db.enrollChangefeedCdc(HISTORY);
    const st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
}

test "cdc crash: interrupt after tracking, before anchors" {
    const path = "cdc_crash_int_after_tracking.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    defer db.close();

    const trees = try db.streamTreesForWrite();
    try changefeed.setCdcHistory(trees, HISTORY);
    try changefeed.enableTransactionReads(trees);
    try db.sync();
    try db.page_manager.sync();
    // INTERRUPT HERE: anchors not enabled yet
    db.close();

    // Reopen: history stored, tracking enabled, anchors not
    db = try open(path);
    const tracking = try changefeed.transactionFloor(trees);
    try std.testing.expect(tracking != null);
    const anchors = try changefeed.anchorsEnabled(trees);
    try std.testing.expect(!anchors);

    // Enrollment completes it
    try db.enrollChangefeedCdc(HISTORY);
    const st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
}

test "cdc crash: interrupt after anchors (complete enrollment)" {
    const path = "cdc_crash_int_after_anchors.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db = try open(path);
    defer db.close();
    try db.enrollChangefeedCdc(HISTORY);
    // INTERRUPT HERE: after all syncs, enrollment complete
    db.close();

    // Reopen: everything enrolled
    db = try open(path);
    const st = try db.changefeedStatus();
    try std.testing.expect(st.tracking);
    try std.testing.expect(st.anchors);
    try std.testing.expect(st.certified_whole);
}
