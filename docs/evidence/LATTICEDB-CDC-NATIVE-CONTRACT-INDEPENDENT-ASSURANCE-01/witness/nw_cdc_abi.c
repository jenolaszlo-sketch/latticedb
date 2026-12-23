/* ============================================================================
 * Independent public C ABI witness suite
 * Commission: LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01
 *
 * Purpose
 * -------
 * An independent, bounded witness suite that drives the eight public
 * lattice_cdc_*_v1 exports through the public header include/lattice.h only.
 * It exists to verify the corrected native CDC contract without relying on
 * the corrective implementer's test code, on any of its fixtures, or on any
 * internal Zig API as the behavioural oracle.
 *
 * Independence rules honoured by this suite
 * -----------------------------------------
 * 1. Every call goes through the public C ABI declared in include/lattice.h.
 *    No internal Zig function, type or error set is referenced.
 * 2. Expected results are derived from the documented public contract
 *    (the header's result-code table, per-call documentation and the
 *    independently scripted operation ledgers below) -- never from the
 *    candidate's actual output. Where the header is deliberately silent on
 *    a corner, the suite asserts only the minimally documented exclusion
 *    (e.g. "not OK") and records the observed code for transparency instead
 *    of inventing a promise.
 * 3. Fixture intended states are established independently: every open
 *    carries explicit configuration options whose return code is checked,
 *    and post-conditions are observed through the public contract itself
 *    (status bytes, token verification, ledger reads).
 * 4. Discriminating negative controls: the F-03 witnesses (NW-02/03/04 and
 *    their dependents) encode the CORRECTED contract (UNSUPPORTED -2). Run
 *    against the pre-correction baseline library they must fail with an
 *    observed PROTOCOL (-16); run against the corrected candidate they must
 *    pass. A suite that could not fail the old behaviour would not be an
 *    oracle for the correction.
 * 5. This suite never replaces or modifies the production candidate. It is
 *    compiled and linked against a built library like any external consumer.
 *
 * Witness inventory (see NIA-D13 for the specification)
 * -----------------------------------------------------
 *  NW-01  supported durable enrollment succeeds (idempotency, foreign refusal)
 *  NW-02  in-memory enrollment returns UNSUPPORTED (-2)   [F-03 discriminator]
 *  NW-03  no-WAL enrollment returns UNSUPPORTED (-2)      [F-03 discriminator]
 *  NW-04  missing required locking returns UNSUPPORTED (-2) [F-03 discriminator]
 *  NW-05  rejected enrollment publishes no valid CDC state
 *  NW-06  repeated rejection then valid operation remain coherent
 *  NW-07  committed transaction visibility (independent ledger)
 *  NW-08  rolled-back transaction exclusion (incl. rollback-only vacuity guard)
 *  NW-09  lifecycle and invalid-state handling (NULL, read-only, disabled, busy)
 *  NW-10  public error taxonomy discrimination (no documented condition -> PROTOCOL)
 *  NW-11  fresh-process durability recovery (two-phase, separate processes)
 *  NW-12  loaded native artifact identity (capability bits + build identity)
 *  NW-13  read contract boundaries (max_events/capacity, SIZE, cursor unchanged)
 *  NW-14  anchor/verify discrimination (exact boundaries, forged, flipped, history)
 *  NW-15  audit/trim/retention semantics (cut -> GAP, retained tail verifiable)
 *  NW-16  abrupt-termination durability (process kill, fresh-process reopen)
 *
 * Build (external consumer style; the library is passed as the link input):
 *   zig cc -std=c11 -I include witness/nw_cdc_abi.c -o nw-cdc-abi.exe <lattice.dll>
 *   (or: cc -std=c11 -I include ... -L <dir> -llattice)
 *
 * Run modes:
 *   nw-cdc-abi                      full in-process suite (NW-01..NW-15, NW-12)
 *   nw-cdc-abi f03-probe            raw F-03 code observation (no pass/fail gates)
 *   nw-cdc-abi recover-create <p>   NW-11 phase one (own process)
 *   nw-cdc-abi recover-verify <p>   NW-11 phase two (separate fresh process)
 *   nw-cdc-abi crash-create <p>     NW-16 phase one (abrupt TerminateProcess)
 *   nw-cdc-abi crash-verify <p>     NW-16 phase two (separate fresh process)
 *
 * Environment:
 *   NW_TEST_DIR            scratch directory for fixtures (default: platform temp)
 *   NW_EXPECTED_BUILD_ID   64 hex digits; when set, NW-12 requires the loaded
 *                          library to embed exactly this CDC build identity.
 *                          This is the artifact-load proof: a process that
 *                          loaded a different build cannot match it.
 * ========================================================================== */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>

#include "lattice.h"

#ifdef _WIN32
#include <windows.h>
#else
#include <signal.h>
#include <unistd.h>
#endif

/* ------------------------------------------------------------------ */
/* The documented public result-code domain (include/lattice.h table) */
/* ------------------------------------------------------------------ */

#define NW_OK 0
#define NW_EMPTY 1
#define NW_NONE 2
#define NW_ARGUMENT (-1)
#define NW_UNSUPPORTED (-2)
#define NW_DISABLED (-3)
#define NW_UNENROLLED (-4)
#define NW_GAP (-5)
#define NW_POSITION (-6)
#define NW_SIZE (-7)
#define NW_MISSING_ANCHOR (-8)
#define NW_MISMATCH (-9)
#define NW_HISTORY (-10)
#define NW_CORRUPT (-11)
#define NW_BUSY (-12)
#define NW_READ_ONLY (-13)
#define NW_IO (-14)
#define NW_MEMORY (-15)
#define NW_PROTOCOL (-16)

/* This suite's own fixture identity. Independent of every other suite. */
static const uint8_t HISTORY[16] = {
    0x4e, 0x49, 0x41, 0x2d, 0x30, 0x31, 0xa1, 0xb2,
    0xc3, 0xd4, 0xe5, 0xf6, 0x07, 0x18, 0x29, 0x3a
};

static int checks = 0;
static int failures = 0;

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

static char path_buf[512];

static const char *scratch_dir(void) {
    const char *env = getenv("NW_TEST_DIR");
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
    snprintf(path_buf, sizeof(path_buf), "%s/nw_%s.ltdb", scratch_dir(), name);
    return path_buf;
}

static void remove_file(const char *path) {
    char full[600];
    remove(path);
    snprintf(full, sizeof(full), "%s-wal", path);
    remove(full);
    snprintf(full, sizeof(full), "%s-journal", path);
    remove(full);
}

/* The supported durable configuration, spelled out field by field so the
 * fixture's intended state is explicit: file-backed, WAL present, page
 * manager holds the file lock, retention ALL. */
