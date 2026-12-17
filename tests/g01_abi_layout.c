/* Compile on each actual native runner against the pinned C header. */
#include <stddef.h>
#include "lattice.h"

#define FIELD(name, offset, width) \
    _Static_assert(offsetof(lattice_open_options_v5, name) == (offset), "v5 offset: " #name); \
    _Static_assert(sizeof(((lattice_open_options_v5 *)0)->name) == (width), "v5 width: " #name)

_Static_assert(sizeof(void *) == 8 && sizeof(size_t) == 8 && sizeof(bool) == 1, "64-bit C contract");
_Static_assert(sizeof(lattice_open_options_v5) == 48, "v5 size");
_Static_assert(_Alignof(lattice_open_options_v5) == 8, "v5 alignment");
FIELD(struct_size, 0, 8);
FIELD(create, 8, 1);
FIELD(read_only, 9, 1);
FIELD(cache_size_mb, 12, 4);
FIELD(page_size, 16, 4);
FIELD(enable_vector, 20, 1);
FIELD(vector_dimensions, 22, 2);
FIELD(enable_wal, 24, 1);
FIELD(enable_adjacency_cache, 25, 1);
FIELD(lock, 26, 1);
FIELD(sync_mode, 27, 1);
FIELD(full_fsync, 28, 1);
FIELD(vector_metric, 29, 1);
FIELD(vector_m, 30, 2);
FIELD(vector_ef_construction, 32, 2);
FIELD(changefeed_retention, 34, 1);
FIELD(changefeed_retention_value, 40, 8);
_Static_assert(LATTICE_CHANGEFEED_RETENTION_OFF == 4, "retention wire representation");

/* Lock the exact declarations and calling types independently of Zig. */
static int32_t (*const info)(uint64_t *, uint8_t *) = lattice_cdc_info_v1;
static int32_t (*const enroll)(lattice_database *, const uint8_t *) = lattice_cdc_enroll_v1;
static int32_t (*const status)(lattice_database *, uint8_t *) = lattice_cdc_status_v1;
static int32_t (*const anchor)(lattice_database *, uint64_t, uint8_t *) = lattice_cdc_anchor_v1;
static int32_t (*const audit)(lattice_database *) = lattice_cdc_audit_v1;
static int32_t (*const verify)(lattice_database *, const uint8_t *) = lattice_cdc_verify_v1;
static int32_t (*const read_batch)(lattice_database *, const uint8_t *, uint64_t,
                                  uint8_t *, uint64_t, uint64_t *) = lattice_cdc_read_v1;
static int32_t (*const trim)(lattice_database *, uint64_t *) = lattice_cdc_trim_v1;
