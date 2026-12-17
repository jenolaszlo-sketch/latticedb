"""
Tests for the versioned CDC bridge: probing it, its result-code domain, and
one complete committed transaction read after a verified boundary.

The bridge's eight calls live in ``latticedb._bindings`` and pass the C ABI
through unchanged, so these tests exercise them at that layer: the high-level
``Database`` has no bridge API yet.
"""

import hashlib
import os
from pathlib import Path
import struct

import pytest

from latticedb import Database, library_available
from latticedb._bindings import (
    _CDC_ERROR_MAP,
    CDC_ANCHOR_SIZE,
    CDC_BUILD_ID_SIZE,
    CDC_EMPTY,
    CDC_HISTORY_SIZE,
    CDC_NONE,
    CDC_OK,
    CDC_PROTOCOL,
    CDC_STATUS_SIZE,
    CDC_TOKEN_SIZE,
    LatticeCdcBusyError,
    LatticeCdcError,
    LatticeCdcGapError,
    LatticeUnsupportedError,
    cdc_anchor,
    cdc_anchor_token,
    cdc_audit,
    cdc_enroll,
    cdc_info,
    cdc_origin_token,
    cdc_read,
    cdc_result_name,
    cdc_status,
    cdc_trim,
    cdc_verify,
    check_cdc_result,
    get_lib,
)

pytestmark = pytest.mark.skipif(
    not library_available(),
    reason="Native library not found - build with 'zig build' first",
)


def _require_cdc() -> None:
    """Skip unless the native library offers the whole v1 capability set."""
    lib = get_lib()
    if not getattr(lib, "_has_cdc_info_v1", False):
        pytest.skip("native library has no lattice_cdc_info_v1")


def _handle(db: Database) -> object:
    """The raw database handle the C bridge's wrappers take."""
    handle = getattr(db, "_handle", None)
    if handle is None:
        raise RuntimeError("Database is not open")
    return handle


# A 16-byte history identity. All zeros is not one: enroll refuses it.
IDENTITY = bytes(range(1, 17))


class TestCdcInfo:
    def test_reports_every_v1_capability_bit_and_no_reserved_bit(self):
        _require_cdc()
        bits, build_id = cdc_info()
        assert bits & 0x7F == 0x7F, f"missing capability bits: {bits:#x}"
        assert bits >> 7 == 0, f"reserved bits are set: {bits:#x}"
        expected = os.environ.get("LATTICE_CDC_EXPECTED_BUILD_ID")
        if expected is not None:
            assert bytes(build_id).hex() == expected
            loaded = Path(get_lib()._lib._name).resolve(strict=True)
            assert loaded == Path(os.environ["LATTICE_LIB_PATH"]).resolve(strict=True)
            assert hashlib.sha256(loaded.read_bytes()).hexdigest() == os.environ["LATTICE_CDC_EXPECTED_SHA256"]

    def test_build_identity_is_the_exact_size_and_not_zero(self):
        _require_cdc()
        _, build_id = cdc_info()
        assert len(build_id) == CDC_BUILD_ID_SIZE
        assert build_id != bytes(CDC_BUILD_ID_SIZE)