static lattice_database *open_durable_opts(const char *path, bool create) {
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = create;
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

static lattice_database *open_durable(const char *path) {
    return open_durable_opts(path, true);
}

/* Enrollment helper: returns the native result code (the suite's raw
 * observation channel for the F-03 dimension). */
static int enroll(lattice_database *db) {
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    return lattice_cdc_enroll_v1(db, history);
}

/* One transaction: `nodes` unlabeled node inserts, then `labels` label adds
 * on the first `labels` created nodes. The ledger prediction is nodes +
 * labels events: a null-label node create is one node_insert event, a label
 * add is one node_label_add event carrying its text. */
static void commit_nodes(lattice_database *db, int nodes, int labels, const char *label) {
    lattice_txn *txn = NULL;
    lattice_error rc = lattice_begin(db, LATTICE_TXN_READ_WRITE, &txn);
    if (rc != LATTICE_OK) { fprintf(stderr, "begin failed: %d\n", (int)rc); exit(2); }
    lattice_node_id ids[8];
    for (int i = 0; i < nodes; i++) {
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

/* One transaction that creates `nodes` nodes and is rolled back: it must
 * contribute nothing to the bridge. */
static void commit_then_rollback(lattice_database *db, int nodes) {
    lattice_txn *txn = NULL;
    lattice_error rc = lattice_begin(db, LATTICE_TXN_READ_WRITE, &txn);
    if (rc != LATTICE_OK) { fprintf(stderr, "begin failed: %d\n", (int)rc); exit(2); }
    lattice_node_id ids[8];
    for (int i = 0; i < nodes; i++) {
        rc = lattice_node_create(txn, NULL, &ids[i]);
        if (rc != LATTICE_OK) { fprintf(stderr, "node_create failed: %d\n", (int)rc); exit(2); }
    }
    rc = lattice_rollback(txn);
    if (rc != LATTICE_OK) { fprintf(stderr, "rollback failed: %d\n", (int)rc); exit(2); }
}

/* ------------------------------------------------------------------ */
/* Independent wire reading                                            */
/* ------------------------------------------------------------------ */

/* The published batch layout this reader is written against (the wire
 * contract qualified with the S01/G01 evidence): an 89-byte anchor record
 * (version byte, first/last sequence, event count, previous digest, digest)
 * followed by one 17-byte frame per event (sequence u64 LE, op u8, id u64
 * LE), with op 7/8 adding source/target u64 LE, ops other than 1/2 adding a
 * u32 LE text length and UTF-8 text, and property ops adding two tagged
 * value blobs. The reader walks the frames and asserts the layout as it
 * goes; it shares no code with the encoder that produced the bytes. */

#define NW_ANCHOR_BYTES 89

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
    const uint8_t *text;
    uint32_t text_len;
} nw_event;

/* Returns the event count, or -1 when the bytes violate the layout. */
static long decode_batch(const uint8_t *bytes, uint64_t used, nw_event *out, long capacity) {
    if (used < NW_ANCHOR_BYTES) return -1;
    if (bytes[0] != 2) return -1;
    uint64_t first = le64(bytes + 1);
    uint64_t last = le64(bytes + 9);
    uint64_t count = le64(bytes + 17);
    if (first == 0 || last < first || count != last - first + 1) return -1;

    long events = 0;
    size_t pos = NW_ANCHOR_BYTES;
    while (pos < used) {
        if (events >= capacity) return -1;
        if (pos + 17 > used) return -1;
        nw_event *e = &out[events];
        e->sequence = le64(bytes + pos);
        e->op = bytes[pos + 8];
        e->id = le64(bytes + pos + 9);
        e->text = NULL;
        e->text_len = 0;
        pos += 17;
        if (e->op < 1 || e->op > 10) return -1;
        if (e->op == 7 || e->op == 8) pos += 16; /* edge source/target */
        if (e->op != 1 && e->op != 2) {
            if (pos + 4 > used) return -1;
            uint32_t len = le32(bytes + pos);
            pos += 4;
            if (pos + len > used) return -1;
            e->text = bytes + pos;
            e->text_len = len;
            pos += len;
            for (uint32_t i = 0; i < len; i++) {
                if ((bytes[pos - len + i] & 0xC0) == 0x80) return -1; /* strict UTF-8 lead */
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
                    case 2: case 3: if (pos + 9 > used) return -1; len = 9; break;
                    case 4: case 5:
                        if (pos + 5 > used) return -1;
                        len = 5 + le32(value + 1);
                        break;
                    case 6:
                        if (pos + 5 > used) return -1;
                        len = 5 + (size_t)le32(value + 1) * 4;
                        break;
                    case 7: case 8:
                        if (pos + 5 > used) return -1;
                        len = 5; /* conservative: nested payloads stay inside the batch */
                        break;
                    default: return -1;
                }
                if (pos + len > used) return -1;
                pos += len;
            }
        }
        events++;
    }
    return events;
}

static void make_token(const uint8_t history[16], const uint8_t *anchor, uint8_t token[106]) {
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
/* NW-12: loaded native artifact identity                              */
/* ------------------------------------------------------------------ */

static void test_nw12_artifact_identity(void) {
    uint64_t bits = 0xDEAD;
    uint8_t build_id[32];
    memset(build_id, 0, sizeof(build_id));
    int rc = lattice_cdc_info_v1(&bits, build_id);
    check_eq(rc, NW_OK, "NW-12: info returns OK");
    check_u64(bits, 0x7f, "NW-12: all seven v1 capability bits and no reserved bit");
    int nonzero = 0;
    for (int i = 0; i < 32; i++) if (build_id[i]) nonzero = 1;
    check(nonzero, "NW-12: the loaded library embeds a non-zero build identity");
    char hex[65];
    for (size_t i = 0; i < sizeof(build_id); ++i) snprintf(hex + i * 2, 3, "%02x", (unsigned)build_id[i]);
    printf("NW_OBS build_id=%s\n", hex);
    const char *expected = getenv("NW_EXPECTED_BUILD_ID");
    if (expected && expected[0] != '\0') {
        /* Artifact-load proof: the running process loaded a library whose
         * embedded build identity is exactly the one this run selected. */
        check(strcmp(hex, expected) == 0, "NW-12: the loaded library is the selected build");
    }
    /* info takes no database: its NULL-argument surface is the output pair. */
    check_eq(lattice_cdc_info_v1(NULL, build_id), NW_ARGUMENT, "NW-12: info rejects a null bits output");
    check_eq(lattice_cdc_info_v1(&bits, NULL), NW_ARGUMENT, "NW-12: info rejects a null build_id output");
}

/* ------------------------------------------------------------------ */
/* NW-01: supported durable enrollment succeeds                        */
/* ------------------------------------------------------------------ */

static void test_nw01_supported_enrollment(void) {
    const char *path = scratch_path("nw01");
    remove_file(path);
    lattice_database *db = open_durable(path);

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-01: status describes an unenrolled database");
    check_eq(status[1], 0, "NW-01: tracking off before enrollment");
    check_eq(status[2], 0, "NW-01: anchors off before enrollment");
    int identity_zero = 1;
    for (int i = 40; i < 56; i++) if (status[i]) identity_zero = 0;
    check(identity_zero, "NW-01: no history identity before enrollment");

    check_eq(enroll(db), NW_OK, "NW-01: supported durable enrollment succeeds");

    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-01: status after enrollment");
    check_eq(status[1], 1, "NW-01: boundary tracking enrolled");
    check_eq(status[2], 1, "NW-01: anchors enrolled");
    check_eq(status[3], 1, "NW-01: retained history certified whole");
    check_eq(status[0], LATTICE_CHANGEFEED_RETENTION_ALL, "NW-01: retention mode ALL");
    check_u64(le64(status + 32), 0, "NW-01: no sequence assigned yet");
    check(memcmp(status + 40, HISTORY, 16) == 0, "NW-01: the durable identity is the enrolled one");

    /* The same completed identity is idempotent (documented). */
    check_eq(enroll(db), NW_OK, "NW-01: the same identity enrolls idempotently");

    /* A foreign identity is refused rather than replaced (documented). */
    uint8_t foreign[16];
    memcpy(foreign, HISTORY, 16);
    foreign[0] ^= 0x01;
    int rc = lattice_cdc_enroll_v1(db, foreign);
    check(rc != NW_OK, "NW-01: a foreign identity is refused");
    printf("NW_OBS foreign_identity_code=%d\n", rc);

    /* The refusal left the completed identity intact. */
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-01: status after the foreign refusal");
    check(memcmp(status + 40, HISTORY, 16) == 0, "NW-01: the completed identity is unchanged");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-02/03/04: the F-03 durable-storage preconditions                 */
/*                                                                           */
/* Corrected contract (include/lattice.h): enrollment requires a           */
/* file-backed database with a WAL whose page manager holds the file       */
/* lock; a configuration the bridge cannot host is reported as             */
/* UNSUPPORTED (-2), never PROTOCOL (-16), and leaves the database         */
/* unenrolled with no output consumed.                                     */
/* ------------------------------------------------------------------ */

static void test_nw02_in_memory_unsupported(void) {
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
    check_eq(rc, LATTICE_OK, "NW-02: the in-memory fixture opens");
    if (rc != LATTICE_OK) return;

    int code = enroll(db);
    printf("NW_F03_OBS in_memory code=%d\n", code);
    check_eq(code, NW_UNSUPPORTED, "NW-02: in-memory enrollment reports UNSUPPORTED");

    /* The refusal is not a silent no-op: the database is left unenrolled. */
    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-02: the refused database still reports status");
    check_eq(status[1], 0, "NW-02: tracking still off after the refusal");
    check_eq(status[2], 0, "NW-02: anchors still off after the refusal");
    int identity_zero = 1;
    for (int i = 40; i < 56; i++) if (status[i]) identity_zero = 0;
    check(identity_zero, "NW-02: no identity published by the refusal");

    lattice_close(db);
}

static void test_nw03_no_wal_unsupported(void) {
    const char *path = scratch_path("nw03");
    remove_file(path);
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = false;   /* the single deviating configuration */
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    check_eq(rc, LATTICE_OK, "NW-03: the no-WAL fixture opens");
    if (rc != LATTICE_OK) return;

    int code = enroll(db);
    printf("NW_F03_OBS no_wal code=%d\n", code);
    check_eq(code, NW_UNSUPPORTED, "NW-03: no-WAL enrollment reports UNSUPPORTED");

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-03: the refused database still reports status");
    check_eq(status[1], 0, "NW-03: tracking still off after the refusal");

    lattice_close(db);
    remove_file(path);
}

static void test_nw04_no_lock_unsupported(void) {
    const char *path = scratch_path("nw04");
    remove_file(path);
    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = false;         /* the single deviating configuration */
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    lattice_error rc = lattice_open_v5(path, &options, &db);
    check_eq(rc, LATTICE_OK, "NW-04: the no-lock fixture opens");
    if (rc != LATTICE_OK) return;

    int code = enroll(db);
    printf("NW_F03_OBS no_lock code=%d\n", code);
    check_eq(code, NW_UNSUPPORTED, "NW-04: no-lock enrollment reports UNSUPPORTED");

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-04: the refused database still reports status");
    check_eq(status[1], 0, "NW-04: tracking still off after the refusal");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-05: rejected enrollment publishes no valid CDC state              */
/* ------------------------------------------------------------------ */

/* Derivation basis: the header guarantees a refused enrollment leaves the
 * database unenrolled and consumes no output; the status layout is
 * documented (tracking/anchors/identity bytes); and verify/read/audit each
 * check enrollment -- an unenrolled database therefore cannot yield a
 * verified boundary, and the taxonomy's UNENROLLED (-4) is the code that
 * says exactly that. */
static void check_unenrolled_surface(lattice_database *db, const char *tag) {
    uint8_t status[56];
    memset(status, 0xAB, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-05: status remains a useful answer");
    check_eq(status[1], 0, "NW-05: tracking not published");
    check_eq(status[2], 0, "NW-05: anchors not published");
    int identity_zero = 1;
    for (int i = 40; i < 56; i++) if (status[i]) identity_zero = 0;
    check(identity_zero, "NW-05: no identity published");

    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    check_eq(lattice_cdc_verify_v1(db, token), NW_UNENROLLED, "NW-05: verify reports UNENROLLED");

    static uint8_t buffer[1 << 20];
    uint64_t used = UINT64_MAX;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_UNENROLLED,
             "NW-05: read reports UNENROLLED");
    check_u64(used, 0, "NW-05: a rejected read consumes nothing");

    check_eq(lattice_cdc_audit_v1(db), NW_UNENROLLED, "NW-05: audit reports UNENROLLED");
    (void)tag;
}

static void test_nw05_rejection_publishes_nothing(void) {
    /* In-memory configuration. */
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
    if (rc == LATTICE_OK) {
        check_eq(enroll(db), NW_UNSUPPORTED, "NW-05: in-memory enrollment refused");
        check_unenrolled_surface(db, "in_memory");
        lattice_close(db);
    } else {
        check(0, "NW-05: in-memory fixture opens");
    }

    /* No-WAL configuration. */
    const char *path = scratch_path("nw05");
    remove_file(path);
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = false;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    rc = lattice_open_v5(path, &options, &db);
    if (rc == LATTICE_OK) {
        check_eq(enroll(db), NW_UNSUPPORTED, "NW-05: no-WAL enrollment refused");
        check_unenrolled_surface(db, "no_wal");
        lattice_close(db);
    } else {
        check(0, "NW-05: no-WAL fixture opens");
    }
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-06: repeated rejection and subsequent valid operation coherent   */
/* ------------------------------------------------------------------ */

static void test_nw06_rejection_then_valid(void) {
    const char *path = scratch_path("nw06");
    remove_file(path);

    /* Repeated rejection is deterministic and leaves no partial state. */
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
    if (rc != LATTICE_OK) { check(0, "NW-06: no-lock fixture opens"); return; }
    check_eq(enroll(db), NW_UNSUPPORTED, "NW-06: first no-lock enrollment refused");
    check_eq(enroll(db), NW_UNSUPPORTED, "NW-06: the rejection repeats identically");
    check_eq(enroll(db), NW_UNSUPPORTED, "NW-06: the rejection repeats a third time");
    lattice_close(db);

    /* The same database file, corrected configuration, enrolls successfully:
     * the earlier refusals corrupted nothing persistent. */
    db = open_durable_opts(path, false);
    check_eq(enroll(db), NW_OK, "NW-06: the corrected configuration enrolls on the same file");

    /* A valid operation follows coherently. */
    commit_nodes(db, 1, 0, NULL);
    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_OK,
             "NW-06: a committed transaction reads after the corrected enrollment");
    nw_event events[8];
    long n = decode_batch(buffer, used, events, 8);
    check(n == 1, "NW-06: exactly the committed transaction is captured");
    if (n > 0) {
        check_u64(le64(buffer + 1), 1, "NW-06: its sequence starts at 1");
        check_eq(events[0].op, 1, "NW-06: the event is the scripted node insert");
    }

    /* The refusal surface still works on the now-enrolled database. */
    uint8_t foreign[16];
    memcpy(foreign, HISTORY, 16);
    foreign[15] ^= 0xFF;
    check(lattice_cdc_enroll_v1(db, foreign) != NW_OK, "NW-06: foreign identity still refused");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-07: committed transaction visibility                             */
/* ------------------------------------------------------------------ */

static void test_nw07_commit_visibility(void) {
    const char *path = scratch_path("nw07");
    remove_file(path);
    lattice_database *db = open_durable(path);
    check_eq(enroll(db), NW_OK, "NW-07: enrollment for the visibility witness");

    /* Ledger, scripted independently of any read: 1 event, then 4 events
     * (3 inserts + 1 label add carrying "Person"). */
    commit_nodes(db, 1, 0, NULL);
    commit_nodes(db, 3, 1, "Person");

    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_OK,
             "NW-07: the first committed transaction reads OK");
    nw_event events[16];
    long n = decode_batch(buffer, used, events, 16);
    check(n == 1, "NW-07: the first transaction holds exactly one event");
    check_u64(le64(buffer + 1), 1, "NW-07: the first transaction starts at sequence 1");
    check_u64(le64(buffer + 9), 1, "NW-07: the first transaction ends at sequence 1");
    check_u64(le64(buffer + 17), 1, "NW-07: the anchor count matches the frames");
    if (n > 0) {
        check_eq(events[0].op, 1, "NW-07: the event is a node insert");
        check_u64(events[0].sequence, 1, "NW-07: the frame carries sequence 1");
        check(events[0].text == NULL, "NW-07: an insert carries no text field");
    }

    make_token(HISTORY, buffer, token);
    used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_OK,
             "NW-07: the second committed transaction reads OK");
    n = decode_batch(buffer, used, events, 16);
    check(n == 4, "NW-07: the second transaction holds the ledgered four events");
    check_u64(le64(buffer + 1), 2, "NW-07: the second transaction starts at sequence 2");
    check_u64(le64(buffer + 9), 5, "NW-07: the second transaction ends at sequence 5");
    long label_events = 0;
    for (long k = 0; k < n; k++) {
        check_u64(events[k].sequence, (uint64_t)2 + (uint64_t)k, "NW-07: sequences are consecutive");
        if (events[k].op == 3) {
            label_events++;
            check(events[k].text_len == 6 && memcmp(events[k].text, "Person", 6) == 0,
                  "NW-07: the label add carries its text");
        }
    }
    check(label_events == 1, "NW-07: exactly one label-add event");

    /* The validated tail reads EMPTY and writes nothing. */
    make_token(HISTORY, buffer, token);
    used = UINT64_MAX;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, 128, &used), NW_EMPTY, "NW-07: the tail reads EMPTY");
    check_u64(used, 0, "NW-07: an EMPTY read writes nothing");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-08: rolled-back transaction exclusion                            */
/* ------------------------------------------------------------------ */

static void test_nw08_rollback_exclusion(void) {
    const char *path = scratch_path("nw08");
    remove_file(path);
    lattice_database *db = open_durable(path);
    check_eq(enroll(db), NW_OK, "NW-08: enrollment for the rollback witness");

    /* Vacuity guard: with nothing ever committed, the origin reads EMPTY.
     * Without this, a rollback-exclusion PASS could be explained by a
     * fixture that never committed anything at all. */
    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_EMPTY,
             "NW-08: an enrolled empty history reads EMPTY");

    /* One committed transaction, then a rolled-back one. */
    commit_nodes(db, 1, 0, NULL);
    commit_then_rollback(db, 2);

    used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_OK,
             "NW-08: the committed transaction reads after the rollback");
    nw_event events[16];
    long n = decode_batch(buffer, used, events, 16);
    check(n == 1, "NW-08: only the committed transaction is captured");
    check_u64(le64(buffer + 1), 1, "NW-08: the committed transaction starts at sequence 1");
    check_u64(le64(buffer + 9), 1, "NW-08: the rolled-back nodes consumed no sequence");
    check_u64(le64(buffer + 17), 1, "NW-08: the anchor holds exactly the committed event");

    /* The next commit continues the sequence: the rollback left no gap and
     * no consumed position. */
    commit_nodes(db, 1, 0, NULL);
    make_token(HISTORY, buffer, token);
    used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_OK,
             "NW-08: the following committed transaction reads");
    check_u64(le64(buffer + 1), 2, "NW-08: the next transaction starts at sequence 2");
    check_u64(le64(buffer + 9), 2, "NW-08: it is a single event");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-09: lifecycle and invalid-state handling                         */
