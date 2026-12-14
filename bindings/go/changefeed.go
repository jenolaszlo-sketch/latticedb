package latticedb

import (
	"encoding/binary"
	"errors"
	"fmt"
	"math"
	"strconv"
	"strings"

	cgobridge "github.com/jeffhajewski/latticedb/bindings/go/internal/cgo"
)

// ChangefeedStatus is the changefeed's retention policy and the events it
// holds.
type ChangefeedStatus struct {
	// Retention is the policy in force, in the form
	// OpenOptions.ChangefeedRetention takes: "all", "off", "last:<events>" or
	// "age:<duration>".
	Retention string
	// OldestSequence is the oldest event held, 0 when the changefeed holds
	// none.
	OldestSequence uint64
	// LastSequence is the last sequence handed to an event, 0 if none ever
	// was.
	LastSequence uint64
}

// ErrChangesTrimmed matches (with errors.Is) the error Changes returns when
// the changefeed no longer holds the events after the position read from:
// its retention policy, or a trim, dropped them, so the reader has missed
// changes. Reading from afterSequence 0 starts at the oldest event held.
// Like every *Error, it matches by code, here ErrorNotFound.
var ErrChangesTrimmed = &Error{Code: ErrorNotFound, Message: "changefeed events dropped"}

// lattice_changefeed_retention values.
const (
	changefeedRetentionDefault uint8 = 0
	changefeedRetentionAll     uint8 = 1
	changefeedRetentionLast    uint8 = 2
	changefeedRetentionAge     uint8 = 3
	changefeedRetentionOff     uint8 = 4
)

// Duration suffixes of an "age:" policy, "ms" first so it is not read as "s".
var durationUnits = []struct {
	suffix string
	ms     uint64
}{
	{"ms", 1},
	{"s", 1000},
	{"m", 60 * 1000},
	{"h", 60 * 60 * 1000},
	{"d", 24 * 60 * 60 * 1000},
}

func allDigits(s string) bool {
	if s == "" {
		return false
	}
	for _, c := range s {
		if c < '0' || c > '9' {
			return false
		}
	}
	return true
}

// changefeedRetentionCode turns a policy such as "last:1000" into the C API's
// mode and value.
func changefeedRetentionCode(policy string) (uint8, uint64, error) {
	switch {
	case policy == "":
		return changefeedRetentionDefault, 0, nil
	case strings.EqualFold(policy, "all"):
		return changefeedRetentionAll, 0, nil
	case strings.EqualFold(policy, "off"):
		return changefeedRetentionOff, 0, nil
	case strings.HasPrefix(policy, "last:"):
		digits := policy[len("last:"):]
		if allDigits(digits) {
			if n, err := strconv.ParseUint(digits, 10, 64); err == nil && n > 0 {
				return changefeedRetentionLast, n, nil
			}
		}
	case strings.HasPrefix(policy, "age:"):
		text := policy[len("age:"):]
		for _, unit := range durationUnits {
			number := strings.TrimSuffix(text, unit.suffix)
			if number == text || !allDigits(number) {
				continue
			}
			n, err := strconv.ParseUint(number, 10, 64)
			if err == nil && n > 0 && n <= math.MaxUint64/unit.ms {
				return changefeedRetentionAge, n * unit.ms, nil
			}
			break
		}
	}
	return 0, 0, &Error{Code: ErrorInvalidArg, Message: fmt.Sprintf(
		"ChangefeedRetention must be \"all\", \"off\", \"last:<events>\" or \"age:<duration>\" "+
			"(such as \"age:7d\", \"age:12h\", \"age:500ms\"), not %q", policy)}
}

func changefeedRetentionText(mode uint8, value uint64) string {
	switch mode {
	case changefeedRetentionOff:
		return "off"
	case changefeedRetentionLast:
		return fmt.Sprintf("last:%d", value)
	case changefeedRetentionAge:
		for i := len(durationUnits) - 1; i >= 1; i-- {
			if value%durationUnits[i].ms == 0 {
				return fmt.Sprintf("age:%d%s", value/durationUnits[i].ms, durationUnits[i].suffix)
			}
		}
		return fmt.Sprintf("age:%dms", value)
	default:
		return "all"
	}
}

