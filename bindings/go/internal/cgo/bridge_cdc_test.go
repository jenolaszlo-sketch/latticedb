//go:build lattice_cdc

package cgobridge

import (
	"encoding/hex"
	"os"
	"testing"
)

func TestManagedCdcBuildID(t *testing.T) {
	bits, id, err := (&DB{}).CdcInfo()
	if err != nil {
		t.Fatal(err)
	}
	if bits != 0x7f || len(id) != 32 {
		t.Fatalf("unexpected CDC capabilities or ID length: %x %d", bits, len(id))
	}
	if expected := os.Getenv("LATTICE_CDC_EXPECTED_BUILD_ID"); expected != "" && hex.EncodeToString(id) != expected {
		t.Fatalf("loaded CDC build ID %x; expected %s", id, expected)
	}
}