/* ------------------------------------------------------------------ */

static void test_nw09_lifecycle(void) {
    /* NULL database rejection across the seven database-taking exports,
     * with output buffers preserved (documented: no output consumed). */
    uint8_t history[16];
    memcpy(history, HISTORY, 16);
    check_eq(lattice_cdc_enroll_v1(NULL, history), NW_ARGUMENT, "NW-09: enroll rejects a null database");

    uint8_t status[56];
    memset(status, 0xAB, sizeof(status));
    check_eq(lattice_cdc_status_v1(NULL, status), NW_ARGUMENT, "NW-09: status rejects a null database");
    int untouched = 1;
    for (int i = 0; i < 56; i++) if (status[i] != 0xAB) untouched = 0;
    check(untouched, "NW-09: a rejected status call leaves the caller's buffer alone");

    uint8_t anchor[89];
    memset(anchor, 0xAC, sizeof(anchor));
    check_eq(lattice_cdc_anchor_v1(NULL, 0, anchor), NW_ARGUMENT, "NW-09: anchor rejects a null database");
    for (size_t i = 0; i < sizeof(anchor); i++) check_eq(anchor[i], 0xAC, "NW-09: rejected anchor preserves the buffer");

    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    check_eq(lattice_cdc_verify_v1(NULL, token), NW_ARGUMENT, "NW-09: verify rejects a null database");

    static uint8_t buffer[256];
    uint64_t used = UINT64_MAX;
    check_eq(lattice_cdc_read_v1(NULL, token, 1, buffer, sizeof(buffer), &used), NW_ARGUMENT,
             "NW-09: read rejects a null database");
    check_u64(used, 0, "NW-09: a rejected read clears its scalar output");

    check_eq(lattice_cdc_audit_v1(NULL), NW_ARGUMENT, "NW-09: audit rejects a null database");

    uint64_t removed = 0xDEAD;
    check_eq(lattice_cdc_trim_v1(NULL, &removed), NW_ARGUMENT, "NW-09: trim rejects a null database");
    check_u64(removed, 0, "NW-09: a rejected trim zeroes its output");

    const char *path = scratch_path("nw09");
    remove_file(path);
    lattice_database *db = open_durable(path);

    /* A null history identity is an argument rejection. */
    check_eq(lattice_cdc_enroll_v1(db, NULL), NW_ARGUMENT, "NW-09: enroll rejects a null history");

    /* Enrollment succeeds, then the lifecycle states are exercised. */
    check_eq(enroll(db), NW_OK, "NW-09: enrollment for the lifecycle witness");

    /* BUSY: an open write transaction makes the database non-quiescent. */
    lattice_txn *txn = NULL;
    check_eq(lattice_begin(db, LATTICE_TXN_READ_WRITE, &txn), LATTICE_OK, "NW-09: the writer begins");
    int busy = lattice_cdc_enroll_v1(db, history);
    printf("NW_OBS busy_enroll_code=%d\n", busy);
    check_eq(busy, NW_BUSY, "NW-09: enrollment during an open writer reports BUSY");
    check_eq(lattice_rollback(txn), LATTICE_OK, "NW-09: the writer rolls back");
    /* The same identity is idempotent once quiescent again. */
    check_eq(enroll(db), NW_OK, "NW-09: enrollment is idempotent once quiescent");

    lattice_close(db);

    /* READ_ONLY: a read-only handle cannot enroll or trim; status still
     * answers (a status describes, it does not fail). */
    lattice_database *ro = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = false;
    options.read_only = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    lattice_error rc = lattice_open_v5(path, &options, &ro);
    check_eq(rc, LATTICE_OK, "NW-09: the read-only fixture opens");
    if (rc == LATTICE_OK) {
        check_eq(enroll(ro), NW_READ_ONLY, "NW-09: a read-only handle cannot enroll");
        uint64_t r = UINT64_MAX;
        check_eq(lattice_cdc_trim_v1(ro, &r), NW_READ_ONLY, "NW-09: a read-only handle cannot trim");
        check_u64(r, 0, "NW-09: a rejected trim clears its output");
        uint8_t st[56];
        check_eq(lattice_cdc_status_v1(ro, st), NW_OK, "NW-09: status answers on a read-only handle");
        lattice_close(ro);
    }

    /* DISABLED: retention OFF refuses enrollment and disables the feed. */
    const char *path2 = scratch_path("nw09off");
    remove_file(path2);
    lattice_database *off = NULL;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_OFF;
    rc = lattice_open_v5(path2, &options, &off);
    check_eq(rc, LATTICE_OK, "NW-09: the retention-OFF fixture opens");
    if (rc == LATTICE_OK) {
        check_eq(enroll(off), NW_DISABLED, "NW-09: enrollment into a disabled feed reports DISABLED");
        uint8_t st[56];
        memset(st, 0, sizeof(st));
        check_eq(lattice_cdc_status_v1(off, st), NW_OK, "NW-09: a disabled feed reports status");
        check_eq(st[0], LATTICE_CHANGEFEED_RETENTION_OFF, "NW-09: the status names the OFF policy");
        uint8_t tk[106];
        make_token(HISTORY, NULL, tk);
        check_eq(lattice_cdc_verify_v1(off, tk), NW_DISABLED, "NW-09: verify reports DISABLED");
        check_eq(lattice_cdc_audit_v1(off), NW_DISABLED, "NW-09: audit reports DISABLED");
        lattice_close(off);
    }
    remove_file(path2);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-10: public error taxonomy discrimination                         */
/*                                                                           */
/* Every documented condition must yield its own code; the generic        */
/* fail-closed bucket PROTOCOL (-16) must not appear for any known         */
/* condition, and UNSUPPORTED (-2) must never be conflated with it.        */
/* ------------------------------------------------------------------ */

static void test_nw10_taxonomy(void) {
    /* Numeric identities of the documented table (independent restatement
     * of include/lattice.h): they must remain distinct and unchanged. */
    check(NW_OK != NW_EMPTY && NW_EMPTY != NW_NONE, "NW-10: positive codes are distinct");
    check(NW_UNSUPPORTED != NW_PROTOCOL, "NW-10: UNSUPPORTED is not PROTOCOL");
    check(NW_ARGUMENT == -1 && NW_UNSUPPORTED == -2 && NW_DISABLED == -3 && NW_UNENROLLED == -4 &&
          NW_GAP == -5 && NW_POSITION == -6 && NW_SIZE == -7 && NW_MISSING_ANCHOR == -8 &&
          NW_MISMATCH == -9 && NW_HISTORY == -10 && NW_CORRUPT == -11 && NW_BUSY == -12 &&
          NW_READ_ONLY == -13 && NW_IO == -14 && NW_MEMORY == -15 && NW_PROTOCOL == -16,
          "NW-10: the documented numeric identities are unchanged");

    const char *path = scratch_path("nw10");
    remove_file(path);
    lattice_database *db = open_durable(path);

    uint8_t history[16];
    memcpy(history, HISTORY, 16);

    /* Zero identity: the header does not name a code for this degenerate
     * identity, so the suite asserts the documented minimum -- it must not
     * succeed and must not publish state -- and records the observation. */
    int zero_code = lattice_cdc_enroll_v1(db, (const uint8_t[16]){0});
    printf("NW_OBS zero_identity_code=%d\n", zero_code);
    check(zero_code != NW_OK, "NW-10: an all-zero identity does not enroll");
    check(zero_code != NW_PROTOCOL, "NW-10: an all-zero identity is not a PROTOCOL failure");
    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-10: status after the zero-identity refusal");
    check_eq(status[1], 0, "NW-10: the zero-identity refusal published no tracking");

    /* The supported configuration then enrolls with the identity code. */
    check_eq(lattice_cdc_enroll_v1(db, history), NW_OK, "NW-10: the supported enrollment succeeds");

    /* A wrong-history token is HISTORY, not UNSUPPORTED and not PROTOCOL. */
    uint8_t wrong[16];
    memcpy(wrong, HISTORY, 16);
    wrong[0] ^= 0xFF;
    uint8_t token[106];
    make_token(wrong, NULL, token);
    check_eq(lattice_cdc_verify_v1(db, token), NW_HISTORY, "NW-10: a foreign-history token is HISTORY");

    /* An empty history reads EMPTY at origin. */
    make_token(HISTORY, NULL, token);
    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_EMPTY,
             "NW-10: an enrolled empty history reads EMPTY");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-13: read contract boundaries                                     */
/* ------------------------------------------------------------------ */

static void test_nw13_read_boundaries(void) {
    const char *path = scratch_path("nw13");
    remove_file(path);
    lattice_database *db = open_durable(path);
    check_eq(enroll(db), NW_OK, "NW-13: enrollment for the boundary witness");
    commit_nodes(db, 3, 0, NULL); /* one transaction, three events */

    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    static uint8_t buffer[1 << 20];
    uint64_t used;

    /* Limits outside the documented contract are SIZE before any read. */
    used = UINT64_MAX;
    check_eq(lattice_cdc_read_v1(db, token, 0, buffer, sizeof(buffer), &used), NW_SIZE,
             "NW-13: max_events below 1 is SIZE");
    check_u64(used, 0, "NW-13: a SIZE read writes nothing");
    check_eq(lattice_cdc_read_v1(db, token, 65537, buffer, sizeof(buffer), &used), NW_SIZE,
             "NW-13: max_events above 65536 is SIZE");
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, 127, &used), NW_SIZE,
             "NW-13: capacity below 128 is SIZE");
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, 67108865u, &used), NW_SIZE,
             "NW-13: capacity above 67108864 is SIZE");
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, 88, &used), NW_SIZE,
             "NW-13: a capacity below the 89-byte anchor is SIZE");

    /* An event ceiling below the transaction's count is SIZE with the
     * cursor unchanged: never a truncated batch. */
    used = UINT64_MAX;
    check_eq(lattice_cdc_read_v1(db, token, 2, buffer, sizeof(buffer), &used), NW_SIZE,
             "NW-13: a ceiling below the transaction count is SIZE");
    check_u64(used, 0, "NW-13: the refused read leaves the cursor unchanged");

    /* At the transaction's own count it succeeds. */
    used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 3, buffer, sizeof(buffer), &used), NW_OK,
             "NW-13: the ceiling at the transaction count succeeds");
    nw_event events[16];
    long n = decode_batch(buffer, used, events, 16);
    check(n == 3, "NW-13: all three events are read, untruncated");

    /* Argument surface of the read call. */
    check_eq(lattice_cdc_read_v1(db, token, 3, buffer, sizeof(buffer), NULL), NW_ARGUMENT,
             "NW-13: a null used output is ARGUMENT");
    check_eq(lattice_cdc_read_v1(db, NULL, 3, buffer, sizeof(buffer), &used), NW_ARGUMENT,
             "NW-13: a null token is ARGUMENT");
    check_eq(lattice_cdc_read_v1(db, token, 3, NULL, sizeof(buffer), &used), NW_ARGUMENT,
             "NW-13: a null destination is ARGUMENT");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-14: anchor and verify discrimination                             */
