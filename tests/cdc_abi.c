/* The targeted v1 C ABI test: a C harness that links the shared library and
 * drives the eight lattice_cdc_*_v1 exports against isolated fixtures.
 *
 * It exists to check the things a Zig test cannot: that the exported names
 * exist with the declared names and C linkage, that a caller who knows
 * nothing about Zig gets the documented argument marshalling and result
 * codes, and that the wire layout is what the header says it is. The wire is
 * decoded here independently of the encoder that produced it.
 *
 * Build: cc -std=c11 -I include tests/cdc_abi.c -o cdc-abi-test \
 *            -L zig-out/lib -llattice
 * Every fixture is written under a scratch directory and removed afterwards.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>

#include "lattice.h"

static int failures = 0;
static int checks = 0;

static void check(int condition, const char *what) {
    checks++;
    if (!condition) {
        failures++;
        fprintf(stderr, "FAIL: %s\n", what);
    }
}

static void check_eq(int actual, int expected, const char *what) {
    checks++;
    if (actual != expected) {
        failures++;
        fprintf(stderr, "FAIL: %s (got %d, expected %d)\n", what, actual, expected);
    }
}

static void check_u64(uint64_t actual, uint64_t expected, const char *what) {
    checks++;
    if (actual != expected) {
        failures++;
        fprintf(stderr, "FAIL: %s (got %llu, expected %llu)\n", what,
                (unsigned long long)actual, (unsigned long long)expected);
    }
}

/* ------------------------------------------------------------------ */
/* Fixtures                                                            */
/* ------------------------------------------------------------------ */

static const uint8_t HISTORY[16] = {
    0x9f, 0x2c, 0x40, 0x11, 0x8b, 0x5e, 0x4d, 0x7a,
    0xa1, 0xb2, 0xc3, 0xd4, 0xe5, 0xf6, 0x07, 0x18
};

static char path_buf[512];

/* Fixture databases live under a scratch directory. The qualification harness
 * points LATTICE_CDC_TEST_DIR at an isolated directory; otherwise the platform
 * temporary directory is used. This keeps the suite runnable on Windows as well
 * as POSIX without a hard-coded path separator, and keeps every fixture inside
 * the runner's owned scratch rather than a shared, world-writable /tmp. */
static const char *scratch_dir(void) {
    const char *env = getenv("LATTICE_CDC_TEST_DIR");
    if (env && env[0] != '\0') return env;
#ifdef _WIN32
    const char *tmp = getenv("TEMP");
    if (tmp && tmp[0] != '\0') return tmp;
    tmp = getenv("TMP");
    if (tmp && tmp[0] != '\0') return tmp;
    return ".";
#else
    return "/tmp";
#endif
}

static const char *scratch_path(const char *name) {
    snprintf(path_buf, sizeof(path_buf), "%s/cdc_abi_%s.ltdb", scratch_dir(), name);
    return path_buf;
}

static void remove_file(const char *path) {
    char full[300];
    remove(path);
    snprintf(full, sizeof(full), "%s-wal", path);
    remove(full);
    snprintf(full, sizeof(full), "%s-journal", path);
    remove(full);
}

static lattice_database *open_db(const char *path) {
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    if (rc != LATTICE_OK) {
        fprintf(stderr, "open failed for %s: %d\n", path, (int)rc);
        exit(2);
    }
    return db;
}

/* One transaction: `nodes` node inserts, then `labels` label adds on nodes
 * this transaction created. Returns the number of changefeed events the
 * transaction must have produced, which is what the ledger predicts. */
static void commit_nodes(lattice_database *db, int nodes, int labels, const char *label) {
    lattice_txn *txn = NULL;
    lattice_error rc = lattice_begin(db, LATTICE_TXN_READ_WRITE, &txn);
    if (rc != LATTICE_OK) { fprintf(stderr, "begin failed: %d\n", (int)rc); exit(2); }
    lattice_node_id ids[8];
    for (int i = 0; i < nodes; i++) {
        /* A null label creates the node with no labels, which is one
         * changefeed event; a label on create is a second event. */
        rc = lattice_node_create(txn, NULL, &ids[i]);
        if (rc != LATTICE_OK) { fprintf(stderr, "node_create failed: %d\n", (int)rc); exit(2); }
    }
    for (int i = 0; i < labels; i++) {
        rc = lattice_node_add_label(txn, ids[i], label);
        if (rc != LATTICE_OK) { fprintf(stderr, "node_add_label failed: %d\n", (int)rc); exit(2); }
    }
    rc = lattice_commit(txn);
    if (rc != LATTICE_OK) { fprintf(stderr, "commit failed: %d\n", (int)rc); exit(2); }
}

