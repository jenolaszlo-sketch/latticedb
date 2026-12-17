//! Simulated storage failures during the real CDC enrollment and commit path.

const std = @import("std");
const lattice = @import("lattice");
const fault = lattice.storage.fault_vfs;
const Database = lattice.storage.database.Database;
const changefeed = lattice.stream.changefeed;

const allocator = std.testing.allocator;
const history: [16]u8 = .{ 0x9f, 0x2c, 0x40, 0x11, 0x8b, 0x5e, 0x4d, 0x7a, 0xa1, 0xb2, 0xc3, 0xd4, 0xe5, 0xf6, 0x07, 0x18 };
const path = "cdc";

fn open(fs: *fault.FaultVfs, create: bool) !*Database {
    return Database.openWithVfs(allocator, path, .{
        .create = create,
        .config = .{
            .enable_fts = false,
            .enable_vector = false,
            .buffer_pool_size = 1024 * 1024,
            .auto_checkpoint = null,
            .changefeed_retention = .keep_all,
        },
    }, fs.vfs());
}

const Enrollment = enum { fresh, tracking_only, anchors_without_identity, complete };

fn checkEnrollment(db: *Database) !Enrollment {
    const trees = db.streamTreesForStatus() orelse {
        try std.testing.expectEqual(@as(?[16]u8, null), try db.changefeedHistory());
        return .fresh;
    };
    const tracking = try changefeed.transactionFloor(trees);
    const anchors = try changefeed.anchorsEnabled(trees);
    const identity = try db.changefeedHistory();
    if (identity) |actual| {
        try std.testing.expectEqualSlices(u8, &history, &actual);
        try std.testing.expect(tracking != null and anchors);
        try db.enrollChangefeedCdc(history);
        return .complete;
    }
    if (!anchors and tracking == null) return .fresh;
    try std.testing.expect(tracking != null);
    try std.testing.expectError(error.TrackingUnavailable, db.enrollChangefeedCdc(history));
    return if (anchors) .anchors_without_identity else .tracking_only;
}

test "G01_H1_ENROLLMENT_SYNC_CUTS" {
    var fs = fault.FaultVfs.init(allocator);
    defer fs.deinit();
    const db = try open(&fs, true);
    defer db.close();
    try db.sync();
    const start = fs.trace.items.len;
    try db.enrollChangefeedCdc(history);
    const end = fs.trace.items.len;
    try std.testing.expectEqual(Enrollment.complete, try checkEnrollment(db));

    var prng = std.Random.DefaultPrng.init(0x6485c001);
    var saw = [_]bool{false} ** 4;
    var syncs: usize = 0;
    for (start..end) |index| {
        if (!fs.trace.items[index].isSync()) continue;
        syncs += 1;
        for ([_]usize{ index, index + 1 }) |cut| {
            for ([_]fault.DiskModel.Style{ .everything, .reordered }) |style| {
                var image = try fault.crashImage(allocator, null, fs.trace.items[0..cut], prng.random(), style);
                defer image.deinit(allocator);
                var crashed = try fault.FaultVfs.initFromImage(allocator, &image);
                defer crashed.deinit();
                const first = blk: {
                    const reopened = try open(&crashed, false);
                    defer reopened.close();
                    break :blk try checkEnrollment(reopened);
                };
                saw[@intFromEnum(first)] = true;
                const again = try open(&crashed, false);
                defer again.close();
                try std.testing.expectEqual(first, try checkEnrollment(again));
                std.debug.print("G01_H1_CUT sync={d} cut={d} style={s} state={s}\n", .{
                    index, cut, @tagName(style), @tagName(first),
                });
            }
        }
    }
    try std.testing.expect(syncs >= 3);
    try std.testing.expect(saw[@intFromEnum(Enrollment.tracking_only)]);
    try std.testing.expect(saw[@intFromEnum(Enrollment.anchors_without_identity)]);
    try std.testing.expect(saw[@intFromEnum(Enrollment.complete)]);
    std.debug.print("G01_PASS G01_H1_ENROLLMENT_SYNC_CUTS\n", .{});
}

fn checkCommitted(fs: *fault.FaultVfs) !void {
    const recovered = try open(fs, false);
    defer recovered.close();
    try std.testing.expectEqual(Enrollment.complete, try checkEnrollment(recovered));
    try std.testing.expectEqual(@as(u64, 3), (try recovered.changefeedStatus()).last_sequence);
    const anchor = (try recovered.readChangefeedAnchor(null)).?;
    try std.testing.expectEqual(@as(u64, 2), anchor.first_sequence);
    try std.testing.expectEqual(@as(u64, 3), anchor.last_sequence);
    try std.testing.expect((try recovered.changefeedAnchorStatus()).intact);
}

test "G01_H1_ACKNOWLEDGED_COMMIT_REOPEN" {
    var fs = fault.FaultVfs.init(allocator);
    defer fs.deinit();
    const db = try open(&fs, true);
    defer db.close();
    try db.enrollChangefeedCdc(history);
    var txn = try db.beginTransaction(.read_write);
    _ = try db.createNode(&txn, &.{});
    try db.commitTransaction(&txn);
    txn = try db.beginTransaction(.read_write);
    for (0..2) |_| _ = try db.createNode(&txn, &.{});
    try db.commitTransaction(&txn);
    txn = try db.beginTransaction(.read_write);
    _ = try db.createNode(&txn, &.{});
    // Observe the simulated crash while the uncommitted writer is live.
    var prng = std.Random.DefaultPrng.init(0x6485c002);
    var image = try fault.crashImage(allocator, null, fs.trace.items, prng.random(), .reordered);
    defer image.deinit(allocator);
    try db.abortTransaction(&txn);
    var crashed = try fault.FaultVfs.initFromImage(allocator, &image);
    defer crashed.deinit();
    try checkCommitted(&crashed);
    try checkCommitted(&crashed);
    std.debug.print("G01_PASS G01_H1_ACKNOWLEDGED_COMMIT_REOPEN\n", .{});
}
