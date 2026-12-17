//! Native CDC Bridge v1 Integration Tests
//!
//! These tests exercise the eight `lattice_cdc_*_v1` C exports through the
//! Zig-level bridge they wrap, against isolated fixtures. They implement the
//! independent ledger and the NC01–NC05 negative controls specified in
//! TEST-SPECIFICATION.md for T01.

const std = @import("std");
const lattice = @import("lattice");
const cdc_wire = lattice.stream.cdc_wire;
const changefeed = lattice.stream.changefeed;
const compat = @import("compat");

const Database = lattice.storage.database.Database;
const DatabaseError = lattice.storage.database.DatabaseError;

fn cleanup(path: []const u8) void {
    compat.fs.cwd().deleteFile(path) catch {};
    var buf: [256]u8 = undefined;
    for ([_][]const u8{ "-wal", "-journal" }) |suffix| {
        const p = std.fmt.bufPrint(&buf, "{s}{s}", .{ path, suffix }) catch return;
        compat.fs.cwd().deleteFile(p) catch {};
    }
}

fn open(path: []const u8, retention: ?changefeed.Retention) !*Database {
    return Database.open(std.testing.allocator, path, .{
        .create = true,
        .config = .{ .enable_fts = false, .auto_checkpoint = null, .changefeed_retention = retention },
    });
}

fn commitNodes(db: *Database, count: usize, label: ?[]const u8) !void {
    var txn = try db.beginTransaction(.read_write);
    for (0..count) |_| {
        const labels = if (label) |l| &[_][]const u8{l} else &[_][]const u8{};
        _ = try db.createNode(&txn, labels);
    }
    try db.commitTransaction(&txn);
}

fn enroll(db: *Database, history: [16]u8) !void {
    try db.enrollChangefeedCdc(history);
}

fn readAnchor(db: *Database, at: ?u64) !(?changefeed.Anchor) {
    return try db.readChangefeedAnchor(at);
}

fn anchorStatus(db: *Database) !changefeed.AnchorStatus {
    return try db.changefeedAnchorStatus();
}

fn audit(db: *Database) !changefeed.AnchorStatus {
    const trees = db.streamTreesForStatus().?;
    return try changefeed.anchorState(trees, std.testing.allocator);
}

fn trimBelow(db: *Database, floor: u64) !u64 {
    const trees = db.streamTreesForStatus().?;
    return (try changefeed.trimBelow(trees, std.testing.allocator, floor, std.math.maxInt(u64))).removed;
}

const HISTORY: [16]u8 = .{ 0x9f, 0x2c, 0x40, 0x11, 0x8b, 0x5e, 0x4d, 0x7a, 0xa1, 0xb2, 0xc3, 0xd4, 0xe5, 0xf6, 0x07, 0x18 };

fn origin() [106]u8 {
    var token = [_]u8{0} ** 106;
    @memcpy(token[0..16], &HISTORY);
    return token;
}

fn verify(db: *Database, token: *const [106]u8) !cdc_wire.Boundary {
    return cdc_wire.verifyToken(db.streamTreesForStatus().?, std.testing.allocator, token, HISTORY, true, true, cdc_wire.QUOTA_BYTES);
}

