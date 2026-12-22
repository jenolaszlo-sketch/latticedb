"""Hosted G01 recipes and evidence reconciliation for the native candidate."""

import argparse
import ctypes
import json
import struct
import os
from pathlib import Path
import platform
import re
import shutil
import sys
import tarfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from g01_gate import Cell, Rejected, checkout_identity, json_bytes, load_json, named_passes, put_json, require, sha, verify_cell

ROOT = Path(__file__).resolve().parents[2]
ZIG = "0.16.0"
RELEASE = "https://ziglang.org/download/0.16.0"
TARGETS = {
    "linux-x64": ("Linux", {"x86_64", "amd64"}, "x86_64-linux-gnu", "liblattice.so", "x86_64-linux", "tar.xz",
                  "70e49664a74374b48b51e6f3fdfbf437f6395d42509050588bd49abe52ba3d00"),
    "win-x64": ("Windows", {"x86_64", "amd64"}, "x86_64-windows-gnu", "lattice.dll", "x86_64-windows", "zip",
                "68659eb5f1e4eb1437a722f1dd889c5a322c9954607f5edcf337bc3684a75a7e"),
    "osx-arm64": ("Darwin", {"arm64", "aarch64"}, "aarch64-macos", "liblattice.dylib", "aarch64-macos", "tar.xz",
                  "b23d70deaa879b5c2d486ed3316f7eaa53e84acf6fc9cc747de152450d401489"),
}
CDC_EXPORTS = ("info", "enroll", "status", "anchor", "audit", "verify", "read", "trim")
T01 = (
    "G01_T01_LEDGER", "G01_T01_STALE_ANCHOR", "G01_T01_TRIM_CUTS", "G01_T01_MIXED_NET_EFFECTS",
    "G01_H1_ALLOCATIONS", "G01_H1_METADATA_SIZE", "G01_H1_EXACT_AND_OVER_CAPACITY",
)
H1 = ("G01_H1_ENROLLMENT_SYNC_CUTS", "G01_H1_ACKNOWLEDGED_COMMIT_REOPEN")
C_CASES = tuple("C_ABI_" + key for key in (
    "info", "managed_fresh_default", "null_arguments", "enroll_and_identity", "read_against_a_ledger", "limits",
    "anchor_and_verify", "audit_and_trim", "disabled_feed", "read_only_handle",
    # F-03 reconciliation: the durable-storage enrollment precondition reports
    # UNSUPPORTED (-2), rolled-back transactions contribute nothing, and the
    # fresh-process recovery witness proves durability across a process boundary.
    "in_memory_enrollment", "no_wal_enrollment", "no_lock_enrollment", "rollback_exclusion",
))
PYTHON_CASES = (
    "test_reports_every_v1_capability_bit_and_no_reserved_bit",
    "test_build_identity_is_the_exact_size_and_not_zero",
    "test_every_code_has_its_own_name",
    "test_each_failing_code_raises_only_its_own_exception",
    "test_empty_and_none_are_results_not_failures",
    "test_a_code_outside_the_domain_fails_closed",
    "test_origin_token_is_the_identity_kind_zero_and_zeros",
    "test_anchor_token_is_the_identity_kind_one_and_the_record",
    "test_a_buffer_of_the_wrong_size_is_refused_before_the_call",
    "test_enroll_describes_a_fresh_history",
    "test_read_returns_exactly_one_committed_transaction",
    "test_anchor_lookup_and_audit",
    "test_a_foreign_history_is_refused_rather_than_replaced",
    "test_a_token_from_another_history_is_a_mismatch",
    "test_a_trimmed_prefix_is_a_gap_not_a_boundary",
    "test_trim_is_refused_while_a_write_transaction_is_open",
    "test_a_library_without_the_bridge_is_refused",
)
TS_CASES = (
    "every result code is its own number and its own name",
    "the capability word names each of the seven v1 features",
    "every wire buffer is the size the C ABI fixes",
    "info reports every v1 capability bit and no reserved bit",
    "enroll describes a fresh history, then reads one transaction",
    "read bounds outside the contract report SIZE, not a failure",
    "a trimmed prefix is a gap, and trim is busy during a write",
)
LEGACY_TESTS = ("unit", "library-unit", "cli-args", "cli-keys", "cli-main", "integration", "crash", "fuzz")
# Measured on macos-15-arm64 (run 50228211941): integration 1763.9 s, crash 865.1 s,
# unit 326.4 s, library-unit 108.1 s; every other suite under 11 s. Bounds give the
# slowest measured suite 1.36x headroom instead of one shared arbitrary ceiling.
LEGACY_TIMEOUTS = {"unit": 900, "library-unit": 900, "cli-args": 900, "cli-keys": 900,
                   "cli-main": 900, "integration": 2400, "crash": 1800, "fuzz": 900}
LEGACY_STALL_TIMEOUT = 600
NATIVE_COMMANDS = (
    "zig-version", "format", "managed-build", "managed-fast-build", "managed-fast-repeat", "c-layout",
    "legacy-build", "t01-build", "t01-run", "h1-build", "h1-run", "cabi-compile", "cabi-run",
    "cabi-recovery-create", "cabi-recovery-verify", "legacy-test-build", *LEGACY_TESTS,
)
BINDING_COMMANDS = {
    "cabi": ("cc-version", "c-compile", "c-abi"),
    "python-3.9": ("python-version", "python-install", "python-cdc", "python-regression"),
    "python-3.11": ("python-version", "python-install", "python-cdc", "python-regression", "ruff", "mypy"),
    "python-3.12": ("python-version", "python-install", "python-cdc", "python-regression"),
    "typescript": ("node-version", "npm-install", "typescript-build", "typescript-regression", "typescript-cdc"),
    "go": ("go-version", "go", "go-cdc-link"),
    "java": ("java-version", "java"),
}
PY_CELLS = tuple(name for name in BINDING_COMMANDS if name.startswith("python-"))
MUTATIONS = {
    "NC01": ("G01_MUTATION NC01", "G01_LEDGER_FRAME_COUNT_MISMATCH"),
    "NC02": ("G01_MUTATION NC02", "G01_LEDGER_FRAME_COUNT_MISMATCH"),
    "NC03": ("G01_MUTATION NC03", "G01_LEDGER_EVENT_MISMATCH"),
    "NC04-merge": ("G01_MUTATION NC04-merge", "G01_LEDGER_BOUNDARY_MISMATCH"),
    "NC04-split": ("G01_MUTATION NC04-split", "G01_LEDGER_BOUNDARY_MISMATCH"),
    "NC05": ("G01_MUTATION NC05", "G01_LEDGER_STALE_ACCEPTED"),
}
MUTATION_COMMANDS = {"baseline-build": None, "baseline-run": None, "restored-build": None, "restored-run": None}
for key, (_, expected) in MUTATIONS.items():
    MUTATION_COMMANDS[f"{key}-build"] = None
    MUTATION_COMMANDS[f"{key}-run"] = expected


