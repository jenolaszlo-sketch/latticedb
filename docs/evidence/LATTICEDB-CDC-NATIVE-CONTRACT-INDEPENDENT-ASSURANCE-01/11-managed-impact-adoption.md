# 11 — Managed Consumer-Impact Characterization and MGT Reconciliation (NIA-D22, NIA-D23)

This phase is read-only. The managed canonical checkout
(`C:\Users\Laszlos\source\repos\LatticeDBSharp`, HEAD `4a27c29e97965f084fef665f76f892463f221db6`,
clean) was inspected exclusively through read-only Git operations (`git show`, `git grep` at
specific revisions); no checkout, branch, file or build state was modified, and the previously
qualified managed/native combination was not invalidated or replaced.

## §1 — NIA-D22: Managed consumer-impact assessment

### The managed error path (verified at `e68fcf7` and at the terminal `4a27c29`)

- `src/LatticeDbSharp/Interop/NativeCdc.cs`:
  - `NativeCdcError` mirrors the native CDC domain exactly: `Unsupported = -2` (line 159),
    `Protocol = -16` (line 173).
  - `NativeCdcErrorMap.Map(int code)`: `-2 => NativeCdcError.Unsupported` (line 187),
    `-16 => NativeCdcError.Protocol` (line 201), `_ => NativeCdcError.Protocol` (line 202 —
    unknown codes fail closed). **The mapper already handles the corrected native code.**
  - `ThrowIfFailed(code, operation)` throws the public `LatticeCdcException` carrying
    `(LatticeCdcError)Map(code)`, the operation identity and `NativeCode`.
- `src/LatticeDbSharp/LatticeCdcTypes.cs`: `LatticeCdcError.Unsupported = -2` (line 207),
  `Protocol = -16` (line 235); `LatticeCdcException` exposes `Error`, `Operation`, `NativeCode`.
- `src/LatticeDbSharp/PublicAPI.Unshipped.txt`: `LatticeDbSharp.LatticeCdcError.Protocol = -16`
  (line 176) and `Unsupported = -2` (line 180) are public API surface — both identities exist
  in the managed public contract.
- `src/LatticeDbSharp/LatticeDatabase.cs` — `EnrollCdc(Guid)`: probes the CDC bridge
  (`LatticeNative.CdcCapabilities`), calls `CdcEnroll`, and on any non-zero code routes through
  `NativeCdcErrorMap.ThrowIfFailed(code, "cdc/enroll")`. The `ReadCdc` path's defensive
  `throw new LatticeCdcException(LatticeCdcError.Protocol, "cdc/read", code)` (line 1068) is a
  fail-closed fallback on the **read** operation, untouched by the enrollment mapping change.

### Impact of the corrected native result (-2 instead of -16)

