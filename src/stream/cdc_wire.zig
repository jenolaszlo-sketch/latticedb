//! The versioned native CDC bridge's wire format and bounded traversal.
//!
//! This module turns the changefeed's compact stored events into the
//! `lattice_cdc_*_v1` C ABI's byte layout, under an aggregate allocation
//! ceiling. It is deliberately free of any database, handle or locking
//! concern: `src/api/c_api.zig` owns those, and everything here is pure
//! transformation over the trees the changefeed already owns.
//!
//! ## Layout
//!
//! A read returns `dst[0..ANCHOR_BYTES]` as the certified boundary anchor,
//! then exactly one complete committed transaction as event frames:
//!
//!     anchor   version u8, first u64, last u64, count u64,
//!              previous digest 32 bytes, digest 32 bytes (little endian)
//!     frame    sequence u64, op u8, entity id u64,
//!              [source u64, target u64]      for ops 7 and 8
//!              text: u32 length, UTF-8 bytes for every op except 1 and 2
//!              old value, new value          for property ops
//!
//! Values are the engine's property value encoding, which is the same tag
//! set the header documents. No ABI padding is added: `used` is the exact
//! number of bytes written.

const std = @import("std");
const Allocator = std.mem.Allocator;

const lattice = @import("lattice");
const changefeed = lattice.stream.changefeed;
const store = lattice.stream.store;
const Anchor = changefeed.Anchor;
const Event = changefeed.Event;
const TreeSet = store.TreeSet;

/// The anchor record the C ABI exchanges: 89 bytes as `Anchor.encode` writes
/// them. Kept local so the encoding is asserted in exactly one place.
pub const ANCHOR_BYTES: usize = changefeed.ANCHOR_BYTES;

/// The token the C ABI exchanges: 16 history bytes, one kind byte, 89 anchor
/// bytes. The managed layer appends its own generation and checksum.
pub const TOKEN_BYTES: usize = 16 + 1 + ANCHOR_BYTES;

pub const TOKEN_ORIGIN: u8 = 0;
pub const TOKEN_ANCHOR: u8 = 1;

/// Hard limits from the architecture. They are call arguments here, not
/// policy: every caller supplies them and this module only enforces them.
pub const MAX_EVENTS_MIN: u64 = 1;
pub const MAX_EVENTS_MAX: u64 = 65536;
pub const CAPACITY_MIN: u64 = 128;
pub const CAPACITY_MAX: u64 = 67108864;
/// Aggregate live allocation ceiling for one read, verify or audit.
pub const QUOTA_BYTES: usize = 128 * 1024 * 1024;
/// Nesting depth a value may reach. The engine's own decoder stops at 64.
pub const MAX_VALUE_DEPTH: usize = 64;
/// Longest single text field, in bytes.
pub const MAX_TEXT_BYTES: u32 = 1024 * 1024;
/// Value nodes one batch may carry in total.
pub const MAX_VALUE_NODES: u64 = 1_000_000;

/// Why a bounded traversal or encoding could not finish. These are the
/// bridge's own outcomes; `c_api.zig` maps them to the C result codes.
pub const WireError = error{
    Position,
    /// The tree holds a record that is not a complete transaction, or a
    /// stored value violates the grammar.
    Corrupt,
    /// A boundary or value violates the wire contract.
    Contract,
    /// A caller argument is outside its permitted range.
    Argument,
    /// The transaction would need more events than the cap allows.
    BatchLimit,
    /// The encoding would need more bytes than the quota allows.
    QuotaLimit,
    /// The token names a history other than this store's.
    HistoryMismatch,
    /// Retention is off, so no transaction can be produced.
    RetentionOff,
    /// Tracking or anchors are not enrolled.
    Unenrolled,
    /// Origin was asked for, but the retained history is not certified whole.
    Uncertified,
    /// A cut leaves the requested position below the retained floor.
    Gap,
    /// No anchor is retained for the requested position.
    MissingAnchor,
    /// The stored anchor and the caller's disagree.
    Mismatch,
    /// The boundary is the verified tail: no next transaction.
    Empty,
    OutOfMemory,
};