def flags_for(rid, optimization="ReleaseSafe"):
    return ["-Dtarget=" + TARGETS[rid][2], f"-Doptimize={optimization}", "-Dmanaged-cdc=true", "-j1"]


def install_zig(work, rid):
    _, _, _, _, archive_triple, extension, digest = TARGETS[rid]
    base = f"zig-{archive_triple}-{ZIG}"
    archive = work / f"{base}.{extension}"
    if not archive.exists():
        with urllib.request.urlopen(f"{RELEASE}/{archive.name}", timeout=90) as response, archive.open("xb") as target:
            shutil.copyfileobj(response, target)
    require(sha(archive) == digest, "Zig archive digest mismatch")
    tool_root = work / base
    if not tool_root.exists():
        if extension == "zip":
            with zipfile.ZipFile(archive) as source:
                source.extractall(work)
        else:
            with tarfile.open(archive, "r:xz") as source:
                source.extractall(work, filter="data")
    return tool_root / ("zig.exe" if rid == "win-x64" else "zig")


def source_tree(commit):
    import subprocess
    return subprocess.check_output(["git", "rev-parse", f"{commit}^{{tree}}"], text=True, timeout=30).strip()


def build_input(identity, rid, compiler, optimization):
    base = "5100df162dee2419159fd6893bcfca861059c6b2"
    return {
        "abi": 1, "anchor": 2, "bits": 127,
        "baseCommit": base, "baseTree": source_tree(base), "commit": identity["commit"], "tree": identity["tree"],
        "patches": [], "headerSha256": sha(ROOT / "include/lattice.h"), "licenseSha256": sha(ROOT / "LICENSE"),
        "compilerSha256": sha(compiler), "archiveSha256": TARGETS[rid][5], "zig": ZIG,
        "flags": flags_for(rid, optimization), "target": TARGETS[rid][2], "rid": rid, "sdk": "zig-bundled",
        "linker": f"zig-{ZIG}", "minimumRuntime": "macOS 11 target" if rid == "osx-arm64" else "unqualified",
        "recipeSha256": sha(Path(__file__)),
    }


def exports_from_header():
    declaration = (ROOT / "include/lattice.h").read_text(encoding="utf-8")
    stripped = re.sub(r"/\*.*?\*/|//[^\n]*", "", declaration, flags=re.DOTALL)
    return sorted(set(re.findall(r"\b(lattice_[a-z][a-z0-9_]*)\s*\(", stripped)))


def probe(library, expected_id):
    lib = ctypes.CDLL(str(library.resolve(strict=True)))
    exports = exports_from_header()
    for symbol in exports:
        require(hasattr(lib, symbol), f"native export missing: {symbol}")
    require({"lattice_cdc_" + name + "_v1" for name in CDC_EXPORTS} <= set(exports), "incomplete header contract")
    info = lib.lattice_cdc_info_v1
    info.argtypes = (ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint8))
    info.restype = ctypes.c_int32
    bits = ctypes.c_uint64()
    build_id = (ctypes.c_uint8 * 32)()
    require(info(ctypes.byref(bits), build_id) == 0 and bits.value == 127, "wrong native CDC capabilities")
    require(bytes(build_id).hex() == expected_id, "loaded native build ID mismatch")
    return {"buildId": expected_id, "capabilities": bits.value, "exports": exports, "librarySha256": sha(library)}


def native_machine(library, rid):
    size = library.stat().st_size
    with library.open("rb") as stream:
        header = stream.read(64)
        if rid == "linux-x64":
            if len(header) != 64 or header[:6] != b"\x7fELF\x02\x01" or header[16:20] != b"\x03\x00\x3e\x00":
                return False
            ph_offset, = struct.unpack_from("<Q", header, 32)
            eh_size, ph_size, ph_count = struct.unpack_from("<HHH", header, 52)
            if eh_size != 64 or ph_size != 56 or not ph_count or ph_offset < 64 or ph_offset + ph_count * ph_size > size:
                return False
            stream.seek(ph_offset)
            loaded = False
            for _ in range(ph_count):
                entry = stream.read(ph_size)
                kind, _, offset, _, _, file_size = struct.unpack_from("<IIQQQQ", entry)
                if kind == 1 and file_size > 0 and offset + file_size <= size:
                    loaded = True
            return loaded
        if rid == "osx-arm64":
            if len(header) != 64 or header[:8] != b"\xcf\xfa\xed\xfe\x0c\x00\x00\x01":
                return False
            file_type, commands, command_bytes = struct.unpack_from("<III", header, 12)
            return file_type == 6 and commands > 0 and 32 + command_bytes < size and commands * 8 <= command_bytes
        if len(header) != 64 or header[:2] != b"MZ":
            return False
        pe_offset, = struct.unpack_from("<I", header, 60)
        if pe_offset < 64 or pe_offset + 24 > size:
            return False
        stream.seek(pe_offset)
        pe = stream.read(24)
        if pe[:6] != b"PE\0\0\x64\x86":
            return False
        count, = struct.unpack_from("<H", pe, 6)
        optional_size, flags = struct.unpack_from("<HH", pe, 20)
        return bool(flags & 0x2000 and count and optional_size >= 2 and
                    pe_offset + 24 + optional_size + count * 40 < size and stream.read(2) == b"\x0b\x02")


