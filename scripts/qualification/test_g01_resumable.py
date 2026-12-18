"""Deterministic controls for the provenance-bound resumable aggregation.

These controls exercise the aggregate's evidence-equivalence and rejection
behaviour offline, against receipts produced by the real gate machinery in a
temporary directory. They are a qualification-infrastructure control suite: a
failure here blocks the controls cell, not the native implementation.
"""

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

import g01_hosted
import g01_gate
from g01_gate import Cell
from g01_hosted import expectations

IDENTITY = {"repository": "example/repo", "commit": "a" * 40, "tree": "b" * 40,
            "workflow": "a" * 40, "run": "123", "attempt": "2"}


class FakeJobsClient:
    def __init__(self, jobs):
        self.jobs = jobs

    def job_view(self, cell, attempt):
        return self.jobs.get((cell, str(attempt)))


def build_receipt(base, identity, name):
    """Produce a genuine, self-consistent controls receipt via the gate machinery."""
    expected, witnesses = expectations(name)
    cell = Cell(base / f"g01-{identity['attempt']}-{name}", identity, name)
    observed = {}
    for command in expected:
        if command == "controls":
            cell.execute(command, [sys.executable, "-c", "print('Ran 14 tests'); print('OK')"])
        else:
            cell.execute(command, [sys.executable, "-c", "print('OK')"])
        observed[{"controls": "gate-controls"}.get(command, "resumable-controls")] = "passed"
    cell.finish(expected, observed)
    return cell.path


def run_aggregate(base, names, identity=IDENTITY, client=None, providers=None):
    if providers is None:
        providers = {name: "success" for name in ("control", "linux", "native", "binding", "mutation")}
    result_path = base / "aggregate.json"
    error = None
    try:
        g01_hosted.check_aggregate(base, base / "assets", identity, result_path,
                                   names=names, client=client, providers=providers)
    except g01_hosted.Rejected as failure:
        error = str(failure)
    verdict = json.loads(result_path.read_bytes()) if result_path.exists() else None
    return error, verdict