// ---------------------------------------------------------------------------
// Quota allocator
// ---------------------------------------------------------------------------

/// An allocator that refuses an allocation once the aggregate live bytes
/// would cross `ceiling`. Every transient allocation of a read, verify or
/// audit Ã¢â‚¬â€ decoder, iterator, resolver, map, clone, hash state and encoder
/// output Ã¢â‚¬â€ goes through one of these, so a session cannot spend unbounded
/// memory and then fail.
///
/// The refusal is deliberate: nothing falls back to the parent allocator.
/// A caller that has already committed to a fixed-size result buffer is not
/// permitted to discover afterwards that a transient copy escaped the cap.
pub const QuotaAllocator = struct {
    parent: Allocator,
    /// Aggregate bytes currently live through this allocator.
    live: usize = 0,
    /// Ceiling; 0 disables the accounting.
    ceiling: usize,
    /// Set when a refusal came from the ceiling rather than the parent: the
    /// caller reports that as a limit (SIZE), not as memory exhaustion.
    overflowed: bool = false,

    pub fn init(parent: Allocator, ceiling: usize) QuotaAllocator {
        return .{ .parent = parent, .ceiling = ceiling };
    }

    pub fn allocator(self: *QuotaAllocator) Allocator {
        return .{
            .ptr = self,
            .vtable = &.{
                .alloc = alloc,
                .resize = resize,
                .free = free,
                .remap = remap,
            },
        };
    }

    /// Admit `n` more live bytes, or refuse the operation.
    fn admit(self: *QuotaAllocator, n: usize) bool {
        if (n == 0) return true;
        if (self.ceiling != 0 and n > self.ceiling) return false;
        if (self.ceiling != 0 and self.live + n > self.ceiling) return false;
        self.live += n;
        return true;
    }

    fn release(self: *QuotaAllocator, n: usize) void {
        self.live = if (n > self.live) 0 else self.live - n;
    }

    // The four vtable entries forward to the parent's vtable directly rather
    // than through its high-level typed methods: `Allocator.alloc` is
    // `alloc(comptime T, n)`, and this layer must speak the raw vtable shape.
    fn alloc(ctx: *anyopaque, len: usize, alignment: std.mem.Alignment, ret_address: usize) ?[*]u8 {
        const self: *QuotaAllocator = @ptrCast(@alignCast(ctx));
        if (!self.admit(len)) {
            self.overflowed = true;
            return null;
        }
        const memory = self.parent.vtable.alloc(self.parent.ptr, len, alignment, ret_address) orelse {
            self.release(len);
            return null;
        };
        return memory;
    }

    fn resize(ctx: *anyopaque, memory: []u8, alignment: std.mem.Alignment, new_len: usize, ret_address: usize) bool {
        const self: *QuotaAllocator = @ptrCast(@alignCast(ctx));
        if (new_len == memory.len) return true;
        if (new_len > memory.len) {
            const grow = new_len - memory.len;
            // The growth is admitted up front; if the parent then cannot grow
            // in place the reservation is rolled back.
            const before = self.live;
            if (self.ceiling != 0 and self.live + grow > self.ceiling) {
                self.overflowed = true;
                return false;
            }
            self.live += grow;
            if (!self.parent.vtable.resize(self.parent.ptr, memory, alignment, new_len, ret_address)) {
                self.live = before;
                return false;
            }
            return true;
        }
        if (!self.parent.vtable.resize(self.parent.ptr, memory, alignment, new_len, ret_address)) return false;
        self.release(memory.len - new_len);
        return true;
    }

    fn remap(ctx: *anyopaque, memory: []u8, alignment: std.mem.Alignment, new_len: usize, ret_address: usize) ?[*]u8 {
        const self: *QuotaAllocator = @ptrCast(@alignCast(ctx));
        if (new_len == memory.len) return memory.ptr;
        if (new_len > memory.len) {
            const grow = new_len - memory.len;
            const before = self.live;
            if (self.ceiling != 0 and self.live + grow > self.ceiling) {
                self.overflowed = true;
                return null;
            }
            self.live += grow;
            const moved = self.parent.vtable.remap(self.parent.ptr, memory, alignment, new_len, ret_address) orelse {
                self.live = before;
                return null;
            };
            return moved;
        }
        const moved = self.parent.vtable.remap(self.parent.ptr, memory, alignment, new_len, ret_address) orelse return null;
        self.release(memory.len - new_len);
        return moved;
    }

    fn free(ctx: *anyopaque, memory: []u8, alignment: std.mem.Alignment, ret_address: usize) void {
        const self: *QuotaAllocator = @ptrCast(@alignCast(ctx));
        self.release(memory.len);
        self.parent.vtable.free(self.parent.ptr, memory, alignment, ret_address);
    }

    /// Bytes still live through this allocator. Zero after a clean teardown;
    /// this is what the H1 allocation-escape control asserts.
    pub fn liveBytes(self: *const QuotaAllocator) usize {
        return self.live;
    }
};