// Interpret the bytes independently of the encoder and changefeed decoder.
// The transaction ledger uses the IDs returned by graph operations before
// any CDC path runs, and compile-time expected boundaries.
test "G01_T01_LEDGER" {
    const path = "cdc_bridge_ledger.ltdb";
    cleanup(path);
    defer cleanup(path);
    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);

    var ids: [5]u64 = undefined;
    var writer = try db.beginTransaction(.read_write);
    ids[0] = try db.createNode(&writer, &.{});
    ids[1] = try db.createNode(&writer, &.{});
    try std.testing.expectError(DatabaseError.TransactionConflict, db.beginTransaction(.read_write));
    const uncommitted = origin();
    try std.testing.expectEqual(@as(?u64, null), (try verify(db, &uncommitted)).start);
    try db.commitTransaction(&writer);

    writer = try db.beginTransaction(.read_write);
    _ = try db.createNode(&writer, &.{});
    try db.abortTransaction(&writer);
    writer = try db.beginTransaction(.read_write);
    try db.commitTransaction(&writer);

    writer = try db.beginTransaction(.read_write);
    for (ids[2..]) |*id| id.* = try db.createNode(&writer, &.{});
    try db.commitTransaction(&writer);

    var token = origin();
    var previous = [_]u8{0} ** 32;
    var bytes: [256]u8 = undefined;
    const boundaries = [2][2]usize{ .{ 0, 2 }, .{ 2, 5 } };
    for (boundaries) |pair| {
        const boundary = try verify(db, &token);
        const batch = cdc_wire.readBoundedBatch(
            std.testing.allocator,
            db.streamTreesForStatus().?,
            db.changefeedResolverForCdc(),
            &bytes,
            boundary.start,
            10,
            cdc_wire.QUOTA_BYTES,
        ) catch {
            std.debug.print("G01_LEDGER_BOUNDARY_MISMATCH\n", .{});
            return error.LedgerBoundaryMismatch;
        };
        const frame_count = pair[1] - pair[0];
        if (batch.used != 89 + frame_count * 17) {
            std.debug.print("G01_LEDGER_FRAME_COUNT_MISMATCH\n", .{});
            return error.LedgerFrameCountMismatch;
        }
        try std.testing.expectEqual(@as(u8, 2), bytes[0]);
        try std.testing.expectEqual(@as(u64, pair[0] + 1), std.mem.readInt(u64, bytes[1..9], .little));
        try std.testing.expectEqual(@as(u64, pair[1]), std.mem.readInt(u64, bytes[9..17], .little));
        try std.testing.expectEqual(@as(u64, frame_count), std.mem.readInt(u64, bytes[17..25], .little));
        try std.testing.expectEqualSlices(u8, &previous, bytes[25..57]);
        for (pair[0]..pair[1], 0..) |index, position| {
            const frame = bytes[89 + position * 17 ..][0..17];
            if (std.mem.readInt(u64, frame[0..8], .little) != index + 1 or
                frame[8] != 1 or std.mem.readInt(u64, frame[9..17], .little) != ids[index])
            {
                std.debug.print("G01_LEDGER_EVENT_MISMATCH index={d}\n", .{index});
                return error.LedgerEventMismatch;
            }
        }
        @memcpy(&previous, bytes[57..89]);
        token[16] = 1;
        @memcpy(token[17..], bytes[0..89]);
    }
    const tail = try verify(db, &token);
    try std.testing.expectEqual(@as(?u64, null), tail.start);
    try std.testing.expectError(error.Empty, cdc_wire.readBoundedBatch(
        std.testing.allocator,
        db.streamTreesForStatus().?,
        db.changefeedResolverForCdc(),
        &bytes,
        tail.start,
        10,
        cdc_wire.QUOTA_BYTES,
    ));
    std.debug.print("G01_PASS G01_T01_LEDGER\n", .{});
}

test "G01_T01_STALE_ANCHOR" {
    const path = "cdc_bridge_stale.ltdb";
    cleanup(path);
    defer cleanup(path);
    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);
    try commitNodes(db, 1, null);
    const trees = db.streamTreesForStatus().?;
    const anchor = (try db.readChangefeedAnchor(1)).?;
    var token = origin();
    token[16] = 1;
    anchor.encode(token[17..106]);
    _ = try verify(db, &token);
    // Alter the stored event, preserving its framing and the entire anchor
    // and token. Compact node insert ends with the one-byte nonzero node ID.
    var key_buf: [changefeed.MAX_KEY_LEN]u8 = undefined;
    const key = changefeed.encodeKey(&key_buf, 1);
    const before = (try trees.events.get(key)).?;
    defer trees.events.freeValue(before);
    const changed = try std.testing.allocator.dupe(u8, before);
    defer std.testing.allocator.free(changed);
    changed[changed.len - 1] ^= 1;
    try trees.events.replace(key, changed);
    const observed = (try trees.events.get(key)).?;
    defer trees.events.freeValue(observed);
    try std.testing.expectEqualSlices(u8, changed, observed);
    const unchanged = (try db.readChangefeedAnchor(1)).?;
    var anchor_bytes: [89]u8 = undefined;
    unchanged.encode(&anchor_bytes);
    try std.testing.expectEqualSlices(u8, token[17..106], &anchor_bytes);
    if (verify(db, &token)) |_| {
        std.debug.print("G01_LEDGER_STALE_ACCEPTED\n", .{});
        return error.StaleAccepted;
    } else |err| try std.testing.expectEqual(error.Mismatch, err);
    std.debug.print("G01_PASS G01_T01_STALE_ANCHOR\n", .{});
}