// ============================================================================
// The versioned CDC bridge: lattice_cdc_*_v1.
//
// The changefeed's generic stream never establishes completeness: its
// sequences are not transaction boundaries, and a reader cannot tell a cut
// transaction from a whole one. The eight calls below expose exactly one
// complete committed transaction per read, with a certificate a caller can
// verify independently of this library. They add no handle type and no heap
// handle of their own: every output is written into a caller-owned buffer and
// nothing is retained after the call returns.
// ============================================================================

// CdcResultCode is the bridge's result-code domain, separate from ErrorCode:
// a CDC call reports what it learned about the change feed, not a file error.
type CdcResultCode int

const (
	CdcResultOK           CdcResultCode = CdcResultCode(cgobridge.CdcResultOK)
	CdcResultEmpty        CdcResultCode = CdcResultCode(cgobridge.CdcResultEmpty)
	CdcResultNone         CdcResultCode = CdcResultCode(cgobridge.CdcResultNone)
	CdcResultArgument     CdcResultCode = CdcResultCode(cgobridge.CdcResultArgument)
	CdcResultUnsupported  CdcResultCode = CdcResultCode(cgobridge.CdcResultUnsupported)
	CdcResultDisabled     CdcResultCode = CdcResultCode(cgobridge.CdcResultDisabled)
	CdcResultUnenrolled   CdcResultCode = CdcResultCode(cgobridge.CdcResultUnenrolled)
	CdcResultGap          CdcResultCode = CdcResultCode(cgobridge.CdcResultGap)
	CdcResultPosition     CdcResultCode = CdcResultCode(cgobridge.CdcResultPosition)
	CdcResultSize         CdcResultCode = CdcResultCode(cgobridge.CdcResultSize)
	CdcResultMissingAnchor CdcResultCode = CdcResultCode(cgobridge.CdcResultMissingAnchor)
	CdcResultMismatch     CdcResultCode = CdcResultCode(cgobridge.CdcResultMismatch)
	CdcResultHistory      CdcResultCode = CdcResultCode(cgobridge.CdcResultHistory)
	CdcResultCorrupt      CdcResultCode = CdcResultCode(cgobridge.CdcResultCorrupt)
	CdcResultBusy         CdcResultCode = CdcResultCode(cgobridge.CdcResultBusy)
	CdcResultReadOnly     CdcResultCode = CdcResultCode(cgobridge.CdcResultReadOnly)
	CdcResultIO           CdcResultCode = CdcResultCode(cgobridge.CdcResultIO)
	CdcResultMemory       CdcResultCode = CdcResultCode(cgobridge.CdcResultMemory)
	CdcResultProtocol     CdcResultCode = CdcResultCode(cgobridge.CdcResultProtocol)
)

// CdcResultError reports a CDC bridge result other than OK, EMPTY or NONE. It
// matches (with errors.Is) by code, as every *Error does.
type CdcResultError struct {
	Code    CdcResultCode
	Message string
}

func (e *CdcResultError) Error() string {
	return e.Message
}

func (e *CdcResultError) Is(target error) bool {
	other, ok := target.(*CdcResultError)
	return ok && e.Code == other.Code
}

// One sentinel per result code, so a caller can match a specific code without
// naming every code it does not care about.
var (
	ErrCdcArgument     = &CdcResultError{Code: CdcResultArgument, Message: "cdc bridge: ARGUMENT"}
	ErrCdcUnsupported  = &CdcResultError{Code: CdcResultUnsupported, Message: "cdc bridge: UNSUPPORTED"}
	ErrCdcDisabled     = &CdcResultError{Code: CdcResultDisabled, Message: "cdc bridge: DISABLED (retention off)"}
	ErrCdcUnenrolled   = &CdcResultError{Code: CdcResultUnenrolled, Message: "cdc bridge: UNENROLLED"}
	ErrCdcGap          = &CdcResultError{Code: CdcResultGap, Message: "cdc bridge: GAP"}
	ErrCdcPosition     = &CdcResultError{Code: CdcResultPosition, Message: "cdc bridge: POSITION"}
	ErrCdcSize         = &CdcResultError{Code: CdcResultSize, Message: "cdc bridge: SIZE"}
	ErrCdcMissingAnchor = &CdcResultError{Code: CdcResultMissingAnchor, Message: "cdc bridge: MISSING_ANCHOR"}
	ErrCdcMismatch     = &CdcResultError{Code: CdcResultMismatch, Message: "cdc bridge: MISMATCH"}
	ErrCdcHistory      = &CdcResultError{Code: CdcResultHistory, Message: "cdc bridge: HISTORY"}
	ErrCdcCorrupt      = &CdcResultError{Code: CdcResultCorrupt, Message: "cdc bridge: CORRUPT"}
	ErrCdcBusy         = &CdcResultError{Code: CdcResultBusy, Message: "cdc bridge: BUSY"}
	ErrCdcReadOnly     = &CdcResultError{Code: CdcResultReadOnly, Message: "cdc bridge: READ_ONLY"}
	ErrCdcIO           = &CdcResultError{Code: CdcResultIO, Message: "cdc bridge: IO"}
	ErrCdcMemory       = &CdcResultError{Code: CdcResultMemory, Message: "cdc bridge: MEMORY"}
	ErrCdcProtocol     = &CdcResultError{Code: CdcResultProtocol, Message: "cdc bridge: PROTOCOL"}
)