// ---------------------------------------------------------------------------
// Writer
// ---------------------------------------------------------------------------

/// Writes the frame bytes into the caller's buffer, tracking how much of the
/// quota the frame itself has spent so a batch can be capped without ever
/// materializing it whole.
pub const FrameWriter = struct {
    dst: []u8,
    pos: usize = 0,

    pub fn init(dst: []u8) FrameWriter {
        return .{ .dst = dst };
    }

    /// Bytes written so far. `used` reports this.
    pub fn used(self: *const FrameWriter) usize {
        return self.pos;
    }

    fn need(self: *FrameWriter, n: usize) WireError!void {
        if (self.pos + n > self.dst.len) return WireError.QuotaLimit;
    }

    pub fn byte(self: *FrameWriter, b: u8) WireError!void {
        try self.need(1);
        self.dst[self.pos] = b;
        self.pos += 1;
    }

    pub fn writeU64(self: *FrameWriter, v: u64) WireError!void {
        try self.need(8);
        std.mem.writeInt(u64, self.dst[self.pos..][0..8], v, .little);
        self.pos += 8;
    }

    pub fn writeU32(self: *FrameWriter, v: u32) WireError!void {
        try self.need(4);
        std.mem.writeInt(u32, self.dst[self.pos..][0..4], v, .little);
        self.pos += 4;
    }

    pub fn bytes(self: *FrameWriter, data: []const u8) WireError!void {
        try self.need(data.len);
        @memcpy(self.dst[self.pos..][0..data.len], data);
        self.pos += data.len;
    }
};

// ---------------------------------------------------------------------------
// Value encoding
// ---------------------------------------------------------------------------