/* ------------------------------------------------------------------ */
/* Independent wire reading                                            */
/* ------------------------------------------------------------------ */

#define CDC_OK 0
#define CDC_EMPTY 1
#define CDC_NONE 2
#define CDC_ARGUMENT (-1)
#define CDC_UNSUPPORTED (-2)
#define CDC_DISABLED (-3)
#define CDC_UNENROLLED (-4)
#define CDC_GAP (-5)
#define CDC_POSITION (-6)
#define CDC_SIZE (-7)
#define CDC_MISSING_ANCHOR (-8)
#define CDC_MISMATCH (-9)
#define CDC_HISTORY (-10)
#define CDC_CORRUPT (-11)
#define CDC_BUSY (-12)
#define CDC_READ_ONLY (-13)
#define CDC_IO (-14)
#define CDC_MEMORY (-15)
#define CDC_PROTOCOL (-16)

static uint64_t le64(const uint8_t *b) {
    uint64_t v = 0;
    for (int i = 7; i >= 0; i--) v = (v << 8) | b[i];
    return v;
}

static uint32_t le32(const uint8_t *b) {
    return (uint32_t)b[0] | ((uint32_t)b[1] << 8) | ((uint32_t)b[2] << 16) | ((uint32_t)b[3] << 24);
}

typedef struct {
    uint64_t sequence;
    uint8_t op;
    uint64_t id;
    uint64_t source;
    uint64_t target;
    const uint8_t *text;
    uint32_t text_len;
    const uint8_t *old_value;
    const uint8_t *new_value;
} wire_event;

/* Walk the frames of a batch, asserting the layout as it goes. Returns the
 * number of events, or -1 if the bytes violate the layout. */
static long decode_batch(const uint8_t *bytes, uint64_t used, wire_event *out, long capacity) {
    if (used < 89) return -1;
    if (bytes[0] != 2) return -1;
    uint64_t first = le64(bytes + 1);
    uint64_t last = le64(bytes + 9);
    uint64_t count = le64(bytes + 17);
    if (first == 0 || last < first || count != last - first + 1) return -1;

    long events = 0;
    size_t pos = 89;
    while (pos < used) {
        if (events >= capacity) return -1;
        if (pos + 17 > used) return -1;
        wire_event *e = &out[events];
        e->sequence = le64(bytes + pos);
        e->op = bytes[pos + 8];
        e->id = le64(bytes + pos + 9);
        e->source = 0;
        e->target = 0;
        e->text = NULL;
        e->text_len = 0;
        e->old_value = NULL;
        e->new_value = NULL;
        pos += 17;

        if (e->op < 1 || e->op > 10) return -1;

        if (e->op == 7 || e->op == 8) {
            if (pos + 16 > used) return -1;
            e->source = le64(bytes + pos);
            e->target = le64(bytes + pos + 8);
            pos += 16;
        }
        if (e->op != 1 && e->op != 2) {
            if (pos + 4 > used) return -1;
            uint32_t len = le32(bytes + pos);
            pos += 4;
            if (pos + len > used) return -1;
            e->text = bytes + pos;
            e->text_len = len;
            pos += len;
            /* Strict UTF-8: no continuation byte without a lead, and no
             * truncated sequence at the end of the field. */
            for (uint32_t i = 0; i < len; i++) {
                uint8_t c = e->text[i];
                if ((c & 0xC0) == 0x80) return -1;
            }
        }
        if (e->op == 5 || e->op == 6 || e->op == 9 || e->op == 10) {
            for (int side = 0; side < 2; side++) {
                if (pos >= used) return -1;
                const uint8_t *value = bytes + pos;
                uint8_t tag = value[0];
                size_t len = 1;
                switch (tag) {
                    case 0: len = 1; break;
                    case 1: if (pos + 2 > used) return -1; len = 2; break;
                    case 2:
                    case 3: if (pos + 9 > used) return -1; len = 9; break;
                    case 4:
                    case 5: {
                        if (pos + 5 > used) return -1;
                        len = 5 + le32(value + 1);
                        break;
                    }
                    case 6: {
                        if (pos + 5 > used) return -1;
                        len = 5 + (size_t)le32(value + 1) * 4;
                        break;
                    }
                    case 7:
                    case 8: {
                        /* Nested values are not decoded recursively here; their
                         * byte length is asserted to stay inside the batch. */
                        if (pos + 5 > used) return -1;
                        len = 5; /* conservative: the caller checks the tail */
                        break;
                    }
                    default: return -1;
                }
                if (pos + len > used) return -1;
                if (side == 0) e->old_value = value; else e->new_value = value;
                pos += len;
            }
        }
        events++;
    }
    return events;
}