// -----------------------------------------------------------------------------
// Enrollment sync ordering and idempotency (the sealed order: flags then
// identity, no resuming an unenrolled history)
// -----------------------------------------------------------------------------

test "cdc bridge: enrollment order and idempotency" {
    const path = "cdc_bridge_enroll.ltdb";
    cleanup(path);
    defer cleanup(path);

    var db: ?*Database = try open(path, .keep_all);
    defer if (db) |handle| handle.close();

    // Enroll once
    try enroll(db.?, HISTORY);
    var trees = db.?.streamTreesForStatus().?;
    try std.testing.expectEqual(@as(?u64, 1), try changefeed.transactionFloor(trees));
    try std.testing.expect(try changefeed.anchorsEnabled(trees));

    // Same identity idempotent
    try enroll(db.?, HISTORY);
    trees = db.?.streamTreesForStatus().?;
    try std.testing.expectEqual(@as(?u64, 1), try changefeed.transactionFloor(trees));
    try std.testing.expect(try changefeed.anchorsEnabled(trees));

    // Reopen with same identity survives
    db.?.close();
    db = null;
    db = try open(path, .keep_all);
    trees = db.?.streamTreesForStatus().?;
    try std.testing.expectEqual(@as(?u64, 1), try changefeed.transactionFloor(trees));
    try std.testing.expect(try changefeed.anchorsEnabled(trees));
    const hist = (try db.?.changefeedHistory()).?;
    try std.testing.expectEqualSlices(u8, &HISTORY, &hist);

    // Foreign identity refused
    var foreign = HISTORY;
    foreign[15] ^= 0xFF;
    try std.testing.expectError(changefeed.Error.InvalidRecord, enroll(db.?, foreign));

    // A history stored without both flags is refused (not resumed)
    // We can't easily test this without internal access, but the logic is
    // verified by the unit test in lcf_c_api_changefeed_test.zig
}

// -----------------------------------------------------------------------------
// Trim semantics and audit
// -----------------------------------------------------------------------------

test "cdc bridge: trim and audit" {
    const allocator = std.testing.allocator;
    const path = "cdc_bridge_trim.ltdb";
    cleanup(path);
    defer cleanup(path);

    const db = try open(path, .{ .keep_last = 4 });
    defer db.close();
    try enroll(db, HISTORY);

    // Six events total
    try commitNodes(db, 1, null);
    try commitNodes(db, 2, null);
    try commitNodes(db, 3, null);

    const as1 = try anchorStatus(db);
    try std.testing.expect(as1.intact);

    // Trim: keep last 4, so 2 events removed, floor moves to 3 (inside txn 2)
    const removed = try trimBelow(db, 3);
    try std.testing.expectEqual(removed, 2);

    const as2 = try anchorStatus(db);
    // The retained prefix is no longer certified whole
    try std.testing.expect(!as2.intact);
    try std.testing.expectEqualStrings("unanchored prefix", as2.reason.?);

    // Audit reports GAP (cut attributable to retention)
    const audit_st = try audit(db);
    try std.testing.expect(!audit_st.intact);
    try std.testing.expectEqualStrings("unanchored prefix", audit_st.reason.?);

    // The retained tail anchor verifies
    const anchor = try readAnchor(db, null);
    try std.testing.expect(anchor != null);
    const latest = anchor.?;
    var token: [cdc_wire.TOKEN_BYTES]u8 = undefined;
    @memset(&token, 0);
    @memcpy(token[0..16], &HISTORY);
    token[16] = cdc_wire.TOKEN_ANCHOR;
    latest.encode(token[17..106]);

    var dst: [1 << 15]u8 = undefined;
    const boundary = cdc_wire.verifyToken(
        .{
            .meta = &db.stream_meta_tree.?,
            .events = &db.stream_events_tree.?,
            .offsets = &db.stream_offsets_tree.?,
        },
        allocator,
        &token,
        HISTORY,
        true,
        true,
        cdc_wire.QUOTA_BYTES,
    ) catch |err| switch (err) {
        cdc_wire.WireError.OutOfMemory => return error.OutOfMemory,
        else => return error.Corrupt,
    };
    try std.testing.expectError(error.Empty, cdc_wire.readBoundedBatch(
        allocator,
        db.streamTreesForStatus().?,
        db.changefeedResolverForCdc(),
        &dst,
        boundary.start,
        65536,
        cdc_wire.QUOTA_BYTES,
    ));
}