/* ------------------------------------------------------------------ */

static void test_nw14_anchor_verify(void) {
    const char *path = scratch_path("nw14");
    remove_file(path);
    lattice_database *db = open_durable(path);
    check_eq(enroll(db), NW_OK, "NW-14: enrollment for the anchor witness");

    /* Ledger: A=1 event (seq 1), B=2 events (seq 2-3), C=1 event (seq 4). */
    commit_nodes(db, 1, 0, NULL);
    commit_nodes(db, 2, 0, NULL);
    commit_nodes(db, 1, 0, NULL);

    uint8_t latest[89];
    check_eq(lattice_cdc_anchor_v1(db, UINT64_MAX, latest), NW_OK, "NW-14: the latest anchor is found");
    check_u64(le64(latest + 1), 4, "NW-14: the latest anchor starts at 4");
    check_u64(le64(latest + 9), 4, "NW-14: the latest anchor ends at 4");
    check_u64(le64(latest + 17), 1, "NW-14: the latest anchor counts one event");

    /* Each exact boundary is found and verifies. */
    const uint64_t ends[3] = {1, 3, 4};
    for (int i = 0; i < 3; i++) {
        uint8_t at[89];
        check_eq(lattice_cdc_anchor_v1(db, ends[i], at), NW_OK, "NW-14: an exact boundary is found");
        uint8_t token[106];
        make_token(HISTORY, at, token);
        check_eq(lattice_cdc_verify_v1(db, token), NW_OK, "NW-14: an exact boundary verifies");
    }

    /* A position below the oldest boundary has no anchor: NONE. */
    uint8_t none[89];
    memset(none, 0xCD, sizeof(none));
    check_eq(lattice_cdc_anchor_v1(db, 0, none), NW_NONE, "NW-14: a position below the floor is NONE");

    /* A mislabelled anchor (range fields rewritten toward another record)
     * is not accepted: verification recomputes, it does not trust. */
    uint8_t forged[89];
    memcpy(forged, latest, 89);
    for (int i = 0; i < 8; i++) forged[1 + i] = 0xFF;
    uint8_t forged_token[106];
    make_token(HISTORY, forged, forged_token);
    int forged_rc = lattice_cdc_verify_v1(db, forged_token);
    printf("NW_OBS forged_anchor_code=%d\n", forged_rc);
    check(forged_rc != NW_OK, "NW-14: a mislabelled anchor is not accepted");

    /* A single flipped digest byte is MISMATCH: the certificate is compared
     * in full, not by position alone. */
    uint8_t flipped[89];
    memcpy(flipped, latest, 89);
    flipped[88] ^= 0x01;
    uint8_t flipped_token[106];
    make_token(HISTORY, flipped, flipped_token);
    check_eq(lattice_cdc_verify_v1(db, flipped_token), NW_MISMATCH, "NW-14: a flipped digest byte mismatches");

    /* A foreign anchor version is not accepted. */
    uint8_t bad_version[89];
    memcpy(bad_version, latest, 89);
    bad_version[0] = 3;
    uint8_t bad_token[106];
    make_token(HISTORY, bad_version, bad_token);
    int version_rc = lattice_cdc_verify_v1(db, bad_token);
    printf("NW_OBS foreign_anchor_version_code=%d\n", version_rc);
    check(version_rc != NW_OK, "NW-14: a foreign anchor version is not accepted");

    /* The origin of an intact enrolled history is a valid boundary. */
    uint8_t origin[106];
    make_token(HISTORY, NULL, origin);
    check_eq(lattice_cdc_verify_v1(db, origin), NW_OK, "NW-14: the origin verifies on an intact history");

    /* A wrong-history token is HISTORY. */
    uint8_t wrong[16];
    memcpy(wrong, HISTORY, 16);
    wrong[15] ^= 0x01;
    uint8_t wrong_token[106];
    make_token(wrong, NULL, wrong_token);
    check_eq(lattice_cdc_verify_v1(db, wrong_token), NW_HISTORY, "NW-14: a foreign-history token is HISTORY");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-15: audit, trim and retention semantics                          */
/* ------------------------------------------------------------------ */

static void test_nw15_audit_trim(void) {
    const char *path = scratch_path("nw15");
    remove_file(path);

    /* Retention LAST 4: six events in, the last four kept. */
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
    if (rc != LATTICE_OK) { check(0, "NW-15: the LAST-4 fixture opens"); return; }

    check_eq(enroll(db), NW_OK, "NW-15: enrollment for the audit witness");
    commit_nodes(db, 1, 0, NULL);
    commit_nodes(db, 2, 0, NULL);
    commit_nodes(db, 3, 0, NULL);

    check_eq(lattice_cdc_audit_v1(db), NW_OK, "NW-15: an intact chain audits OK");

    /* Trim keeps the last four of six: two events go and the floor moves
     * to sequence 3, inside the second transaction. */
    uint64_t removed = UINT64_MAX;
    check_eq(lattice_cdc_trim_v1(db, &removed), NW_OK, "NW-15: trim succeeds");
    check_u64(removed, 2, "NW-15: trim removed the ledgered two events");

    uint8_t status[56];
    memset(status, 0, sizeof(status));
    check_eq(lattice_cdc_status_v1(db, status), NW_OK, "NW-15: status after trim");
    check_u64(le64(status + 24), 3, "NW-15: the oldest retained event is the third");
    check_u64(le64(status + 32), 6, "NW-15: the last assigned sequence is unchanged");
    check_u64(le64(status + 16), 3, "NW-15: the floor moved to three");

    /* The retained history is no longer certified whole: origin past the
     * cut is GAP, not a silent skip. */
    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    check_eq(lattice_cdc_verify_v1(db, token), NW_GAP, "NW-15: origin past a cut is GAP");

    /* The retained tail boundary still verifies and reads EMPTY. */
    uint8_t at[89];
    check_eq(lattice_cdc_anchor_v1(db, UINT64_MAX, at), NW_OK, "NW-15: the retained boundary is found");
    make_token(HISTORY, at, token);
    check_eq(lattice_cdc_verify_v1(db, token), NW_OK, "NW-15: the retained boundary verifies");
    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    check_eq(lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used), NW_EMPTY,
             "NW-15: the retained tail reads EMPTY");

    /* The cut prefix audits as GAP (attributable to retention). */
    check_eq(lattice_cdc_audit_v1(db), NW_GAP, "NW-15: the cut prefix audits as GAP");

    /* Trim during an open write transaction is BUSY (non-quiescent). */
    lattice_txn *txn = NULL;
    check_eq(lattice_begin(db, LATTICE_TXN_READ_WRITE, &txn), LATTICE_OK, "NW-15: the writer begins");
    uint64_t r2 = UINT64_MAX;
    check_eq(lattice_cdc_trim_v1(db, &r2), NW_BUSY, "NW-15: trim during a writer is BUSY");
    check_u64(r2, 0, "NW-15: the refused trim clears its output");
    check_eq(lattice_rollback(txn), LATTICE_OK, "NW-15: the writer rolls back");

    /* Contract-consistency probe: the header comment for trim says the
     * removed output "may be NULL", while the CDC domain implementation
     * requires it. The suite records the observed behaviour (ARGUMENT) and
     * flags the inconsistency in the evidence; it does not paper over it. */
    int null_removed = lattice_cdc_trim_v1(db, NULL);
    printf("NW_OBS trim_null_removed_code=%d\n", null_removed);
    check(null_removed != NW_OK, "NW-15: a null removed output does not succeed (header comment discrepancy recorded)");

    lattice_close(db);
    remove_file(path);
}

