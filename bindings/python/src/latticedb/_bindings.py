"""
Low-level ctypes bindings to liblattice.

This module provides the raw FFI interface to the Lattice C API.
Users should use the high-level Python API instead.
"""

import ctypes
import os
import subprocess
import sys
from ctypes import (
    POINTER,
    Structure,
    Union,
    byref,
    c_bool,
    c_char,
    c_char_p,
    c_double,
    c_int,
    c_int64,
    c_size_t,
    c_ubyte,
    c_uint16,
    c_uint32,
    c_uint64,
    c_void_p,
)
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


def _get_lib_name() -> str:
    """Get the library filename for the current platform."""
    return {
        "darwin": "liblattice.dylib",
        "linux": "liblattice.so",
        "win32": "lattice.dll",
    }.get(sys.platform, "liblattice.so")


def _find_library() -> Optional[Path]:
    """Find the lattice shared library.

    Search order:
    1. LATTICE_LIB_PATH environment variable (explicit path)
    2. Package lib directory (bundled in wheel)
    3. LATTICE_PREFIX environment variable (installed prefix)
    4. Development build directory (zig-out/lib, plus zig-out/bin on Windows)
    5. pkg-config lattice libdir
    6. Homebrew/system library paths
    """
    lib_name = _get_lib_name()

    # 1. Check environment variable for explicit path
    env_path = os.environ.get("LATTICE_LIB_PATH")
    if env_path:
        path = Path(env_path)
        if path.is_file():
            return path
        # If env var is a directory, look for lib inside
        if path.is_dir():
            lib_path = path / lib_name
            if lib_path.exists():
                return lib_path

    # 2. Package lib directory (for bundled wheels)
    package_lib = Path(__file__).parent / "lib" / lib_name
    if package_lib.exists():
        return package_lib

    # 3. Installed prefix override. An installed Windows DLL sits in bin/,
    # with only the import library under lib/.
    prefix = os.environ.get("LATTICE_PREFIX")
    if prefix:
        prefix_dirs = ["bin", "lib"] if sys.platform == "win32" else ["lib"]
        for prefix_dir in prefix_dirs:
            prefix_lib = Path(prefix) / prefix_dir / lib_name
            if prefix_lib.exists():
                return prefix_lib

    # 4. Development: relative to bindings (zig-out/lib). Windows keeps the DLL
    # beside the executables and leaves only the import library under lib/.
    zig_out = Path(__file__).parent.parent.parent.parent.parent / "zig-out"
    dev_dirs = [zig_out / "bin", zig_out / "lib"] if sys.platform == "win32" else [zig_out / "lib"]
    for dev_dir in dev_dirs:
        dev_path = dev_dir / lib_name
        if dev_path.exists():
            return dev_path

    # 5. pkg-config metadata
    try:
        libdir = subprocess.run(
            ["pkg-config", "--variable=libdir", "lattice"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        if libdir:
            pkg_config_path = Path(libdir) / lib_name
            if pkg_config_path.exists():
                return pkg_config_path
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass

    # 6. System paths
    system_paths = [
        Path("/usr/local/lib"),
        Path("/usr/lib"),
        Path.home() / ".local" / "lib",
    ]

    # Add Homebrew paths on macOS
    if sys.platform == "darwin":
        system_paths.insert(0, Path("/opt/homebrew/lib"))
        system_paths.insert(1, Path("/usr/local/opt/latticedb/lib"))

    for path in system_paths:
        lib_path = path / lib_name
        if lib_path.exists():
            return lib_path

    return None


# Error codes
LATTICE_OK = 0
LATTICE_ERROR = -1
LATTICE_ERROR_IO = -2
LATTICE_ERROR_CORRUPTION = -3
LATTICE_ERROR_NOT_FOUND = -4
LATTICE_ERROR_ALREADY_EXISTS = -5
LATTICE_ERROR_INVALID_ARG = -6
LATTICE_ERROR_TXN_ABORTED = -7
LATTICE_ERROR_LOCK_TIMEOUT = -8
LATTICE_ERROR_READ_ONLY = -9
LATTICE_ERROR_FULL = -10
LATTICE_ERROR_VERSION_MISMATCH = -11
LATTICE_ERROR_CHECKSUM = -12
LATTICE_ERROR_OUT_OF_MEMORY = -13
LATTICE_ERROR_UNSUPPORTED = -14
LATTICE_ERROR_VALUE_TOO_LARGE = -15
LATTICE_ERROR_DATABASE_LOCKED = -16
LATTICE_ERROR_HAS_RELATIONSHIPS = -17
LATTICE_ERROR_CONFIG_MISMATCH = -18
LATTICE_ERROR_NEEDS_NEWER_WRITER = -19


# Exception classes
class LatticeError(Exception):
    """Base exception for all Lattice errors."""

    def __init__(self, message: str, code: int = LATTICE_ERROR):
        super().__init__(message)
        self.code = code


class LatticeIOError(LatticeError):
    """I/O error during database operations."""

    pass


class LatticeCorruptionError(LatticeError):
    """Database corruption detected."""

    pass


class LatticeNotFoundError(LatticeError):
    """Requested item not found."""

    pass


class LatticeAlreadyExistsError(LatticeError):
    """Item already exists."""

    pass


class LatticeInvalidArgError(LatticeError):
    """Invalid argument provided."""

    pass


class LatticeTxnAbortedError(LatticeError):
    """Transaction was aborted."""

    pass


class LatticeLockTimeoutError(LatticeError):
    """Lock acquisition timed out."""

    pass


class LatticeDatabaseLockedError(LatticeError):
    """The database is open in another process.

    Distinct from :class:`LatticeLockTimeoutError`, which means something inside
    this process is already writing.
    """

    pass


class LatticeHasRelationshipsError(LatticeError):
    """A plain delete was refused because the node still has relationships.

    Deleting the node alone would leave edges pointing at nothing. Use
    ``delete_node(node_id, detach=True)`` to delete the node with its
    relationships.
    """

    pass


class LatticeConfigMismatchError(LatticeError):
    """The open options contradict the vector index the database file records.

    Raised when ``vector_dimensions`` (with vectors enabled), ``vector_metric``,
    ``vector_m`` or ``vector_ef_construction`` differ from the file's index.
    Nothing was read with the wrong configuration.
    """

    pass


class LatticeNeedsNewerWriterError(LatticeError):
    """The database file was written by a newer release that does not let this
    one write it.

    The file opens with ``read_only=True``. A writable open fails with this
    error and writes nothing.
    """

    pass


class LatticeReadOnlyError(LatticeError):
    """Cannot write to read-only database/transaction."""

    pass


class LatticeFullError(LatticeError):
    """Database is full."""

    pass


class LatticeVersionMismatchError(LatticeError):
    """Database version mismatch."""

    pass


class LatticeChecksumError(LatticeError):
    """Checksum verification failed."""

    pass


class LatticeOutOfMemoryError(LatticeError):
    """Out of memory."""

    pass


class LatticeUnsupportedError(LatticeError):
    """Requested operation or value type is not supported by the public C API."""

    pass


class LatticeValueTooLargeError(LatticeError):
    """Value is too large for the engine's storage limits."""

    pass


class LatticeChangesTrimmedError(LatticeNotFoundError):
    """The changefeed no longer holds the events after the position read from.

    Its retention policy, or a trim, dropped them: the reader has missed
    changes. Reading from ``after_sequence=0`` starts at the oldest event held.
    """

    pass


# ---------------------------------------------------------------------------
# The versioned CDC bridge: lattice_cdc_*_v1.
#
# The bridge reports what it learned about the change feed through its own
# result-code domain, separate from lattice_error. EMPTY and NONE are ordinary
# outcomes of a read and an anchor lookup rather than failures, so the check
# below accepts them and the wrappers hand them back as data; every other code
# has an exception class of its own, and no two codes share one.
# ---------------------------------------------------------------------------

# The result codes, as include/lattice.h documents them.
CDC_OK = 0
CDC_EMPTY = 1
CDC_NONE = 2
CDC_ARGUMENT = -1
CDC_UNSUPPORTED = -2
CDC_DISABLED = -3
CDC_UNENROLLED = -4
CDC_GAP = -5
CDC_POSITION = -6
CDC_SIZE = -7
CDC_MISSING_ANCHOR = -8
CDC_MISMATCH = -9
CDC_HISTORY = -10
CDC_CORRUPT = -11
CDC_BUSY = -12
CDC_READ_ONLY = -13
CDC_IO = -14
CDC_MEMORY = -15
CDC_PROTOCOL = -16

_CDC_RESULT_NAMES = {
    CDC_OK: "OK",
    CDC_EMPTY: "EMPTY",
    CDC_NONE: "NONE",
    CDC_ARGUMENT: "ARGUMENT",
    CDC_UNSUPPORTED: "UNSUPPORTED",
    CDC_DISABLED: "DISABLED",
    CDC_UNENROLLED: "UNENROLLED",
    CDC_GAP: "GAP",
    CDC_POSITION: "POSITION",
    CDC_SIZE: "SIZE",
    CDC_MISSING_ANCHOR: "MISSING_ANCHOR",
    CDC_MISMATCH: "MISMATCH",
    CDC_HISTORY: "HISTORY",
    CDC_CORRUPT: "CORRUPT",
    CDC_BUSY: "BUSY",
    CDC_READ_ONLY: "READ_ONLY",
    CDC_IO: "IO",
    CDC_MEMORY: "MEMORY",
    CDC_PROTOCOL: "PROTOCOL",
}

# Bits 0..6 of lattice_cdc_info_v1's capability word, the v1 set. High bits are
# reserved and never set by a conforming implementation.
CDC_CAP_ENROLLMENT_AND_IDENTITY = 1 << 0
CDC_CAP_STATUS = 1 << 1
CDC_CAP_ANCHOR_LOOKUP = 1 << 2
CDC_CAP_AUDIT_AND_VERIFY = 1 << 3
CDC_CAP_VERIFIED_READ = 1 << 4
CDC_CAP_TRIM = 1 << 5
CDC_CAP_ANCHOR_DIGEST_V2 = 1 << 6
CDC_CAP_ALL_V1 = (1 << 7) - 1

# lattice_cdc_status_v1's retention mode byte.
CDC_RETENTION_MODE_ALL = 1
CDC_RETENTION_MODE_LAST = 2
CDC_RETENTION_MODE_AGE = 3
CDC_RETENTION_MODE_OFF = 4

# Byte 16 of a CDC token: what the 89 anchor bytes that follow it mean.
CDC_TOKEN_KIND_ORIGIN = 0
CDC_TOKEN_KIND_EXACT_ANCHOR = 1

# Wire sizes the C ABI fixes, in bytes.
CDC_HISTORY_SIZE = 16
CDC_BUILD_ID_SIZE = 32
CDC_STATUS_SIZE = 56
CDC_ANCHOR_SIZE = 89
CDC_TOKEN_SIZE = 106

# lattice_cdc_read_v1's documented bounds. The binding refuses to allocate
# beyond them rather than hand the C call a buffer it would never fill.
CDC_MAX_EVENTS_MIN = 1
CDC_MAX_EVENTS_MAX = 65536
CDC_CAPACITY_MIN = 128
CDC_CAPACITY_MAX = 67108864


class LatticeCdcError(LatticeError):
    """A CDC bridge call reported a result code other than OK, EMPTY or NONE.

    The bridge's codes are its own domain, not ``lattice_error``: a CDC call
    reports what it learned about the change feed. The code is preserved on
    :attr:`LatticeError.code` and names the class it was raised as.
    """


class LatticeCdcArgumentError(LatticeCdcError):
    """CDC -1 ARGUMENT: a parameter was outside what the call accepts."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_ARGUMENT)


class LatticeCdcUnsupportedError(LatticeCdcError):
    """CDC -2 UNSUPPORTED: the build does not do what the call asks."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_UNSUPPORTED)


class LatticeCdcDisabledError(LatticeCdcError):
    """CDC -3 DISABLED: the changefeed's retention policy is off."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_DISABLED)


class LatticeCdcUnenrolledError(LatticeCdcError):
    """CDC -4 UNENROLLED: the database has no CDC history identity yet."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_UNENROLLED)


class LatticeCdcGapError(LatticeCdcError):
    """CDC -5 GAP: retained history does not cover the position, or a cut is
    attributable to retention and must be reconciled from a trusted snapshot.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_GAP)


class LatticeCdcPositionError(LatticeCdcError):
    """CDC -6 POSITION: the position asked about is not a usable boundary."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_POSITION)


class LatticeCdcSizeError(LatticeCdcError):
    """CDC -7 SIZE: the transaction does not fit the buffer given. The cursor
    is unchanged; nothing was truncated.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_SIZE)


class LatticeCdcMissingAnchorError(LatticeCdcError):
    """CDC -8 MISSING ANCHOR: the anchor the position names is gone."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_MISSING_ANCHOR)


class LatticeCdcMismatchError(LatticeCdcError):
    """CDC -9 MISMATCH: the token does not match this history, or a nonzero
    position is not the stored anchor, recomputed from stored events.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_MISMATCH)


class LatticeCdcHistoryError(LatticeCdcError):
    """CDC -10 HISTORY: the identity does not belong to this history."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_HISTORY)


class LatticeCdcCorruptError(LatticeCdcError):
    """CDC -11 CORRUPT: the retained anchor chain does not verify."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_CORRUPT)


class LatticeCdcBusyError(LatticeCdcError):
    """CDC -12 BUSY: another write transaction holds the database."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_BUSY)


class LatticeCdcReadOnlyError(LatticeCdcError):
    """CDC -13 READ ONLY: the database is open read-only and cannot change."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_READ_ONLY)


class LatticeCdcIoError(LatticeCdcError):
    """CDC -14 IO: storage failed underneath the bridge."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_IO)


class LatticeCdcMemoryError(LatticeCdcError):
    """CDC -15 MEMORY: the engine could not allocate for the call."""

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_MEMORY)


class LatticeCdcProtocolError(LatticeCdcError):
    """CDC -16 PROTOCOL: the result is unknown or impossible, so the call
    failed closed rather than guess.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message, CDC_PROTOCOL)


# Map each result code to the one exception class that reports it.
_CDC_ERROR_MAP = {
    CDC_ARGUMENT: LatticeCdcArgumentError,
    CDC_UNSUPPORTED: LatticeCdcUnsupportedError,
    CDC_DISABLED: LatticeCdcDisabledError,
    CDC_UNENROLLED: LatticeCdcUnenrolledError,
    CDC_GAP: LatticeCdcGapError,
    CDC_POSITION: LatticeCdcPositionError,
    CDC_SIZE: LatticeCdcSizeError,
    CDC_MISSING_ANCHOR: LatticeCdcMissingAnchorError,
    CDC_MISMATCH: LatticeCdcMismatchError,
    CDC_HISTORY: LatticeCdcHistoryError,
    CDC_CORRUPT: LatticeCdcCorruptError,
    CDC_BUSY: LatticeCdcBusyError,
    CDC_READ_ONLY: LatticeCdcReadOnlyError,
    CDC_IO: LatticeCdcIoError,
    CDC_MEMORY: LatticeCdcMemoryError,
    CDC_PROTOCOL: LatticeCdcProtocolError,
}


class LatticeQueryError(LatticeError):
    """Rich query execution error with stage-aware diagnostics."""

    def __init__(
        self,
        message: str,
        code: int = LATTICE_ERROR,
        *,
        stage: str = "none",
        diagnostic_code: Optional[str] = None,
        location: Optional[Dict[str, int]] = None,
    ):
        super().__init__(message, code)
        self.stage = stage
        self.diagnostic_code = diagnostic_code
        self.location = location


# Map error codes to exception classes
_ERROR_MAP = {
    LATTICE_ERROR: LatticeError,
    LATTICE_ERROR_IO: LatticeIOError,
    LATTICE_ERROR_CORRUPTION: LatticeCorruptionError,
    LATTICE_ERROR_NOT_FOUND: LatticeNotFoundError,
    LATTICE_ERROR_ALREADY_EXISTS: LatticeAlreadyExistsError,
    LATTICE_ERROR_INVALID_ARG: LatticeInvalidArgError,
    LATTICE_ERROR_TXN_ABORTED: LatticeTxnAbortedError,
    LATTICE_ERROR_LOCK_TIMEOUT: LatticeLockTimeoutError,
    LATTICE_ERROR_READ_ONLY: LatticeReadOnlyError,
    LATTICE_ERROR_FULL: LatticeFullError,
    LATTICE_ERROR_VERSION_MISMATCH: LatticeVersionMismatchError,
    LATTICE_ERROR_CHECKSUM: LatticeChecksumError,
    LATTICE_ERROR_OUT_OF_MEMORY: LatticeOutOfMemoryError,
    LATTICE_ERROR_UNSUPPORTED: LatticeUnsupportedError,
    LATTICE_ERROR_VALUE_TOO_LARGE: LatticeValueTooLargeError,
    LATTICE_ERROR_DATABASE_LOCKED: LatticeDatabaseLockedError,
    LATTICE_ERROR_HAS_RELATIONSHIPS: LatticeHasRelationshipsError,
    LATTICE_ERROR_CONFIG_MISMATCH: LatticeConfigMismatchError,
    LATTICE_ERROR_NEEDS_NEWER_WRITER: LatticeNeedsNewerWriterError,
}


# Transaction modes
LATTICE_TXN_READ_ONLY = 0
LATTICE_TXN_READ_WRITE = 1

# Query diagnostic stages
LATTICE_QUERY_STAGE_NONE = 0
LATTICE_QUERY_STAGE_PARSE = 1
LATTICE_QUERY_STAGE_SEMANTIC = 2
LATTICE_QUERY_STAGE_PLAN = 3
LATTICE_QUERY_STAGE_EXECUTION = 4

_QUERY_STAGE_NAMES = {
    LATTICE_QUERY_STAGE_NONE: "none",
    LATTICE_QUERY_STAGE_PARSE: "parse",
    LATTICE_QUERY_STAGE_SEMANTIC: "semantic",
    LATTICE_QUERY_STAGE_PLAN: "plan",
    LATTICE_QUERY_STAGE_EXECUTION: "execution",
}

# Value types
LATTICE_VALUE_NULL = 0
LATTICE_VALUE_BOOL = 1
LATTICE_VALUE_INT = 2
LATTICE_VALUE_FLOAT = 3
LATTICE_VALUE_STRING = 4
LATTICE_VALUE_BYTES = 5
LATTICE_VALUE_VECTOR = 6
LATTICE_VALUE_LIST = 7
LATTICE_VALUE_MAP = 8


class StringValue(Structure):
    _fields_ = [
        ("ptr", POINTER(c_char)),
        ("len", c_size_t),
    ]


class BytesValue(Structure):
    _fields_ = [
        ("ptr", POINTER(ctypes.c_uint8)),
        ("len", c_size_t),
    ]


class VectorValue(Structure):
    _fields_ = [
        ("ptr", POINTER(ctypes.c_float)),
        ("dimensions", c_uint32),
    ]


class LatticeList(Structure):
    pass


class LatticeMapEntry(Structure):
    pass


class LatticeMap(Structure):
    pass


class ValueData(Union):
    pass


class LatticeValue(Structure):
    pass


LatticeList._fields_ = [
    ("items", POINTER(LatticeValue)),
    ("len", c_size_t),
]

ValueData._fields_ = [
    ("bool_val", c_bool),
    ("int_val", c_int64),
    ("float_val", c_double),
    ("string_val", StringValue),
    ("bytes_val", BytesValue),
    ("vector_val", VectorValue),
    ("list_val", POINTER(LatticeList)),
    ("map_val", POINTER(LatticeMap)),
]

LatticeValue._fields_ = [
    ("type", c_int),
    ("data", ValueData),
]

LatticeMapEntry._fields_ = [
    ("key", POINTER(c_char)),
    ("key_len", c_size_t),
    ("value", LatticeValue),
]

LatticeMap._fields_ = [
    ("entries", POINTER(LatticeMapEntry)),
    ("len", c_size_t),
]


class NodeWithVector(Structure):
    """Corresponds to lattice_node_with_vector in lattice.h."""

    _fields_ = [
        ("label", c_char_p),
        ("vector", POINTER(ctypes.c_float)),
        ("dimensions", c_uint32),
    ]


class OpenOptions(Structure):
    _fields_ = [
        ("create", c_bool),
        ("read_only", c_bool),
        ("cache_size_mb", c_uint32),
        ("page_size", c_uint32),
        ("enable_vector", c_bool),
        ("vector_dimensions", c_uint16),
    ]


class OpenOptionsV2(Structure):
    _fields_ = [
        ("struct_size", c_size_t),
        ("create", c_bool),
        ("read_only", c_bool),
        ("cache_size_mb", c_uint32),
        ("page_size", c_uint32),
        ("enable_vector", c_bool),
        ("vector_dimensions", c_uint16),
        ("enable_wal", c_bool),
    ]


class OpenOptionsV3(Structure):
    _fields_ = [
        ("struct_size", c_size_t),
        ("create", c_bool),
        ("read_only", c_bool),
        ("cache_size_mb", c_uint32),
        ("page_size", c_uint32),
        ("enable_vector", c_bool),
        ("vector_dimensions", c_uint16),
        ("enable_wal", c_bool),
        ("enable_adjacency_cache", c_bool),
    ]


class OpenOptionsV4(Structure):
    _fields_ = [
        ("struct_size", c_size_t),
        ("create", c_bool),
        ("read_only", c_bool),
        ("cache_size_mb", c_uint32),
        ("page_size", c_uint32),
        ("enable_vector", c_bool),
        ("vector_dimensions", c_uint16),
        ("enable_wal", c_bool),
        ("enable_adjacency_cache", c_bool),
        ("lock", c_bool),
    ]


# lattice_open_options_v5 enum values. 0 means "not set" for each.
LATTICE_SYNC_MODE_FULL = 1
LATTICE_SYNC_MODE_NORMAL = 2
LATTICE_FULL_FSYNC_OFF = 1
LATTICE_FULL_FSYNC_ON = 2
LATTICE_VECTOR_METRIC_COSINE = 1
LATTICE_VECTOR_METRIC_EUCLIDEAN = 2
LATTICE_VECTOR_METRIC_DOT_PRODUCT = 3
LATTICE_CHANGEFEED_RETENTION_ALL = 1
LATTICE_CHANGEFEED_RETENTION_LAST = 2
LATTICE_CHANGEFEED_RETENTION_AGE = 3
LATTICE_CHANGEFEED_RETENTION_OFF = 4


class OpenOptionsV5(Structure):
    _fields_ = [
        ("struct_size", c_size_t),
        ("create", c_bool),
        ("read_only", c_bool),
        ("cache_size_mb", c_uint32),
        ("page_size", c_uint32),
        ("enable_vector", c_bool),
        ("vector_dimensions", c_uint16),
        ("enable_wal", c_bool),
        ("enable_adjacency_cache", c_bool),
        ("lock", c_bool),
        ("sync_mode", ctypes.c_uint8),
        ("full_fsync", ctypes.c_uint8),
        ("vector_metric", ctypes.c_uint8),
        ("vector_m", c_uint16),
        ("vector_ef_construction", c_uint16),
        ("changefeed_retention", ctypes.c_uint8),
        ("changefeed_retention_value", c_uint64),
    ]


# lattice_checkpoint_mode values.
LATTICE_CHECKPOINT_PASSIVE = 0
LATTICE_CHECKPOINT_FULL = 1
LATTICE_CHECKPOINT_TRUNCATE = 2


class LatticeCheckpointStats(Structure):
    _fields_ = [
        ("pages_flushed", c_uint32),
        ("duration_ns", c_uint64),
        ("checkpoint_lsn", c_uint64),
        ("wal_truncated", c_bool),
    ]


# Type aliases
LatticeDatabase = c_void_p
LatticeTxn = c_void_p
LatticeQuery = c_void_p
LatticeResult = c_void_p
LatticeVectorResult = c_void_p
LatticeFtsResult = c_void_p
LatticeEdgeResult = c_void_p
LatticeStreamBatch = c_void_p
LatticeEmbeddingClient = c_void_p
LatticeNodeId = c_uint64
LatticeEdgeId = c_uint64

# Caller-owned CDC wire buffers, sized exactly as the C ABI fixes them. Each
# one is a plain byte array: nothing in the bridge hands out a pointer, so
# there is nothing to free and no NUL terminator to strip.
CdcBuildId = c_ubyte * CDC_BUILD_ID_SIZE
CdcStatusBuffer = c_ubyte * CDC_STATUS_SIZE
CdcAnchorRecord = c_ubyte * CDC_ANCHOR_SIZE
CdcTokenBuffer = c_ubyte * CDC_TOKEN_SIZE
CdcHistoryId = c_ubyte * CDC_HISTORY_SIZE


class EmbeddingConfig(Structure):
    _fields_ = [
        ("endpoint", c_char_p),
        ("model", c_char_p),
        ("api_format", c_int),
        ("api_key", c_char_p),
        ("timeout_ms", c_uint32),
    ]


class LatticeLib:
    """Wrapper for the Lattice C library."""

    def __init__(self) -> None:
        lib_path = _find_library()
        if lib_path is None:
            raise RuntimeError(
                "Could not find liblattice. "
                "Set LATTICE_LIB_PATH or LATTICE_PREFIX, "
                "configure PKG_CONFIG_PATH for an installed build, "
                "or build from source with 'zig build shared'."
            )

        self._lib = ctypes.CDLL(str(lib_path))
        self._has_lattice_open_v2 = hasattr(self._lib, "lattice_open_v2")
        self._has_lattice_open_v3 = hasattr(self._lib, "lattice_open_v3")
        self._has_lattice_open_v4 = hasattr(self._lib, "lattice_open_v4")
        self._has_lattice_open_v5 = hasattr(self._lib, "lattice_open_v5")
        self._has_node_detach_delete = hasattr(self._lib, "lattice_node_detach_delete")
        self._has_serialize = hasattr(self._lib, "lattice_serialize")
        self._has_changefeed_status = hasattr(self._lib, "lattice_changefeed_status")
        self._has_deserialize_borrowed = hasattr(self._lib, "lattice_deserialize_borrowed")
        self._has_deserialize_v5 = hasattr(self._lib, "lattice_deserialize_v5")
        self._has_deserialize_borrowed_v5 = hasattr(self._lib, "lattice_deserialize_borrowed_v5")
        self._has_checkpoint = hasattr(self._lib, "lattice_checkpoint")
        self._has_set_auto_checkpoint = hasattr(self._lib, "lattice_set_auto_checkpoint")
        # The versioned CDC bridge. Probe lattice_cdc_info_v1 before any other
        # CDC call: a library without the extension reports fewer than all
        # seven capability bits and must not be used at all.
        self._has_cdc_info_v1 = hasattr(self._lib, "lattice_cdc_info_v1")
        self._has_cdc_enroll_v1 = hasattr(self._lib, "lattice_cdc_enroll_v1")
        self._has_cdc_status_v1 = hasattr(self._lib, "lattice_cdc_status_v1")
        self._has_cdc_anchor_v1 = hasattr(self._lib, "lattice_cdc_anchor_v1")
        self._has_cdc_audit_v1 = hasattr(self._lib, "lattice_cdc_audit_v1")
        self._has_cdc_verify_v1 = hasattr(self._lib, "lattice_cdc_verify_v1")
        self._has_cdc_read_v1 = hasattr(self._lib, "lattice_cdc_read_v1")
        self._has_cdc_trim_v1 = hasattr(self._lib, "lattice_cdc_trim_v1")
        self._setup_functions()

    def _setup_functions(self) -> None:
        """Set up function signatures."""
        # lattice_open
        self._lib.lattice_open.argtypes = [
            c_char_p,
            POINTER(OpenOptions),
            POINTER(LatticeDatabase),
        ]
        self._lib.lattice_open.restype = c_int

        if self._has_lattice_open_v2:
            self._lib.lattice_open_v2.argtypes = [
                c_char_p,
                POINTER(OpenOptionsV2),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_open_v2.restype = c_int

        if self._has_lattice_open_v3:
            self._lib.lattice_open_v3.argtypes = [
                c_char_p,
                POINTER(OpenOptionsV3),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_open_v3.restype = c_int

        if self._has_lattice_open_v4:
            self._lib.lattice_open_v4.argtypes = [
                c_char_p,
                POINTER(OpenOptionsV4),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_open_v4.restype = c_int

        if self._has_lattice_open_v5:
            self._lib.lattice_open_v5.argtypes = [
                c_char_p,
                POINTER(OpenOptionsV5),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_open_v5.restype = c_int

        if self._has_changefeed_status:
            self._lib.lattice_changefeed_status.argtypes = [
                LatticeDatabase,
                POINTER(ctypes.c_uint8),
                POINTER(c_uint64),
                POINTER(c_uint64),
                POINTER(c_uint64),
            ]
            self._lib.lattice_changefeed_status.restype = c_int
            self._lib.lattice_changefeed_trim.argtypes = [LatticeDatabase, POINTER(c_uint64)]
            self._lib.lattice_changefeed_trim.restype = c_int

        # The versioned CDC bridge. Every output is a caller-owned buffer of
        # the exact size the C ABI names; nothing is retained after the call.
        if self._has_cdc_info_v1:
            self._lib.lattice_cdc_info_v1.argtypes = [
                POINTER(c_uint64),
                POINTER(c_ubyte),
            ]
            self._lib.lattice_cdc_info_v1.restype = c_int

        if self._has_cdc_enroll_v1:
            self._lib.lattice_cdc_enroll_v1.argtypes = [
                LatticeDatabase,
                POINTER(c_ubyte),
            ]
            self._lib.lattice_cdc_enroll_v1.restype = c_int

        if self._has_cdc_status_v1:
            self._lib.lattice_cdc_status_v1.argtypes = [
                LatticeDatabase,
                POINTER(c_ubyte),
            ]
            self._lib.lattice_cdc_status_v1.restype = c_int

        if self._has_cdc_anchor_v1:
            self._lib.lattice_cdc_anchor_v1.argtypes = [
                LatticeDatabase,
                c_uint64,
                POINTER(c_ubyte),
            ]
            self._lib.lattice_cdc_anchor_v1.restype = c_int

        if self._has_cdc_audit_v1:
            self._lib.lattice_cdc_audit_v1.argtypes = [LatticeDatabase]
            self._lib.lattice_cdc_audit_v1.restype = c_int

        if self._has_cdc_verify_v1:
            self._lib.lattice_cdc_verify_v1.argtypes = [
                LatticeDatabase,
                POINTER(c_ubyte),
            ]
            self._lib.lattice_cdc_verify_v1.restype = c_int

        if self._has_cdc_read_v1:
            self._lib.lattice_cdc_read_v1.argtypes = [
                LatticeDatabase,
                POINTER(c_ubyte),
                c_uint64,
                POINTER(c_ubyte),
                c_uint64,
                POINTER(c_uint64),
            ]
            self._lib.lattice_cdc_read_v1.restype = c_int

        if self._has_cdc_trim_v1:
            self._lib.lattice_cdc_trim_v1.argtypes = [
                LatticeDatabase,
                POINTER(c_uint64),
            ]
            self._lib.lattice_cdc_trim_v1.restype = c_int

        if self._has_serialize:
            self._lib.lattice_serialize.argtypes = [
                LatticeDatabase,
                POINTER(POINTER(c_ubyte)),
                POINTER(c_size_t),
            ]
            self._lib.lattice_serialize.restype = c_int
            self._lib.lattice_deserialize.argtypes = [
                POINTER(c_ubyte),
                c_size_t,
                POINTER(OpenOptionsV4),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_deserialize.restype = c_int
            self._lib.lattice_free_bytes.argtypes = [POINTER(c_ubyte), c_size_t]
            self._lib.lattice_free_bytes.restype = None

        if self._has_deserialize_borrowed:
            self._lib.lattice_deserialize_borrowed.argtypes = [
                POINTER(c_ubyte),
                c_size_t,
                POINTER(OpenOptionsV4),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_deserialize_borrowed.restype = c_int

        if self._has_deserialize_v5:
            self._lib.lattice_deserialize_v5.argtypes = [
                POINTER(c_ubyte),
                c_size_t,
                POINTER(OpenOptionsV5),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_deserialize_v5.restype = c_int

        if self._has_deserialize_borrowed_v5:
            self._lib.lattice_deserialize_borrowed_v5.argtypes = [
                POINTER(c_ubyte),
                c_size_t,
                POINTER(OpenOptionsV5),
                POINTER(LatticeDatabase),
            ]
            self._lib.lattice_deserialize_borrowed_v5.restype = c_int

        # lattice_close
        self._lib.lattice_close.argtypes = [LatticeDatabase]
        self._lib.lattice_close.restype = c_int

        if self._has_checkpoint:
            self._lib.lattice_checkpoint.argtypes = [
                LatticeDatabase,
                c_int,
                POINTER(LatticeCheckpointStats),
            ]
            self._lib.lattice_checkpoint.restype = c_int

        if self._has_set_auto_checkpoint:
            self._lib.lattice_set_auto_checkpoint.argtypes = [
                LatticeDatabase,
                c_uint64,
                c_uint64,
            ]
            self._lib.lattice_set_auto_checkpoint.restype = c_int

        # lattice_begin
        self._lib.lattice_begin.argtypes = [
            LatticeDatabase,
            c_int,
            POINTER(LatticeTxn),
        ]
        self._lib.lattice_begin.restype = c_int

        # lattice_commit
        self._lib.lattice_commit.argtypes = [LatticeTxn]
        self._lib.lattice_commit.restype = c_int

        # lattice_rollback
        self._lib.lattice_rollback.argtypes = [LatticeTxn]
        self._lib.lattice_rollback.restype = c_int

        # lattice_node_create
        self._lib.lattice_node_create.argtypes = [
            LatticeTxn,
            c_char_p,
            POINTER(LatticeNodeId),
        ]
        self._lib.lattice_node_create.restype = c_int

        # lattice_node_add_label
        self._lib.lattice_node_add_label.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
        ]
        self._lib.lattice_node_add_label.restype = c_int

        # lattice_node_remove_label
        self._lib.lattice_node_remove_label.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
        ]
        self._lib.lattice_node_remove_label.restype = c_int

        # lattice_node_delete
        self._lib.lattice_node_delete.argtypes = [LatticeTxn, LatticeNodeId]
        self._lib.lattice_node_delete.restype = c_int

        if self._has_node_detach_delete:
            self._lib.lattice_node_detach_delete.argtypes = [LatticeTxn, LatticeNodeId]
            self._lib.lattice_node_detach_delete.restype = c_int

        # lattice_node_set_property
        self._lib.lattice_node_set_property.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
            POINTER(LatticeValue),
        ]
        self._lib.lattice_node_set_property.restype = c_int

        # lattice_node_get_property
        self._lib.lattice_node_get_property.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
            POINTER(LatticeValue),
        ]
        self._lib.lattice_node_get_property.restype = c_int

        # lattice_node_exists
        self._lib.lattice_node_exists.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            POINTER(c_bool),
        ]
        self._lib.lattice_node_exists.restype = c_int

        # lattice_node_get_labels
        self._lib.lattice_node_get_labels.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            POINTER(c_char_p),
        ]
        self._lib.lattice_node_get_labels.restype = c_int

        # lattice_get_nodes_by_label
        self._lib.lattice_get_nodes_by_label.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_size_t,
            POINTER(POINTER(LatticeNodeId)),
            POINTER(c_size_t),
        ]
        self._lib.lattice_get_nodes_by_label.restype = c_int

        # lattice_get_nodes_by_label_txn
        self._lib.lattice_get_nodes_by_label_txn.argtypes = [
            LatticeTxn,
            c_char_p,
            c_size_t,
            POINTER(POINTER(LatticeNodeId)),
            POINTER(c_size_t),
        ]
        self._lib.lattice_get_nodes_by_label_txn.restype = c_int

        self._lib.lattice_node_property_index_create.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_node_property_index_create.restype = c_int

        self._lib.lattice_node_property_index_drop.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_node_property_index_drop.restype = c_int

        self._lib.lattice_nodes_find_by_label_property.argtypes = [
            LatticeTxn,
            c_char_p,
            c_char_p,
            POINTER(LatticeValue),
            c_size_t,
            POINTER(POINTER(LatticeNodeId)),
            POINTER(c_size_t),
        ]
        self._lib.lattice_nodes_find_by_label_property.restype = c_int

        self._lib.lattice_edge_property_index_create.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_edge_property_index_create.restype = c_int

        self._lib.lattice_edge_property_index_drop.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_edge_property_index_drop.restype = c_int

        self._lib.lattice_edges_find_by_type_property.argtypes = [
            LatticeTxn,
            c_char_p,
            c_char_p,
            POINTER(LatticeValue),
            c_size_t,
            POINTER(POINTER(LatticeEdgeId)),
            POINTER(c_size_t),
        ]
        self._lib.lattice_edges_find_by_type_property.restype = c_int

        self._lib.lattice_free_edge_ids.argtypes = [
            POINTER(LatticeEdgeId),
            c_size_t,
        ]
        self._lib.lattice_free_edge_ids.restype = None

        # lattice_free_node_ids
        self._lib.lattice_free_node_ids.argtypes = [
            POINTER(LatticeNodeId),
            c_size_t,
        ]
        self._lib.lattice_free_node_ids.restype = None

        # lattice_free_string
        self._lib.lattice_free_string.argtypes = [c_char_p]
        self._lib.lattice_free_string.restype = None

        # lattice_value_free
        self._lib.lattice_value_free.argtypes = [POINTER(LatticeValue)]
        self._lib.lattice_value_free.restype = None

        # stream operations
        self._lib.lattice_stream_publish.argtypes = [
            LatticeTxn,
            c_char_p,
            c_size_t,
            c_char_p,
            c_size_t,
            POINTER(LatticeValue),
        ]
        self._lib.lattice_stream_publish.restype = c_int

        self._lib.lattice_stream_publish_get_sequence.argtypes = [
            LatticeTxn,
            c_char_p,
            c_size_t,
            c_char_p,
            c_size_t,
            POINTER(LatticeValue),
            POINTER(c_uint64),
        ]
        self._lib.lattice_stream_publish_get_sequence.restype = c_int

        self._lib.lattice_stream_read.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_size_t,
            c_uint64,
            c_size_t,
            c_uint32,
            POINTER(LatticeStreamBatch),
        ]
        self._lib.lattice_stream_read.restype = c_int

        self._lib.lattice_stream_batch_count.argtypes = [LatticeStreamBatch]
        self._lib.lattice_stream_batch_count.restype = c_size_t

        self._lib.lattice_stream_batch_get.argtypes = [
            LatticeStreamBatch,
            c_size_t,
            POINTER(c_uint64),
            POINTER(POINTER(c_char)),
            POINTER(c_size_t),
            POINTER(POINTER(LatticeValue)),
        ]
        self._lib.lattice_stream_batch_get.restype = c_int

        self._lib.lattice_stream_batch_free.argtypes = [LatticeStreamBatch]
        self._lib.lattice_stream_batch_free.restype = None

        self._lib.lattice_stream_get_offset.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_size_t,
            c_char_p,
            c_size_t,
            POINTER(c_bool),
            POINTER(c_uint64),
        ]
        self._lib.lattice_stream_get_offset.restype = c_int

        self._lib.lattice_stream_set_offset.argtypes = [
            LatticeTxn,
            c_char_p,
            c_size_t,
            c_char_p,
            c_size_t,
            c_uint64,
        ]
        self._lib.lattice_stream_set_offset.restype = c_int

        self._lib.lattice_stream_trim.argtypes = [
            LatticeTxn,
            c_char_p,
            c_size_t,
            c_uint64,
        ]
        self._lib.lattice_stream_trim.restype = c_int

        # lattice_node_set_vector
        self._lib.lattice_node_set_vector.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
            POINTER(ctypes.c_float),
            c_uint32,
        ]
        self._lib.lattice_node_set_vector.restype = c_int

        # lattice_node_get_vector
        self._lib.lattice_node_get_vector.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
            POINTER(POINTER(ctypes.c_float)),
            POINTER(c_uint32),
        ]
        self._lib.lattice_node_get_vector.restype = c_int

        # lattice_free_vector
        self._lib.lattice_free_vector.argtypes = [
            POINTER(ctypes.c_float),
            c_uint32,
        ]
        self._lib.lattice_free_vector.restype = None

        # lattice_node_remove_vector
        self._lib.lattice_node_remove_vector.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
        ]
        self._lib.lattice_node_remove_vector.restype = c_int

        # lattice_batch_insert
        self._lib.lattice_batch_insert.argtypes = [
            LatticeTxn,
            POINTER(NodeWithVector),
            c_uint32,
            POINTER(LatticeNodeId),
            POINTER(c_uint32),
        ]
        self._lib.lattice_batch_insert.restype = c_int

        # lattice_vector_search
        self._lib.lattice_vector_search.argtypes = [
            LatticeDatabase,
            POINTER(ctypes.c_float),
            c_uint32,
            c_uint32,
            c_uint16,
            POINTER(LatticeVectorResult),
        ]
        self._lib.lattice_vector_search.restype = c_int

        # lattice_vector_search_txn
        self._lib.lattice_vector_search_txn.argtypes = [
            LatticeTxn,
            POINTER(ctypes.c_float),
            c_uint32,
            c_uint32,
            c_uint16,
            POINTER(LatticeVectorResult),
        ]
        self._lib.lattice_vector_search_txn.restype = c_int

        # lattice_vector_result_count
        self._lib.lattice_vector_result_count.argtypes = [LatticeVectorResult]
        self._lib.lattice_vector_result_count.restype = c_uint32

        # lattice_vector_result_get
        self._lib.lattice_vector_result_get.argtypes = [
            LatticeVectorResult,
            c_uint32,
            POINTER(LatticeNodeId),
            POINTER(ctypes.c_float),
        ]
        self._lib.lattice_vector_result_get.restype = c_int

        # lattice_vector_result_free
        self._lib.lattice_vector_result_free.argtypes = [LatticeVectorResult]
        self._lib.lattice_vector_result_free.restype = None

        # lattice_fts_search
        self._lib.lattice_fts_search.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
            c_char_p,
            c_size_t,
            c_uint32,
            POINTER(LatticeFtsResult),
        ]
        self._lib.lattice_fts_search.restype = c_int

        # lattice_fts_search_txn
        self._lib.lattice_fts_search_txn.argtypes = [
            LatticeTxn,
            c_char_p,
            c_char_p,
            c_char_p,
            c_size_t,
            c_uint32,
            POINTER(LatticeFtsResult),
        ]
        self._lib.lattice_fts_search_txn.restype = c_int

        # lattice_fts_search_fuzzy
        self._lib.lattice_fts_search_fuzzy.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
            c_char_p,
            c_size_t,
            c_uint32,
            c_uint32,
            c_uint32,
            POINTER(LatticeFtsResult),
        ]
        self._lib.lattice_fts_search_fuzzy.restype = c_int

        # lattice_fts_search_fuzzy_txn
        self._lib.lattice_fts_search_fuzzy_txn.argtypes = [
            LatticeTxn,
            c_char_p,
            c_char_p,
            c_char_p,
            c_size_t,
            c_uint32,
            c_uint32,
            c_uint32,
            POINTER(LatticeFtsResult),
        ]
        self._lib.lattice_fts_search_fuzzy_txn.restype = c_int

        # lattice_node_fts_index_create
        self._lib.lattice_node_fts_index_create.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_node_fts_index_create.restype = c_int

        # lattice_node_fts_index_drop
        self._lib.lattice_node_fts_index_drop.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_node_fts_index_drop.restype = c_int

        # lattice_node_fts_index_exists
        self._lib.lattice_node_fts_index_exists.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
            POINTER(ctypes.c_bool),
        ]
        self._lib.lattice_node_fts_index_exists.restype = c_int

        # lattice_edge_fts_index_create
        self._lib.lattice_edge_fts_index_create.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_edge_fts_index_create.restype = c_int

        # lattice_edge_fts_index_drop
        self._lib.lattice_edge_fts_index_drop.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
        ]
        self._lib.lattice_edge_fts_index_drop.restype = c_int

        # lattice_edge_fts_index_exists
        self._lib.lattice_edge_fts_index_exists.argtypes = [
            LatticeDatabase,
            c_char_p,
            c_char_p,
            POINTER(ctypes.c_bool),
        ]
        self._lib.lattice_edge_fts_index_exists.restype = c_int

        # lattice_fts_result_count
        self._lib.lattice_fts_result_count.argtypes = [LatticeFtsResult]
        self._lib.lattice_fts_result_count.restype = c_uint32

        # lattice_fts_result_get
        self._lib.lattice_fts_result_get.argtypes = [
            LatticeFtsResult,
            c_uint32,
            POINTER(LatticeNodeId),
            POINTER(ctypes.c_float),
        ]
        self._lib.lattice_fts_result_get.restype = c_int

        # lattice_fts_result_free
        self._lib.lattice_fts_result_free.argtypes = [LatticeFtsResult]
        self._lib.lattice_fts_result_free.restype = None

        # lattice_edge_create
        self._lib.lattice_edge_create.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            LatticeNodeId,
            c_char_p,
            POINTER(LatticeEdgeId),
        ]
        self._lib.lattice_edge_create.restype = c_int

        # lattice_edge_delete
        self._lib.lattice_edge_delete.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            LatticeNodeId,
            c_char_p,
        ]
        self._lib.lattice_edge_delete.restype = c_int

        # lattice_edge_set_property
        self._lib.lattice_edge_set_property.argtypes = [
            LatticeTxn,
            LatticeEdgeId,
            c_char_p,
            POINTER(LatticeValue),
        ]
        self._lib.lattice_edge_set_property.restype = c_int

        # lattice_edge_get_property
        self._lib.lattice_edge_get_property.argtypes = [
            LatticeTxn,
            LatticeEdgeId,
            c_char_p,
            POINTER(LatticeValue),
        ]
        self._lib.lattice_edge_get_property.restype = c_int

        # lattice_edge_remove_property
        self._lib.lattice_edge_remove_property.argtypes = [
            LatticeTxn,
            LatticeEdgeId,
            c_char_p,
        ]
        self._lib.lattice_edge_remove_property.restype = c_int

        # lattice_edge_get_outgoing
        self._lib.lattice_edge_get_outgoing.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            POINTER(LatticeEdgeResult),
        ]
        self._lib.lattice_edge_get_outgoing.restype = c_int

        # lattice_edge_get_incoming
        self._lib.lattice_edge_get_incoming.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            POINTER(LatticeEdgeResult),
        ]
        self._lib.lattice_edge_get_incoming.restype = c_int

        # lattice_edge_get_outgoing_by_type
        self._lib.lattice_edge_get_outgoing_by_type.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
            c_size_t,
            POINTER(LatticeEdgeResult),
        ]
        self._lib.lattice_edge_get_outgoing_by_type.restype = c_int

        # lattice_edge_get_incoming_by_type
        self._lib.lattice_edge_get_incoming_by_type.argtypes = [
            LatticeTxn,
            LatticeNodeId,
            c_char_p,
            c_size_t,
            POINTER(LatticeEdgeResult),
        ]
        self._lib.lattice_edge_get_incoming_by_type.restype = c_int

        # lattice_edge_result_count
        self._lib.lattice_edge_result_count.argtypes = [LatticeEdgeResult]
        self._lib.lattice_edge_result_count.restype = c_uint32

        # lattice_edge_result_get_id
        self._lib.lattice_edge_result_get_id.argtypes = [
            LatticeEdgeResult,
            c_uint32,
            POINTER(LatticeEdgeId),
        ]
        self._lib.lattice_edge_result_get_id.restype = c_int

        # lattice_edge_result_get
        self._lib.lattice_edge_result_get.argtypes = [
            LatticeEdgeResult,
            c_uint32,
            POINTER(LatticeNodeId),
            POINTER(LatticeNodeId),
            # A (pointer, length) pair, read by length: not a C string.
            POINTER(c_void_p),
            POINTER(c_uint32),
        ]
        self._lib.lattice_edge_result_get.restype = c_int

        # lattice_edge_result_free
        self._lib.lattice_edge_result_free.argtypes = [LatticeEdgeResult]
        self._lib.lattice_edge_result_free.restype = None

        # lattice_query_prepare
        self._lib.lattice_query_prepare.argtypes = [
            LatticeDatabase,
            c_char_p,
            POINTER(LatticeQuery),
        ]
        self._lib.lattice_query_prepare.restype = c_int

        # lattice_query_bind
        self._lib.lattice_query_bind.argtypes = [
            LatticeQuery,
            c_char_p,
            POINTER(LatticeValue),
        ]
        self._lib.lattice_query_bind.restype = c_int

        # lattice_query_bind_vector
        self._lib.lattice_query_bind_vector.argtypes = [
            LatticeQuery,
            c_char_p,
            POINTER(ctypes.c_float),
            c_uint32,
        ]
        self._lib.lattice_query_bind_vector.restype = c_int

        # lattice_query_execute
        self._lib.lattice_query_execute.argtypes = [
            LatticeQuery,
            LatticeTxn,
            POINTER(LatticeResult),
        ]
        self._lib.lattice_query_execute.restype = c_int

        # lattice_query_last_error_*
        self._lib.lattice_query_last_error_stage.argtypes = [LatticeQuery]
        self._lib.lattice_query_last_error_stage.restype = c_int

        self._lib.lattice_query_last_error_message.argtypes = [LatticeQuery]
        self._lib.lattice_query_last_error_message.restype = c_char_p

        self._lib.lattice_query_last_error_code.argtypes = [LatticeQuery]
        self._lib.lattice_query_last_error_code.restype = c_char_p

        self._lib.lattice_query_writes.argtypes = [LatticeQuery]
        self._lib.lattice_query_writes.restype = c_bool

        self._lib.lattice_query_last_error_has_location.argtypes = [LatticeQuery]
        self._lib.lattice_query_last_error_has_location.restype = c_bool

        self._lib.lattice_query_last_error_line.argtypes = [LatticeQuery]
        self._lib.lattice_query_last_error_line.restype = c_uint32

        self._lib.lattice_query_last_error_column.argtypes = [LatticeQuery]
        self._lib.lattice_query_last_error_column.restype = c_uint32

        self._lib.lattice_query_last_error_length.argtypes = [LatticeQuery]
        self._lib.lattice_query_last_error_length.restype = c_uint32

        # lattice_query_free
        self._lib.lattice_query_free.argtypes = [LatticeQuery]
        self._lib.lattice_query_free.restype = None

        # lattice_query_cache_clear
        self._lib.lattice_query_cache_clear.argtypes = [LatticeDatabase]
        self._lib.lattice_query_cache_clear.restype = c_int

        # lattice_query_cache_stats
        self._lib.lattice_query_cache_stats.argtypes = [
            LatticeDatabase,
            POINTER(c_uint32),
            POINTER(c_uint64),
            POINTER(c_uint64),
        ]
        self._lib.lattice_query_cache_stats.restype = c_int

        # lattice_result_next
        self._lib.lattice_result_next.argtypes = [LatticeResult]
        self._lib.lattice_result_next.restype = c_bool

        # lattice_result_column_count
        self._lib.lattice_result_column_count.argtypes = [LatticeResult]
        self._lib.lattice_result_column_count.restype = c_uint32

        # lattice_result_column_name
        self._lib.lattice_result_column_name.argtypes = [LatticeResult, c_uint32]
        self._lib.lattice_result_column_name.restype = c_char_p

        # lattice_result_get
        self._lib.lattice_result_get.argtypes = [
            LatticeResult,
            c_uint32,
            POINTER(LatticeValue),
        ]
        self._lib.lattice_result_get.restype = c_int

        # lattice_result_free
        self._lib.lattice_result_free.argtypes = [LatticeResult]
        self._lib.lattice_result_free.restype = None

        # lattice_version
        self._lib.lattice_version.argtypes = []
        self._lib.lattice_version.restype = c_char_p

        # lattice_error_message
        self._lib.lattice_error_message.argtypes = [c_int]
        self._lib.lattice_error_message.restype = c_char_p

        # lattice_hash_embed
        self._lib.lattice_hash_embed.argtypes = [
            c_char_p,
            c_size_t,
            c_uint16,
            POINTER(POINTER(ctypes.c_float)),
            POINTER(c_uint32),
        ]
        self._lib.lattice_hash_embed.restype = c_int

        # lattice_hash_embed_free
        self._lib.lattice_hash_embed_free.argtypes = [
            POINTER(ctypes.c_float),
            c_uint32,
        ]
        self._lib.lattice_hash_embed_free.restype = None

        # lattice_embedding_client_create
        self._lib.lattice_embedding_client_create.argtypes = [
            POINTER(EmbeddingConfig),
            POINTER(LatticeEmbeddingClient),
        ]
        self._lib.lattice_embedding_client_create.restype = c_int

        # lattice_embedding_client_embed
        self._lib.lattice_embedding_client_embed.argtypes = [
            LatticeEmbeddingClient,
            c_char_p,
            c_size_t,
            POINTER(POINTER(ctypes.c_float)),
            POINTER(c_uint32),
        ]
        self._lib.lattice_embedding_client_embed.restype = c_int

        # lattice_embedding_client_free
        self._lib.lattice_embedding_client_free.argtypes = [LatticeEmbeddingClient]
        self._lib.lattice_embedding_client_free.restype = None


# Global library instance (lazy loaded)
_lib: Optional[LatticeLib] = None


def get_lib() -> LatticeLib:
    """Get the global library instance."""
    global _lib
    if _lib is None:
        _lib = LatticeLib()
    return _lib


def library_available() -> bool:
    """Check if the native library is available."""
    return _find_library() is not None


def check_error(code: int) -> None:
    """Check error code and raise appropriate exception if not OK.

    Args:
        code: The error code returned by a C API function.

    Raises:
        LatticeError: If the code indicates an error.
    """
    if code == LATTICE_OK:
        return

    # Try to get error message from library
    try:
        lib = get_lib()
        msg_ptr = lib._lib.lattice_error_message(code)
        if msg_ptr:
            message = msg_ptr.decode("utf-8")
        else:
            message = f"Unknown error (code {code})"
    except Exception:
        message = f"Error code {code}"

    # Get the appropriate exception class
    exc_class = _ERROR_MAP.get(code, LatticeError)
    raise exc_class(message, code)


NO_VECTOR_INDEX_MESSAGE = (
    "the database was created without a vector index; open it with "
    "enable_vectors=True and vector_dimensions=<n> to add one"
)


def check_vector_error(code: int, action: str) -> None:
    """Check the code of a call that needs the vector index.

    Such a call returns LATTICE_ERROR_UNSUPPORTED on a database created
    without one (LATTICE_ERROR_IO before 0.18.1), and the library's text for
    that code does not say so.

    Args:
        code: The error code returned by the C API function.
        action: What the call does, for the message ("set a vector").

    Raises:
        LatticeUnsupportedError: If the database has no vector index.
        LatticeError: For any other error.
    """
    if code == LATTICE_ERROR_UNSUPPORTED:
        raise LatticeUnsupportedError(f"cannot {action}: {NO_VECTOR_INDEX_MESSAGE}", code)
    check_error(code)


def check_query_error(code: int, query_ptr: Any) -> None:
    """Check query error code and raise query diagnostics when available.

    Args:
        code: Error code returned by lattice_query_execute.
        query_ptr: Opaque lattice_query* handle used to fetch diagnostics.

    Raises:
        LatticeQueryError: If query diagnostics are available.
        LatticeError: Fallback for generic errors.
    """
    if code == LATTICE_OK:
        return

    stage = "none"
    diagnostic_code: Optional[str] = None
    location: Optional[Dict[str, int]] = None
    message: Optional[str] = None

    try:
        lib = get_lib()

        stage_value = lib._lib.lattice_query_last_error_stage(query_ptr)
        stage = _QUERY_STAGE_NAMES.get(stage_value, "none")

        msg_ptr = lib._lib.lattice_query_last_error_message(query_ptr)
        if msg_ptr:
            message = msg_ptr.decode("utf-8")

        diag_code_ptr = lib._lib.lattice_query_last_error_code(query_ptr)
        if diag_code_ptr:
            diagnostic_code = diag_code_ptr.decode("utf-8")

        if bool(lib._lib.lattice_query_last_error_has_location(query_ptr)):
            location = {
                "line": int(lib._lib.lattice_query_last_error_line(query_ptr)),
                "column": int(lib._lib.lattice_query_last_error_column(query_ptr)),
                "length": int(lib._lib.lattice_query_last_error_length(query_ptr)),
            }
    except Exception:
        # If diagnostics lookup fails, we still surface a normal lattice error below.
        pass

    if message is None:
        try:
            lib = get_lib()
            msg_ptr = lib._lib.lattice_error_message(code)
            if msg_ptr:
                message = msg_ptr.decode("utf-8")
        except Exception:
            message = None

    if message is None:
        message = f"Error code {code}"

    if stage != "none" or diagnostic_code is not None or location is not None:
        raise LatticeQueryError(
            message,
            code,
            stage=stage,
            diagnostic_code=diagnostic_code,
            location=location,
        )

    check_error(code)


# ---------------------------------------------------------------------------
# The versioned CDC bridge: check helper, wire record types and the eight
# thin wrappers over lattice_cdc_*_v1.
#
# Every buffer is allocated here, sized exactly as the C ABI names it, and
# dropped when the wrapper returns: the bridge writes into caller-owned memory
# and retains nothing, so a caller of these wrappers frees nothing.
# ---------------------------------------------------------------------------


def cdc_result_name(code: int) -> str:
    """Return the name the C header gives a CDC result code."""
    return _CDC_RESULT_NAMES.get(code, f"UNKNOWN({code})")


def check_cdc_result(code: int, what: str = "a CDC bridge call") -> int:
    """Check a CDC result code and return it unless it reports a failure.

    OK, EMPTY and NONE pass through: EMPTY is a read that found no complete
    committed transaction, and NONE is an anchor lookup that found no anchor.
    Every other code raises the one exception class mapped to it, so no two
    codes are collapsed into one.

    Args:
        code: The result code a lattice_cdc_*_v1 call returned.
        what: What the call does, for the message.

    Returns:
        The code unchanged, so a caller can branch on EMPTY or NONE.

    Raises:
        LatticeCdcError: The subclass for the code reported, with
            :attr:`LatticeError.code` set to it.
    """
    if code in (CDC_OK, CDC_EMPTY, CDC_NONE):
        return code

    exc_class = _CDC_ERROR_MAP.get(code)
    name = cdc_result_name(code)
    if exc_class is None:
        # Not a code the header defines. Fail closed with the domain's base,
        # which keeps the number rather than guessing PROTOCOL.
        raise LatticeCdcError(f"{what} reported unknown CDC result {name}", code)
    raise exc_class(f"{what} reported {name}")


def _cdc_require(lib: "LatticeLib", flag: str, what: str) -> None:
    """Raise LatticeUnsupportedError when the library lacks a CDC entry point."""
    if not getattr(lib, flag, False):
        raise LatticeUnsupportedError(
            f"the native library is too old for the CDC bridge: {what}",
            LATTICE_ERROR_UNSUPPORTED,
        )


def _cdc_u64(buf: Any, offset: int) -> int:
    """Read a little-endian u64 out of a CDC wire buffer, exactly.

    A Python int holds every u64, so a 64-bit field is never routed through a
    float and never loses its high bits.
    """
    return int.from_bytes(bytes(buf[offset : offset + 8]), "little")


def _cdc_fixed(value: Any, size: int, what: str) -> bytes:
    """Return ``size`` bytes of a bytes-like ``value``, or raise.

    The C ABI names the size of each byte array, so a caller cannot hand in a
    shorter or longer one: the call has no length parameter, and anything but
    the exact size would read or write past the buffer.
    """
    if isinstance(value, bytes):
        raw = value
    elif isinstance(value, (bytearray, memoryview)):
        raw = bytes(value)
    else:
        raise TypeError(f"{what} must be bytes of exactly {size} bytes, not {type(value).__name__}")
    if len(raw) != size:
        raise ValueError(f"{what} must be exactly {size} bytes, not {len(raw)}")
    return raw


def _cdc_count(value: Any, what: str) -> int:
    """Check a 64-bit count or capacity a caller passes as a Python int."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{what} must be an integer, not {type(value).__name__}")
    if not 0 <= value <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError(f"{what} does not fit in an unsigned 64-bit value")
    # The int() is what makes the declared return type honest: isinstance
    # narrows to int, but the checker sees the original Any.
    return int(value)