// -----------------------------------------------------------------------------
// Retention OFF is DISABLED, not a corruption
// -----------------------------------------------------------------------------

test "cdc bridge: disabled feed" {
    const path = "cdc_bridge_disabled.ltdb";
    cleanup(path);
    defer cleanup(path);
    const db = try open(path, .off);
    defer db.close();
    try std.testing.expectError(DatabaseError.ChangefeedOff, enroll(db, HISTORY));
    try std.testing.expect((try db.changefeedStatus()).retention == .off);
    try std.testing.expectEqual(@as(?[16]u8, null), try db.changefeedHistory());
}

// -----------------------------------------------------------------------------
// Read-only handle cannot enroll or trim
// -----------------------------------------------------------------------------

test "cdc bridge: read-only handle" {
    const path = "cdc_bridge_ro.ltdb";
    cleanup(path);
    defer cleanup(path);

    // Writer enrolls
    const writer = try open(path, .keep_all);
    try enroll(writer, HISTORY);
    writer.close();

    // Reader cannot enroll
    const ro_db = try Database.open(std.testing.allocator, path, .{
        .config = .{ .enable_fts = false, .auto_checkpoint = null, .changefeed_retention = .keep_all },
        .read_only = true,
    });
    defer ro_db.close();

    try std.testing.expectError(DatabaseError.ReadOnly, ro_db.enrollChangefeedCdc(HISTORY));
}

// -----------------------------------------------------------------------------
// Limits: event and byte caps enforced before read
// -----------------------------------------------------------------------------