/* ------------------------------------------------------------------ */
/* NW-11: fresh-process durability recovery (two-phase)                */
/* ------------------------------------------------------------------ */

static int recover_create(const char *path) {
    remove_file(path);
    lattice_database *db = open_durable(path);
    if (enroll(db) != NW_OK) {
        fprintf(stderr, "recover-create: enrollment failed\n");
        return 1;
    }
    commit_nodes(db, 2, 0, NULL);
    if (lattice_close(db) != LATTICE_OK) {
        fprintf(stderr, "recover-create: close failed\n");
        return 1;
    }
    printf("NW_RECOVERY_CREATE_OK %s\n", path);
    return 0;
}

static int recover_verify(const char *path) {
    /* create=false: a database that was not persisted fails the open
     * instead of being silently recreated. */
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
        fprintf(stderr, "recover-verify: reopen failed (%d)\n", (int)rc);
        return 1;
    }
    uint8_t status[56];
    memset(status, 0, sizeof(status));
    if (lattice_cdc_status_v1(db, status) != NW_OK || status[1] != 1 || status[2] != 1) {
        fprintf(stderr, "recover-verify: bridge not enrolled after reopen\n");
        lattice_close(db);
        return 1;
    }
    if (memcmp(status + 40, HISTORY, 16) != 0) {
        fprintf(stderr, "recover-verify: the history identity did not persist\n");
        lattice_close(db);
        return 1;
    }
    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    int crc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
    if (crc != NW_OK) {
        fprintf(stderr, "recover-verify: the committed transaction did not read back (%d)\n", crc);
        lattice_close(db);
        return 1;
    }
    nw_event events[16];
    long n = decode_batch(buffer, used, events, 16);
    if (n != 2) {
        fprintf(stderr, "recover-verify: expected 2 persisted events, read %ld\n", n);
        lattice_close(db);
        return 1;
    }
    check_u64(le64(buffer + 1), 1, "recover-verify: the persisted transaction starts at 1");
    check_u64(le64(buffer + 9), 2, "recover-verify: the persisted transaction ends at 2");
    make_token(HISTORY, buffer, token);
    used = 0;
    crc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
    if (crc != NW_EMPTY) {
        fprintf(stderr, "recover-verify: the tail did not read EMPTY (%d)\n", crc);
        lattice_close(db);
        return 1;
    }
    lattice_close(db);
    remove_file(path);
    printf("NW_RECOVERY_VERIFY_OK\n");
    return 0;
}

