"""Fail-closed G01 command receipts and aggregate validation."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess


class Rejected(RuntimeError):
    """Mandatory evidence was failed, absent, or associated with another run."""


def require(condition, reason):
    if not condition:
        raise Rejected(reason)


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def put_json(path, value):
    with path.open("xb") as stream:
        stream.write(json_bytes(value))


def load_json(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), f"{path}: duplicate JSON field")
        return result

    try:
        return json.loads(path.read_bytes(), object_pairs_hook=unique)
    except (OSError, ValueError) as error:
        raise Rejected(f"{path}: {error}") from error


def checkout_identity():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, timeout=30).strip()

    expected = os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}", expected), "invalid provider SHA")
    require(git("rev-parse", "HEAD") == expected, "checkout is not the selected commit")
    require(os.environ["GITHUB_WORKFLOW_SHA"] == expected, "workflow is not at the selected commit")
    return {
        "repository": os.environ["GITHUB_REPOSITORY"],
        "commit": expected,
        "tree": git("rev-parse", "HEAD^{tree}"),
        "workflow": os.environ["GITHUB_WORKFLOW_SHA"],
        "run": os.environ["GITHUB_RUN_ID"],
        "attempt": os.environ["GITHUB_RUN_ATTEMPT"],
    }


def run_status(returncode):
    if returncode == 0:
        return "passed"
    if returncode < 0 or returncode >= 0x80000000:
        return "aborted"
    return "failed"


def terminate(process):
    if os.name == "nt":
        subprocess.run(["taskkill", "/pid", str(process.pid), "/t", "/f"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        process.kill()


class Cell:
    def __init__(self, path, identity, name):
        self.path = path
        self.path.mkdir(exist_ok=False, parents=True)
        self.identity = identity
        self.name = name
        self.report = {"schema": 1, "identity": identity, "cell": name, "commands": {}, "files": {}}
        put_json(path / "identity.json", identity)

    def attach(self, filename):
        path = self.path / filename
        if not path.is_file() or path.stat().st_size == 0:
            raise Rejected(f"{self.name}: missing or empty result {filename}")
        self.report["files"][filename] = sha(path)
        return path

    def execute(self, name, args, *, directory=None, environment=None, timeout=720, expected=None):
        require(name not in self.report["commands"], f"duplicate command {name}")
        args = [str(arg) for arg in args]
        executable = shutil.which(args[0])
        if executable and os.name == "nt" and Path(executable).suffix.lower() in (".cmd", ".bat"):
            args = [os.environ["COMSPEC"], "/d", "/s", "/c", subprocess.list2cmdline(args)]
        log = self.path / f"{name}.log"
        result = {"argv": args, "exit": None, "status": "not-started", "expected": expected}
        with log.open("xb") as stream:
            try:
                process = subprocess.Popen(
                    args, cwd=directory, env=environment, stdout=stream, stderr=subprocess.STDOUT,
                    start_new_session=os.name != "nt",
                )
                try:
                    result["exit"] = process.wait(timeout=timeout)
                    result["status"] = run_status(result["exit"])
                except subprocess.TimeoutExpired:
                    result["status"] = "timeout"
                    terminate(process)
                    result["exit"] = process.wait(timeout=20)
            except OSError as error:
                stream.write(str(error).encode())
        self.report["files"][log.name] = sha(log)
        self.report["commands"][name] = result
        data = log.read_text(encoding="utf-8", errors="replace")
        print(f"{self.name}/{name}: {result['status']} exit={result['exit']}", flush=True)
        if expected is None:
            require(result["status"] == "passed", f"{name} did not pass; see {log.name}\n{data[-5000:]}")
        else:
            require(result["status"] == "failed" and expected in data,
                    f"{name}: required oracle failure {expected!r} absent; see {log.name}\n{data[-3000:]}")
        return data

    def finish(self, expected, witnesses, error=None):
        self.report["required"] = list(expected)
        self.report["witnesses"] = witnesses
        self.report["error"] = str(error) if error else None
        self.report["verdict"] = "pass" if error is None else "fail"
        put_json(self.path / "result.json", self.report)


def verify_cell(path, identity, name, expected, required_witnesses):
    result = load_json(path / "result.json")
    require(load_json(path / "identity.json") == identity, f"{name}: wrong/missing primary checkout identity")
    require(result.get("schema") == 1 and result.get("cell") == name, f"{name}: wrong result schema/cell")
    require(result.get("identity") == identity, f"{name}: wrong source revision or stale attempt")
    require(result.get("verdict") == "pass" and result.get("error") is None, f"{name}: mandate failed")
    commands = result.get("commands")
    require(isinstance(commands, dict) and set(commands) == set(expected), f"{name}: incomplete command coverage")
    require(result.get("required") == list(expected), f"{name}: wrong required command list")
    observed = result.get("witnesses")
    require(isinstance(observed, dict) and set(observed) == set(required_witnesses), f"{name}: missing or extra witnesses")
    require(all(status == "passed" for status in observed.values()), f"{name}: failed or skipped witness")
    files = result.get("files")
    require(isinstance(files, dict) and len(files) >= len(expected), f"{name}: missing evidence files")
    for command, wanted in expected.items():
        outcome = commands[command]
        require(isinstance(outcome, dict) and outcome.get("expected") == wanted, f"{name}/{command}: unexpected receipt")
        if wanted is None:
            require(type(outcome.get("exit")) is int and outcome["exit"] == 0 and outcome.get("status") == "passed", f"{name}/{command}: failure")
        else:
            require(outcome.get("status") == "failed" and type(outcome.get("exit")) is int
                    and outcome["exit"] > 0, f"{name}/{command}: negative control did not fail as required")
        require(f"{command}.log" in files, f"{name}/{command}: missing primary log")
        if wanted is not None:
            try:
                require(wanted in (path / f"{command}.log").read_text(encoding="utf-8", errors="replace"),
                        f"{name}/{command}: negative control failed for another reason")
            except OSError as error:
                raise Rejected(f"{name}/{command}: missing primary log") from error
    for filename, digest in files.items():
        require(re.fullmatch(r"[a-zA-Z0-9_.-]+", filename) and filename not in (".", ".."),
                f"{name}: unsafe evidence path")
        evidence_file = path / filename
        require(evidence_file.is_file() and sha(evidence_file) == digest, f"{name}: missing/changed artifact {filename}")
    return result


def named_passes(log, required):
    names = re.findall(r"\bG01_PASS ([A-Z_a-z0-9]+)\s*$", log, re.MULTILINE)
    require(set(names) == set(required) and len(names) == len(required), f"incomplete or duplicated execution: {names}")
    return dict.fromkeys(names, "passed")