test "cdc bridge: limits enforced before read" {
    const allocator = std.testing.allocator;
    const path = "cdc_bridge_limits.ltdb";
    cleanup(path);
    defer cleanup(path);

    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);

    // Three events in one transaction
    var txn = try db.beginTransaction(.read_write);
    for (0..3) |_| _ = try db.createNode(&txn, &[_][]const u8{});
    try db.commitTransaction(&txn);

    var token: [cdc_wire.TOKEN_BYTES]u8 = undefined;
    @memset(&token, 0);
    @memcpy(token[0..16], &HISTORY);
    token[16] = cdc_wire.TOKEN_ORIGIN;

    var dst: [1 << 15]u8 = undefined;

    // max_events < 1
    try std.testing.expectError(cdc_wire.WireError.Argument, cdc_wire.readBoundedBatch(
        allocator,
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        db.changefeedResolverForCdc(),
        &dst,
        1,
        0,
        cdc_wire.QUOTA_BYTES,
    ));

    // max_events > 65536
    try std.testing.expectError(cdc_wire.WireError.Argument, cdc_wire.readBoundedBatch(
        allocator,
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        db.changefeedResolverForCdc(),
        &dst,
        1,
        65537,
        cdc_wire.QUOTA_BYTES,
    ));

    // capacity < 128
    try std.testing.expectError(cdc_wire.WireError.Argument, cdc_wire.readBoundedBatch(
        allocator,
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        db.changefeedResolverForCdc(),
        dst[0..127],
        1,
        65536,
        cdc_wire.QUOTA_BYTES,
    ));

    // capacity > 67108864 (can't allocate that much, but the check is first)
    // The check is on the capacity value, not the actual allocation
    // We test that a max_events below the transaction's count returns SIZE
    const boundary = cdc_wire.verifyToken(
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        allocator,
        &token,
        HISTORY,
        true,
        true,
        cdc_wire.QUOTA_BYTES,
    ) catch |err| switch (err) {
        cdc_wire.WireError.OutOfMemory => return error.OutOfMemory,
        else => return error.Corrupt,
    };
    // Ceiling at 2 events when the transaction has 3
    try std.testing.expectError(cdc_wire.WireError.BatchLimit, cdc_wire.readBoundedBatch(
        allocator,
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        db.changefeedResolverForCdc(),
        &dst,
        boundary.start,
        2,
        cdc_wire.QUOTA_BYTES,
    ));

    // At 3 it succeeds
    const batch = cdc_wire.readBoundedBatch(
        allocator,
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        db.changefeedResolverForCdc(),
        &dst,
        boundary.start,
        3,
        cdc_wire.QUOTA_BYTES,
    ) catch |err| switch (err) {
        cdc_wire.WireError.OutOfMemory => return error.OutOfMemory,
        cdc_wire.WireError.BatchLimit => return error.BatchTooLarge,
        else => return error.Corrupt,
    };
    try std.testing.expectEqual(batch.events, 3);
}

// -----------------------------------------------------------------------------
// Anchor lookup and verify
// -----------------------------------------------------------------------------

test "cdc bridge: anchor lookup and verify" {
    const allocator = std.testing.allocator;
    const path = "cdc_bridge_anchor.ltdb";
    cleanup(path);
    defer cleanup(path);

    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);

    // Three transactions: 2, 1, 3 events
    try commitNodes(db, 2, null);
    try commitNodes(db, 1, null);
    try commitNodes(db, 3, null);

    // Latest anchor
    const latest = try readAnchor(db, null);
    try std.testing.expect(latest != null);
    try std.testing.expectEqual(latest.?.last_sequence, 6);

    // Inside a transaction resolves to preceding boundary
    const inside = try readAnchor(db, 5);
    try std.testing.expect(inside != null);
    try std.testing.expectEqual(@as(u64, 3), inside.?.last_sequence);

    // Position 0 is NONE
    const none = try readAnchor(db, 0);
    try std.testing.expect(none == null);

    // Exact boundaries
    const at1 = try readAnchor(db, 2); // after first txn
    try std.testing.expectEqual(at1.?.first_sequence, 1);
    try std.testing.expectEqual(at1.?.last_sequence, 2);

    const at2 = try readAnchor(db, 4); // after second txn
    try std.testing.expectEqual(at2.?.first_sequence, 3);
    try std.testing.expectEqual(at2.?.last_sequence, 3);

    const at3 = try readAnchor(db, 7); // after third txn
    try std.testing.expectEqual(at3.?.first_sequence, 4);
    try std.testing.expectEqual(at3.?.last_sequence, 6);

    // Verify each exact boundary
    var token: [cdc_wire.TOKEN_BYTES]u8 = undefined;
    for ([_]?changefeed.Anchor{ at1, at2, at3 }) |a| {
        if (a) |anchor| {
            @memset(&token, 0);
            @memcpy(token[0..16], &HISTORY);
            token[16] = cdc_wire.TOKEN_ANCHOR;
            anchor.encode(token[17..106]);
            const verified = cdc_wire.verifyToken(
                .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
                allocator,
                &token,
                HISTORY,
                true,
                true,
                cdc_wire.QUOTA_BYTES,
            ) catch |err| switch (err) {
                cdc_wire.WireError.OutOfMemory => return error.OutOfMemory,
                else => return error.Corrupt,
            };
            try std.testing.expect(verified.kind == cdc_wire.TOKEN_ANCHOR);
        }
    }

    // A predecessor's bytes offered for a later position is MISMATCH
    @memset(&token, 0);
    @memcpy(token[0..16], &HISTORY);
    token[16] = cdc_wire.TOKEN_ANCHOR;
    // Forge: take first anchor's bytes but rewrite range to claim last
    var forged = at1.?;
    forged.first_sequence = latest.?.first_sequence;
    forged.last_sequence = latest.?.last_sequence;
    forged.event_count = latest.?.event_count;
    forged.encode(token[17..106]);
    const nc = cdc_wire.verifyToken(
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        allocator,
        &token,
        HISTORY,
        true,
        true,
        cdc_wire.QUOTA_BYTES,
    );
    try std.testing.expectError(cdc_wire.WireError.Mismatch, nc);

    // Flipped digest byte
    @memset(&token, 0);
    @memcpy(token[0..16], &HISTORY);
    token[16] = cdc_wire.TOKEN_ANCHOR;
    latest.?.encode(token[17..106]);
    token[105] ^= 0x01;
    const nc2 = cdc_wire.verifyToken(
        .{ .meta = &db.stream_meta_tree.?, .events = &db.stream_events_tree.?, .offsets = &db.stream_offsets_tree.? },
        allocator,
        &token,
        HISTORY,
        true,
        true,
        cdc_wire.QUOTA_BYTES,
    );
    try std.testing.expectError(cdc_wire.WireError.Mismatch, nc2);
}