/* ------------------------------------------------------------------ */
/* NW-16: abrupt-termination durability (process kill)                 */
/* ------------------------------------------------------------------ */

/* Phase one arms a committed, enrolled database and then dies abruptly --
 * no close, no checkpoint, no CRT cleanup. Whatever the operating system
 * leaves on disk is all the next process gets. This exercises crash
 * behaviour; it does not by itself establish a crash-recovery guarantee
 * beyond the exercised observation. */
static int crash_create(const char *path) {
    remove_file(path);
    lattice_database *db = open_durable(path);
    if (enroll(db) != NW_OK) {
        fprintf(stderr, "crash-create: enrollment failed\n");
        return 1;
    }
    commit_nodes(db, 2, 0, NULL);
    printf("NW_CRASH_CREATE_ARMED %s\n", path);
    fflush(stdout);
#ifdef _WIN32
    TerminateProcess(GetCurrentProcess(), 3);
#else
    raise(SIGKILL);
#endif
    return 1; /* unreachable */
}

static int crash_verify(const char *path) {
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
        fprintf(stderr, "crash-verify: reopen failed (%d)\n", (int)rc);
        return 1;
    }
    uint8_t status[56];
    memset(status, 0, sizeof(status));
    if (lattice_cdc_status_v1(db, status) != NW_OK || status[1] != 1 || status[2] != 1) {
        fprintf(stderr, "crash-verify: bridge not enrolled after the abrupt kill\n");
        lattice_close(db);
        return 1;
    }
    if (memcmp(status + 40, HISTORY, 16) != 0) {
        fprintf(stderr, "crash-verify: the history identity did not survive the kill\n");
        lattice_close(db);
        return 1;
    }
    uint8_t token[106];
    make_token(HISTORY, NULL, token);
    static uint8_t buffer[1 << 20];
    uint64_t used = 0;
    int crc = lattice_cdc_read_v1(db, token, 65536, buffer, sizeof(buffer), &used);
    if (crc != NW_OK) {
        fprintf(stderr, "crash-verify: the committed transaction did not survive the kill (%d)\n", crc);
        lattice_close(db);
        return 1;
    }
    nw_event events[16];
    long n = decode_batch(buffer, used, events, 16);
    if (n != 2) {
        fprintf(stderr, "crash-verify: expected 2 survived events, read %ld\n", n);
        lattice_close(db);
        return 1;
    }
    check_u64(le64(buffer + 1), 1, "crash-verify: the survived transaction starts at 1");
    check_u64(le64(buffer + 9), 2, "crash-verify: the survived transaction ends at 2");
    lattice_close(db);
    remove_file(path);
    printf("NW_CRASH_VERIFY_OK\n");
    return 0;
}