// cdcResult converts a bridge result into the public error domain. EMPTY and
// NONE are ordinary outcomes rather than failures, so they arrive here as nil.
func cdcResult(err error) error {
	var res *cgobridge.CdcResultError
	if errors.As(err, &res) {
		return &CdcResultError{Code: CdcResultCode(res.Code), Message: res.Message}
	}
	return wrapError(err)
}

// Bits 0..6 of the capability word lattice_cdc_info_v1 reports, the v1 set.
// High bits are reserved and never set by a conforming implementation.
const (
	CdcCapEnrollmentAndIdentity uint64 = 1 << 0
	CdcCapStatus                uint64 = 1 << 1
	CdcCapAnchorLookup          uint64 = 1 << 2
	CdcCapAuditAndVerify        uint64 = 1 << 3
	CdcCapVerifiedRead          uint64 = 1 << 4
	CdcCapTrim                  uint64 = 1 << 5
	CdcCapAnchorDigestV2        uint64 = 1 << 6
	CdcCapAllV1                 uint64 = (1 << 7) - 1
)

// Wire sizes the C ABI fixes, in bytes.
const (
	CdcHistorySize  = 16
	CdcBuildIDSize  = 32
	CdcStatusSize   = 56
	CdcAnchorSize   = 89
	CdcTokenSize    = 106
)

// Byte offsets of the 56-byte status record lattice_cdc_status_v1 writes.
const (
	cdcStatusRetentionMode  = 0
	cdcStatusBoundary       = 1
	cdcStatusAnchors        = 2
	cdcStatusCertified      = 3
	cdcStatusRetentionValue = 8
	cdcStatusFloor          = 16
	cdcStatusOldestEvent    = 24
	cdcStatusLastSequence   = 32
	cdcStatusIdentity       = 40
)

// Byte offsets of the 89-byte v2 anchor record.
const (
	cdcAnchorVersion    = 0
	cdcAnchorFirst      = 1
	cdcAnchorLast       = 9
	cdcAnchorCount      = 17
	cdcAnchorPrevDigest = 25
	cdcAnchorDigest     = 57
)

// Byte offsets of the 106-byte token: the identity, one kind byte, the record.
const (
	cdcTokenHistory = 0
	cdcTokenKind    = 16
	cdcTokenAnchor  = 17
)

// A token's kind byte.
const (
	CdcTokenOrigin      uint8 = 0
	CdcTokenExactAnchor uint8 = 1
)

// lattice_cdc_read_v1's documented bounds. A transaction that does not fit is
// reported as CdcResultSize with the cursor unchanged, never truncated.
const (
	CdcMaxEventsMin  = 1
	CdcMaxEventsMax  = 65536
	CdcCapacityMin   = 128
	CdcCapacityMax   = 67108864
)

// cdcU64 reads a little-endian u64 out of a wire record.
func cdcU64(raw []byte, offset int) uint64 {
	return binary.LittleEndian.Uint64(raw[offset:])
}