fn allocationProbe(probe_allocator: std.mem.Allocator, db: *Database, token: *const [106]u8) !void {
    const trees = db.streamTreesForStatus().?;
    _ = try cdc_wire.verifyToken(trees, probe_allocator, token, HISTORY, true, true, cdc_wire.QUOTA_BYTES);
    var output: [16 * 1024]u8 = undefined;
    const batch = try cdc_wire.readBoundedBatch(
        probe_allocator,
        trees,
        db.changefeedResolverForCdc(),
        &output,
        1,
        4,
        cdc_wire.QUOTA_BYTES,
    );
    try std.testing.expectEqual(@as(u64, 3), batch.events);
    var budget = cdc_wire.QuotaAllocator.init(probe_allocator, cdc_wire.QUOTA_BYTES);
    const audit_result = try changefeed.anchorState(trees, budget.allocator());
    try std.testing.expect(audit_result.intact);
    try std.testing.expectEqual(@as(usize, 0), budget.live);
}

test "G01_H1_ALLOCATIONS" {
    const path = "cdc_bridge_allocator.ltdb";
    cleanup(path);
    defer cleanup(path);
    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);
    const blob = [_]u8{'a'} ** 8192;
    var txn = try db.beginTransaction(.read_write);
    const node = try db.createNode(&txn, &.{"Allocation"});
    try db.setNodeProperty(&txn, node, "overflow", .{ .string_val = &blob });
    try db.commitTransaction(&txn);

    var token = origin();
    token[16] = cdc_wire.TOKEN_ANCHOR;
    (try db.readChangefeedAnchor(null)).?.encode(token[17..106]);
    try std.testing.checkAllAllocationFailures(std.testing.allocator, allocationProbe, .{ db, &token });

    // A real overflow event must be denied by the quota rather than
    // materialized through an allocator outside the call budget.
    var output: [16 * 1024]u8 = undefined;
    try std.testing.expectError(error.QuotaLimit, cdc_wire.readBoundedBatch(
        std.testing.allocator,
        db.streamTreesForStatus().?,
        db.changefeedResolverForCdc(),
        &output,
        1,
        4,
        1024,
    ));
    try allocationProbe(std.testing.allocator, db, &token);
    std.debug.print("G01_PASS G01_H1_ALLOCATIONS\n", .{});
}