class CdcStatus:
    """The bridge's 56-byte status record, decoded.

    ``lattice_cdc_status_v1`` describes a database that is off or unenrolled
    rather than failing it, so an unenrolled history reads as a zero identity
    and no exception is raised.
    """

    def __init__(self, raw: Any) -> None:
        #: Retention mode: 1 all, 2 last, 3 age, 4 off.
        self.retention_mode: int = raw[0]
        #: Whether boundary tracking is enrolled.
        self.boundary_tracking: bool = bool(raw[1])
        #: Whether anchors are enrolled.
        self.anchors: bool = bool(raw[2])
        #: Whether retained history is certified whole from the floor.
        self.certified_whole: bool = bool(raw[3])
        #: Retention value: the events, or the milliseconds, that mode keeps.
        self.retention_value: int = _cdc_u64(raw, 8)
        #: Logical floor of the retained history.
        self.floor: int = _cdc_u64(raw, 16)
        #: Oldest event held, or 0.
        self.oldest_event: int = _cdc_u64(raw, 24)
        #: Last sequence assigned, or 0.
        self.last_sequence: int = _cdc_u64(raw, 32)
        #: The 16-byte history identity, or zeros when unenrolled.
        self.identity: bytes = bytes(raw[40:56])


class CdcRead:
    """What ``lattice_cdc_read_v1`` wrote into its buffer.

    ``code`` is :data:`CDC_OK` when one complete committed transaction follows
    the anchor, and :data:`CDC_EMPTY` at a validated tail. On any result other
    than OK the library consumes no output, so ``anchor``, ``events`` and
    ``used`` are empty and zero.
    """

    def __init__(self, code: int, anchor: bytes, events: bytes, used: int) -> None:
        self.code = code
        self.anchor = anchor
        self.events = events
        self.used = used

    @property
    def empty(self) -> bool:
        """Whether the read found no complete committed transaction."""
        return self.code == CDC_EMPTY


