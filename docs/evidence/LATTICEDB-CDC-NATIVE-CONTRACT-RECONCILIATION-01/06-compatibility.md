# 06 — ABI and Behavioural Compatibility, Managed Boundary Impact (NCRC-D17, D18, D19, D20)

## §1 — NCRC-D17: Public ABI compatibility analysis

The corrected candidate (`461d4e5`) is compared against the qualified S01/G01 baseline
(`684fd053`).

| Compatibility dimension | Assessment | Evidence |
|---|---|---|
| Exported symbols | **Preserved.** The eight `lattice_cdc_*_v1` exports and every other `lattice_*` export are unchanged. No symbol added or removed. | The harness `probe()`/`verify_asset()` enumerates every header declaration and requires each to be present in the built library; this passed in the linux and win native jobs (`managed-safe-abi.json` `exports` == `exports_from_header()`). The C layout witness `tests/g01_abi_layout.c` compiled in every native job (`c-layout: passed`). |
| Function signatures | **Unchanged.** No parameter list, return type or `callconv(.c)` altered. | Source diff: `c_api.zig` change is one `switch` arm inside `lattice_cdc_enroll_v1`; the signature line is untouched. `lattice.h` change is comment-only. |
| Calling conventions | **Compatible.** All CDC exports remain `callconv(.c)`. | Source unchanged. |
| Public structures | **Layout and alignment preserved.** No `typedef`, struct field, enum value or macro changed. | `lattice.h` additions are entirely inside `/* ... */` comments; `g01_abi_layout.c` (offsets/sizes of `lattice_open_options_v5` and friends) compiled and passed. |
| Error constants | **Existing numeric identities preserved.** UNSUPPORTED is already `-2`; PROTOCOL is already `-16`; no constant added, removed or renumbered. | `CdcResult` enum unchanged; header code table unchanged (only an explanatory paragraph added). |
| Handle semantics | **Preserved.** Handle pinning, registry and mutex behaviour unchanged. | No handle/registry code modified. |
| Storage format | **No change.** No persistence-format, page, WAL or record-layout change. | No storage-layer file modified except the enrollment boundary mapping in `c_api.zig`; `database.zig` untouched. |
| Database reopening | **Existing supported databases remain usable.** A database enrolled on the baseline (file-backed) reopens on the candidate with identity and anchors intact. | No format change; the recovery/reopen witnesses pass; managed reopen semantics unaffected. |
| Error behaviour | **One intentional change**, fully characterized in §2. | — |
| Consumer source | **Existing supported source remains compilable.** No public declaration changed, so any consumer that compiled against the baseline header compiles against the candidate. | Header declaration surface identical. |
| Consumer binaries | **Assessed via the managed consumer** (§4). A binary compiled against the baseline links and runs against the candidate (ABI unchanged); the only observable difference is the corrected result code for an unsupported enrollment configuration. | See §2 and §4. |

**Conclusion:** binary/ABI compatibility is preserved. The single externally observable change is
behavioural (a result code for one configuration), not ABI.

## §2 — NCRC-D18: Behavioural compatibility analysis

A behavioural change exists even where ABI is preserved. It is stated explicitly and without
minimization:

- **Changed:** `lattice_cdc_enroll_v1` on a database whose storage configuration cannot host the
  bridge (in-memory VFS, absent WAL, or unheld file lock) now returns **UNSUPPORTED (-2)** where
  the baseline returned **PROTOCOL (-16)**.
- **Unchanged:** every supported outcome — successful file-backed enrollment (OK), idempotent
  re-enrollment, foreign-identity refusal, DISABLED (retention off), READ_ONLY, BUSY, ARGUMENT,
  CORRUPT (zero identity), GAP, MISMATCH, NONE, EMPTY, SIZE, POSITION, HISTORY, IO, MEMORY, and
  PROTOCOL for genuinely unclassifiable conditions. All are re-witnessed (D11, D14, D15) and pass
  identically to the baseline.
- **Blast radius:** the change is confined to the enrollment boundary (`lattice_cdc_enroll_v1`).
  `mapDatabaseErrorCdc` (used by other CDC functions) was deliberately not modified, so no other
  CDC function's error mapping changes.

**Consumer adaptation:** a consumer that specifically expects PROTOCOL (-16) for an unsupported
enrollment configuration must adapt to UNSUPPORTED (-2). A consumer that treats "any non-OK CDC
result" as failure requires no change. A consumer that branches on the specific code must be
updated. This is the managed consequence assessed in §3.

**Honesty note (commission §16):** complete backward behavioural compatibility is **not** claimed.
The -16 → -2 change for unsupported enrollment is an intentional, documented, diagnosability-
improving behavioural change, and its consumer impact is recorded as a managed adoption obligation
(§3, D32).

## §3 — NCRC-D19: Managed boundary impact assessment

Read-only inspection of the corrected managed implementation at `e68fcf7`
(`LatticeDBSharp`), focusing on `NativeCdcErrorMap.ThrowIfFailed` and `LatticeCdcException`.

### The managed error path

`src/LatticeDbSharp/Interop/NativeCdc.cs`:

- `NativeCdcError` enum mirrors the native CDC domain exactly, including `Unsupported = -2` and
  `Protocol = -16`.
- `NativeCdcErrorMap.Map(int code)` maps `-2 => NativeCdcError.Unsupported` (line 187) and
  `-16 => NativeCdcError.Protocol` (line 201); unknown codes fail closed to `Protocol`.
- `ThrowIfFailed(int code, string operation)` throws the **public** `LatticeCdcException` with
  `(LatticeCdcError)Map(code)`, the operation identity, and the native code (lines 210-218).
- `LatticeCdcException` (`LatticeCdcTypes.cs`) exposes `Error` (`LatticeCdcError`), `Operation`
  (string), `NativeCode` (int). `LatticeCdcError.Unsupported = -2` exists (line 207).

### Impact of the corrected native result (-2 instead of -16)

| Question | Finding |
|---|---|
| Is the revised native code recognized by the current managed mapper? | **Yes.** `Map(-2) => Unsupported`; no mapper change required. |
| Does the public managed exception remain catchable? | **Yes.** `ThrowIfFailed` still throws the public `LatticeCdcException`. |
| Does native numeric information remain available? | **Yes.** `NativeCode` carries `-2`. |
| Does operation identity remain correct? | **Yes.** `Operation` remains `"cdc/enroll"`. |
| Do existing managed tests become incompatible? | **Yes — one witness.** `Enroll_cdc_rejected_on_in_memory_database` (`CdcBehavioralTests.cs:459-469`) asserts `ex.Error == LatticeCdcError.Protocol` and `ex.NativeCode == -16`. Against the corrected native these become `Unsupported` / `-2`, so the two assertions fail. |
| Is a managed documentation/test-expectation update required? | **Yes.** The witness assertions (lines 466-467) and its XML doc comment (lines 447-453, which references "PROTOCOL (-16)") must be updated to the corrected contract. |
| Is a managed **production-code** correction required? | **No.** The mapper, exception type and public API already handle `-2` correctly. Only the test expectation and its doc comment require adaptation. |

### Classification

This is a **managed adoption obligation (AD-2)**, not a native defect and not a managed
production defect. Per the commission's critical interpretation rule: a correctly reconciled native
contract may require a subsequent managed adaptation commission; that does not invalidate native
implementer qualification, provided the native change is legitimate, documented, and its adoption
remains withheld. The corrected native candidate **must not** replace the currently qualified
native artifact beneath the managed implementation without a managed adaptation + compatibility
qualification commission.

## §4 — NCRC-D20: Experimental managed compatibility execution

**Status: PARTIAL — characterization complete; full-suite experimental run deferred with
justification.**

### What is established executably

- **Native side (executed, this commission):** hosted run `51017105375` witnesses
  `C_ABI_in_memory_enrollment`, `C_ABI_no_wal_enrollment`, `C_ABI_no_lock_enrollment` passing on
  linux-x64 and win-x64 — the corrected native returns UNSUPPORTED (-2) for these configurations
  through the **public C ABI**, with the loaded-artifact build-id asserted.
- **Managed side (source-exact):** the mapper recognises -2 (§3), and the witness expects -16
  (§3). The compatibility consequence (the in-memory enrollment witness observes
  `Unsupported`/`-2` and fails its two `Protocol`/`-16` assertions) follows deterministically from
  these two facts.

### What is deferred and why

The full "run the unchanged corrected managed suite against the isolated experimental native
candidate" execution was **not performed in this commission**, for recorded reasons:

1. **Isolation.** The corrected managed implementation and its qualification tests live in the
   shared `LatticeDBSharp` canonical checkout, which is concurrently in use by the parallel
   managed independent-assurance commission. Building or running there risks disturbing that
   commission's working state; the commission forbids modifying managed production code or
   qualification tests and forbids sharing mutable build outputs with managed assurance.
2. **Cross-repository artifact pairing.** The experimental candidate native library is produced in
   the native fork; pairing it with the managed suite requires a dedicated compatibility-
   qualification harness that this commission is not authorized to add to the managed repository.
3. **Local resource admission.** Local native/.NET builds were gated by workstation resource
   admission during the execution window (D23).

The commission explicitly permits this: G18 distinguishes characterization from experimental
compatibility, and a discovered managed compatibility failure "may be correctly characterized
without being resolved" while remaining "visible as an adoption blocker."

### Disposition of the experimental obligation

The experimental unchanged-consumer compatibility run is recorded as an **adoption blocker** and is
the explicit subject of the proposed follow-up commission
`LATTICEDBSHARP-CDC-NATIVE-CONTRACT-ADAPTATION-01` (managed test/doc expectation update) followed by
`LATTICEDBSHARP-CDC-MANAGED-NATIVE-COMPATIBILITY-QUALIFICATION-01` (exact revised-native + managed
pairing). Until those complete, the corrected native candidate is **not** adopted beneath the
managed implementation, and the currently qualified managed/native combination
(baseline `684fd053` + corrected managed `e68fcf7`) remains intact and undisturbed.

**Adoption status: AD-2 — Managed adaptation required before adoption** (see D32).