class TestCdcResultCodes:
    def test_every_code_has_its_own_name(self):
        codes = {
            0: "OK",
            1: "EMPTY",
            2: "NONE",
            -1: "ARGUMENT",
            -2: "UNSUPPORTED",
            -3: "DISABLED",
            -4: "UNENROLLED",
            -5: "GAP",
            -6: "POSITION",
            -7: "SIZE",
            -8: "MISSING_ANCHOR",
            -9: "MISMATCH",
            -10: "HISTORY",
            -11: "CORRUPT",
            -12: "BUSY",
            -13: "READ_ONLY",
            -14: "IO",
            -15: "MEMORY",
            -16: "PROTOCOL",
        }
        for code, name in codes.items():
            assert cdc_result_name(code) == name
        assert cdc_result_name(CDC_PROTOCOL) == "PROTOCOL"
        assert cdc_result_name(99) == "UNKNOWN(99)"

    def test_each_failing_code_raises_only_its_own_exception(self):
        # Every code in the domain has an exception class of its own, and no
        # two codes share one: nothing is collapsed into a generic failure.
        classes = set()
        for code, exc_class in _CDC_ERROR_MAP.items():
            assert exc_class not in classes, f"{code} shares {exc_class.__name__}"
            classes.add(exc_class)
            with pytest.raises(exc_class) as info:
                check_cdc_result(code, "a bridge call")
            assert info.value.code == code
            assert isinstance(info.value, LatticeCdcError)

    def test_empty_and_none_are_results_not_failures(self):
        assert check_cdc_result(CDC_OK, "a bridge call") == CDC_OK
        assert check_cdc_result(CDC_EMPTY, "a bridge call") == CDC_EMPTY
        assert check_cdc_result(CDC_NONE, "a bridge call") == CDC_NONE

    def test_a_code_outside_the_domain_fails_closed(self):
        # An unknown result is the base class, not guessed as PROTOCOL, and it
        # keeps the number it was handed.
        with pytest.raises(LatticeCdcError) as info:
            check_cdc_result(99, "a bridge call")
        assert info.value.code == 99
        assert type(info.value) is LatticeCdcError


class TestCdcTokens:
    def test_origin_token_is_the_identity_kind_zero_and_zeros(self):
        token = cdc_origin_token(IDENTITY)
        assert len(token) == CDC_TOKEN_SIZE
        assert token[:CDC_HISTORY_SIZE] == IDENTITY
        assert token[16] == 0
        assert token[17:] == bytes(CDC_ANCHOR_SIZE)

    def test_anchor_token_is_the_identity_kind_one_and_the_record(self):
        anchor = bytes(range(CDC_ANCHOR_SIZE))
        token = cdc_anchor_token(IDENTITY, anchor)
        assert len(token) == CDC_TOKEN_SIZE
        assert token[:CDC_HISTORY_SIZE] == IDENTITY
        assert token[16] == 1
        assert token[17:] == anchor

    def test_a_buffer_of_the_wrong_size_is_refused_before_the_call(self):
        # The C ABI names each buffer's size and has no length parameter, so a
        # wrong-sized one can only be refused here.
        with pytest.raises(ValueError):
            cdc_origin_token(IDENTITY[:-1])
        with pytest.raises(TypeError):
            cdc_origin_token("not bytes")
        with pytest.raises(ValueError):
            cdc_anchor_token(IDENTITY, bytes(88))