def verify_asset(asset_path, identity, rid, optimization="ReleaseSafe"):
    asset = load_json(asset_path / "asset.json")
    require(set(asset) == {"identity", "rid", "librarySha256", "abiSha256"} and asset.get("identity") == identity
            and asset.get("rid") == rid, "native asset identity mismatch")
    build_path = asset_path / "build-input.json"
    manifest = load_json(build_path)
    require(build_path.read_bytes() == json_bytes(manifest), "noncanonical build-input manifest")
    fields = {
        "abi": 1, "anchor": 2, "bits": 127,
        "baseCommit": "5100df162dee2419159fd6893bcfca861059c6b2",
        "baseTree": source_tree("5100df162dee2419159fd6893bcfca861059c6b2"),
        "commit": identity["commit"], "tree": identity["tree"], "patches": [], "zig": ZIG,
        "rid": rid, "target": TARGETS[rid][2], "flags": flags_for(rid, optimization),
        "headerSha256": sha(ROOT / "include/lattice.h"), "licenseSha256": sha(ROOT / "LICENSE"),
        "archiveSha256": TARGETS[rid][5], "sdk": "zig-bundled", "linker": f"zig-{ZIG}",
        "recipeSha256": sha(Path(__file__)),
    }
    require(set(manifest) == set(fields) | {"compilerSha256", "minimumRuntime"}
            and all(manifest[key] == expected for key, expected in fields.items())
            and isinstance(manifest["compilerSha256"], str)
            and re.fullmatch(r"[a-f0-9]{64}", manifest["compilerSha256"])
            and isinstance(manifest["minimumRuntime"], str) and manifest["minimumRuntime"],
            "wrong or incomplete build inputs")
    abi = load_json(asset_path / "abi.json")
    require(asset.get("abiSha256") == sha(asset_path / "abi.json"), "native ABI digest mismatch")
    require(set(abi) == {"cLayout", "buildId", "capabilities", "exports", "librarySha256"}
            and abi.get("cLayout") == "passed" and abi.get("buildId") == sha(build_path)
            and abi.get("capabilities") == 127 and abi.get("exports") == exports_from_header(),
            "invalid native ABI evidence")
    library = asset_path / TARGETS[rid][3]
    require(library.is_file() and sha(library) == asset.get("librarySha256") == abi.get("librarySha256"),
            "wrong native library digest")
    require(native_machine(library, rid), "wrong native binary format or target architecture")
    return library, sha(build_path)


