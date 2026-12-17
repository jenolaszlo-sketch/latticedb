//go:build !lattice_cdc

package cgobridge

// Keep the legacy binding linkable when the optional native bridge isn't
// present. The CDC build selects the linked declarations with lattice_cdc.

func (db *DB) CdcInfo() (uint64, []byte, error) {
	return 0, nil, cdcResultFromCode(CdcResultUnsupported)
}

func (db *DB) CdcEnroll([]byte) error {
	return cdcResultFromCode(CdcResultUnsupported)
}

func (db *DB) CdcStatus() (CdcResultCode, []byte, error) {
	return CdcResultUnsupported, nil, cdcResultFromCode(CdcResultUnsupported)
}

func (db *DB) CdcAnchor(uint64) (CdcResultCode, []byte, error) {
	return CdcResultUnsupported, nil, cdcResultFromCode(CdcResultUnsupported)
}

func (db *DB) CdcAudit() error {
	return cdcResultFromCode(CdcResultUnsupported)
}

func (db *DB) CdcVerify([]byte) error {
	return cdcResultFromCode(CdcResultUnsupported)
}

func (db *DB) CdcRead([]byte, uint64, uint64, []byte) (CdcResultCode, uint64, error) {
	return CdcResultUnsupported, 0, cdcResultFromCode(CdcResultUnsupported)
}

func (db *DB) CdcTrim() (uint64, error) {
	return 0, cdcResultFromCode(CdcResultUnsupported)
}