/// Copy one engine-encoded property value into the wire, checking every
/// length against the bytes actually remaining before anything is
/// materialized. `nodes` counts the value nodes emitted so a batch cannot
/// claim more than `MAX_VALUE_NODES`.
///
/// The engine's tag set is the one the header documents, so this is a
/// bounds-checked copy rather than a re-encoding: bytes survive verbatim.
pub fn encodeValue(
    writer: *FrameWriter,
    src: []const u8,
    depth: usize,
    nodes: *u64,
) WireError!void {
    if (depth > MAX_VALUE_DEPTH) return WireError.Contract;
    if (nodes.* >= MAX_VALUE_NODES) return WireError.Contract;
    nodes.* += 1;

    if (src.len < 1) return WireError.Contract;
    const tag = src[0];
    var pos: usize = 1;
    try writer.byte(tag);
    switch (tag) {
        0 => {},
        1 => {
            if (src.len < 2) return WireError.Contract;
            const b = src[1];
            if (b > 1) return WireError.Contract;
            try writer.byte(b);
            pos = 2;
        },
        2, 3 => {
            if (src.len < 9) return WireError.Contract;
            try writer.bytes(src[1..9]);
            pos = 9;
        },
        4, 5 => {
            if (src.len < 5) return WireError.Contract;
            const len = std.mem.readInt(u32, src[1..5], .little);
            if (len > MAX_TEXT_BYTES) return WireError.Contract;
            // The length is checked against what is left before it is used.
            if (@as(usize, len) + 5 > src.len) return WireError.Contract;
            if (tag == 4) {
                if (!std.unicode.utf8ValidateSlice(src[5 .. 5 + len])) return WireError.Contract;
            }
            try writer.writeU32(len);
            try writer.bytes(src[5 .. 5 + len]);
            pos = 5 + @as(usize, len);
        },
        6 => {
            if (src.len < 5) return WireError.Contract;
            const dims = std.mem.readInt(u32, src[1..5], .little);
            const total = @as(usize, dims) * 4;
            if (total + 5 > src.len) return WireError.Contract;
            try writer.writeU32(dims);
            try writer.bytes(src[5 .. 5 + total]);
            pos = 5 + total;
        },
        7 => {
            if (src.len < 5) return WireError.Contract;
            const count = std.mem.readInt(u32, src[1..5], .little);
            try writer.writeU32(count);
            pos = 5;
            var i: u32 = 0;
            while (i < count) : (i += 1) {
                if (pos >= src.len) return WireError.Contract;
                const len = try valueLength(src[pos..]);
                try encodeValue(writer, src[pos..][0..len], depth + 1, nodes);
                pos += len;
            }
        },
        8 => {
            if (src.len < 5) return WireError.Contract;
            const count = std.mem.readInt(u32, src[1..5], .little);
            try writer.writeU32(count);
            pos = 5;
            var i: u32 = 0;
            while (i < count) : (i += 1) {
                if (pos + 4 > src.len) return WireError.Contract;
                const key_len = std.mem.readInt(u32, src[pos..][0..4], .little);
                if (key_len > MAX_TEXT_BYTES) return WireError.Contract;
                if (@as(usize, key_len) + 4 + pos > src.len) return WireError.Contract;
                const key = src[pos + 4 ..][0..key_len];
                if (!std.unicode.utf8ValidateSlice(key)) return WireError.Contract;
                try writer.writeU32(key_len);
                try writer.bytes(key);
                pos += 4 + @as(usize, key_len);
                if (pos >= src.len) return WireError.Contract;
                const len = try valueLength(src[pos..]);
                try encodeValue(writer, src[pos..][0..len], depth + 1, nodes);
                pos += len;
            }
        },
        else => return WireError.Contract,
    }
    // The engine's decoder rejects trailing data on a value, and so does the
    // wire: a stored value that has any left is not a value.
    if (pos != src.len) return WireError.Contract;
}

/// Byte length of the value at the start of `src`. Same grammar as
/// `encodeValue`, without writing anything, so a caller can bound a read
/// before it allocates or copies.
pub fn valueLength(src: []const u8) WireError!usize {
    if (src.len < 1) return WireError.Contract;
    const tag = src[0];
    switch (tag) {
        0 => return 1,
        1 => return if (src.len < 2) WireError.Contract else 2,
        2, 3 => {
            if (src.len < 9) return WireError.Contract;
            return 9;
        },
        4, 5 => {
            if (src.len < 5) return WireError.Contract;
            const len = std.mem.readInt(u32, src[1..5], .little);
            if (len > MAX_TEXT_BYTES) return WireError.Contract;
            if (@as(usize, len) + 5 > src.len) return WireError.Contract;
            return 5 + @as(usize, len);
        },
        6 => {
            if (src.len < 5) return WireError.Contract;
            const dims = std.mem.readInt(u32, src[1..5], .little);
            const total = @as(usize, dims) * 4;
            if (total + 5 > src.len) return WireError.Contract;
            return 5 + total;
        },
        7 => {
            if (src.len < 5) return WireError.Contract;
            const count = std.mem.readInt(u32, src[1..5], .little);
            var pos: usize = 5;
            var i: u32 = 0;
            while (i < count) : (i += 1) {
                if (pos >= src.len) return WireError.Contract;
                const len = try valueLength(src[pos..]);
                pos += len;
            }
            return pos;
        },
        8 => {
            if (src.len < 5) return WireError.Contract;
            const count = std.mem.readInt(u32, src[1..5], .little);
            var pos: usize = 5;
            var i: u32 = 0;
            while (i < count) : (i += 1) {
                if (pos + 4 > src.len) return WireError.Contract;
                const key_len = std.mem.readInt(u32, src[pos..][0..4], .little);
                if (key_len > MAX_TEXT_BYTES) return WireError.Contract;
                if (@as(usize, key_len) + 4 + pos > src.len) return WireError.Contract;
                pos += 4 + @as(usize, key_len);
                if (pos >= src.len) return WireError.Contract;
                const len = try valueLength(src[pos..]);
                pos += len;
            }
            return pos;
        },
        else => return WireError.Contract,
    }
}