/* ------------------------------------------------------------------ */
/* f03-probe: raw observation mode                                     */
/* ------------------------------------------------------------------ */

/* Prints the observed enrollment code for each durable-storage
 * configuration without gating on it. Used to record the baseline
 * (-16) and corrected (-2) observations through the public ABI. */
static int f03_probe(void) {
    uint8_t history[16];
    memcpy(history, HISTORY, 16);

    lattice_database *db = NULL;
    lattice_open_options_v5 options;
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    if (lattice_open_v5(":memory:", &options, &db) == LATTICE_OK) {
        printf("NW_F03_OBS in_memory code=%d\n", lattice_cdc_enroll_v1(db, history));
        lattice_close(db);
    }

    const char *path = scratch_path("probe");
    remove_file(path);
    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = false;
    options.lock = true;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    if (lattice_open_v5(path, &options, &db) == LATTICE_OK) {
        printf("NW_F03_OBS no_wal code=%d\n", lattice_cdc_enroll_v1(db, history));
        lattice_close(db);
    }
    remove_file(path);

    memset(&options, 0, sizeof(options));
    options.struct_size = sizeof(options);
    options.create = true;
    options.enable_wal = true;
    options.lock = false;
    options.cache_size_mb = 32;
    options.changefeed_retention = LATTICE_CHANGEFEED_RETENTION_ALL;
    if (lattice_open_v5(path, &options, &db) == LATTICE_OK) {
        printf("NW_F03_OBS no_lock code=%d\n", lattice_cdc_enroll_v1(db, history));
        lattice_close(db);
    }
    remove_file(path);

    db = open_durable(path);
    printf("NW_F03_OBS supported code=%d\n", lattice_cdc_enroll_v1(db, history));
    lattice_close(db);
    remove_file(path);
    return 0;
}