class ResumableAggregationControls(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.names = ["controls"]

    def tearDown(self):
        self._tmp.cleanup()

    def test_complete_single_attempt_evidence_admits(self):
        build_receipt(self.base, IDENTITY, "controls")
        error, verdict = run_aggregate(self.base, self.names)
        self.assertIsNone(error)
        self.assertTrue(verdict["passed"])
        self.assertFalse(verdict["multiAttempt"])
        self.assertEqual(verdict["cellProvenance"]["controls"]["attempt"], "2")

    def test_equivalent_same_candidate_multi_attempt_admits(self):
        build_receipt(self.base, dict(IDENTITY, attempt="1"), "controls")
        client = FakeJobsClient({("controls", "1"): {"conclusion": "success", "steps": 4,
                                                     "labels": ["ubuntu-24.04"]}})
        error, verdict = run_aggregate(self.base, self.names, client=client)
        self.assertIsNone(error)
        self.assertTrue(verdict["passed"])
        self.assertTrue(verdict["multiAttempt"])
        self.assertEqual(verdict["cellProvenance"]["controls"]["attempt"], "1")

    def test_single_attempt_provider_rejection_preserved(self):
        build_receipt(self.base, IDENTITY, "controls")
        error, verdict = run_aggregate(self.base, self.names,
                                       providers={"control": "success", "linux": "success",
                                                  "native": "abandoned", "binding": "success",
                                                  "mutation": "success"})
        self.assertIsNotNone(error)
        self.assertFalse(verdict["passed"])

    def test_missing_cell_rejected_and_classified(self):
        build_receipt(self.base, IDENTITY, "controls")
        client = FakeJobsClient({("osx-arm64", "1"): {"conclusion": "cancelled", "steps": 0,
                                                      "labels": ["macos-15"]},
                                 ("osx-arm64", "2"): {"conclusion": "cancelled", "steps": 0,
                                                      "labels": ["macos-15"]}})
        error, verdict = run_aggregate(self.base, ["controls", "osx-arm64"], client=client)
        self.assertIsNotNone(error)
        self.assertFalse(verdict["passed"])
        self.assertIn("runner not acquired", verdict["missingCellClassification"]["osx-arm64"])

    def test_executed_failure_classified_distinctly(self):
        build_receipt(self.base, IDENTITY, "controls")
        client = FakeJobsClient({("osx-arm64", "2"): {"conclusion": "failure", "steps": 12,
                                                      "labels": ["macos-15"]}})
        error, verdict = run_aggregate(self.base, ["controls", "osx-arm64"], client=client)
        self.assertIn("job failure", verdict["missingCellClassification"]["osx-arm64"])

    def test_wrong_candidate_sha_rejected(self):
        path = build_receipt(self.base, dict(IDENTITY, commit="c" * 40), "controls")
        error, _ = run_aggregate(self.base, self.names)
        self.assertIn("identity mismatch on ['commit']", error)

    def test_modified_workflow_identity_rejected(self):
        build_receipt(self.base, dict(IDENTITY, workflow="d" * 40), "controls")
        error, _ = run_aggregate(self.base, self.names)
        self.assertIn("identity mismatch on ['workflow']", error)

    def test_historical_evidence_from_other_run_rejected(self):
        build_receipt(self.base, dict(IDENTITY, run="999"), "controls")
        error, _ = run_aggregate(self.base, self.names)
        self.assertIn("identity mismatch on ['run']", error)

    def test_invalid_artifact_digest_rejected(self):
        path = build_receipt(self.base, IDENTITY, "controls")
        (path / "controls.log").write_bytes(b"tampered evidence")
        error, verdict = run_aggregate(self.base, self.names)
        self.assertIsNotNone(error)
        self.assertIn("missing/changed artifact", error)
        self.assertFalse(verdict["passed"])

    def test_duplicate_receipts_rejected(self):
        build_receipt(self.base, IDENTITY, "controls")
        build_receipt(self.base, dict(IDENTITY, attempt="1"), "controls")
        error, _ = run_aggregate(self.base, self.names)
        self.assertIn("expected exactly one receipt across all attempts", error)

    def test_missing_batch_rejected(self):
        error, verdict = run_aggregate(self.base, self.names)
        self.assertIn("found []", error)
        self.assertFalse(verdict["passed"])

    def test_unexpected_skip_rejected(self):
        expected, witnesses = expectations("controls")
        cell = Cell(self.base / f"g01-{IDENTITY['attempt']}-controls", IDENTITY, "controls")
        observed = {}
        for command in expected:
            cell.execute(command, [sys.executable, "-c", "print('OK')"])
            observed[{"controls": "gate-controls"}.get(command, "resumable-controls")] = "passed"
        observed["gate-controls"] = "skipped"
        cell.finish(expected, observed)
        error, _ = run_aggregate(self.base, self.names)
        self.assertIn("failed or skipped witness", error)

    def test_failed_test_concealed_by_job_success_rejected(self):
        expected, witnesses = expectations("controls")
        cell = Cell(self.base / f"g01-{IDENTITY['attempt']}-controls", IDENTITY, "controls")
        observed = {}
        for command in expected:
            cell.execute(command, [sys.executable, "-c", "print('OK')"])
            observed[{"controls": "gate-controls"}.get(command, "resumable-controls")] = "passed"
        cell.finish(expected, observed, error=RuntimeError("a witness failed"))
        client = FakeJobsClient({("controls", "2"): {"conclusion": "success", "steps": 4,
                                                     "labels": ["ubuntu-24.04"]}})
        error, verdict = run_aggregate(self.base, self.names, client=client)
        self.assertIn("mandate failed", error)
        self.assertFalse(verdict["passed"])

    def test_unauthorized_runner_substitution_rejected(self):
        build_receipt(self.base, dict(IDENTITY, attempt="1"), "controls")
        client = FakeJobsClient({("controls", "1"): {"conclusion": "success", "steps": 4,
                                                     "labels": ["windows-2025"]}})
        error, verdict = run_aggregate(self.base, self.names, client=client)
        self.assertIn("unauthorized runner", error)
        self.assertFalse(verdict["passed"])

    def test_interrupted_execution_rejected(self):
        expected, witnesses = expectations("controls")
        cell = Cell(self.base / f"g01-{IDENTITY['attempt']}-controls", IDENTITY, "controls")
        observed = {}
        try:
            cell.execute("controls", [sys.executable, "-c", "raise SystemExit(1)"])
        except g01_gate.Rejected:
            pass
        observed["gate-controls"] = "passed"
        cell.execute("controls-resumable", [sys.executable, "-c", "print('OK')"])
        observed["resumable-controls"] = "passed"
        # force the recorded status to the interrupted classification the gate would write
        cell.report["commands"]["controls"]["status"] = "timeout"
        cell.finish(expected, observed)
        error, _ = run_aggregate(self.base, self.names)
        self.assertIn("failure", error)


class ObservabilityControls(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cell = Cell(Path(self._tmp.name) / "cell", IDENTITY, "controls")

    def tearDown(self):
        self._tmp.cleanup()

    def test_execution_timing_recorded(self):
        self.cell.execute("controls", [sys.executable, "-c", "print('OK')"])
        outcome = self.cell.report["commands"]["controls"]
        self.assertIn("startedAt", outcome)
        self.assertIn("finishedAt", outcome)
        self.assertIsInstance(outcome["elapsedSeconds"], float)

    def test_stall_detection_classifies_and_terminates(self):
        started = time.time()
        try:
            self.cell.execute("controls", [sys.executable, "-c",
                                           "import time; print('started', flush=True); time.sleep(120)"],
                              stall_timeout=1, timeout=300)
        except g01_gate.Rejected:
            pass
        outcome = self.cell.report["commands"]["controls"]
        self.assertEqual(outcome["status"], "stalled")
        self.assertLess(time.time() - started, 90)
        self.assertNotEqual(outcome["exit"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
