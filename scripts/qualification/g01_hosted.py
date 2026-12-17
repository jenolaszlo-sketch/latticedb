"""Hosted G01 recipes and evidence reconciliation for the native candidate."""

import argparse
import ctypes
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
T01 = ("G01_T01_LEDGER", "G01_T01_STALE_ANCHOR")
H1 = ("G01_H1_ENROLLMENT_SYNC_CUTS", "G01_H1_ACKNOWLEDGED_COMMIT_REOPEN")
C_CASES = tuple("C_ABI_" + key for key in (
    "info", "null_arguments", "enroll_and_identity", "read_against_a_ledger", "limits",
    "anchor_and_verify", "audit_and_trim", "disabled_feed", "read_only_handle",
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
NATIVE_COMMANDS = ("zig-version", "format", "managed-build", "c-layout", "legacy-build", "unit", "integration",
                   "crash", "fuzz", "t01-build", "t01-run", "h1-build", "h1-run")
BINDING_COMMANDS = {
    "cabi": ("cc-version", "c-compile", "c-abi"),
    "python-3.9": ("python-version", "python-install", "python-cdc", "python-regression"),
    "python-3.11": ("python-version", "python-install", "python-cdc", "python-regression", "ruff", "mypy"),
    "python-3.12": ("python-version", "python-install", "python-cdc", "python-regression"),
    "typescript": ("node-version", "npm-install", "typescript-build", "typescript-regression", "typescript-cdc"),
    "go": ("go-version", "go"),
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


def flags_for(rid):
    return ["-Dtarget=" + TARGETS[rid][2], "-Doptimize=ReleaseSafe", "-Dmanaged-cdc=true", "-j1"]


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


def build_input(identity, rid, compiler):
    base = "5100df162dee2419159fd6893bcfca861059c6b2"
    return {
        "abi": 1, "anchor": 2, "bits": 127,
        "baseCommit": base, "baseTree": source_tree(base), "commit": identity["commit"], "tree": identity["tree"],
        "patches": [], "headerSha256": sha(ROOT / "include/lattice.h"), "licenseSha256": sha(ROOT / "LICENSE"),
        "compilerSha256": sha(compiler), "archiveSha256": TARGETS[rid][5], "zig": ZIG,
        "flags": flags_for(rid), "target": TARGETS[rid][2], "rid": rid, "sdk": "zig-bundled",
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


def verify_asset(asset_path, identity, rid):
    asset = load_json(asset_path / "asset.json")
    require(asset.get("identity") == identity and asset.get("rid") == rid, "native asset identity mismatch")
    build_path = asset_path / "build-input.json"
    manifest = load_json(build_path)
    require(build_path.read_bytes() == json_bytes(manifest), "noncanonical build-input manifest")
    require(manifest.get("commit") == identity["commit"] and manifest.get("tree") == identity["tree"]
            and manifest.get("rid") == rid and manifest.get("flags") == flags_for(rid)
            and manifest.get("archiveSha256") == TARGETS[rid][5]
            and manifest.get("headerSha256") == sha(ROOT / "include/lattice.h")
            and manifest.get("recipeSha256") == sha(Path(__file__)), "wrong build inputs")
    abi = load_json(asset_path / "abi.json")
    require(asset.get("abiSha256") == sha(asset_path / "abi.json"), "native ABI digest mismatch")
    require(abi.get("cLayout") == "passed" and abi.get("buildId") == sha(build_path)
            and abi.get("capabilities") == 127 and abi.get("exports") == exports_from_header(), "invalid native ABI evidence")
    library = asset_path / TARGETS[rid][3]
    require(library.is_file() and sha(library) == asset.get("librarySha256") == abi.get("librarySha256"),
            "wrong native library digest")
    return library, sha(build_path)


def run_native(cell, work, assets, observed):
    rid = cell.name
    os_name, machines, target, filename, *_ = TARGETS[rid]
    require(platform.system() == os_name and platform.machine().lower() in machines, "wrong native runner for RID")
    zig = install_zig(work, rid)
    require(cell.execute("zig-version", [zig, "version"]).strip() == ZIG, "wrong Zig release")
    manifest = build_input(cell.identity, rid, zig)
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
    cell.execute("c-layout", [zig, "cc", "-target", target, "-std=c11", "-I", ROOT / "include",
                              "-fsyntax-only", ROOT / "tests/g01_abi_layout.c"], environment=env)
    metadata["cLayout"] = "passed"
    shutil.copyfile(library, assets / filename)
    put_json(assets / "abi.json", metadata)
    put_json(assets / "asset.json", {
        "identity": cell.identity, "rid": rid, "librarySha256": sha(assets / filename),
        "abiSha256": sha(assets / "abi.json"),
    })
    verify_asset(assets, cell.identity, rid)
    observed["ABI"] = "passed"

    cell.execute("format", [zig, "fmt", "--check", "."], environment=env)
    cell.execute("legacy-build", [zig, "build", "--prefix", work / "legacy", *legacy], environment=env)
    for name in ("unit", "integration", "crash", "fuzz"):
        step = {"unit": "test", "integration": "integration-test", "crash": "crash-test"}.get(name, "fuzz")
        cell.execute(name, [zig, "build", step, *legacy, "--test-timeout", "10m"], environment=env)
    for label, required in (("t01", T01), ("h1", H1)):
        cell.execute(f"{label}-build", [zig, "build", f"g01-{label}", "--prefix", prefix, *flags], environment=env)
        executable = prefix / "bin" / (f"g01-{label}" + (".exe" if rid == "win-x64" else ""))
        output = cell.execute(f"{label}-run", [executable], directory=work, environment=env)
        observed.update(named_passes(output, required))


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
    library_env = os.environ | {"LATTICE_LIB_PATH": str(assets), "LD_LIBRARY_PATH": str(assets)}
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
                         directory=directory, environment=library_env)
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
                         directory=directory, environment=library_env | {"LATTICE_REQUIRE_CDC": "1"})
            observed.update(jest_report(cell.attach(report.name), names))
    elif name == "go":
        cell.execute("go-version", ["go", "version"])
        output = cell.execute("go", ["go", "test", "-json", "-count=1", "-tags", "repolocal", "./..."],
                              directory=ROOT / "bindings/go", environment=library_env)
        require(re.search(r'"Action":"pass".*"Test":', output), "Go found no executed tests")
    elif name == "java":
        cell.execute("java-version", ["java", "-version"])
        directory = ROOT / "bindings/java"
        cell.execute("java", ["mvn", "--batch-mode", "clean", "test"], directory=directory, environment=library_env)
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
    encode = "        try encodeEventFrame(&writer, sequence, event, symbol_name);"
    if name == "NC01":
        return wire, encode, """        if (sequence == 2) {
            std.debug.print("G01_MUTATION NC01\\n", .{});
        } else {
            try encodeEventFrame(&writer, sequence, event, symbol_name);
        }"""
    if name == "NC02":
        return wire, encode, encode + """
        if (sequence == 2) {
            std.debug.print("G01_MUTATION NC02\\n", .{});
            try encodeEventFrame(&writer, sequence, event, symbol_name);
        }"""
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
        return dict.fromkeys(NATIVE_COMMANDS), ("ABI", *T01, *H1)
    if name == "controls":
        return {"controls": None}, ("gate-controls",)
    if name == "mutations":
        return MUTATION_COMMANDS, tuple(MUTATIONS)
    witness_names = PYTHON_CASES if name in PY_CELLS else {
        "cabi": C_CASES, "typescript": TS_CASES, "go": (), "java": (),
    }[name]
    return dict.fromkeys(BINDING_COMMANDS[name]), witness_names


def check_aggregate(base, identity, result_path):
    outcomes = {}
    names = [*TARGETS, *BINDING_COMMANDS, "controls", "mutations"]
    for name in names:
        expected, witnesses = expectations(name)
        try:
            verify_cell(base / f"g01-{identity['attempt']}-{name}", identity, name, expected, witnesses)
            outcomes[name] = "pass"
        except (Rejected, KeyError, TypeError, ValueError) as error:
            outcomes[name] = str(error)
    accepted = all(status == "pass" for status in outcomes.values())
    put_json(result_path, {"identity": identity, "requiredCells": names, "actualCells": outcomes, "passed": accepted})
    require(accepted, f"mandatory evidence rejected: {outcomes}")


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
        check_aggregate(args.receipts.resolve(strict=True), identity, base / "aggregate.json")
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
            require(re.search(r"Ran 14 tests", output) and "skipped" not in output.lower(), "incomplete control execution")
            observed["gate-controls"] = "passed"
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
