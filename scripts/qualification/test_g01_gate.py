"""Executable rejection controls for the G01 receipt validator."""
import copy
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from g01_gate import Cell, Rejected, load_json, put_json, verify_cell

IDENTITY = {"commit": "a" * 40, "tree": "b" * 40, "workflow": "a" * 40, "run": "2", "attempt": "1"}
COMMANDS = {"compile": None, "required": None, "abi": None}
WITNESSES = {"one": "passed", "two": "passed"}


class GateControls(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cell = Cell(self.root / "fixture", IDENTITY, "fixture")
        for name in COMMANDS:
            self.cell.execute(name, [sys.executable, "-c", "print('fixture')"])
        self.cell.finish(COMMANDS, WITNESSES)
        self.receipt = self.cell.path / "result.json"

    def check(self, identity=IDENTITY):
        return verify_cell(self.cell.path, identity, "fixture", COMMANDS, WITNESSES)

    def revise(self, change):
        result = load_json(self.receipt)
        change(result)
        self.receipt.unlink()
        put_json(self.receipt, result)

    def reject_change(self, change):
        self.revise(change)
        with self.assertRaises(Rejected):
            self.check()

    def subprocess_failure(self, program, status, timeout=30):
        with self.assertRaises(Rejected):
            self.cell.execute("control", [sys.executable, "-c", program], directory=self.root, timeout=timeout)
        self.assertEqual(self.cell.report["commands"]["control"]["status"], status)

    def test_complete_primary_receipt(self):
        self.check()

    def test_nonzero(self):
        self.subprocess_failure("raise SystemExit(4)", "failed")

    @unittest.skipIf(os.name == "nt", "abort classification is exercised on Linux")
    def test_abort(self):
        self.subprocess_failure(
            "import os,resource; resource.setrlimit(resource.RLIMIT_CORE,(0,0)); os.abort()", "aborted"
        )

    def test_compile_failure(self):
        self.subprocess_failure('compile("def broken(", "<invalid-fixture>", "exec")', "failed")
        self.assertIn("SyntaxError", (self.cell.path / "control.log").read_text())

    def test_timeout(self):
        self.subprocess_failure("import time; time.sleep(10)", "timeout", timeout=0.1)

    def test_missing_identifier(self):
        self.reject_change(lambda item: item["witnesses"].pop("one"))

    def test_skipped(self):
        self.reject_change(lambda item: item["witnesses"].update(one="skipped"))

    def test_missing_result(self):
        self.receipt.unlink()
        with self.assertRaises(Rejected):
            self.check()

    def test_malformed_result(self):
        self.receipt.write_text('{"truncated":')
        with self.assertRaises(Rejected):
            self.check()

    def test_wrong_commit(self):
        with self.assertRaises(Rejected):
            self.check(IDENTITY | {"commit": "c" * 40})

    def test_incorrect_binary(self):
        # The same digest mechanism binds raw result files and binary bytes.
        def add_binary(item):
            from g01_gate import sha
            library = self.cell.path / "library.so"
            library.write_bytes(b"selected binary")
            item["files"][library.name] = sha(library)
            library.write_bytes(b"different binary")
        self.reject_change(add_binary)

    def test_failed_mandatory_abi(self):
        self.reject_change(lambda item: item["commands"]["abi"].update(exit=1, status="failed"))

    def test_incomplete_coverage(self):
        self.reject_change(lambda item: item["commands"].pop("compile"))

    def test_stale_attempt(self):
        with self.assertRaises(Rejected):
            self.check(IDENTITY | {"attempt": "2"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