// CdcToken is the 106-byte boundary a caller hands back: a 16-byte history
// identity, one kind byte and the 89-byte anchor record, zeros for an origin
// token. It is a native boundary only: identity, enrollment, retention and
// position are all checked against it, and a nonzero position must match the
// stored anchor exactly, its range and all 89 bytes. A predecessor-only lookup
// is never accepted, and UINT64_MAX is not a position.
type CdcToken struct {
	History [CdcHistorySize]byte
	Kind    uint8
	Anchor  [CdcAnchorSize]byte
}

// Bytes returns the token's 106-byte wire form.
func (t CdcToken) Bytes() []byte {
	out := make([]byte, CdcTokenSize)
	copy(out[cdcTokenHistory:cdcTokenHistory+CdcHistorySize], t.History[:])
	out[cdcTokenKind] = t.Kind
	copy(out[cdcTokenAnchor:cdcTokenAnchor+CdcAnchorSize], t.Anchor[:])
	return out
}

// OriginToken builds the origin token for a history identity: kind 0 with 89
// zero bytes, reading from the beginning of retained history.
func OriginToken(history []byte) (CdcToken, error) {
	return anchorTokenWith(history, CdcTokenOrigin, make([]byte, CdcAnchorSize))
}

// AnchorToken builds an exact-anchor token from an identity and the 89-byte
// record CdcAnchor returned. A token is checked against the stored anchor
// exactly, so a record from anywhere else is refused rather than guessed at.
func AnchorToken(history, anchor []byte) (CdcToken, error) {
	return anchorTokenWith(history, CdcTokenExactAnchor, anchor)
}

func anchorTokenWith(history []byte, kind uint8, anchor []byte) (CdcToken, error) {
	var token CdcToken
	if len(history) != CdcHistorySize {
		return token, fmt.Errorf("history identity must be exactly %d bytes, not %d", CdcHistorySize, len(history))
	}
	if len(anchor) != CdcAnchorSize {
		return token, fmt.Errorf("anchor must be exactly %d bytes, not %d", CdcAnchorSize, len(anchor))
	}
	copy(token.History[:], history)
	token.Kind = kind
	copy(token.Anchor[:], anchor)
	return token, nil
}

// CdcAnchorRecord is the v2 anchor record, decoded.
type CdcAnchorRecord struct {
	Version        uint8
	First          uint64
	Last           uint64
	Count          uint64
	PreviousDigest [32]byte
	Digest         [32]byte
}

// decodeCdcAnchor decodes the 89-byte record lattice_cdc_anchor_v1 wrote.
func decodeCdcAnchor(raw []byte) CdcAnchorRecord {
	var record CdcAnchorRecord
	if len(raw) < CdcAnchorSize {
		return record
	}
	record.Version = raw[cdcAnchorVersion]
	record.First = cdcU64(raw, cdcAnchorFirst)
	record.Last = cdcU64(raw, cdcAnchorLast)
	record.Count = cdcU64(raw, cdcAnchorCount)
	copy(record.PreviousDigest[:], raw[cdcAnchorPrevDigest:cdcAnchorPrevDigest+32])
	copy(record.Digest[:], raw[cdcAnchorDigest:cdcAnchorDigest+32])
	return record
}

// CdcStatus is the bridge's view of a history. A database that is off or
// unenrolled is described rather than failed, so an unenrolled history reads
// as a zero identity.
type CdcStatus struct {
	// RetentionMode is 1 all, 2 last, 3 age, 4 off.
	RetentionMode uint8
	// BoundaryTracking is whether boundary tracking is enrolled.
	BoundaryTracking bool
	// Anchors is whether anchors are enrolled.
	Anchors bool
	// CertifiedWhole is whether retained history is certified whole from the
	// floor.
	CertifiedWhole bool
	// RetentionValue is the events, or the milliseconds, the mode keeps.
	RetentionValue uint64
	// Floor is the logical floor of the retained history.
	Floor uint64
	// OldestEvent is the oldest event held, or 0.
	OldestEvent uint64
	// LastSequence is the last sequence assigned, or 0.
	LastSequence uint64
	// Identity is the 16-byte history identity, zeros when unenrolled.
	Identity [CdcHistorySize]byte
}