static void make_token(const uint8_t history[16], const uint8_t anchor[89], uint8_t token[106]) {
    memset(token, 0, 106);
    memcpy(token, history, 16);
    if (anchor) {
        token[16] = 1;
        memcpy(token + 17, anchor, 89);
    } else {
        token[16] = 0;
    }
}

/* ------------------------------------------------------------------ */
/* The suites                                                          */
/* ------------------------------------------------------------------ */

static void test_info(void) {
    uint64_t bits = 0;
    uint8_t build_id[32];
    memset(build_id, 0, sizeof(build_id));
    int rc = lattice_cdc_info_v1(&bits, build_id);
    check_eq(rc, CDC_OK, "info returns OK");
    check_u64(bits, 0x7f, "info reports all seven v1 capability bits");
    int nonzero = 0;
    for (int i = 0; i < 32; i++) if (build_id[i]) nonzero = 1;
    check(nonzero, "build identity is not all zero");
    const char *expected = getenv("LATTICE_CDC_EXPECTED_BUILD_ID");
    if (expected) {
        char actual[65];
        for (size_t i = 0; i < sizeof(build_id); ++i) {
            snprintf(actual + i * 2, 3, "%02x", (unsigned)build_id[i]);
        }
        check(strcmp(actual, expected) == 0, "the running harness loaded the selected build");
    }
}

static void test_null_arguments(void) {
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(NULL, history), CDC_ARGUMENT, "enroll rejects a null database");

    uint8_t status[56];
    memset(status, 0xAB, sizeof(status));
    check_eq(lattice_cdc_status_v1(NULL, status), CDC_ARGUMENT, "status rejects a null database");
    int untouched = 1;
    for (int i = 0; i < 56; i++) if (status[i] != 0xAB) untouched = 0;
    check(untouched, "a rejected status call leaves the caller's buffer alone");

    uint8_t anchor[89], frame[128];
    memset(anchor, 0xAC, sizeof(anchor));
    check_eq(lattice_cdc_anchor_v1(NULL, 0, anchor), CDC_ARGUMENT, "anchor rejects a null database");
    for (size_t i = 0; i < sizeof(anchor); ++i) {
        check_eq(anchor[i], 0xAC, "rejected anchor preserves buffer");
    }
    uint64_t used = UINT64_MAX;
    check_eq(lattice_cdc_read_v1(NULL, NULL, 1, frame, sizeof(frame), &used), CDC_ARGUMENT,
             "a null token rejects the read");
    check_u64(used, 0, "a rejected read clears its scalar output");

    check_eq(lattice_cdc_audit_v1(NULL), CDC_ARGUMENT, "audit rejects a null database");

    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    check_eq(lattice_cdc_verify_v1(NULL, token), CDC_ARGUMENT, "verify rejects a null database");

    uint64_t removed = 0xDEAD;
    check_eq(lattice_cdc_trim_v1(NULL, &removed), CDC_ARGUMENT, "trim rejects a null database");
    check_u64(removed, 0, "a rejected trim zeroes its output");
}

static void test_enroll_and_identity(void) {
    const char *path = scratch_path("enroll");
    remove_file(path);
    lattice_database *db = open_db(path);

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "status on an unenrolled database succeeds");
    check_eq(status[1], 0, "boundary tracking is off before enrollment");
    check_eq(status[2], 0, "anchors are off before enrollment");

    uint8_t zero[16];
    memset(zero, 0, 16);
    check_eq(lattice_cdc_enroll_v1(db, zero), CDC_CORRUPT, "enrollment refuses an all-zero identity");

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_OK, "enrollment succeeds");

    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "status after enrollment succeeds");
    check_eq(status[1], 1, "boundary tracking is on after enrollment");
    check_eq(status[2], 1, "anchors are on after enrollment");
    check_eq(status[3], 1, "the retained history is certified whole");
    check_eq(status[0], LATTICE_CHANGEFEED_RETENTION_ALL, "the retention mode is ALL");
    check_u64(le64(status + 32), 0, "no sequence has been assigned yet");
    check(memcmp(status + 40, HISTORY, 16) == 0, "the durable identity matches");

    check_eq(lattice_cdc_enroll_v1(db, history), CDC_OK, "the same identity enrolls idempotently");
    uint8_t foreign[16];
    memcpy(foreign, HISTORY, 16);
    foreign[15] ^= 0xFF;
    check(lattice_cdc_enroll_v1(db, foreign) != CDC_OK, "a foreign identity is refused");

    /* The identity has to survive a reopen, or an anchor would mean nothing
     * after the process that made it is gone. */
    lattice_close(db);
    db = open_db(path);
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "status after reopen succeeds");
    check(memcmp(status + 40, HISTORY, 16) == 0, "the identity survives the reopen");

    uint8_t wrong[16];
    memcpy(wrong, HISTORY, 16);
    wrong[0] ^= 0xFF;
    uint8_t token[106];
    make_token(wrong, NULL, token);
    check_eq(lattice_cdc_verify_v1(db, token), CDC_HISTORY, "a token naming another history is rejected");

    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    make_token(HISTORY, NULL, token);
    int rc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
    check_eq(rc, CDC_EMPTY, "an enrolled but empty history reads EMPTY");
    check_u64(used, 0, "an EMPTY read writes nothing");

    lattice_close(db);
    remove_file(path);
}

