# 05 — Static and Binary ABI Compatibility (NIA-D11)

## §1 — Static ABI comparison (baseline `684fd053` vs candidate `461d4e5`)

### Header declaration surface

- Comment-stripped `include/lattice.h` content (comments removed, whitespace normalized):
  **byte-identical** between baseline and candidate. This proves at the strongest available
  level that no `typedef`, struct field, enum value, macro, prototype or declaration changed —
  the entire header delta is comment text.
- Function-declaration extraction (comment-stripped, sorted, unique): **123 declarations in
  both** revisions; `Compare-Object` → identical sets. The eight CDC exports are among them,
  with names and parameter shapes exactly as declared.

### The eight public CDC exports (inventory from the verified header, not from memory)

```c
int32_t lattice_cdc_info_v1(uint64_t* bits, uint8_t build_id[32]);
int32_t lattice_cdc_enroll_v1(lattice_database* db, const uint8_t history[16]);
int32_t lattice_cdc_status_v1(lattice_database* db, uint8_t status[56]);
int32_t lattice_cdc_anchor_v1(lattice_database* db, uint64_t at_or_before, uint8_t anchor[89]);
int32_t lattice_cdc_audit_v1(lattice_database* db);
int32_t lattice_cdc_verify_v1(lattice_database* db, const uint8_t token[106]);
int32_t lattice_cdc_read_v1(lattice_database* db, const uint8_t token[106],
                            uint64_t max_events, uint8_t* dst,
                            uint64_t capacity, uint64_t* used);
int32_t lattice_cdc_trim_v1(lattice_database* db, uint64_t* removed);
```

Export gating: the eight `@export`s in `src/api/c_api.zig` are under the `managed_cdc` build
profile (comptime-verified); the candidate diff touched none of them.

### Signatures, conventions, constants

- Every CDC export remains `callconv(.c) i32` — the diff touched no signature line.
- `CdcResult` enum (internal mirror of the public table): untouched; numeric identities
  0,1,2,-1…-16 unchanged (diff-verified; run-time-asserted by NW-10).
- `lattice_open_options_v5` and all public structures: untouched (comment-stripped identity
  above). The C layout witness `tests/g01_abi_layout.c` (offsets/sizes; compiled with
  `-Werror=incompatible-pointer-types`) passed in every hosted native job of both runs.
- Calling conventions, visibility and linkage declarations: untouched.

**Static ABI conclusion: preserved.** No symbol, signature, convention, layout, alignment,
constant or visibility change between baseline and candidate.

## §2 — Binary-level verification (independent container parsing)

An independent verifier (`witness/verify_exports.py`, committed) parses PE, ELF and Mach-O
containers from bytes — no library toolchain involved — and checks the complete public CDC
export inventory in each binary:

| Binary | Container | Symbols | 8 CDC exports | Result |
|---|---|---|---|---|
| win-x64 local baseline build (`684fd053`) | PE32+ x86-64 | 124 | present | **OK** |
| win-x64 local candidate build (`461d4e5`) | PE32+ x86-64 | 124 | present | **OK** |
| win-x64 hosted candidate artifact (run `51017105375`, `3bc86ebd…`) | PE32+ x86-64 | 124 | present | **OK** |
| win-x64 export-set equality: local baseline == local candidate | — | — | — | **identical** |
| win-x64 CDC export sets: local candidate == hosted candidate | — | — | — | **identical** |
| linux-x64 hosted candidate artifact (run `51017105375`, `4c29bb21…`) | ELF64 x86-64 `.dynsym` | 123 | present | **OK** |
| osx-arm64 hosted candidate artifact (run `51017105375`, `9f2d33ee…`) | Mach-O arm64 symtab (underscore-stripped) | 123 | present | **OK** |

(`logs/binary-export-verification.log`.) The win-x64 images carry 124 named exports versus the
header's 123 declarations; the extra name is `_DllMainCRTStartup` (identified here by set
difference), the standard PE CRT entry point, present identically in the baseline, the candidate
and the hosted artifact — a stable platform-standard image-level export, not a candidate
introduction, and the baseline==candidate set equality is the compatibility-relevant fact.
The osx dylib carries its export surface in the symbol table under the Mach-O underscore
convention; resolution was proved executably by the hosted osx C ABI binary linking and
calling all eight exports through this dylib.

Machine-format verification (independent of the harness): the verifier also checks each
container's architecture (PE machine 0x8664, ELF64 x86-64, Mach-O CPU_TYPE_ARM64), so each
platform artifact is confirmed to be a binary for its declared platform.

### Behavioural versus binary compatibility (commission §9.3)

| Dimension | Disposition | Basis |
|---|---|---|
| **ABI compatibility** | **Preserved** | static identity (§1) + binary export identity across baseline/candidate and across local/hosted builds (§2) |
| **Source compatibility** | **Established** | identical declaration surface; any consumer compiling against the baseline header compiles against the candidate (comment-only delta) |
| **Behavioural change** | **Identified and characterized** | exactly one: enrollment on an unsupported durable-storage configuration returns UNSUPPORTED (-2) where the baseline returned PROTOCOL (-16); supported outcomes unchanged (executable differential: 8 identity checks differ, 261 identical) |
| **Managed adoption** | **Withheld** | AD-2 characterization independently confirmed (`11-managed-impact-adoption.md`); the -16 → -2 change remains visible in the disposition |

Per the commission's instruction, identical binary hashes across differing toolchains/hosts
are **not** required for ABI compatibility. Observed for the record: this commission's local
win-x64 candidate build is byte-distinct from the hosted win-x64 artifact (same size
3,680,256; same build inputs; same embedded build-id; different binary hash — cross-host
reproducibility is outside the qualification scope and is recorded as observation OBS-IA-1).
The embedded build-id (SHA-256 of the build-input manifest) binds both binaries to the same
verified source revision and build inputs, and each was exercised with its own runtime
artifact-identity assertion.