// decodeCdcStatus decodes the 56-byte record lattice_cdc_status_v1 wrote.
func decodeCdcStatus(raw []byte) CdcStatus {
	var status CdcStatus
	if len(raw) < CdcStatusSize {
		return status
	}
	status.RetentionMode = raw[cdcStatusRetentionMode]
	status.BoundaryTracking = raw[cdcStatusBoundary] != 0
	status.Anchors = raw[cdcStatusAnchors] != 0
	status.CertifiedWhole = raw[cdcStatusCertified] != 0
	status.RetentionValue = cdcU64(raw, cdcStatusRetentionValue)
	status.Floor = cdcU64(raw, cdcStatusFloor)
	status.OldestEvent = cdcU64(raw, cdcStatusOldestEvent)
	status.LastSequence = cdcU64(raw, cdcStatusLastSequence)
	copy(status.Identity[:], raw[cdcStatusIdentity:cdcStatusIdentity+CdcHistorySize])
	return status
}

// CdcReadResult is what a verified read wrote. Code is CdcResultOK when one
// complete committed transaction follows the anchor, and CdcResultEmpty at a
// validated tail. On any result other than OK the library consumes no output,
// so Events is empty and Used is 0.
type CdcReadResult struct {
	Code CdcResultCode
	// Anchor is the 89-byte record that preceded the transaction.
	Anchor [CdcAnchorSize]byte
	// Events is the frame bytes of the one complete committed transaction.
	Events []byte
	// Used is the exact number of bytes the C call wrote.
	Used uint64
}

// CdcInfo probes the versioned CDC bridge: the v1 capability bits and the
// SHA-256 of the archived build-input manifest this library was built from, as
// 32 raw bytes. Probe it before any other CDC call: a library without the
// extension reports fewer than all seven bits (CdcCapAllV1) and must not be
// used at all.
//
// Result codes: CdcResultOK. The call reports no failure of its own.
func (db *DB) CdcInfo() (uint64, []byte, error) {
	if db == nil || db.raw == nil {
		return 0, nil, ErrDatabaseClosed
	}
	bits, buildID, err := db.raw.CdcInfo()
	if err != nil {
		return 0, nil, cdcResult(err)
	}
	return bits, buildID, nil
}

// CdcEnroll enrolls this database for the CDC bridge: assign its durable
// 16-byte history identity, then enable boundary tracking and anchors. The
// identity is what an anchor means across a reopen, a restore or a clone, and
// what a caller's token must match. The same completed identity is idempotent;
// a foreign identity is refused rather than replaced.
//
// Result codes: CdcResultOK, and CdcResultGap when a retained prefix may begin
// mid-transaction and must be reconciled from a trusted snapshot instead. A
// database that is not writable is CdcResultReadOnly, one that is not quiescent
// is CdcResultBusy, and one already enrolled with a foreign identity is
// CdcResultMismatch: refused rather than replaced.
func (db *DB) CdcEnroll(history []byte) error {
	if db == nil || db.raw == nil {
		return ErrDatabaseClosed
	}
	if len(history) != CdcHistorySize {
		return fmt.Errorf("history identity must be exactly %d bytes, not %d", CdcHistorySize, len(history))
	}
	return cdcResult(db.raw.CdcEnroll(history))
}

// CdcStatus reports the bridge's view of this history. A database that is off
// or unenrolled is described, not failed.
//
// Result codes: CdcResultOK.
func (db *DB) CdcStatus() (CdcStatus, error) {
	if db == nil || db.raw == nil {
		return CdcStatus{}, ErrDatabaseClosed
	}
	_, raw, err := db.raw.CdcStatus()
	if err != nil {
		return CdcStatus{}, cdcResult(err)
	}
	return decodeCdcStatus(raw), nil
}

// CdcAnchor copies the greatest retained anchor at or before atOrBefore
// (math.MaxUint64 for the latest) as the v2 record. The returned code is
// CdcResultNone when there is none, and the zero record comes with it.
//
// Result codes: CdcResultOK, CdcResultNone (no anchor at or before the
// position), CdcResultGap when the position is below the retained floor, and
// CdcResultUnenrolled on a history without boundary tracking or anchors yet.
func (db *DB) CdcAnchor(atOrBefore uint64) (CdcAnchorRecord, CdcResultCode, error) {
	if db == nil || db.raw == nil {
		return CdcAnchorRecord{}, CdcResultArgument, ErrDatabaseClosed
	}
	code, raw, err := db.raw.CdcAnchor(atOrBefore)
	if err != nil {
		return CdcAnchorRecord{}, CdcResultCode(code), cdcResult(err)
	}
	return decodeCdcAnchor(raw), CdcResultCode(code), nil
}