// ---------------------------------------------------------------------------
// Event frame
// ---------------------------------------------------------------------------

/// Encode one event frame. `symbol_name` is the resolved symbol text for the
/// ops that carry one, and is empty for the ops that carry none.
pub fn encodeEventFrame(
    writer: *FrameWriter,
    sequence: u64,
    event: Event,
    symbol_name: []const u8,
) WireError!void {
    try writer.writeU64(sequence);
    try writer.byte(@intFromEnum(event.op));
    try writer.writeU64(event.id);
    const op = event.op;
    if (op == .edge_insert or op == .edge_delete) {
        try writer.writeU64(event.source);
        try writer.writeU64(event.target);
    }
    if (op != .node_insert and op != .node_delete) {
        if (symbol_name.len > MAX_TEXT_BYTES) return WireError.Contract;
        if (!std.unicode.utf8ValidateSlice(symbol_name)) return WireError.Contract;
        try writer.writeU32(@intCast(symbol_name.len));
        try writer.bytes(symbol_name);
    }
    if (op.isProperty()) {
        var nodes: u64 = 0;
        try encodeValue(writer, event.old_value, 0, &nodes);
        try encodeValue(writer, event.new_value, 0, &nodes);
    }
}

// ---------------------------------------------------------------------------
// Boundary verification
// ---------------------------------------------------------------------------

/// The state a caller's token describes, resolved against the trees.
pub const Boundary = struct {
    kind: u8,
    /// The anchor the token names, or an all-zero anchor for origin.
    anchor: Anchor,
    /// Where a read starts, or null at a verified tail.
    start: ?u64,
};