/* ------------------------------------------------------------------ */
/* Driver                                                              */
/* ------------------------------------------------------------------ */

#define RUN_NW(name, fn) do { \
    const int c0 = checks; \
    const int f0 = failures; \
    fn(); \
    if (checks > c0 && failures == f0) \
        printf("NW_PASS %s (%d checks)\n", name, checks - c0); \
    else \
        printf("NW_FAIL %s (%d checks, %d new failures)\n", name, checks - c0, failures - f0); \
} while (0)

int main(int argc, char **argv) {
    if (argc == 3 && strcmp(argv[1], "recover-create") == 0) return recover_create(argv[2]);
    if (argc == 3 && strcmp(argv[1], "recover-verify") == 0) return recover_verify(argv[2]);
    if (argc == 3 && strcmp(argv[1], "crash-create") == 0) return crash_create(argv[2]);
    if (argc == 3 && strcmp(argv[1], "crash-verify") == 0) return crash_verify(argv[2]);
    if (argc == 2 && strcmp(argv[1], "f03-probe") == 0) return f03_probe();

    printf("nw_cdc_abi: independent public C ABI witnesses\n");

    RUN_NW("NW-01", test_nw01_supported_enrollment);
    RUN_NW("NW-02", test_nw02_in_memory_unsupported);
    RUN_NW("NW-03", test_nw03_no_wal_unsupported);
    RUN_NW("NW-04", test_nw04_no_lock_unsupported);
    RUN_NW("NW-05", test_nw05_rejection_publishes_nothing);
    RUN_NW("NW-06", test_nw06_rejection_then_valid);
    RUN_NW("NW-07", test_nw07_commit_visibility);
    RUN_NW("NW-08", test_nw08_rollback_exclusion);
    RUN_NW("NW-09", test_nw09_lifecycle);
    RUN_NW("NW-10", test_nw10_taxonomy);
    RUN_NW("NW-12", test_nw12_artifact_identity);
    RUN_NW("NW-13", test_nw13_read_boundaries);
    RUN_NW("NW-14", test_nw14_anchor_verify);
    RUN_NW("NW-15", test_nw15_audit_trim);
    /* NW-11 and NW-16 run as separate process pairs (see the modes above);
     * the driver invokes them explicitly so no in-process state can
     * substitute for the process boundary. */

    printf("nw_cdc_abi: %d checks, %d failures\n", checks, failures);
    if (failures != 0) {
        printf("nw_cdc_abi: FAILURES\n");
        return 1;
    }
    printf("nw_cdc_abi: PASS\n");
    return 0;
}