def run_native(cell, work, assets, observed):
    rid = cell.name
    os_name, machines, target, filename, *_ = TARGETS[rid]
    require(platform.system() == os_name and platform.machine().lower() in machines, "wrong native runner for RID")
    zig = install_zig(work, rid)
    require(cell.execute("zig-version", [zig, "version"]).strip() == ZIG, "wrong Zig release")
    manifest = build_input(cell.identity, rid, zig, "ReleaseSafe")
    assets.mkdir()
    build_path = assets / "build-input.json"
    put_json(build_path, manifest)
    build_id = sha(build_path)
    flags = flags_for(rid) + [f"-Dcdc-build-id={build_id}"]
    legacy = ["-Dtarget=" + target, "-j1"]
    env = os.environ | {"ZIG_GLOBAL_CACHE_DIR": str(work / "zig-cache"), "ZIG_LOCAL_CACHE_DIR": str(work / "zig-local")}
    prefix = work / "managed"
    cell.execute("managed-build", [zig, "build", "shared", "--prefix", prefix, *flags], environment=env)
    library = prefix / ("bin" if rid == "win-x64" else "lib") / filename
    metadata = probe(library, build_id)
    layout_object = cell.path / "abi-layout.o"
    cell.execute("c-layout", [zig, "cc", "-target", target, "-std=c11", "-Werror=incompatible-pointer-types",
                              "-I", "include", "-c", "tests/g01_abi_layout.c", "-o", layout_object],
                 directory=ROOT, environment=env)
    cell.attach(layout_object.name)
    metadata["cLayout"] = "passed"
    shutil.copyfile(library, assets / filename)
    put_json(assets / "abi.json", metadata)
    put_json(assets / "asset.json", {
        "identity": cell.identity, "rid": rid, "librarySha256": sha(assets / filename),
        "abiSha256": sha(assets / "abi.json"),
    })
    verify_asset(assets, cell.identity, rid)
    fast = assets / "release-fast"
    fast.mkdir()
    fast_input = fast / "build-input.json"
    put_json(fast_input, build_input(cell.identity, rid, zig, "ReleaseFast"))
    fast_id = sha(fast_input)
    fast_prefix = work / "managed-fast"
    cell.execute("managed-fast-build", [zig, "build", "shared", "--prefix", fast_prefix,
                 *flags_for(rid, "ReleaseFast"), f"-Dcdc-build-id={fast_id}"], environment=env)
    fast_library = fast_prefix / ("bin" if rid == "win-x64" else "lib") / filename
    fast_metadata = probe(fast_library, fast_id) | {"cLayout": "passed"}
    shutil.copyfile(fast_library, fast / filename)
    put_json(fast / "abi.json", fast_metadata)
    put_json(fast / "asset.json", {
        "identity": cell.identity, "rid": rid, "librarySha256": sha(fast / filename),
        "abiSha256": sha(fast / "abi.json"),
    })
    verify_asset(fast, cell.identity, rid, "ReleaseFast")
    repeat_prefix = work / "managed-fast-repeat"
    repeat_env = env | {
        "ZIG_GLOBAL_CACHE_DIR": str(work / "repeat-global-cache"),
        "ZIG_LOCAL_CACHE_DIR": str(work / "repeat-local-cache"),
    }
    cell.execute("managed-fast-repeat", [zig, "build", "shared", "--prefix", repeat_prefix,
                 *flags_for(rid, "ReleaseFast"), f"-Dcdc-build-id={fast_id}"], environment=repeat_env)
    repeat_library = repeat_prefix / ("bin" if rid == "win-x64" else "lib") / filename
    repeated = probe(repeat_library, fast_id)
    put_json(cell.path / "repeat-build.json", {
        "rid": rid, "buildId": fast_id, "firstSha256": fast_metadata["librarySha256"],
        "repeatSha256": repeated["librarySha256"], "separateCaches": True,
    })
    cell.attach("repeat-build.json")
    for profile, directory in (("managed-safe", assets), ("managed-fast", fast)):
        for material in ("build-input.json", "abi.json", "asset.json"):
            name = f"{profile}-{material}"
            shutil.copyfile(directory / material, cell.path / name)
            cell.attach(name)
    observed["ABI"] = "passed"

    cell.execute("format", [zig, "fmt", "--check", "."], environment=env)
    legacy_prefix = work / "legacy"
    cell.execute("legacy-build", [zig, "build", "--prefix", legacy_prefix, *legacy], environment=env)
    legacy_dir = assets / "legacy"
    legacy_dir.mkdir()
    legacy_library = legacy_prefix / ("bin" if rid == "win-x64" else "lib") / filename
    require(native_machine(legacy_library, rid), "wrong legacy binary format or target")
    legacy_handle = ctypes.CDLL(str(legacy_library))
    require(hasattr(legacy_handle, "lattice_open_v5") and not hasattr(legacy_handle, "lattice_cdc_info_v1"),
            "legacy profile selection was not respected")
    shutil.copyfile(legacy_library, legacy_dir / filename)
    put_json(legacy_dir / "identity.json", {"identity": cell.identity, "rid": rid,
             "flags": legacy, "librarySha256": sha(legacy_library), "profile": "legacy"})
    shutil.copyfile(legacy_dir / "identity.json", cell.path / "legacy-identity.json")
    cell.attach("legacy-identity.json")
    for label, required in (("t01", T01), ("h1", H1)):
        cell.execute(f"{label}-build", [zig, "build", f"g01-{label}", "--prefix", prefix, *flags], environment=env)
        executable = prefix / "bin" / (f"g01-{label}" + (".exe" if rid == "win-x64" else ""))
        output = cell.execute(f"{label}-run", [executable], directory=work, environment=env)
        observed.update(named_passes(output, required))

    # Direct public C ABI consumer coverage on this platform. The suite is
    # compiled with the same pinned Zig toolchain that produced the asset and
    # linked against that asset's shared library, with the library copied next
    # to the test binary, so the receipt proves which native library this
    # platform actually loaded and exercised through the public header.
    cabi_dir = work / "cabi"
    cabi_dir.mkdir()
    cabi_binary = cabi_dir / ("cdc-abi.exe" if rid == "win-x64" else "cdc-abi")
    cell.execute("cabi-compile", [zig, "cc", "-std=c11", "-I", "include",
                                  "tests/cdc_abi.c", "-o", cabi_binary, library],
                 directory=ROOT, environment=env)
    shutil.copyfile(library, cabi_dir / filename)
    cabi_env = env | {
        "LATTICE_CDC_EXPECTED_BUILD_ID": build_id,
        "LATTICE_CDC_TEST_DIR": str(cabi_dir),
    }
    if rid == "linux-x64":
        cabi_env["LD_LIBRARY_PATH"] = str(cabi_dir)
    elif rid == "osx-arm64":
        cabi_env["DYLD_LIBRARY_PATH"] = str(cabi_dir)
    cabi_output = cell.execute("cabi-run", [cabi_binary], directory=cabi_dir, environment=cabi_env)
    observed.update(named_passes(cabi_output, C_CASES))
    # Fresh-process durability witness. Phase two is a separate process that
    # reopens the database with create disabled, so neither retained process
    # memory nor an accidental recreation can explain the result.
    recovery_path = cabi_dir / "cdc_abi_recovery.ltdb"
    create_output = cell.execute("cabi-recovery-create",
                                 [cabi_binary, "recover-create", str(recovery_path)],
                                 directory=cabi_dir, environment=cabi_env)
    require("CDC_RECOVERY_CREATE_OK" in create_output, "recovery create did not complete")
    verify_output = cell.execute("cabi-recovery-verify",
                                 [cabi_binary, "recover-verify", str(recovery_path)],
                                 directory=cabi_dir, environment=cabi_env)
    require("CDC_RECOVERY_VERIFY_OK" in verify_output, "recovery verify did not complete")
    observed["C_ABI_RECOVERY"] = "passed"

    cell.execute("legacy-test-build", [zig, "build", "g01-legacy-tests", "--prefix", legacy_prefix, *legacy],
                 environment=env)
    for name in LEGACY_TESTS:
        executable = legacy_prefix / "bin" / (f"g01-legacy-{name}" + (".exe" if rid == "win-x64" else ""))
        # Measured per-suite bounds (see LEGACY_TIMEOUTS); the stall watcher kills a
        # suite whose progress log has been silent for LEGACY_STALL_TIMEOUT seconds,
        # which the Zig test runners demonstrably avoid while tests are completing.
        output = cell.execute(name, [executable], directory=ROOT, environment=env,
                              timeout=LEGACY_TIMEOUTS[name], stall_timeout=LEGACY_STALL_TIMEOUT)
        counts = zig_regression_report(output)
        put_json(cell.path / f"{name}-cases.json", counts)
        cell.attach(f"{name}-cases.json")


def zig_regression_report(output):
    discovered = re.findall(r"^(\d+)/(\d+) ([^\r\n]+?)\.\.\.", output, re.MULTILINE)
    require(discovered, "Zig test inventory missing")
    count = len(discovered)
    require(all(int(index) == number and int(total) == count
                for number, (index, total, _) in enumerate(discovered, 1)), "incomplete Zig test inventory")
    names = [name for _, _, name in discovered]
    require(len(set(names)) == count, "duplicate Zig test identifier")
    skipped = re.findall(r"^\d+/\d+ ([^\r\n]+?)\.\.\.SKIP\s*$", output, re.MULTILINE)
    complete = re.search(r"^All (\d+) tests passed\.$", output, re.MULTILINE)
    if complete:
        require(int(complete[1]) == count and not skipped, "incorrect Zig all-pass result")
    else:
        summary = re.search(r"^(\d+) passed; (\d+) skipped; (\d+) failed\.$", output, re.MULTILINE)
        require(summary and int(summary[3]) == 0 and int(summary[1]) > 0 and
                int(summary[2]) == len(skipped) and int(summary[1]) + len(skipped) == count,
                "Zig pass and skip results are incomplete")
    return {"discovered": names, "skipped": skipped}


def junit(path, required=()):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        raise Rejected(f"invalid JUnit results: {error}") from error
    require(root.tag in ("testsuite", "testsuites"), "invalid JUnit result root")
    cases = list(root.iter("testcase"))
    require(cases and not list(root.iter("failure")) and not list(root.iter("error")), "empty or failed JUnit report")
    suites = list(root.iter("testsuite"))
    require(suites and sum(int(suite.get("tests", "-1")) for suite in suites) == len(cases),
            "partial JUnit results")
    if not required:
        require(any(case.find("skipped") is None for case in cases), "JUnit report contains no executed tests")
        return {"discovered": len(cases), "skipped": sum(case.find("skipped") is not None for case in cases)}
    names = [case.get("name") for case in cases if case.find("skipped") is None]
    require(len(names) == len(cases) == len(required) and set(names) == set(required), "mandatory pytest case absent or skipped")
    return dict.fromkeys(names, "passed")


