# 02 — Candidate Identity, Predecessor Evidence Integrity, Governance Exceptions (NIA-D03, D04, D05)

All Git facts in this report were established in a **fresh isolated clone** created by this
commission directly from `https://github.com/jenolaszlo-sketch/latticedb.git`, not in the
predecessor environment.

## §1 — NIA-D03: Candidate identity and ancestry manifest

### Immutable anchors (full SHAs resolved, existence and ancestry verified)

| Anchor | Full SHA | Tree | Role (verified) |
|---|---|---|---|
| Protected native baseline | `684fd053c11a349ed283dcec2f459540e1c9cfb7` | `f5391c63927a89e053d38cba3e4dee8dff7cb26b` | tip of `cdc/v1-native-bridge-g01-hosted-optimization-01` (remote tip == baseline; branch has not moved past it) |
| Corrective implementation | `8829c1a9f144a59eaf6432c0d76a40f31fe8b943` | `0e87596b75b8e729674fb636bd3b1526a9cb0ec1` | "Report unsupported CDC enrollment storage configuration" — production change only |
| Qualification candidate | `461d4e5b1b2f4ffe40026e836589932d6994a627` | `1983bce870ea76ad6019f943fd866dfc21c8333d` | "Qualify the CDC public C ABI on every platform" — qualification-infrastructure change only |
| Predecessor evidence seal | `3912699d6bb4d3be13326a5324c6fb9a2eddce6e` | `534894f57b3ee4be82e4b28803f33efd8192b809` | "Evidence: seal native CDC contract reconciliation deliverables" — evidence-only; current tip of the corrective branch |

Ancestry (each `git merge-base --is-ancestor` exit 0):

```
684fd053 → 8829c1a → 461d4e5 → 3912699
(baseline)  (fix)     (candidate)  (evidence seal, branch tip)
```

### Implementation versus evidence-only boundaries (verified by diff, not by message)

- `git diff --name-status 684fd053 8829c1a` → exactly two files: `include/lattice.h` (M),
  `src/api/c_api.zig` (M). One precisely scoped error-mapping switch arm plus public-header
  documentation, as claimed.
- `git show --stat 461d4e5` → exactly three files: `.github/workflows/cdc-qualification.yml`
  (+5), `scripts/qualification/g01_hosted.py` (+50/-5), `tests/cdc_abi.c` (+268/-…); **no**
  production source (`src/`, `include/`) change over the implementation commit.
- `git diff --name-only 461d4e5 3912699` filtered to non-`docs/evidence/**` paths → **empty**:
  the evidence seal is evidence-only (14 files, all under `docs/evidence/`).

**Tested-candidate correspondence:** the hosted qualification run `51017105375` was bound to
`461d4e5` (run `headSha` verified via the GitHub API; every receipt `identity.json` carries
commit `461d4e5…`/tree `1983bce8…`). The tested candidate therefore *is* the declared
implementation candidate: `461d4e5` contains `8829c1a`'s production change verbatim as its
ancestor, and no production source changed between them. The evidence-seal revision
(`3912699`) was never substituted for the executable candidate anywhere in this assurance.

### Remote branch observations (git ls-remote, independent of local state)

- `refs/heads/commission/latticedb-cdc-native-contract-reconciliation-01` = `3912699…` (tip = evidence seal; matches local).
- `refs/heads/cdc/v1-native-bridge-g01-hosted-optimization-01` = `684fd053…` (protected baseline branch; unchanged).
- `refs/heads/main` = `921f123783c2e75012d20a84a9f9cb635f3ef0b9` (merge-base of the candidate lineage; the candidate branch descends from it).
- Upstream `jeffhajewski/latticedb` was not pushed to, by this or the predecessor commission
  (predecessor record; this commission made no upstream ref activity of any kind).

### Header identity

