//go:build lattice_cdc

package cgobridge

/*
#include "helpers.h"
*/
import "C"

import "unsafe"

// cdcBuffer allocates a zeroed byte buffer for a CDC call to write into. The
// caller owns it, exactly as the C ABI names its size.
func cdcBuffer(size uint64) []byte {
	return make([]byte, size)
}

// cdcBytes is the *C.uint8_t a C call writes a fixed-size record into.
func cdcBytes(buf []byte) *C.uint8_t {
	if len(buf) == 0 {
		return nil
	}
	return (*C.uint8_t)(unsafe.Pointer(&buf[0]))
}

// cdcCopy copies a fixed-size record the caller passes in into C memory, to be
// released with C.free. An empty slice copies nothing.
func cdcCopy(b []byte) unsafe.Pointer {
	if len(b) == 0 {
		return nil
	}
	return C.CBytes(b)
}

// CdcInfo returns the bridge's capability bits and the SHA-256 of the archived
// build-input manifest this library was built from, as 32 raw bytes. Probe it
// before any other CDC call: a library without the extension reports fewer
// than all seven bits (0x7f) and must not be used at all.
func (db *DB) CdcInfo() (uint64, []byte, error) {
	var bits C.uint64_t
	buildID := cdcBuffer(32)
	code := CdcResultCode(C.lattice_cdc_info_v1(&bits, cdcBytes(buildID)))
	if err := cdcResultFromCode(code); err != nil {
		return 0, nil, err
	}
	return uint64(bits), buildID, nil
}

// CdcEnroll assigns this database its durable 16-byte history identity and
// enables boundary tracking and anchors. The same completed identity is
// idempotent; a foreign one is refused rather than replaced.
func (db *DB) CdcEnroll(history []byte) error {
	if len(history) != 16 {
		return cdcResultFromCode(CdcResultArgument)
	}
	historyPtr := cdcCopy(history)
	defer C.free(historyPtr)
	return cdcResultFromCode(CdcResultCode(C.lattice_cdc_enroll_v1(db.ptr, (*C.uint8_t)(historyPtr))))
}

// CdcStatus copies the bridge's 56-byte view of this history into a buffer the
// caller owns. A database that is off or unenrolled is described, not failed.
func (db *DB) CdcStatus() (CdcResultCode, []byte, error) {
	status := cdcBuffer(56)
	code := CdcResultCode(C.lattice_cdc_status_v1(db.ptr, cdcBytes(status)))
	if err := cdcResultFromCode(code); err != nil {
		return code, nil, err
	}
	return code, status, nil
}

// CdcAnchor copies the greatest retained anchor at or before atOrBefore
// (math.MaxUint64 for the latest) into a caller-owned 89-byte record. The
// returned code is CdcResultNone when there is none; anything else is an error.
func (db *DB) CdcAnchor(atOrBefore uint64) (CdcResultCode, []byte, error) {
	anchor := cdcBuffer(89)
	code := CdcResultCode(C.lattice_cdc_anchor_v1(db.ptr, C.uint64_t(atOrBefore), cdcBytes(anchor)))
	if err := cdcResultFromCode(code); err != nil {
		return code, nil, err
	}
	return code, anchor, nil
}

// CdcAudit audits the retained anchor chain: coverage, predecessor links, event
// recomputation, genesis, and any unanchored prefix. Diagnostic and
// O(retained history): never call it per poll.
func (db *DB) CdcAudit() error {
	return cdcResultFromCode(CdcResultCode(C.lattice_cdc_audit_v1(db.ptr)))
}

// CdcVerify checks a 106-byte token against this history and reads nothing. A
// valid tail verifies successfully; only read returns EMPTY.
func (db *DB) CdcVerify(token []byte) error {
	if len(token) != 106 {
		return cdcResultFromCode(CdcResultArgument)
	}
	tokenPtr := cdcCopy(token)
	defer C.free(tokenPtr)
	return cdcResultFromCode(CdcResultCode(C.lattice_cdc_verify_v1(db.ptr, (*C.uint8_t)(tokenPtr))))
}

// CdcRead reads one complete committed transaction after the verified boundary
// into dst, which the caller owns, and reports the exact bytes written. The
// returned code is CdcResultEmpty at a validated tail; anything else is an
// error, and on any error nothing is written.
func (db *DB) CdcRead(token []byte, maxEvents, capacity uint64, dst []byte) (CdcResultCode, uint64, error) {
	if len(token) != 106 || capacity > uint64(len(dst)) {
		return CdcResultArgument, 0, cdcResultFromCode(CdcResultArgument)
	}
	tokenPtr := cdcCopy(token)
	defer C.free(tokenPtr)
	var used C.uint64_t
	code := CdcResultCode(C.lattice_cdc_read_v1(
		db.ptr,
		(*C.uint8_t)(tokenPtr),
		C.uint64_t(maxEvents),
		cdcBytes(dst),
		C.uint64_t(capacity),
		&used,
	))
	if err := cdcResultFromCode(code); err != nil {
		return code, 0, err
	}
	return code, uint64(used), nil
}

// CdcTrim applies the retention policy in full now and reports how many events
// went. Same storage behavior as ChangefeedTrim.
func (db *DB) CdcTrim() (uint64, error) {
	var removed C.uint64_t
	code := CdcResultCode(C.lattice_cdc_trim_v1(db.ptr, &removed))
	if err := cdcResultFromCode(code); err != nil {
		return 0, err
	}
	return uint64(removed), nil
}