def jest_report(path, required):
    result = load_json(path)
    require(result.get("success") is True and result.get("numFailedTests") == 0, "Jest report failed")
    cases = [case for suite in result.get("testResults", []) for case in suite.get("assertionResults", [])]
    require(cases and result.get("numTotalTests") == len(cases), "invalid or partial Jest report")
    if required:
        require(all(case.get("status") == "passed" for case in cases), "Jest mandatory case skipped or failed")
        names = [case.get("title") for case in cases]
        require(len(names) == len(required) and set(names) == set(required), "Jest witness inventory differs")
        return dict.fromkeys(names, "passed")
    require(result.get("numPassedTests", 0) > 0, "Jest regression suite did not execute")
    return {}


def run_binding(cell, work, assets, observed):
    name = cell.name
    library, build_id = verify_asset(assets, cell.identity, "linux-x64")
    put_json(cell.path / "loaded-library.json", probe(library, build_id))
    cell.attach("loaded-library.json")
    legacy = assets / "legacy"
    legacy_record = load_json(legacy / "identity.json")
    legacy_lib = legacy / TARGETS["linux-x64"][3]
    require(legacy_record.get("identity") == cell.identity and legacy_record.get("rid") == "linux-x64"
            and legacy_record.get("profile") == "legacy" and sha(legacy_lib) == legacy_record.get("librarySha256")
            and native_machine(legacy_lib, "linux-x64"), "legacy compatibility asset is untrusted")
    library_env = os.environ | {
        "LATTICE_LIB_PATH": str(library), "LD_LIBRARY_PATH": str(assets),
        "LATTICE_CDC_EXPECTED_BUILD_ID": build_id, "LATTICE_CDC_EXPECTED_SHA256": sha(library),
    }
    compatibility_env = os.environ | {"LATTICE_LIB_PATH": str(legacy_lib), "LD_LIBRARY_PATH": str(legacy)}
    if name == "cabi":
        cell.execute("cc-version", ["cc", "--version"])
        binary = work / "cdc-abi"
        cell.execute("c-compile", ["cc", "-std=c11", "-I", ROOT / "include", ROOT / "tests/cdc_abi.c",
                                  "-o", binary, library, f"-Wl,-rpath,{assets}"])
        output = cell.execute("c-abi", [binary], directory=work, environment=library_env)
        observed.update(named_passes(output, C_CASES))
    elif name.startswith("python-"):
        py = sys.executable
        version = cell.execute("python-version", [py, "--version"])
        require(version.strip().startswith("Python " + name.removeprefix("python-") + "."), "wrong Python runtime")
        directory = ROOT / "bindings/python"
        cell.execute("python-install", [py, "-m", "pip", "install", "-e", ".[dev]"], directory=directory)
        for label, suite, names in (
            ("python-cdc", ["tests/test_cdc_bridge.py"], PYTHON_CASES),
            ("python-regression", ["tests", "--ignore=tests/test_cdc_bridge.py"], ()),
        ):
            artifact = cell.path / f"{label}.xml"
            cell.execute(label, [py, "-m", "pytest", "-q", *suite, "--junitxml", artifact],
                         directory=directory, environment=library_env if names else compatibility_env)
            outcomes = junit(cell.attach(artifact.name), names)
            if names:
                observed.update(outcomes)
            else:
                put_json(cell.path / "python-regression-counts.json", outcomes)
                cell.attach("python-regression-counts.json")
        if name == "python-3.11":
            cell.execute("ruff", [py, "-m", "ruff", "check", "src/"], directory=directory)
            cell.execute("mypy", [py, "-m", "mypy", "src/"], directory=directory)
    elif name == "typescript":
        version = cell.execute("node-version", ["node", "--version"])
        require(version.strip().startswith("v20."), "wrong Node runtime")
        directory = ROOT / "bindings/typescript"
        cell.execute("npm-install", ["npm", "ci", "--ignore-scripts"], directory=directory)
        cell.execute("typescript-build", ["npm", "run", "build"], directory=directory)
        for label, args, names in (
            ("typescript-regression", ["--testPathIgnorePatterns=cdc_bridge.test.ts"], ()),
            ("typescript-cdc", ["--runTestsByPath", "tests/cdc_bridge.test.ts"], TS_CASES),
        ):
            report = cell.path / f"{label}.json"
            cell.execute(label, ["npm", "test", "--", "--runInBand", "--json", "--outputFile", report, *args],
                         directory=directory, environment=(library_env | {"LATTICE_REQUIRE_CDC": "1"}) if names else compatibility_env)
            observed.update(jest_report(cell.attach(report.name), names))
    elif name == "go":
        cell.execute("go-version", ["go", "version"])
        output = cell.execute("go", ["go", "test", "-json", "-count=1", "-tags", "repolocal", "./..."],
                              directory=ROOT / "bindings/go", environment=compatibility_env | {"CGO_LDFLAGS": f"-L{legacy} -Wl,-rpath,{legacy}"})
        go_report(output)
        cdc_output = cell.execute("go-cdc-link", ["go", "test", "-json", "-count=1", "-tags",
                                  "repolocal,lattice_cdc", "-run", "^TestManagedCdcBuildID$", "./internal/cgo"],
                                  directory=ROOT / "bindings/go", environment=library_env)
        go_report(cdc_output, "TestManagedCdcBuildID")
    elif name == "java":
        cell.execute("java-version", ["java", "-version"])
        directory = ROOT / "bindings/java"
        cell.execute("java", ["mvn", "--batch-mode", f"-Dlattice.lib.dir={legacy}", "clean", "test"], directory=directory,
                     environment=compatibility_env)
        reports = list((directory / "target/surefire-reports").glob("TEST-*.xml"))
        require(reports, "missing Surefire result files")
        for index, report in enumerate(sorted(reports)):
            junit(report)
            filename = f"java-{index}.xml"
            shutil.copyfile(report, cell.path / filename)
            cell.attach(filename)