- Baseline `include/lattice.h` blob SHA-256: `c26921a3c0a7c73172b12ef60989b9fe5f8971802ca6d84a89f4db424298e1db` — recomputed from the blob; matches the predecessor's `nativeBaselineHeaderSha256` and the managed product's pinned header identity.
- Candidate `include/lattice.h` blob SHA-256: `DFCD9B1FBF3B43B368A681B6FD9C10B246C2C61BD857812BFD4DEED7207A9F67` — recomputed from the blob; matches the predecessor's `correctiveCandidateHeaderSha256` and the `headerSha256` inside the predecessor's hosted win-x64 build-input manifest.

### Managed protected revisions (read-only)

`9425c53e1e9907855e2ad1b0340f8350cea29f2e`, `a6c05af7b7220398dea3398492adad975658f904`,
`e68fcf7ba21226bb241489d447d01447b3c16aa5` all exist in the managed repository; the first
three are ancestors of the managed terminal revision `4a27c29e97965f084fef665f76f892463f221db6`
(current managed checkout HEAD, clean). `9db0218df593ebce9cdc565b6a32dcb59c8d5e2a` exists on
`commission/latticedbsharp-cdc-s03-g03-managed-boundary-corrective-remediation-01` (a sealed
historical revision of a different commission branch; it is not an ancestor of the acceptance
branch, which is expected and not a defect — it is protected as a historical revision on its
own branch). No managed branch was moved, rewritten or force-pushed by this commission; later
movement of authorized branches was not mistaken for unauthorized modification.

## §2 — NIA-D04: Predecessor evidence integrity report

### Package recovery and inventory

The complete predecessor package was recovered from `3912699:docs/evidence/LATTICEDB-CDC-NATIVE-CONTRACT-RECONCILIATION-01/`
into this commission's scratch area: 11 numbered reports, `README.md`,
`artifacts/SHA256SUMS.txt`, `artifacts/identifiers.json` (14 files). The logical deliverable
map NCRC-D01…D34 is present and explicitly traceable through the README deliverable map; all
34 logical deliverables were read and reconciled (reports `01`–`11`).

### Manifest coverage

`artifacts/SHA256SUMS.txt` covers 13 entries: the 11 reports, `README.md` and
`artifacts/identifiers.json`. Every listed file exists in the sealed tree; no listed file is
missing; the manifest itself (`SHA256SUMS.txt`) is not self-listed (expected). **Manifest
coverage: complete.**

### Hash recomputation — and a portability defect (finding F-IA-01)

Recomputing SHA-256 over a faithful extraction of the sealed tree (git archive of `3912699`)
did **not** match the manifest for 12 of the 13 listed files. Diagnosis:

- The predecessor's Windows checkout ran with `core.autocrlf=true`; their working-tree files
  carry CRLF. The manifest was computed over those CRLF working-tree bytes — the predecessor's
  working tree hashes match the manifest **exactly** (all 13 entries verified against their
  checkout, read-only).
- The committed blobs are LF (the repository normalizes text on commit; `docs/evidence/**`
  carries no `eol` attribute pin). A clean checkout on any platform, or a blob-level
  extraction, yields LF bytes whose SHA-256 differs.
- Content equivalence was established independently: for all 14 files (13 listed + the
  manifest itself), the extracted content equals the predecessor working-tree content modulo
  CRLF→LF normalization (byte-level comparison after normalization: 14/14 EQUIV).

**Assessment:** the sealed evidence content is intact and complete; the manifest is
content-faithful but **not portable** — it verifies only against a CRLF working-tree checkout
of the predecessor environment and cannot be reproduced from the committed objects by an
independent verifier on a clean checkout. Classified **Minor (F-IA-01)**: a bounded evidence
integrity/portability defect that does not invalidate the underlying evidence (content
verified equivalent), per the commission's findings taxonomy.

### Evidence-class distinctions (commission §6.2)