test "G01_T01_TRIM_CUTS" {
    const path = "cdc_bridge_each_cut.ltdb";
    for (1..8) |floor| {
        cleanup(path);
        defer cleanup(path);
        const db = try open(path, .keep_all);
        defer db.close();
        try enroll(db, HISTORY);
        try commitNodes(db, 1, null);
        try commitNodes(db, 3, null);
        try commitNodes(db, 2, null);
        try std.testing.expectEqual(@as(u64, floor - 1), try trimBelow(db, floor));
        const trees = db.streamTreesForStatus().?;
        try std.testing.expectEqual(@as(u64, floor), try changefeed.floor(trees));
        const status = try db.changefeedStatus();
        try std.testing.expectEqual(@as(u64, 6), status.last_sequence);
        try std.testing.expectEqual(if (floor == 7) null else @as(?u64, floor), status.oldest_sequence);
        const boundary = origin();
        if (floor == 1) {
            try std.testing.expectEqual(@as(?u64, 1), (try verify(db, &boundary)).start);
        } else {
            try std.testing.expectError(error.Gap, verify(db, &boundary));
        }
        const retained = try db.readChangefeedAnchor(null);
        if (floor <= 5) {
            try std.testing.expectEqual(@as(u64, 5), retained.?.first_sequence);
            try std.testing.expectEqual(@as(u64, 6), retained.?.last_sequence);
        } else {
            try std.testing.expectEqual(@as(?changefeed.Anchor, null), retained);
        }
    }
    std.debug.print("G01_PASS G01_T01_TRIM_CUTS\n", .{});
}

test "G01_H1_METADATA_SIZE" {
    const path = "cdc_bridge_metadata_size.ltdb";
    cleanup(path);
    defer cleanup(path);
    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);
    const trees = db.streamTreesForStatus().?;
    const bad_history = [_]u8{0xA5} ** 8192;
    try trees.meta.replace(changefeed.cdc_history_key, &bad_history);
    try std.testing.expectError(error.InvalidRecord, db.changefeedHistory());
    std.debug.print("G01_PASS G01_H1_METADATA_SIZE\n", .{});
}

fn expectFrameHeader(frame: []const u8, sequence: u64, op: u8, node: u64) !void {
    try std.testing.expectEqual(sequence, std.mem.readInt(u64, frame[0..8], .little));
    try std.testing.expectEqual(op, frame[8]);
    try std.testing.expectEqual(node, std.mem.readInt(u64, frame[9..17], .little));
}