def mutation_replacement(name):
    wire = ROOT / "src/stream/cdc_wire.zig"
    walk = ROOT / "src/stream/changefeed.zig"
    encode = """        encodeEventFrame(quota_allocator, &writer, sequence, event, symbol_name, &nodes) catch |err| {
            if (err == WireError.OutOfMemory and quota_state.overflowed) return WireError.QuotaLimit;
            return err;
        };"""
    if name == "NC01":
        dropped = """        if (sequence == 2) {
            std.debug.print("G01_MUTATION NC01\\n", .{});
        } else {
""" + "\n".join("    " + line for line in encode.splitlines()) + "\n        }"
        return wire, encode, dropped
    if name == "NC02":
        duplicate = """
        if (sequence == 2) {
            std.debug.print("G01_MUTATION NC02\\n", .{});
""" + "\n".join("    " + line for line in encode.splitlines()) + "\n        }"
        return wire, encode, encode + duplicate
    if name == "NC03":
        point = "    if (events == 0) return WireError.Corrupt;"
        return wire, point, point + """
    if (first == 1 and events == 2 and writer.used() == 34) {
        std.debug.print("G01_MUTATION NC03\\n", .{});
        std.mem.swap([17]u8, dst[ANCHOR_BYTES..][0..17], dst[ANCHOR_BYTES + 17 ..][0..17]);
    }"""
    if name in ("NC04-merge", "NC04-split"):
        point = "        if (event.commit_ms != null and self.seen > 0) {"
        if name == "NC04-merge":
            changed = """        if (event.commit_ms != null and self.seen > 0 and item.sequence == 3)
            std.debug.print("G01_MUTATION NC04-merge\\n", .{});
        if (event.commit_ms != null and self.seen > 0 and item.sequence != 3) {"""
        else:
            changed = """        if (self.seen > 0 and item.sequence == 2)
            std.debug.print("G01_MUTATION NC04-split\\n", .{});
        if (self.seen > 0 and (event.commit_ms != null or item.sequence == 2)) {"""
        return walk, point, changed
    point = "    })) {\n        return WireError.Mismatch;\n    }"
    return wire, point, '    })) {\n        std.debug.print("G01_MUTATION NC05\\n", .{});\n    }'


def run_mutations(cell, work, observed):
    zig = install_zig(work, "linux-x64")
    env = os.environ | {"ZIG_GLOBAL_CACHE_DIR": str(work / "zig-cache"), "ZIG_LOCAL_CACHE_DIR": str(work / "zig-local")}

    def compile_and_run(label, expected=None):
        prefix = work / label
        cell.execute(f"{label}-build", [zig, "build", "g01-t01", "--prefix", prefix, "-j1"], environment=env)
        binary = prefix / "bin/g01-t01"
        log = cell.execute(f"{label}-run", [binary], directory=work, expected=expected)
        return log, sha(binary)

    log, baseline = compile_and_run("baseline")
    named_passes(log, T01)
    records = {}
    for name, (activation, expected) in MUTATIONS.items():
        path, before, replacement = mutation_replacement(name)
        original = path.read_bytes()
        original_digest = sha(path)
        needle = before.encode()
        require(original.count(needle) == 1, f"{name}: production injection site moved or ambiguous")
        modified = original.replace(needle, replacement.encode())
        try:
            path.write_bytes(modified)
            modified_digest = sha(path)
            log, binary_digest = compile_and_run(name, expected)
            require(activation in log and binary_digest != baseline, f"{name}: mutation was not activated")
            records[name] = {
                "baselineSource": original_digest, "mutatedSource": modified_digest,
                "binarySha256": binary_digest, "activated": activation, "detected": expected,
            }
            observed[name] = "passed"
        finally:
            path.write_bytes(original)
        require(sha(path) == original_digest, f"{name}: source restoration mismatch")
    log, restored = compile_and_run("restored")
    named_passes(log, T01)
    put_json(cell.path / "mutation.json", {"baselineBinary": baseline, "restoredBinary": restored, "controls": records})
    cell.attach("mutation.json")


def expectations(name):
    if name in TARGETS:
        return dict.fromkeys(NATIVE_COMMANDS), ("ABI", *T01, *H1, *C_CASES, "C_ABI_RECOVERY")
    if name == "controls":
        return {"controls": None, "controls-resumable": None}, ("gate-controls", "resumable-controls")
    if name == "mutations":
        return MUTATION_COMMANDS, tuple(MUTATIONS)
    witness_names = PYTHON_CASES if name in PY_CELLS else {
        "cabi": C_CASES, "typescript": TS_CASES, "go": (), "java": (),
    }[name]
    return dict.fromkeys(BINDING_COMMANDS[name]), witness_names


def load_adjudication():
    manifest = load_json(ROOT / "scripts/qualification/g01_legacy_skip_adjudication.json")
    require(set(manifest) <= set(TARGETS), "adjudication manifest names unknown RIDs")
    for rid, commands in manifest.items():
        require(set(commands) <= set(LEGACY_TESTS), f"adjudication for {rid} names unknown legacy commands")
        for command, skips in commands.items():
            require(isinstance(skips, list) and len(set(skips)) == len(skips)
                    and all(isinstance(skip, str) and skip for skip in skips),
                    f"adjudication for {rid}/{command} is not a unique non-empty string list")
    return manifest