class TestCdcBridge:
    def _enrolled(self, tmp_path):
        db = Database(tmp_path / "cdc.db", create=True, changefeed_retention="all")
        db.open()
        cdc_enroll(_handle(db), IDENTITY)
        return db

    def test_enroll_describes_a_fresh_history(self, tmp_path):
        _require_cdc()
        db = self._enrolled(tmp_path)
        try:
            with db.write() as txn:
                txn.create_node(labels=["N"])
                txn.commit()  # two changefeed events

            status = cdc_status(_handle(db))
            assert status.identity == IDENTITY
            assert status.boundary_tracking is True
            assert status.anchors is True
            assert status.certified_whole is True
            assert 1 <= status.retention_mode <= 4
            assert status.last_sequence == 2
            assert status.oldest_event >= 1
            assert status.floor >= 1
            # The 56-byte record: mode and three flags, four u64s, then the
            # identity as its last 16 bytes.
            assert CDC_STATUS_SIZE == 40 + CDC_HISTORY_SIZE
        finally:
            db.close()

    def test_read_returns_exactly_one_committed_transaction(self, tmp_path):
        _require_cdc()
        db = self._enrolled(tmp_path)
        try:
            with db.write() as txn:
                txn.create_node(labels=["N"], properties={"name": "first"})
                txn.commit()
            with db.write() as txn:
                txn.create_node(labels=["N"], properties={"name": "second"})
                txn.commit()

            first = cdc_read(_handle(db), cdc_origin_token(IDENTITY), 64, 4096)
            assert first.code == CDC_OK
            # 89 bytes of anchor, then the frames of one committed transaction.
            assert first.used == CDC_ANCHOR_SIZE + len(first.events)
            assert first.used > CDC_ANCHOR_SIZE
            assert len(first.anchor) == CDC_ANCHOR_SIZE
            sequence, op = struct.unpack_from("<QB", first.events, 0)
            assert sequence == 1
            assert op == 1  # node_insert carries no text field

            # The anchor just read is the next boundary: the second
            # transaction follows it.
            second = cdc_read(
                _handle(db), cdc_anchor_token(IDENTITY, first.anchor), 64, 4096
            )
            assert second.code == CDC_OK
            assert second.used > CDC_ANCHOR_SIZE

            # And the transaction after that is the validated tail.
            tail = cdc_read(
                _handle(db), cdc_anchor_token(IDENTITY, second.anchor), 64, 4096
            )
            assert tail.code == CDC_EMPTY
            assert tail.used == 0
            assert tail.events == b""
        finally:
            db.close()

    def test_anchor_lookup_and_audit(self, tmp_path):
        _require_cdc()
        db = self._enrolled(tmp_path)
        try:
            # No committed transaction yet: there is no anchor to hand back.
            assert cdc_anchor(_handle(db), 2**64 - 1) is None
            with db.write() as txn:
                txn.create_node(labels=["N"])
                txn.commit()

            anchor = cdc_anchor(_handle(db), 2**64 - 1)
            assert anchor is not None
            assert len(anchor) == CDC_ANCHOR_SIZE
            # version u8; first u64 LE; last u64 LE; count u64 LE; two digests.
            version, first, last, count = struct.unpack_from("<BQQQ", anchor, 0)
            assert version >= 1
            assert last >= first >= 1
            assert count >= 1

            # The retained chain is intact, so the audit agrees.
            cdc_audit(_handle(db))
            # A boundary the store certifies reads through.
            cdc_verify(_handle(db), cdc_origin_token(IDENTITY))
            cdc_verify(_handle(db), cdc_anchor_token(IDENTITY, anchor))

            assert cdc_trim(_handle(db)) == 0
        finally:
            db.close()

    def test_a_foreign_history_is_refused_rather_than_replaced(self, tmp_path):
        _require_cdc()
        db = self._enrolled(tmp_path)
        try:
            with pytest.raises(LatticeCdcError) as info:
                cdc_enroll(_handle(db), bytes(range(17, 33)))
            assert info.value.code != CDC_OK
        finally:
            db.close()

    def test_a_token_from_another_history_is_a_mismatch(self, tmp_path):
        _require_cdc()
        db = self._enrolled(tmp_path)
        try:
            with db.write() as txn:
                txn.create_node(labels=["N"])
                txn.commit()
            with pytest.raises(LatticeCdcError):
                cdc_verify(_handle(db), cdc_origin_token(bytes(range(17, 33))))
        finally:
            db.close()

    def test_a_trimmed_prefix_is_a_gap_not_a_boundary(self, tmp_path):
        _require_cdc()
        db = Database(tmp_path / "gap.db", create=True, changefeed_retention="last:2")
        db.open()
        try:
            cdc_enroll(_handle(db), IDENTITY)
            for _ in range(4):
                with db.write() as txn:
                    txn.create_node(labels=["N"])
                    txn.commit()
            cdc_trim(_handle(db))
            # The floor has moved past sequence 1, so the origin is no longer a
            # boundary this history can certify.
            with pytest.raises(LatticeCdcGapError):
                cdc_verify(_handle(db), cdc_origin_token(IDENTITY))
        finally:
            db.close()

    def test_trim_is_refused_while_a_write_transaction_is_open(self, tmp_path):
        _require_cdc()
        db = self._enrolled(tmp_path)
        try:
            with db.write() as txn:
                with pytest.raises(LatticeCdcBusyError):
                    cdc_trim(_handle(db))
                txn.rollback()
        finally:
            db.close()

    def test_a_library_without_the_bridge_is_refused(self, monkeypatch):
        _require_cdc()
        lib = get_lib()
        monkeypatch.setattr(lib, "_has_cdc_info_v1", False, raising=False)
        with pytest.raises(LatticeUnsupportedError):
            cdc_info()