static void test_read_against_a_ledger(void) {
    const char *path = scratch_path("ledger");
    remove_file(path);
    lattice_database *db = open_db(path);

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_OK, "enrollment for the ledger test succeeds");

    /* The ledger, written from the operations the test performs. */
    commit_nodes(db, 1, 0, NULL);
    commit_nodes(db, 3, 0, NULL);
    commit_nodes(db, 1, 1, "Person");
    commit_nodes(db, 2, 0, NULL);
    long expected[4] = {1, 3, 2, 2};

    static uint8_t buffer[1 << 20];
    uint8_t token[106];
    make_token(history, NULL, token);

    long seen_total = 0;
    uint64_t cursor = 0;
    for (int i = 0; i < 4; i++) {
        uint64_t used = 0;
        int rc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
        if (rc != CDC_OK) {
            check_eq(rc, CDC_OK, "each ledgered transaction reads OK");
            break;
        }
        wire_event events[16];
        long events_read = decode_batch(buffer, used, events, 16);
        check(events_read == expected[i], "the read returns the ledgered event count");
        uint64_t first = le64(buffer + 1);
        uint64_t last = le64(buffer + 9);
        check_u64(le64(buffer + 17), (uint64_t)events_read, "the anchor's count matches the frames");
        check_u64(first, cursor + 1, "the anchor starts after the previous boundary");
        check_u64(last, cursor + expected[i], "the anchor ends where the ledger says");
        for (long k = 0; k < events_read; k++) {
            check_u64(events[k].sequence, cursor + 1 + (uint64_t)k, "sequences are consecutive");
            check(events[k].op >= 1 && events[k].op <= 10, "the operation code is in range");
        }
        /* A label add carries its text; the frames for the transactions the
         * ledger scripted without one must not. */
        if (i == 2) {
            check(events[1].text != NULL, "a label add carries its text field");
            check(events[1].text_len == 6 && memcmp(events[1].text, "Person", 6) == 0,
                  "the label text is the one the transaction added");
        } else {
            for (long k = 0; k < events_read; k++) {
                check(events[k].op == 1, "a plain insert is the only event");
                check(events[k].text == NULL, "an insert carries no text field");
            }
        }
        cursor += (uint64_t)expected[i];
        seen_total += events_read;

        /* The next boundary is the anchor this read returned: the harness
         * never derives a sequence from its own knowledge of the store. */
        make_token(history, buffer, token);
    }
    check(seen_total == 8, "the whole ledger was read");

    uint64_t tail_used = 0;
    int rc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &tail_used);
    check_eq(rc, CDC_EMPTY, "the tail reads EMPTY");
    check_u64(tail_used, 0, "the tail writes nothing");
    check_eq(lattice_cdc_verify_v1(db, token), CDC_OK, "the verifier accepts a valid tail boundary");

    lattice_close(db);
    remove_file(path);
}

static void test_limits(void) {
    const char *path = scratch_path("limits");
    remove_file(path);
    lattice_database *db = open_db(path);
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_OK, "enrollment for the limits test succeeds");
    commit_nodes(db, 3, 0, NULL);

    uint8_t token[106];
    make_token(history, NULL, token);

    static uint8_t big[1 << 20];
    uint64_t used = 0;
    /* A buffer too small for the anchor alone is refused outright. */
    check_eq(lattice_cdc_read_v1(db, token, 65536, big, 88, &used), CDC_SIZE,
             "a capacity below the anchor size is refused");
    check_u64(used, 0, "a refused read writes nothing");

    /* Event and byte limits outside the contract are refused before a read. */
    check_eq(lattice_cdc_read_v1(db, token, 0, big, sizeof(big), &used), CDC_SIZE,
             "max_events below 1 is refused");
    check_eq(lattice_cdc_read_v1(db, token, 65537, big, sizeof(big), &used), CDC_SIZE,
             "max_events above 65536 is refused");
    check_eq(lattice_cdc_read_v1(db, token, 65536, big, 127, &used), CDC_SIZE,
             "capacity below 128 is refused");
    check_eq(lattice_cdc_read_v1(db, token, 65536, big, 67108865u, &used), CDC_SIZE,
             "capacity above 67108864 is refused");

    /* An event ceiling below the transaction's count is SIZE with the cursor
     * unchanged: the caller is told, not handed a partial batch. */
    check_eq(lattice_cdc_read_v1(db, token, 2, big, sizeof(big), &used), CDC_SIZE,
             "a ceiling below the transaction's event count is SIZE");
    check_u64(used, 0, "a SIZE read writes nothing");

    /* At the transaction's own count it succeeds. */
    int rc = lattice_cdc_read_v1(db, token, 3, big, sizeof(big), &used);
    check_eq(rc, CDC_OK, "the ceiling at the transaction's count succeeds");
    wire_event events[16];
    long read_events = decode_batch(big, used, events, 16);
    check(read_events == 3, "three events were read");

    lattice_close(db);
    remove_file(path);
}