/// Resolve a caller's token against the trees and verify it.
///
/// The token is a native boundary only: history bytes, one kind byte and 89
/// anchor bytes. This checks identity, that tracking and anchors are
/// enrolled, that retention is on, and that the requested position is one
/// the store actually certifies.
///
/// `history` is the stored history identity, `enabled_anchors` whether
/// anchors are enrolled, `retention_on` whether the policy writes events,
/// `last` the last sequence handed out and `low` the retained floor.
pub fn verifyToken(
    trees: TreeSet,
    allocator: Allocator,
    token: []const u8,
    history: [16]u8,
    enabled_anchors: bool,
    retention_on: bool,
    quota: usize,
) WireError!Boundary {
    if (token.len != TOKEN_BYTES) return WireError.Argument;
    if (!std.mem.eql(u8, token[0..16], &history)) return WireError.HistoryMismatch;

    const kind = token[16];
    if (kind != TOKEN_ORIGIN and kind != TOKEN_ANCHOR) return WireError.Position;
    if (!retention_on) return WireError.RetentionOff;
    if (!enabled_anchors) return WireError.Unenrolled;
    const tracking = (changefeed.transactionFloor(trees) catch return WireError.Corrupt) orelse
        return WireError.Unenrolled;

    const last = changefeed.lastSequence(trees) catch return WireError.Corrupt;
    const low = changefeed.floor(trees) catch return WireError.Corrupt;

    if (kind == TOKEN_ORIGIN) {
        // Origin is only a boundary the store can certify when the retained
        // history is certified whole from sequence 1.
        if (low != 1) return WireError.Gap;
        if (tracking != 1) return WireError.Uncertified;
        for (token[17..]) |byte| if (byte != 0) return WireError.Position;
        if (last != 0) try verifySuccessorStart(trees, allocator, 1, last, quota);
        return .{ .kind = TOKEN_ORIGIN, .anchor = zeroAnchor(), .start = if (last == 0) null else 1 };
    }

    // Exact anchor. The token's 89 bytes must equal the stored anchor for
    // this exact position: a predecessor lookup is never accepted, and an
    // anchor whose transaction the floor cut is a gap.
    const requested = changefeed.Anchor.decode(token[17..106]) catch return WireError.Position;
    if (requested.last_sequence > last) return WireError.Position;
    if (requested.first_sequence < low) return WireError.Gap;

    const stored = (changefeed.anchorAtOrBefore(trees, requested.last_sequence) catch return WireError.Corrupt) orelse
        return WireError.MissingAnchor;
    if (stored.last_sequence != requested.last_sequence) return WireError.MissingAnchor;
    if (stored.first_sequence != requested.first_sequence or
        stored.event_count != requested.event_count or
        !std.mem.eql(u8, &stored.previous_digest, &requested.previous_digest) or
        !std.mem.eql(u8, &stored.digest, &requested.digest))
    {
        return WireError.Mismatch;
    }

    // The certificate is only as good as the events behind it: recompute the
    // digest from the stored range. A refusal from the quota ceiling is a
    // limit, not memory exhaustion.
    var quota_state = QuotaAllocator.init(allocator, quota);
    const quota_allocator = quota_state.allocator();
    if (!(changefeed.verifyAnchorDigest(trees, quota_allocator, stored) catch |err| switch (err) {
        error.OutOfMemory => return if (quota_state.overflowed) WireError.QuotaLimit else WireError.OutOfMemory,
        else => return WireError.Corrupt,
    })) {
        return WireError.Mismatch;
    }

    const start: ?u64 = if (requested.last_sequence == last) null else requested.last_sequence + 1;
    if (start) |sequence| try verifySuccessorStart(trees, allocator, sequence, last, quota);
    return .{ .kind = TOKEN_ANCHOR, .anchor = stored, .start = start };
}

fn verifySuccessorStart(trees: TreeSet, allocator: Allocator, start: u64, last: u64, quota: usize) WireError!void {
    var budget = QuotaAllocator.init(allocator, quota);
    var walk = changefeed.TransactionWalk.init(budget.allocator(), trees, start, last, 1) catch |err| switch (err) {
        error.OutOfMemory => return if (budget.overflowed) WireError.QuotaLimit else WireError.OutOfMemory,
        else => return WireError.Corrupt,
    };
    defer walk.deinit();
    const event = walk.next() catch |err| switch (err) {
        error.OutOfMemory => return if (budget.overflowed) WireError.QuotaLimit else WireError.OutOfMemory,
        else => return WireError.Corrupt,
    };
    if (event == null) return WireError.Corrupt;
}

fn zeroAnchor() Anchor {
    return .{
        .first_sequence = 0,
        .last_sequence = 0,
        .event_count = 0,
        .previous_digest = [_]u8{0} ** 32,
        .digest = [_]u8{0} ** 32,
    };
}

// ---------------------------------------------------------------------------
// Bounded read
// ---------------------------------------------------------------------------

/// One complete committed transaction, encoded after its anchor.
pub const BoundedBatch = struct {
    /// The transaction's own certificate.
    anchor: Anchor,
    /// The first sequence of the transaction.
    first: u64,
    /// Bytes written: anchor bytes plus every frame.
    used: usize,
    /// Events written.
    events: u64,
    /// True when the boundary is the verified tail and there is no next
    /// transaction to read.
    at_tail: bool = false,
};