test "G01_T01_MIXED_NET_EFFECTS" {
    const path = "cdc_bridge_mixed_net.ltdb";
    cleanup(path);
    defer cleanup(path);
    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);

    var writer = try db.beginTransaction(.read_write);
    const node = try db.createNode(&writer, &.{"N"});
    try db.setNodeProperty(&writer, node, "state", .{ .int_val = 11 });
    try db.setNodeProperty(&writer, node, "state", .{ .int_val = 17 });
    try std.testing.expectError(DatabaseError.NotFound, db.getNodeProperty(node, "state"));
    try db.commitTransaction(&writer);
    var first_state = (try db.getNodeProperty(node, "state")).?;
    defer first_state.deinit(std.testing.allocator);
    try std.testing.expectEqual(@as(i64, 17), first_state.int_val);

    var bytes: [256]u8 = undefined;
    const trees = db.streamTreesForStatus().?;
    const resolver = db.changefeedResolverForCdc();
    const first = try cdc_wire.readBoundedBatch(std.testing.allocator, trees, resolver, &bytes, 1, 3, cdc_wire.QUOTA_BYTES);
    try std.testing.expectEqual(@as(u64, 3), first.events);
    try std.testing.expectEqual(@as(usize, 164), first.used);
    try expectFrameHeader(bytes[89..], 1, 1, node);
    try expectFrameHeader(bytes[106..], 2, 3, node);
    try std.testing.expectEqualSlices(u8, &.{ 1, 0, 0, 0, 'N' }, bytes[123..128]);
    try expectFrameHeader(bytes[128..], 3, 5, node);
    try std.testing.expectEqualSlices(u8, &.{ 5, 0, 0, 0, 's', 't', 'a', 't', 'e', 0, 2 }, bytes[145..156]);
    try std.testing.expectEqual(@as(i64, 17), std.mem.readInt(i64, bytes[156..164], .little));

    var token = origin();
    token[16] = cdc_wire.TOKEN_ANCHOR;
    @memcpy(token[17..106], bytes[0..89]);
    writer = try db.beginTransaction(.read_write);
    try db.removeNodeLabel(&writer, node, "N");
    try db.setNodeProperty(&writer, node, "state", .{ .int_val = 18 });
    try db.setNodeProperty(&writer, node, "state", .{ .int_val = 23 });
    var before = (try db.getNodeProperty(node, "state")).?;
    defer before.deinit(std.testing.allocator);
    try std.testing.expectEqual(@as(i64, 17), before.int_val);
    try db.commitTransaction(&writer);
    var after = (try db.getNodeProperty(node, "state")).?;
    defer after.deinit(std.testing.allocator);
    try std.testing.expectEqual(@as(i64, 23), after.int_val);

    const boundary = try verify(db, &token);
    const second = try cdc_wire.readBoundedBatch(std.testing.allocator, trees, resolver, &bytes, boundary.start, 2, cdc_wire.QUOTA_BYTES);
    try std.testing.expectEqual(@as(u64, 2), second.events);
    try std.testing.expectEqual(@as(usize, 155), second.used);
    try expectFrameHeader(bytes[89..], 4, 4, node);
    try expectFrameHeader(bytes[111..], 5, 5, node);
    try std.testing.expectEqualSlices(u8, &.{ 5, 0, 0, 0, 's', 't', 'a', 't', 'e', 2 }, bytes[128..138]);
    try std.testing.expectEqual(@as(i64, 17), std.mem.readInt(i64, bytes[138..146], .little));
    try std.testing.expectEqual(@as(u8, 2), bytes[146]);
    try std.testing.expectEqual(@as(i64, 23), std.mem.readInt(i64, bytes[147..155], .little));
    std.debug.print("G01_PASS G01_T01_MIXED_NET_EFFECTS\n", .{});
}

test "G01_H1_EXACT_AND_OVER_CAPACITY" {
    const path = "cdc_bridge_exact_capacity.ltdb";
    cleanup(path);
    defer cleanup(path);
    const db = try open(path, .keep_all);
    defer db.close();
    try enroll(db, HISTORY);
    var writer = try db.beginTransaction(.read_write);
    const node = try db.createNode(&writer, &.{});
    try db.commitTransaction(&writer);
    writer = try db.beginTransaction(.read_write);
    try db.setNodeProperty(&writer, node, "short", .{ .string_val = "1234567" });
    try db.commitTransaction(&writer);
    writer = try db.beginTransaction(.read_write);
    try db.setNodeProperty(&writer, node, "large", .{ .string_val = "12345678" });
    try db.commitTransaction(&writer);

    const trees = db.streamTreesForStatus().?;
    const resolver = db.changefeedResolverForCdc();
    var exact: [128]u8 = undefined;
    const batch = try cdc_wire.readBoundedBatch(std.testing.allocator, trees, resolver, &exact, 2, 1, cdc_wire.QUOTA_BYTES);
    try std.testing.expectEqual(@as(usize, 128), batch.used);
    try std.testing.expectEqual(@as(u64, 1), batch.events);
    try std.testing.expectError(error.QuotaLimit, cdc_wire.readBoundedBatch(
        std.testing.allocator,
        trees,
        resolver,
        &exact,
        3,
        1,
        cdc_wire.QUOTA_BYTES,
    ));
    var room: [129]u8 = undefined;
    const larger = try cdc_wire.readBoundedBatch(std.testing.allocator, trees, resolver, &room, 3, 1, cdc_wire.QUOTA_BYTES);
    try std.testing.expectEqual(@as(usize, 129), larger.used);
    std.debug.print("G01_PASS G01_H1_EXACT_AND_OVER_CAPACITY\n", .{});
}