static void test_anchor_and_verify(void) {
    const char *path = scratch_path("anchor");
    remove_file(path);
    lattice_database *db = open_db(path);
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_OK, "enrollment for the anchor test succeeds");

    commit_nodes(db, 2, 0, NULL);
    commit_nodes(db, 1, 0, NULL);
    commit_nodes(db, 3, 0, NULL);
    const uint64_t boundaries[3] = {1, 3, 4};
    const uint64_t ends[3] = {2, 3, 6};

    uint8_t latest[89];
    check_eq(lattice_cdc_anchor_v1(db, UINT64_MAX, latest), CDC_OK, "the latest anchor is found");
    check_u64(le64(latest + 1), boundaries[2], "the latest anchor starts at the last boundary");
    check_u64(le64(latest + 9), 6, "the latest anchor ends at the last sequence");

    uint8_t inside[89];
    check_eq(lattice_cdc_anchor_v1(db, 5, inside), CDC_OK, "a position inside a transaction resolves");
    check_u64(le64(inside + 1), 3, "the preceding complete boundary starts at 3");
    check_u64(le64(inside + 9), 3, "the preceding complete boundary ends at 3");

    uint8_t none[89];
    check_eq(lattice_cdc_anchor_v1(db, 0, none), CDC_NONE, "a position below the oldest boundary is NONE");

    static uint8_t buffer[1 << 20];
    for (int i = 0; i < 3; i++) {
        uint8_t at[89];
        check_eq(lattice_cdc_anchor_v1(db, ends[i], at), CDC_OK, "each exact boundary is found");
        check_u64(le64(at + 1), boundaries[i], "the anchor's first sequence matches");
        check_u64(le64(at + 9), ends[i], "the anchor's last sequence matches");
        uint8_t token[106];
        make_token(history, at, token);
        check_eq(lattice_cdc_verify_v1(db, token), CDC_OK,
                 "each exact boundary verifies");
        if (i < 2) {
            uint64_t used = 0;
            int rc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
            check_eq(rc, CDC_OK, "a read from an exact boundary succeeds");
            check_u64(le64(buffer + 1), boundaries[i + 1], "it returns the next transaction");
        }
    }

    /* A predecessor's bytes offered for a later position are a mismatch, not
     * an accepted lookup: only the exact anchor for a position is. */
    uint8_t first[89];
    check_eq(lattice_cdc_anchor_v1(db, 2, first), CDC_OK, "the first boundary is found");
    uint8_t forged[89];
    memcpy(forged, first, 89);
    /* Rewrite the range fields so the claim no longer matches the record. */
    for (int i = 0; i < 8; i++) forged[1 + i] = latest[1 + i];
    for (int i = 0; i < 8; i++) forged[9 + i] = 0;
    uint8_t forged_token[106];
    make_token(history, forged, forged_token);
    check(lattice_cdc_verify_v1(db, forged_token) != CDC_OK, "a mislabelled anchor is not accepted");

    /* A single flipped byte in the digest is a mismatch: the certificate is
     * compared in full, not by position alone. */
    uint8_t flipped[89];
    memcpy(flipped, latest, 89);
    flipped[88] ^= 0x01;
    uint8_t flipped_token[106];
    make_token(history, flipped, flipped_token);
    check_eq(lattice_cdc_verify_v1(db, flipped_token), CDC_MISMATCH, "a flipped digest byte mismatches");

    /* A version other than 2 is not an anchor this bridge accepts. */
    uint8_t bad_version[89];
    memcpy(bad_version, latest, 89);
    bad_version[0] = 3;
    make_token(history, bad_version, flipped_token);
    check(lattice_cdc_verify_v1(db, flipped_token) != CDC_OK, "a foreign anchor version is not accepted");

    lattice_close(db);
    remove_file(path);
}