| Question | Finding |
|---|---|
| Is the revised native code recognized by the current managed mapper? | **Yes** — `Map(-2) => Unsupported`; no mapper change required |
| Does the public managed exception remain catchable? | **Yes** — `ThrowIfFailed` still throws the public `LatticeCdcException` |
| Does native numeric information remain available? | **Yes** — `NativeCode` carries -2 |
| Does operation identity remain correct? | **Yes** — `Operation` remains `"cdc/enroll"` |
| Do existing managed tests become incompatible? | **Yes — exactly one live witness**: `Enroll_cdc_rejected_on_in_memory_database` (`tests/LatticeDbSharp.IntegrationTests/CdcBehavioralTests.cs:459-469`) asserts `ex.Error == LatticeCdcError.Protocol` (line 466) and `ex.NativeCode == -16` (line 467), with an XML doc comment (lines ~447-453) referencing "PROTOCOL (-16)". Against the corrected native these two assertions fail. The witness is byte-identical at `e68fcf7` and `4a27c29` (verified by comparison) |
| Is a managed documentation update required? | **Yes — one production-source doc surface added after the predecessor's assessment**: `LatticeDatabase.cs:876-884` (`EnrollCdc` XML remarks, present at `4a27c29`, absent at `e68fcf7`) states "under the current native revision this surfaces as `LatticeCdcError.Protocol` (native code -16), which is subject to upstream reconciliation". The statement is accurate for the currently pinned native (`684fd053`) and version-conditional as written; it must be updated (or re-validated) when the pin moves to the corrected native |
| Is a managed **production-code behavior** correction required? | **No** — the mapper, exception type and public API already handle -2 correctly; `EnrollCdc` routes through the mapper; no retry/terminal-failure interpretation depends on the enrollment code's identity |
| Packaging / native artifact selection | `Directory.Build.props:17-18` pins `LatticeDbNativeVersion=0.19.0` and `LatticeDbNativeCommit=684fd053c11a349ed283dcec2f459540e1c9cfb7` (the protected baseline). Adoption of the corrected native requires re-pinning this commit (and the corresponding header/native asset refresh) — an adoption mechanic of MGT-2, not a native defect |
| Other managed witnesses | `LatticeCdcError.Unsupported` appears in managed tests nowhere else (only the public API declaration); no other managed expectation references the enrollment error identity. Sealed evidence documents (e.g. the managed-boundary assurance report's IW-01, which observed Protocol/-16) are historical records of the then-current pairing and are not modification targets |

### Characterization

The corrected native changes one observable error identity. The managed consumer recognizes it
without any production behavior change; the adaptation surface is **test expectation +
documentation comments + the adoption-time native pin**. This is a managed adoption obligation,
not a native implementation defect and not a managed production defect.

## §2 — NIA-D23: MGT-1/MGT-2 reconciliation

### Exact definitions recovered from the sealed predecessor evidence

- **MGT-1** (predecessor D29 §4): "Managed witness `Enroll_cdc_rejected_on_in_memory_database`
  asserts `Protocol`/`-16`; the corrected native returns `Unsupported`/`-2`. The witness
  assertions (CdcBehavioralTests.cs:466-467) and its XML doc (lines 447-453) require
  adaptation." Type: adoption blocker (not a native defect, not a managed production defect).
  Owner: the managed adaptation commission.
- **MGT-2** (predecessor D29 §4): "Exact revised-native + managed pairing must be
  compatibility-qualified before the corrected native is adopted beneath the managed
  implementation." Type: adoption blocker. Owner: the compatibility/final-qualification
  commission.
- **MGT-3** (predecessor D29 §4): the currently qualified managed/native combination (native
  baseline `684fd053` + corrected managed `e68fcf7`) must remain intact and undisturbed until
  MGT-1/MGT-2 complete. Status: honored — verified in this commission (managed checkout clean
  at `4a27c29`, which descends from `e68fcf7`; native baseline branch tip unchanged at
  `684fd053`).

### Independent confirmation and extension

- MGT-1: **confirmed** at the exact lines cited (466-467 assertions; XML doc comment), and
  **extended** with the `LatticeDatabase.cs:876-884` doc surface that post-dates the
  predecessor's assessment (added by the acceptance/documentation reconciliation commission at
  `4a27c29`). The handoff (`14-handoff-closure-final-report.md` §1) enumerates the full current
  adaptation surface.
- MGT-2: **confirmed** as open. This commission did not execute the exact-pair compatibility
  qualification; the deferred G18 experimental run remains an adoption obligation carried by
  the consolidated subsequent commission (see `12-predecessor-gates-reconciliation.md` and the
  handoff). The commission's charter deliberately consolidates the predecessor's two proposed
  follow-up commissions (adaptation; compatibility/final qualification) — this assurance
  endorses the consolidated path and does not propose a redundant standalone compatibility
  commission.
- MGT-3: **confirmed honored**; this commission modified nothing in either repository's
  protected state.

### Adoption disposition (evidence-derived)

**AD-2 — Managed adaptation required before adoption.** Independently derived from:
the mapper's existing -2 support (no production change), the single failing managed witness
plus its doc comment, the version-conditional `EnrollCdc` doc surface, and the adoption-time
native pin re-pin. The predecessor's AD-2 is confirmed, not inherited. This is **not**
authorization to adopt: the corrected native candidate remains unadopted, the currently
qualified pairing remains intact, and exact-pair compatibility qualification (MGT-2/G18)
precedes any adoption.