| Class | Items |
|---|---|
| Verified evidence | all 14 sealed files (content + index consistency); hosted run `51017105375` receipts/artifacts (downloaded and verified); candidate/baseline identities; all executable claims re-executed in this commission where stated |
| Missing evidence | none within the sealed package (the package is complete as sealed) |
| Recovered after an initial unrecoverable classification | predecessor-cited investigation run `50706661225` and investigation commit `47ab79bc…`: absent from the native fork (initial search scope), **subsequently located and verified in the managed repository** `jenolaszlo-sketch/lattice-db-sharp` (investigation branch `commission/latticedbsharp-cdc-s03-g03-native-boundary-root-cause-investigation-01`; run = workflow "CDC enrollment boundary investigation witness", 3 successful jobs; sealed logs verified: `rc=-16` on all three platforms) — F-IA-02, corrected classification |
| Never performed (transparently recorded) | predecessor-cited *local* baseline re-execution (admission-gated in their window; substantively substituted by this commission's executable baseline reproduction) |
| Historical observations | predecessor's OS-level runner-capacity note for osx attempt 1 (corroborated here via the GitHub API: cancelled, 0 executed steps) |
| Newly executed independent evidence | everything in `03`–`10` of this package (local builds, suites, witnesses, probes, binary verification, independent hosted run) |

### Evidence index consistency

The predecessor README's governing-revision table, deliverable map and disposition summary are
internally consistent and consistent with `identifiers.json` (commit SHAs, tree SHAs, header
hashes, run id, per-RID library/build ids all cross-checked against independently recomputed
values). One labeling nuance noted: the README table labels `461d4e5` as the "corrective
candidate — implementation" while the commission's known-state table separates implementation
(`8829c1a`) from qualification candidate (`461d4e5`); both descriptions resolve to the same
verified ancestry and are not contradictory (461d4e5 *contains* the implementation). No
finding arises.

### Referenced artifact existence and candidate-to-artifact attribution

Every hosted artifact referenced by the predecessor evidence was downloaded from run
`51017105375` and verified: 17 artifacts (12 cell receipts + aggregate-1 + aggregate-2 +
3 native asset bundles + 1 controls/mutations receipt set). Each native asset bundle carries
`asset.json` bound to commit `461d4e5…`/tree `1983bce8…`/run `51017105375` with the correct
RID and attempt; library SHA-256 values recomputed from the downloaded binaries match the
manifest and `identifiers.json` exactly (linux `4c29bb21…`, win `3bc86ebd…`, osx `9f2d33ee…`).
Candidate-to-artifact attribution: **verified** (see `10-cross-platform-hosted.md`).

## §3 — NIA-D05: Governance exception reconciliation

### The predecessor's recorded exception

The predecessor recorded a **one-time, owner-authorized `git push --no-verify`** for the
corrective-branch implementation push: the workstation `.codex/git-identity` pre-push hook
"could not enumerate the 1009-commit new-branch history" (a technical failure during
full-history verification, not an identity-policy violation — every commit carries a
legitimate non-AI identity). The evidence-sealing push touched only `docs/evidence/**`.

### Verification performed here

- The exception is documented in the predecessor's D01 §1 and D33 §2 (read from the sealed
  evidence). It was **not reused** by this commission.
- The hook mechanism was recovered and read (`C:\Users\Laszlos\.codex\git-identity\hooks\identity-hook.sh`):
  the pre-push check enumerates outgoing commits (excluding an existing remote tip), skips
  commits listed in `historical-exceptions.txt` (19 entries), and verifies author/committer
  identity and message trailers for the remainder.
- This commission's assurance-branch push (a new branch, no remote-tip exclusion, full
  ~1010-commit history subject to the hook) was attempted **without any bypass**. Before the
  push, the hook's check logic was simulated read-only over all 1010 reachable commits:
  0 commits flagged for AI identity beyond the recorded historical exceptions, and 0 flagged
  trailers. The push then **succeeded through the hook unmodified** (exit 0). The
  predecessor's enumeration failure did not recur; no owner direction was required and none
  was sought for this commission's pushes.
- Ancestry and commit identities behind the exception are as recorded in §1 (the hook
  examined exactly these commits).

### This commission's push discipline

All pushes by this commission (assurance branch, evidence commit) used the standard hook
path. If any hook failure had occurred, the commission's instruction is to preserve the
failure and request owner direction rather than bypass; no such failure occurred.