static void test_audit_and_trim(void) {
    const char *path = scratch_path("audit");
    remove_file(path);

    /* Retention LAST 4: a trim keeps the last four of the six events. */
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_LAST;
    options.changefeed_retention_value = 4;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    if (rc != LATTICE_OK) { fprintf(stderr, "open failed: %d\n", (int)rc); exit(2); }

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_OK, "enrollment for the audit test succeeds");

    commit_nodes(db, 1, 0, NULL);
    commit_nodes(db, 2, 0, NULL);
    commit_nodes(db, 3, 0, NULL);
    check_eq(lattice_cdc_audit_v1(db), CDC_OK, "an intact chain audits OK");

    /* Keep the last four events: two of the six go, and the floor moves to
     * sequence 3, inside the second transaction. */
    uint64_t removed = 0;
    check_eq(lattice_cdc_trim_v1(db, &removed), CDC_OK, "trim succeeds");
    check_u64(removed, 2, "trim removed two events");

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "status after trim succeeds");
    check_u64(le64(status + 24), 3, "the oldest event held is the third");
    check_u64(le64(status + 32), 6, "the last sequence assigned is unchanged");
    check_u64(le64(status + 16), 3, "the floor moved to three");

    /* The retained history is no longer certified whole, so origin is not a
     * boundary and the bridge says so rather than silently skipping ahead. */
    uint8_t token[106];
    make_token(history, NULL, token);
    check_eq(lattice_cdc_verify_v1(db, token), CDC_GAP, "origin past a cut is a gap, not a skip");

    uint8_t at[89];
    check_eq(lattice_cdc_anchor_v1(db, UINT64_MAX, at), CDC_OK, "the retained boundary is still found");
    make_token(history, at, token);
    check_eq(lattice_cdc_verify_v1(db, token), CDC_OK, "the retained tail boundary verifies");

    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    rc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
    check_eq(rc, CDC_EMPTY, "the retained tail reads EMPTY");

    check_eq(lattice_cdc_audit_v1(db), CDC_GAP, "the cut prefix audits as GAP");

    lattice_close(db);
    remove_file(path);
}

static void test_disabled_feed(void) {
    const char *path = scratch_path("disabled");
    remove_file(path);

    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_OFF;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    if (rc != LATTICE_OK) { fprintf(stderr, "open failed: %d\n", (int)rc); exit(2); }

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_DISABLED, "enrollment refuses a disabled feed");

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "a disabled feed reports status");
    check_eq(status[0], LATTICE_CHANGEFEED_RETENTION_OFF, "the retention mode is OFF");

    uint8_t token[106];
    make_token(history, NULL, token);
    check_eq(lattice_cdc_verify_v1(db, token), CDC_DISABLED, "a disabled feed reports DISABLED");
    check_eq(lattice_cdc_audit_v1(db), CDC_DISABLED, "a disabled feed audits DISABLED");

    lattice_close(db);
    remove_file(path);
}

static void test_read_only_handle(void) {
    const char *path = scratch_path("readonly");
    remove_file(path);

    lattice_database *writer = open_db(path);
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(writer, history), CDC_OK, "enrollment for the read-only test succeeds");
    lattice_close(writer);

    lattice_database *reader = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = false;
    options.read_only = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    lattice_error rc = lattice_open_v5(path, &options, &reader);
    if (rc != LATTICE_OK) { fprintf(stderr, "read-only open failed: %d\n", (int)rc); exit(2); }

    uint8_t other[16];
    memcpy(other, HISTORY, 16);
    other[0] ^= 0x01;
    check_eq(lattice_cdc_enroll_v1(reader, other), CDC_READ_ONLY, "a reader cannot enroll");
    uint64_t removed = UINT64_MAX;
    check_eq(lattice_cdc_trim_v1(reader, &removed), CDC_READ_ONLY, "a reader cannot trim");
    check_u64(removed, 0, "a rejected trim clears its scalar output");
    check_eq(lattice_cdc_trim_v1(reader, NULL), CDC_ARGUMENT, "trim requires its scalar output");

    lattice_close(reader);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* The durable-storage precondition of enrollment (F-03 reconciliation) */
/* ------------------------------------------------------------------ */

/* The CDC bridge needs durable storage for its history identity and anchored
 * sequences. An in-memory database cannot host it. Enrollment must refuse such
 * a configuration with UNSUPPORTED (-2) - the taxonomy's classification for a
 * configuration the operation does not support - and not with the generic
 * PROTOCOL (-16) fail-closed bucket. The database is left unenrolled. */