// CdcAudit audits the retained anchor chain: coverage, predecessor links, event
// recomputation, genesis, and any unanchored prefix. Diagnostic and O(retained
// history): never call it per poll.
//
// Result codes: CdcResultOK, CdcResultGap when a cut is attributable to
// retention, CdcResultCorrupt otherwise, and CdcResultUnenrolled on a history
// without anchors.
func (db *DB) CdcAudit() error {
	if db == nil || db.raw == nil {
		return ErrDatabaseClosed
	}
	return cdcResult(db.raw.CdcAudit())
}

// CdcVerify verifies a caller's token against this history and returns without
// reading. Identity, enrollment, retention and position are all checked, and a
// nonzero position must match the stored anchor exactly, recomputed from stored
// events. UINT64_MAX is not a position; use CdcAnchor to obtain one.
//
// Result codes: CdcResultOK, CdcResultEmpty when the boundary verifies but no
// transaction follows it, as an origin boundary on an empty enrolled history
// does, and the code for whatever the check found: CdcResultUnenrolled,
// CdcResultGap, CdcResultMissingAnchor, CdcResultMismatch and the rest.
func (db *DB) CdcVerify(token CdcToken) error {
	if db == nil || db.raw == nil {
		return ErrDatabaseClosed
	}
	return cdcResult(db.raw.CdcVerify(token.Bytes()))
}

// CdcRead reads one complete committed transaction after the verified
// boundary, preceded by its 89-byte anchor, into a buffer this allocates with
// exactly capacity bytes. maxEvents must be 1..65536 and capacity
// 128..67108864, and outside those bounds the bridge reports
// CdcResultSize, exactly as it does for a transaction that does not fit: the
// cursor is unchanged and nothing is truncated.
//
// Result codes: CdcResultOK, CdcResultEmpty (only at a validated tail),
// CdcResultSize, and the codes CdcVerify reports for the token.
func (db *DB) CdcRead(token CdcToken, maxEvents, capacity uint64) (CdcReadResult, error) {
	if db == nil || db.raw == nil {
		return CdcReadResult{}, ErrDatabaseClosed
	}
	if maxEvents < CdcMaxEventsMin || maxEvents > CdcMaxEventsMax {
		return CdcReadResult{}, &CdcResultError{Code: CdcResultSize,
			Message: fmt.Sprintf("cdc bridge: maxEvents must be %d..%d, not %d", CdcMaxEventsMin, CdcMaxEventsMax, maxEvents)}
	}
	if capacity < CdcCapacityMin || capacity > CdcCapacityMax {
		return CdcReadResult{}, &CdcResultError{Code: CdcResultSize,
			Message: fmt.Sprintf("cdc bridge: capacity must be %d..%d bytes, not %d", CdcCapacityMin, CdcCapacityMax, capacity)}
	}
	dst := make([]byte, capacity)
	code, used, err := db.raw.CdcRead(token.Bytes(), maxEvents, capacity, dst)
	if err != nil {
		return CdcReadResult{}, cdcResult(err)
	}
	result := CdcReadResult{Code: CdcResultCode(code), Used: used}
	if code != cgobridge.CdcResultOK || used < CdcAnchorSize {
		// Nothing was written, so the caller reads nothing.
		return result, nil
	}
	copy(result.Anchor[:], dst[:CdcAnchorSize])
	result.Events = dst[CdcAnchorSize:used]
	return result, nil
}

// CdcTrim applies the retention policy in full now and reports how many events
// went. Same storage behavior as TrimChangefeed.
//
// Result codes: CdcResultOK, CdcResultBusy while a write transaction is open,
// and the code for a history that is off (CdcResultDisabled) or unenrolled
// (CdcResultUnenrolled).
func (db *DB) CdcTrim() (uint64, error) {
	if db == nil || db.raw == nil {
		return 0, ErrDatabaseClosed
	}
	removed, err := db.raw.CdcTrim()
	if err != nil {
		return 0, cdcResult(err)
	}
	return removed, nil
}