def cdc_origin_token(history: Any) -> bytes:
    """Build a 106-byte origin token from a 16-byte history identity.

    Kind 0 with 89 zero bytes: read from the beginning of retained history.
    """
    return _cdc_fixed(history, CDC_HISTORY_SIZE, "history identity") + bytes(
        [CDC_TOKEN_KIND_ORIGIN]
    ) + bytes(CDC_ANCHOR_SIZE)


def cdc_anchor_token(history: Any, anchor: Any) -> bytes:
    """Build a 106-byte exact-anchor token from an identity and an anchor.

    ``anchor`` must be the 89-byte record ``lattice_cdc_anchor_v1`` returned:
    a token is checked against the stored anchor exactly, its range and all 89
    bytes, and a predecessor-only lookup is never accepted.
    """
    return (
        _cdc_fixed(history, CDC_HISTORY_SIZE, "history identity")
        + bytes([CDC_TOKEN_KIND_EXACT_ANCHOR])
        + _cdc_fixed(anchor, CDC_ANCHOR_SIZE, "anchor")
    )


def cdc_info() -> Tuple[int, bytes]:
    """Probe the versioned CDC bridge: ``lattice_cdc_info_v1``.

    Returns the v1 capability bits and the SHA-256 of the archived build-input
    manifest this library was built from, as 32 raw bytes. Probe this before
    any other CDC call: a library without the extension reports fewer than all
    seven bits (:data:`CDC_CAP_ALL_V1`) and must not be used at all.

    Result codes: 0 OK. The call reports no failure, so the only thing this
    raises for its own sake is :class:`LatticeUnsupportedError` when the
    library has no such entry point.
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_info_v1", "lattice_cdc_info_v1")
    bits = c_uint64()
    build_id = CdcBuildId()
    code = lib._lib.lattice_cdc_info_v1(byref(bits), build_id)
    check_cdc_result(code, "lattice_cdc_info_v1")
    return bits.value, bytes(build_id)


def cdc_enroll(db: Any, history: Any) -> None:
    """Enroll this database for the CDC bridge: ``lattice_cdc_enroll_v1``.

    ``history`` is the 16-byte identity the database keeps durably. It is what
    an anchor means across a reopen, a restore or a clone, and what a caller's
    token must match. The same completed identity is idempotent; a foreign one
    is refused rather than replaced.

    Result codes: 0 OK, and -5 GAP when a retained prefix may begin
    mid-transaction, which must be reconciled from a trusted snapshot instead.
    A database that is not writable is -13 READ_ONLY, one that is not quiescent
    is -12 BUSY, and one already enrolled with a foreign identity is -9
    MISMATCH: refused rather than replaced.
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_enroll_v1", "lattice_cdc_enroll_v1")
    record = CdcHistoryId.from_buffer_copy(
        _cdc_fixed(history, CDC_HISTORY_SIZE, "history identity")
    )
    code = lib._lib.lattice_cdc_enroll_v1(db, record)
    check_cdc_result(code, "lattice_cdc_enroll_v1")