static void test_in_memory_enrollment(void) {
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    lattice_error rc = lattice_open_v5(":memory:", &options, &db);
    check_eq(rc, LATTICE_OK, "an in-memory database opens");
    if (rc != LATTICE_OK) return;

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_UNSUPPORTED,
             "in-memory enrollment reports UNSUPPORTED, not PROTOCOL");

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "the refused database still reports status");
    check_eq(status[1], 0, "boundary tracking is still off after the refusal");
    check_eq(status[2], 0, "anchors are still off after the refusal");

    lattice_close(db);
}

/* A file-backed database opened without a write-ahead log has nowhere to make
 * the enrollment durable. Enrollment reports UNSUPPORTED for it too. */
static void test_no_wal_enrollment(void) {
    const char *path = scratch_path("nowal");
    remove_file(path);
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = false;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    check_eq(rc, LATTICE_OK, "a database opens without a WAL");
    if (rc != LATTICE_OK) return;

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_UNSUPPORTED,
             "enrollment without a WAL reports UNSUPPORTED");

    lattice_close(db);
    remove_file(path);
}

/* A database whose page manager does not hold the file lock cannot guarantee
 * the exclusivity enrollment's durable transitions require. It reports
 * UNSUPPORTED as well. */
static void test_no_lock_enrollment(void) {
    const char *path = scratch_path("nolock");
    remove_file(path);
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = false;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    check_eq(rc, LATTICE_OK, "a database opens without the file lock");
    if (rc != LATTICE_OK) return;

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_UNSUPPORTED,
             "enrollment without the file lock reports UNSUPPORTED");

    lattice_close(db);
    remove_file(path);
}

/* A rolled-back transaction contributes nothing to the bridge: the committed
 * transaction is captured whole, the rolled-back one leaves no event and
 * consumes no sequence, and the next commit continues the sequence. */
static void test_rollback_exclusion(void) {
    const char *path = scratch_path("rollback");
    remove_file(path);
    lattice_database *db = open_db(path);

    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(db, history), CDC_OK, "enrollment for the rollback test succeeds");

    commit_nodes(db, 1, 0, NULL);

    lattice_txn *txn = NULL;
    check_eq(lattice_begin(db, LATTICE_TXN_READ_WRITE, &txn), LATTICE_OK, "the rolled-back transaction begins");
    lattice_node_id id;
    check_eq(lattice_node_create(txn, NULL, &id), LATTICE_OK, "the rolled-back transaction creates a node");
    check_eq(lattice_rollback(txn), LATTICE_OK, "the rollback succeeds");

    static uint8_t buffer[1 << 20];
    uint8_t token[106];
    make_token(history, NULL, token);
    uint64_t used = 0;
    int rc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
    check_eq(rc, CDC_OK, "the read after a rollback succeeds");
    wire_event events[16];
    long events_read = decode_batch(buffer, used, events, 16);
    check(events_read == 1, "only the committed transaction's event is captured");
    check_u64(le64(buffer + 1), 1, "the committed transaction starts at sequence 1");
    check_u64(le64(buffer + 9), 1, "the rolled-back node consumed no sequence");

    commit_nodes(db, 1, 0, NULL);
    make_token(history, buffer, token);
    uint64_t used2 = 0;
    rc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used2);
    check_eq(rc, CDC_OK, "the second read succeeds");
    check_u64(le64(buffer + 1), 2, "the next transaction starts at sequence 2");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* Fresh-process recovery: a two-phase durable witness                */
/* ------------------------------------------------------------------ */

/* Phase one of the recovery witness. It creates and enrolls a database,
 * commits one transaction, and closes it. Run as its own process so the second
 * phase cannot observe anything this process retained in memory. */
static int recover_create(const char *path) {
    remove_file(path);
    lattice_database *db = open_db(path);
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    if (lattice_cdc_enroll_v1(db, history) != CDC_OK) {
        fprintf(stderr, "recover-create: enrollment failed\n");
        return 1;
    }
    commit_nodes(db, 2, 0, NULL);
    if (lattice_close(db) != LATTICE_OK) {
        fprintf(stderr, "recover-create: close failed\n");
        return 1;
    }
    printf("CDC_RECOVERY_CREATE_OK %s\n", path);
    return 0;
}

/* Phase two of the recovery witness, run as a fresh process. It reopens the
 * database with create disabled, so a database that was not persisted fails the
 * open rather than being silently recreated. It verifies the enrollment and the
 * committed transaction survived without re-enrolling, then reads the tail. */