def replay_primary(path, result, name, identity, assets):
    files = result["files"]

    def artifact(filename):
        require(filename in files, f"{name}: required primary artifact {filename} not bound")
        return path / filename

    def log(command):
        return artifact(f"{command}.log").read_text(encoding="utf-8", errors="replace")

    if name in TARGETS:
        directory = assets / f"native-asset-{identity['attempt']}-{name}"
        verify_asset(directory, identity, name)
        fast_library, fast_id = verify_asset(directory / "release-fast", identity, name, "ReleaseFast")
        repeat = load_json(artifact("repeat-build.json"))
        require(repeat == {
            "rid": name, "buildId": fast_id, "firstSha256": sha(fast_library),
            "repeatSha256": sha(fast_library), "separateCaches": True,
        }, f"{name}: repeat build mismatch or missing comparison")
        for profile, source in (("managed-safe", directory), ("managed-fast", directory / "release-fast")):
            for filename in ("build-input.json", "abi.json", "asset.json"):
                require(sha(artifact(f"{profile}-{filename}")) == sha(source / filename),
                        f"{name}: artifact differs from producer receipt")
        require(sha(artifact("legacy-identity.json")) == sha(directory / "legacy/identity.json"),
                f"{name}: legacy identity differs from producer receipt")
        artifact("abi-layout.o")
        named_passes(log("t01-run"), T01)
        named_passes(log("h1-run"), H1)
        named_passes(log("cabi-run"), C_CASES)
        require("CDC_RECOVERY_CREATE_OK" in log("cabi-recovery-create"),
                f"{name}: fresh-process recovery create evidence missing")
        require("CDC_RECOVERY_VERIFY_OK" in log("cabi-recovery-verify"),
                f"{name}: fresh-process recovery verify evidence missing")
        adjudication = load_adjudication()
        for command in LEGACY_TESTS:
            counts = zig_regression_report(log(command))
            require(load_json(artifact(f"{command}-cases.json")) == counts, f"{name}: inconsistent regression inventory")
            observed = sorted(counts["skipped"])
            sealed = adjudication.get(name, {}).get(command, [])
            require(observed == sealed,
                    f"{name}/{command}: legacy test skips differ from the sealed adjudication: "
                    f"observed {observed} adjudicated {sealed}")
    elif name == "controls":
        require(re.search(r"Ran 14 tests", log("controls")) and re.search(r"^OK\s*$", log("controls"), re.MULTILINE),
                "qualification rejection controls incomplete")
        require(re.search(r"^OK\s*$", log("controls-resumable"), re.MULTILINE),
                "resumable aggregation controls incomplete")
    elif name == "mutations":
        report = load_json(artifact("mutation.json"))
        require(set(report.get("controls", {})) == set(MUTATIONS), "missing mutation records")
        named_passes(log("baseline-run"), T01)
        named_passes(log("restored-run"), T01)
        for control, (activation, detected) in MUTATIONS.items():
            entry = report["controls"][control]
            output = log(f"{control}-run")
            require(activation in output and detected in output and entry.get("activated") == activation
                    and entry.get("detected") == detected and entry.get("baselineSource") != entry.get("mutatedSource")
                    and entry.get("binarySha256") != report.get("baselineBinary"),
                    f"{control}: activation or intended detection missing")
    else:
        directory = assets / f"native-asset-{identity['attempt']}-linux-x64"
        library, build_id = verify_asset(directory, identity, "linux-x64")
        proof = load_json(artifact("loaded-library.json"))
        require(proof.get("buildId") == build_id and proof.get("librarySha256") == sha(library)
                and proof.get("exports") == exports_from_header() and proof.get("capabilities") == 127,
                f"{name}: loader precheck differs from producer evidence")
        if name == "cabi":
            named_passes(log("c-abi"), C_CASES)
        elif name.startswith("python-"):
            junit(artifact("python-cdc.xml"), PYTHON_CASES)
            junit(artifact("python-regression.xml"))
        elif name == "typescript":
            jest_report(artifact("typescript-cdc.json"), TS_CASES)
            jest_report(artifact("typescript-regression.json"), ())
        elif name == "go":
            go_report(log("go"))
            go_report(log("go-cdc-link"), "TestManagedCdcBuildID")
        elif name == "java":
            reports = [file for file in files if re.fullmatch(r"java-\d+\.xml", file)]
            require(reports, "missing required Surefire primary evidence")
            for file in reports:
                junit(artifact(file))


def go_report(output, required=None):
    events = [json.loads(line) for line in output.splitlines() if line.strip()]
    require(events and not any(event.get("Action") == "fail" for event in events), "Go failed or missing")
    started = {(event.get("Package"), event["Test"]) for event in events
               if event.get("Action") == "run" and "Test" in event}
    terminal = {(event.get("Package"), event["Test"]) for event in events
                if event.get("Action") == "pass" and "Test" in event}
    require(started and terminal == started, "Go test missing or skipped")
    if required:
        require({name for _, name in terminal} == {required}, "Go managed build-ID witness absent")


CELL_JOB_NAMES = {"linux-x64": "Native linux-x64", "win-x64": "Native win-x64",
                  "osx-arm64": "Native osx-arm64", "controls": "controls", "mutations": "mutations"}
CELL_RUNNER_LABELS = {"linux-x64": ["ubuntu-24.04"], "win-x64": ["windows-2025"],
                      "osx-arm64": ["macos-15"], "controls": ["ubuntu-24.04"],
                      "mutations": ["ubuntu-24.04"]}
IDENTITY_BIND_FIELDS = ("repository", "commit", "tree", "workflow", "run")


def job_name(cell):
    return CELL_JOB_NAMES.get(cell, f"G01 {cell}")


def cell_labels(cell):
    return CELL_RUNNER_LABELS.get(cell, ["ubuntu-24.04"])