def cdc_status(db: Any) -> CdcStatus:
    """Report the bridge's view of this history: ``lattice_cdc_status_v1``.

    Result codes: 0 OK. A database that is off or unenrolled is described, not
    failed, so there is nothing here to raise.
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_status_v1", "lattice_cdc_status_v1")
    status = CdcStatusBuffer()
    code = lib._lib.lattice_cdc_status_v1(db, status)
    check_cdc_result(code, "lattice_cdc_status_v1")
    return CdcStatus(status)


def cdc_anchor(db: Any, at_or_before: int) -> Optional[bytes]:
    """Copy the greatest retained anchor at or before a position:
    ``lattice_cdc_anchor_v1``.

    ``at_or_before`` is a position, or ``2**64 - 1`` for the latest. The
    89-byte v2 record is returned, or None when there is none.

    Result codes: 0 OK, 2 NONE (no anchor at or before the position), -5 GAP
    when the position is below the retained floor, and -4 UNENROLLED when the
    history has no boundary tracking or anchors yet.
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_anchor_v1", "lattice_cdc_anchor_v1")
    position = _cdc_count(at_or_before, "at_or_before")
    anchor = CdcAnchorRecord()
    code = lib._lib.lattice_cdc_anchor_v1(db, position, anchor)
    check_cdc_result(code, "lattice_cdc_anchor_v1")
    if code == CDC_NONE:
        return None
    return bytes(anchor)