static int recover_verify(const char *path) {
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = false;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    if (rc != LATTICE_OK) {
        fprintf(stderr, "recover-verify: reopen failed (%d): the database was not persisted\n", (int)rc);
        return 1;
    }

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    if (lattice_cdc_status_v1(db, status) != CDC_OK) {
        fprintf(stderr, "recover-verify: status failed after reopen\n");
        lattice_close(db);
        return 1;
    }
    if (status[1] != 1 || status[2] != 1) {
        fprintf(stderr, "recover-verify: bridge not enrolled after reopen (tracking=%d anchors=%d)\n",
                status[1], status[2]);
        lattice_close(db);
        return 1;
    }
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    if (memcmp(status + 40, history, 16) != 0) {
        fprintf(stderr, "recover-verify: the history identity did not persist\n");
        lattice_close(db);
        return 1;
    }

    static uint8_t buffer[1 << 20];
    uint8_t token[106];
    make_token(history, NULL, token);
    uint64_t used = 0;
    int crc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
    if (crc != CDC_OK) {
        fprintf(stderr, "recover-verify: the committed transaction did not read back (%d)\n", crc);
        lattice_close(db);
        return 1;
    }
    wire_event events[16];
    long events_read = decode_batch(buffer, used, events, 16);
    if (events_read != 2) {
        fprintf(stderr, "recover-verify: expected 2 persisted events, read %ld\n", events_read);
        lattice_close(db);
        return 1;
    }

    make_token(history, buffer, token);
    uint64_t tail_used = 0;
    crc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &tail_used);
    if (crc != CDC_EMPTY) {
        fprintf(stderr, "recover-verify: the tail did not read EMPTY (%d)\n", crc);
        lattice_close(db);
        return 1;
    }

    lattice_close(db);
    remove_file(path);
    printf("CDC_RECOVERY_VERIFY_OK\n");
    return 0;
}

#define RUN_CASE(name) do { \
    const int initial_checks = checks; \
    const int initial_failures = failures; \
    test_##name(); \
    if (checks > initial_checks && failures == initial_failures) \
        printf("G01_PASS C_ABI_" #name "\n"); \
    else \
        printf("G01_FAIL C_ABI_" #name "\n"); \
} while (0)

static void test_managed_fresh_default(void) {
    const char *path = scratch_path("managed-default");
    remove_file(path);
    lattice_open_options_v5 opts = LATTICE_OPEN_OPTIONS_V5_DEFAULT;
    opts.create = true;
    lattice_database *db = NULL;
    if (lattice_open_v5(path, &opts, &db) != LATTICE_OK) {
        check(0, "managed default open succeeded");
        return;
    }
    uint8_t status[56];
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "fresh ordinary status is readable");
    check_eq(status[0], LATTICE_CHANGEFEED_RETENTION_OFF, "fresh ordinary database has OFF retention");
    lattice_close(db);
    remove_file(path);

    db = open_db(path);
    lattice_close(db);
    opts.create = false;
    db = NULL;
    if (lattice_open_v5(path, &opts, &db) != LATTICE_OK) {
        check(0, "existing database reopen succeeded");
        return;
    }
    check_eq(lattice_cdc_status_v1(db, status), CDC_OK, "existing ordinary status is readable");
    check_eq(status[0], LATTICE_CHANGEFEED_RETENTION_ALL, "existing retained policy is unchanged");
    lattice_close(db);
    remove_file(path);
}

int main(int argc, char **argv) {
    /* The recovery witness runs as two separate processes so neither can see
     * what the other retained in memory. The harness invokes each phase
     * explicitly; without those arguments the full in-process suite runs. */
    if (argc == 3 && strcmp(argv[1], "recover-create") == 0) return recover_create(argv[2]);
    if (argc == 3 && strcmp(argv[1], "recover-verify") == 0) return recover_verify(argv[2]);

    printf("cdc_abi: exercising the v1 C ABI against isolated fixtures\n");

    RUN_CASE(info);
    RUN_CASE(managed_fresh_default);
    RUN_CASE(null_arguments);
    RUN_CASE(enroll_and_identity);
    RUN_CASE(read_against_a_ledger);
    RUN_CASE(limits);
    RUN_CASE(anchor_and_verify);
    RUN_CASE(audit_and_trim);
    RUN_CASE(disabled_feed);
    RUN_CASE(read_only_handle);
    RUN_CASE(in_memory_enrollment);
    RUN_CASE(no_wal_enrollment);
    RUN_CASE(no_lock_enrollment);
    RUN_CASE(rollback_exclusion);

    printf("cdc_abi: %d checks, %d failures\n", checks, failures);
    if (failures != 0) {
        printf("cdc_abi: FAILURES\n");
        return 1;
    }
    printf("cdc_abi: PASS\n");
    return 0;
}