class JobsClient:
    """Read-only GitHub Actions job access for receipt provenance verification.

    Used only when evidence from more than one attempt of the same run contributes
    to the verdict, or to classify a missing cell. Every method fails closed:
    unverifiable provenance raises instead of assuming.
    """

    def __init__(self):
        import urllib.request
        self.repository = os.environ["GITHUB_REPOSITORY"]
        self.run_id = os.environ["GITHUB_RUN_ID"]
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise Rejected("provenance verification requires GITHUB_TOKEN")
        self.token = token
        self.api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
        self._jobs = {}

    def _get(self, path):
        import urllib.request
        request = urllib.request.Request(
            f"{self.api}{path}", headers={"Authorization": f"Bearer {self.token}",
                                          "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    def attempt_jobs(self, attempt):
        if attempt not in self._jobs:
            data = self._get(f"/repos/{self.repository}/actions/runs/{self.run_id}"
                             f"/attempts/{attempt}/jobs?per_page=100")
            self._jobs[attempt] = data.get("jobs", [])
        return self._jobs[attempt]

    def job_view(self, cell, attempt):
        name = job_name(cell)
        for job in self.attempt_jobs(attempt):
            if job.get("name") == name:
                return {"conclusion": job.get("conclusion"), "steps": len(job.get("steps") or []),
                        "labels": list(job.get("labels") or []), "id": job.get("id")}
        return None

    def acquisition_blocked(self, cell, attempt):
        view = self.job_view(cell, attempt)
        if view is None:
            return False
        if view["conclusion"] == "cancelled" and view["steps"] == 0:
            return True
        return False


def find_receipt(base, name):
    found = []
    for path in base.iterdir():
        if path.is_dir() and re.fullmatch(rf"g01-\d+-{re.escape(name)}", path.name):
            found.append(path)
    require(len(found) == 1, f"{name}: expected exactly one receipt across all attempts, "
                             f"found {[p.name for p in sorted(found)]}")
    return found[0]


def reconcile_identity(path, identity, name):
    recorded = load_json(path / "identity.json")
    mismatched = [field for field in IDENTITY_BIND_FIELDS if recorded.get(field) != identity.get(field)]
    require(not mismatched, f"{name}: receipt identity mismatch on {mismatched}")
    attempt = recorded.get("attempt")
    require(isinstance(attempt, str) and re.fullmatch(r"\d+", attempt),
            f"{name}: invalid attempt identity")
    return dict(identity, attempt=attempt)


def classify_missing(client, cell, current_attempt):
    """Truthfully classify why a required cell has no admissible receipt."""
    if client is None:
        return "unclassified-missing-evidence"
    try:
        seen = []
        for attempt in range(1, int(current_attempt) + 1):
            view = client.job_view(cell, str(attempt))
            if view is None:
                continue
            if view["conclusion"] == "cancelled" and view["steps"] == 0:
                seen.append(f"attempt {attempt}: runner not acquired (cancelled, 0 executed steps)")
            elif view["conclusion"] == "success":
                seen.append(f"attempt {attempt}: job succeeded but evidence rejected")
            elif view["conclusion"] is None:
                seen.append(f"attempt {attempt}: job incomplete")
            else:
                seen.append(f"attempt {attempt}: job {view['conclusion']}")
        return "; ".join(seen) if seen else "no producing job found in any attempt"
    except (OSError, ValueError, KeyError) as error:
        return f"classification unavailable ({error})"


def check_aggregate(base, assets, identity, result_path, names=None, client=None, providers=None):
    names = names if names is not None else [*TARGETS, *BINDING_COMMANDS, "controls", "mutations"]
    if providers is None:
        providers = {name: os.environ.get(f"{name.upper()}_RESULT") for name in
                     ("control", "linux", "native", "binding", "mutation")}
    outcomes, provenance = {}, {}
    for name in names:
        expected, witnesses = expectations(name)
        try:
            path = find_receipt(base, name)
            cell_identity = reconcile_identity(path, identity, name)
            result = verify_cell(path, cell_identity, name, expected, witnesses)
            replay_primary(path, result, name, cell_identity, assets)
            outcomes[name] = "pass"
            provenance[name] = {"attempt": cell_identity["attempt"], "receipt": path.name}
        except (Rejected, KeyError, TypeError, ValueError, OSError) as error:
            outcomes[name] = str(error)
    cross_attempt = any(provenance[name]["attempt"] != identity["attempt"]
                        for name in outcomes if outcomes[name] == "pass")
    if cross_attempt:
        # Same-candidate multi-attempt aggregation: every admitted cell must be
        # provenance-verified against the producing job of its own attempt, on the
        # contracted runner class. Unverifiable provenance rejects.
        try:
            if client is None:
                client = JobsClient()
            for name in [cell for cell, status in outcomes.items() if status == "pass"]:
                view = client.job_view(name, provenance[name]["attempt"])
                require(view is not None and view["conclusion"] == "success",
                        f"{name}: producing job in attempt {provenance[name]['attempt']} "
                        f"does not corroborate the receipt")
                require(set(cell_labels(name)) <= set(view["labels"]),
                        f"{name}: receipt produced on unauthorized runner {view['labels']}")
        except (Rejected, KeyError, TypeError, ValueError, OSError) as error:
            for name in [cell for cell, status in outcomes.items() if status == "pass"]:
                outcomes[name] = f"{name}: provenance verification failed: {error}"
    elif not all(status == "success" for status in providers.values()):
        for name, status in outcomes.items():
            if status == "pass":
                outcomes[name] = f"{name}: provider outcomes rejected: {providers}"
    accepted = all(status == "pass" for status in outcomes.values())
    missing = {name: classify_missing(client, name, identity["attempt"])
               for name, status in outcomes.items() if status != "pass"}
    put_json(result_path, {"identity": identity, "requiredCells": names, "actualCells": outcomes,
                           "cellProvenance": provenance, "missingCellClassification": missing,
                           "providerOutcomes": providers, "multiAttempt": bool(cross_attempt),
                           "passed": accepted})
    require(accepted, f"mandatory evidence rejected: {outcomes} / {missing or providers}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cell", choices=[*TARGETS, *BINDING_COMMANDS, "mutations", "controls", "aggregate"])
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--receipts", type=Path)
    args = parser.parse_args()
    identity = checkout_identity()
    base = Path(os.environ["RUNNER_TEMP"]) / f"g01-{identity['run']}-{identity['attempt']}"
    if args.cell == "aggregate":
        base.mkdir(parents=True, exist_ok=True)
        check_aggregate(args.receipts.resolve(), args.assets.resolve(), identity, base / "aggregate.json")
        return
    work = base / "work"
    work.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        Path(ROOT.anchor, "tmp").mkdir(exist_ok=True)
    cell = Cell(base / "receipt", identity, args.cell)
    commands, expected_names = expectations(args.cell)
    observed = {}
    error = None
    try:
        if args.cell in TARGETS:
            run_native(cell, work, base / "asset", observed)
        elif args.cell == "controls":
            output = cell.execute("controls", [sys.executable, "-B", ROOT / "scripts/qualification/test_g01_gate.py"])
            require(re.search(r"Ran 14 tests", output) and re.search(r"^OK\s*$", output, re.MULTILINE), "incomplete control execution")
            observed["gate-controls"] = "passed"
            output = cell.execute("controls-resumable", [sys.executable, "-B", ROOT / "scripts/qualification/test_g01_resumable.py"])
            require(re.search(r"^OK\s*$", output, re.MULTILINE), "incomplete resumable-aggregation control execution")
            observed["resumable-controls"] = "passed"
        elif args.cell == "mutations":
            run_mutations(cell, work, observed)
        else:
            run_binding(cell, work, args.assets.resolve(strict=True), observed)
        require(set(observed) == set(expected_names), "mandatory witnesses absent")
    except Exception as failure:
        error = failure
        raise
    finally:
        cell.finish(commands, observed, error)
    verify_cell(cell.path, identity, args.cell, commands, expected_names)


if __name__ == "__main__":
    try:
        main()
    except (Rejected, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