def cdc_audit(db: Any) -> None:
    """Audit the retained anchor chain: ``lattice_cdc_audit_v1``.

    Diagnostic and O(retained history): coverage, predecessor links, event
    recomputation, genesis and any unanchored prefix. Never call it per poll.

    Result codes: 0 OK, -5 GAP when a cut is attributable to retention, -11
    CORRUPT otherwise, and -4 UNENROLLED on a history without anchors.
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_audit_v1", "lattice_cdc_audit_v1")
    code = lib._lib.lattice_cdc_audit_v1(db)
    check_cdc_result(code, "lattice_cdc_audit_v1")


def cdc_verify(db: Any, token: Any) -> None:
    """Verify a caller's token against this history and read nothing:
    ``lattice_cdc_verify_v1``.

    ``token`` is the 106-byte boundary: a 16-byte history identity, one kind
    byte (0 origin, 1 exact anchor) and the 89 anchor bytes. Identity,
    enrollment, retention and position are all checked, and a nonzero position
    must match the stored anchor exactly. UINT64_MAX is not a position; use
    :func:`cdc_anchor` to obtain one.

    Result codes: 0 OK; 1 EMPTY when the boundary verifies but no transaction
    follows it, as an origin boundary on an empty enrolled history does; and
    the negative code for whatever the check found: -4 UNENROLLED, -5 GAP,
    -8 MISSING_ANCHOR, -9 MISMATCH and the rest.
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_verify_v1", "lattice_cdc_verify_v1")
    record = CdcTokenBuffer.from_buffer_copy(
        _cdc_fixed(token, CDC_TOKEN_SIZE, "token")
    )
    code = lib._lib.lattice_cdc_verify_v1(db, record)
    check_cdc_result(code, "lattice_cdc_verify_v1")