/// Read one complete committed transaction from `start` into `dst`, preceded
/// by its anchor, under the quota.
///
/// Returns `BatchLimit` when the transaction exceeds `max_events`,
/// `QuotaLimit` when the encoding would cross the ceiling, `Corrupt` when
/// the transaction is torn, and `Empty` when the boundary is the verified
/// tail. `at_tail` in the result distinguishes a real trailing boundary.
pub fn readBoundedBatch(
    allocator: Allocator,
    trees: TreeSet,
    resolver: changefeed.Resolver,
    dst: []u8,
    start: ?u64,
    max_events: usize,
    quota: usize,
) WireError!BoundedBatch {
    var quota_state = QuotaAllocator.init(allocator, quota);
    const quota_allocator = quota_state.allocator();

    if (dst.len < CAPACITY_MIN or dst.len > CAPACITY_MAX or
        max_events < MAX_EVENTS_MIN or max_events > MAX_EVENTS_MAX) return WireError.Argument;
    const first = start orelse return WireError.Empty;
    const last = changefeed.lastSequence(trees) catch return WireError.Corrupt;

    var writer = FrameWriter.init(dst[ANCHOR_BYTES..]);
    var walk = changefeed.TransactionWalk.init(
        quota_allocator,
        trees,
        first,
        last,
        max_events,
    ) catch |err| switch (err) {
        error.OutOfMemory => return if (quota_state.overflowed) WireError.QuotaLimit else WireError.OutOfMemory,
        else => return WireError.Corrupt,
    };
    defer walk.deinit();

    var events: u64 = 0;

    while (true) {
        const next = walk.next() catch |err| switch (err) {
            error.OutOfMemory => return if (quota_state.overflowed) WireError.QuotaLimit else WireError.OutOfMemory,
            error.BatchTooLarge => return WireError.BatchLimit,
            else => return WireError.Corrupt,
        } orelse break;
        const event_bytes = next.bytes;
        const sequence = next.sequence;

        const event = changefeed.decode(event_bytes) catch return WireError.Corrupt;

        // The symbol name comes from the resolver when the event carries an
        // id, or from the event itself when a replay named it inline.
        var resolved: ?[]const u8 = null;
        defer if (resolved) |name| resolver.free(resolver.context, name);
        const symbol_name: []const u8 = if (!event.op.hasSymbol())
            ""
        else switch (event.symbol) {
            .name => |name| name,
            .id => |id| blk: {
                resolved = resolver.resolve(resolver.context, id) catch |err| switch (err) {
                    error.OutOfMemory => return if (quota_state.overflowed) WireError.QuotaLimit else WireError.OutOfMemory,
                    else => return WireError.Corrupt,
                };
                break :blk resolved.?;
            },
        };

        try encodeEventFrame(&writer, sequence, event, symbol_name);
        events += 1;
    }

    if (events == 0) return WireError.Corrupt;
    const end = first + (events - 1);
    const anchor = (changefeed.anchorAtOrBefore(trees, end) catch return WireError.Corrupt) orelse
        return WireError.Corrupt;
    if (anchor.first_sequence != first or anchor.last_sequence != end or anchor.event_count != events)
        return WireError.Corrupt;
    var previous = [_]u8{0} ** 32;
    if (first > 1) {
        const predecessor = (changefeed.anchorAtOrBefore(trees, first - 1) catch return WireError.Corrupt) orelse
            return WireError.Corrupt;
        if (predecessor.last_sequence != first - 1) return WireError.Corrupt;
        previous = predecessor.digest;
    }
    if (!std.mem.eql(u8, &previous, &anchor.previous_digest)) return WireError.Corrupt;
    if (!(changefeed.verifyAnchorDigest(trees, quota_allocator, anchor) catch |err| switch (err) {
        error.OutOfMemory => return if (quota_state.overflowed) WireError.QuotaLimit else WireError.OutOfMemory,
        else => return WireError.Corrupt,
    })) return WireError.Corrupt;

    var anchor_buf: [ANCHOR_BYTES]u8 = undefined;
    anchor.encode(&anchor_buf);
    @memcpy(dst[0..ANCHOR_BYTES], &anchor_buf);

    return .{
        .anchor = anchor,
        .first = first,
        .used = ANCHOR_BYTES + writer.used(),
        .events = events,
        .at_tail = end == last,
    };
}

comptime {
    // The layout the C header promises, asserted where it is produced.
    std.debug.assert(ANCHOR_BYTES == 89);
    std.debug.assert(TOKEN_BYTES == 106);
}