def cdc_read(
    db: Any, token: Any, max_events: int, capacity: int
) -> CdcRead:
    """Read one complete committed transaction after a verified boundary:
    ``lattice_cdc_read_v1``.

    ``dst`` is allocated here with exactly ``capacity`` bytes: the first 89 are
    the anchor record, then the frames of exactly one committed transaction.
    ``max_events`` must be 1..65536 and ``capacity`` 128..67108864, and outside
    those bounds the call reports -7 SIZE, exactly as it does for a transaction
    that does not fit. This refuses to allocate above the documented ceiling
    rather than hand the C call a buffer it would never fill.

    Result codes: 0 OK, 1 EMPTY (only at a validated tail), -7 SIZE, and the
    codes :func:`cdc_verify` reports for the token.
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_read_v1", "lattice_cdc_read_v1")
    record = CdcTokenBuffer.from_buffer_copy(
        _cdc_fixed(token, CDC_TOKEN_SIZE, "token")
    )
    events = _cdc_count(max_events, "max_events")
    room = _cdc_count(capacity, "capacity")
    if room > CDC_CAPACITY_MAX:
        raise ValueError(
            f"capacity must be at most {CDC_CAPACITY_MAX} bytes, not {room}"
        )
    dst = (c_ubyte * room)()
    used = c_uint64()
    code = lib._lib.lattice_cdc_read_v1(db, record, events, dst, room, byref(used))
    check_cdc_result(code, "lattice_cdc_read_v1")
    if code != CDC_OK:
        # Nothing was written, so the caller reads nothing.
        return CdcRead(code, b"", b"", 0)
    written = used.value
    return CdcRead(
        code, bytes(dst[:CDC_ANCHOR_SIZE]), bytes(dst[CDC_ANCHOR_SIZE:written]), written
    )


def cdc_trim(db: Any) -> int:
    """Apply the retention policy in full now: ``lattice_cdc_trim_v1``.

    Same storage behavior as ``lattice_changefeed_trim``. Returns the number of
    events dropped.

    Result codes: 0 OK, -12 BUSY while a write transaction is open, and the
    codes for a history that is off ( -3 DISABLED) or unenrolled
    (-4 UNENROLLED).
    """
    lib = get_lib()
    _cdc_require(lib, "_has_cdc_trim_v1", "lattice_cdc_trim_v1")
    removed = c_uint64()
    code = lib._lib.lattice_cdc_trim_v1(db, byref(removed))
    check_cdc_result(code, "lattice_cdc_trim_v1")
    return removed.value


def value_to_python(c_value: LatticeValue) -> Any:
    """Convert a LatticeValue to a Python value.

    Args:
        c_value: The C value structure.

    Returns:
        The corresponding Python value.
    """
    value_type = c_value.type

    if value_type == LATTICE_VALUE_NULL:
        return None
    elif value_type == LATTICE_VALUE_BOOL:
        return c_value.data.bool_val
    elif value_type == LATTICE_VALUE_INT:
        return c_value.data.int_val
    elif value_type == LATTICE_VALUE_FLOAT:
        return c_value.data.float_val
    elif value_type == LATTICE_VALUE_STRING:
        string_val = c_value.data.string_val
        if string_val.ptr and string_val.len > 0:
            return ctypes.string_at(string_val.ptr, string_val.len).decode("utf-8")
        return ""
    elif value_type == LATTICE_VALUE_BYTES:
        bytes_val = c_value.data.bytes_val
        if bytes_val.ptr and bytes_val.len > 0:
            return ctypes.string_at(bytes_val.ptr, bytes_val.len)
        return b""
    elif value_type == LATTICE_VALUE_VECTOR:
        import numpy as np
        vector_val = c_value.data.vector_val
        if vector_val.ptr and vector_val.dimensions > 0:
            # Create numpy array from C float pointer
            return np.ctypeslib.as_array(vector_val.ptr, shape=(vector_val.dimensions,)).copy()
        return np.array([], dtype=np.float32)
    elif value_type == LATTICE_VALUE_LIST:
        list_ptr = c_value.data.list_val
        if not list_ptr:
            raise LatticeInvalidArgError("Invalid native LIST value", LATTICE_ERROR_INVALID_ARG)
        list_val = list_ptr.contents
        return [value_to_python(list_val.items[i]) for i in range(list_val.len)]
    elif value_type == LATTICE_VALUE_MAP:
        map_ptr = c_value.data.map_val
        if not map_ptr:
            raise LatticeInvalidArgError("Invalid native MAP value", LATTICE_ERROR_INVALID_ARG)
        map_val = map_ptr.contents
        result: Dict[str, Any] = {}
        for i in range(map_val.len):
            entry = map_val.entries[i]
            key = ctypes.string_at(entry.key, entry.key_len).decode("utf-8") if entry.key_len > 0 else ""
            result[key] = value_to_python(entry.value)
        return result
    else:
        raise LatticeUnsupportedError(
            f"Unsupported native value type: {value_type}",
            LATTICE_ERROR_UNSUPPORTED,
        )


def _is_numpy_array(value: Any) -> bool:
    """Check if a value is a numpy array without importing numpy."""
    return type(value).__module__ == "numpy" and type(value).__name__ == "ndarray"


def python_to_value(py_val: Any, c_value: LatticeValue) -> list[Any]:
    """Fill a LatticeValue from a Python value.

    Args:
        py_val: The Python value to convert.
        c_value: The C value structure to fill.

    Returns:
        References that need to be kept alive during the C call.
    """
    refs: list[Any] = []
    _python_to_value(py_val, c_value, refs)
    return refs


def _python_to_value(py_val: Any, c_value: LatticeValue, refs: list[Any]) -> None:
    if py_val is None:
        c_value.type = LATTICE_VALUE_NULL
    elif isinstance(py_val, bool):
        c_value.type = LATTICE_VALUE_BOOL
        c_value.data.bool_val = py_val
    elif isinstance(py_val, int):
        # ctypes stores an out-of-range int modulo 2**64 without complaint.
        if not -(2**63) <= py_val < 2**63:
            raise OverflowError(f"integer {py_val} does not fit in a signed 64-bit value")
        c_value.type = LATTICE_VALUE_INT
        c_value.data.int_val = py_val
    elif isinstance(py_val, float):
        c_value.type = LATTICE_VALUE_FLOAT
        c_value.data.float_val = py_val
    elif isinstance(py_val, str):
        c_value.type = LATTICE_VALUE_STRING
        encoded = py_val.encode("utf-8")
        if encoded:
            string_buf = (c_char * len(encoded)).from_buffer_copy(encoded)
            refs.append(string_buf)
            c_value.data.string_val.ptr = ctypes.cast(string_buf, POINTER(c_char))
            c_value.data.string_val.len = len(encoded)
        else:
            c_value.data.string_val.ptr = POINTER(c_char)()
            c_value.data.string_val.len = 0
    elif isinstance(py_val, bytes):
        c_value.type = LATTICE_VALUE_BYTES
        if py_val:
            bytes_buf = (ctypes.c_uint8 * len(py_val)).from_buffer_copy(py_val)
            refs.append(bytes_buf)
            c_value.data.bytes_val.ptr = ctypes.cast(bytes_buf, POINTER(ctypes.c_uint8))
            c_value.data.bytes_val.len = len(py_val)
        else:
            c_value.data.bytes_val.ptr = POINTER(ctypes.c_uint8)()
            c_value.data.bytes_val.len = 0
    elif _is_numpy_array(py_val):
        import numpy as np
        vec = np.ascontiguousarray(py_val, dtype=np.float32)
        refs.append(vec)
        c_value.type = LATTICE_VALUE_VECTOR
        c_value.data.vector_val.ptr = vec.ctypes.data_as(POINTER(ctypes.c_float))
        c_value.data.vector_val.dimensions = len(vec)
    elif isinstance(py_val, list):
        c_value.type = LATTICE_VALUE_LIST
        list_struct = LatticeList()
        refs.append(list_struct)
        if py_val:
            items = (LatticeValue * len(py_val))()
            refs.append(items)
            for i, item in enumerate(py_val):
                _python_to_value(item, items[i], refs)
            list_struct.items = ctypes.cast(items, POINTER(LatticeValue))
            list_struct.len = len(py_val)
        else:
            list_struct.items = POINTER(LatticeValue)()
            list_struct.len = 0
        c_value.data.list_val = ctypes.pointer(list_struct)
    elif isinstance(py_val, dict):
        c_value.type = LATTICE_VALUE_MAP
        map_struct = LatticeMap()
        refs.append(map_struct)
        if py_val:
            entries = (LatticeMapEntry * len(py_val))()
            refs.append(entries)
            for i, (key, value) in enumerate(py_val.items()):
                if not isinstance(key, str):
                    raise TypeError("MAP keys must be strings")
                encoded_key = key.encode("utf-8")
                if encoded_key:
                    key_buf = (c_char * len(encoded_key)).from_buffer_copy(encoded_key)
                    refs.append(key_buf)
                    entries[i].key = ctypes.cast(key_buf, POINTER(c_char))
                    entries[i].key_len = len(encoded_key)
                else:
                    entries[i].key = POINTER(c_char)()
                    entries[i].key_len = 0
                _python_to_value(value, entries[i].value, refs)
            map_struct.entries = ctypes.cast(entries, POINTER(LatticeMapEntry))
            map_struct.len = len(py_val)
        else:
            map_struct.entries = POINTER(LatticeMapEntry)()
            map_struct.len = 0
        c_value.data.map_val = ctypes.pointer(map_struct)
    else:
        raise TypeError(f"Unsupported value type: {type(py_val).__name__}")
