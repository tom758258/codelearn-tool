"""Run CodeLearn's complete platform release acceptance and verify its upload gate."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

from build_desktop import build, outputs, run as run_process
from release_package import (
    ROOT, CORE, DESKTOP, TAURI, HELP, COURSE, SCHEMA, PRODUCT,
    artifact, artifact_metadata, candidate_relative, current_platform, digest,
    identity, plain_file, project_version, report_relative, require, run_identity,
    stage_candidate, verify_candidate, check_chain, git, safe_error, public_line,
)
from release_smoke import Blocked, smoke, smoke_evidence

KIND = "codelearn-tool-release-acceptance"
REQUIRED_FILES = (
    "Cargo.toml", "Cargo.lock", str(CORE / "Cargo.toml"), str(TAURI / "Cargo.toml"),
    str(TAURI / "Cargo.lock"), str(TAURI / "tauri.conf.json"), str(DESKTOP / "package.json"),
    str(DESKTOP / "package-lock.json"), str(DESKTOP / "tests/appearance.test.mjs"),
    "AGENTS.md", "README.md", "README.zh-TW.md", "docs/testing-guidelines.md",
    "docs/desktop/README.md", "docs/desktop/README.zh-TW.md",
    "docs/desktop/USER_GUIDE.md", "docs/desktop/USER_GUIDE.zh-TW.md",
    "docs/help/README.md", "docs/help/template.html", "docs/help/help.css", "LICENSE", "THIRD_PARTY_NOTICES.txt",
    str(COURSE / "course.json"),
    *(str(HELP / name) for name in ("desktop.html", "desktop.zh-TW.html", "help.css")),
    "scripts/check_c_foundations.py", "scripts/requirements-help.txt", "scripts/test_generate_help.py",
    "scripts/generate_help.py", "scripts/test_release.py",
    "scripts/build_desktop.py", "scripts/release_package.py", "scripts/release_smoke.py",
    "scripts/release_process.py", "scripts/release_acceptance.py",
)
BASE_STEPS = (
    "git-source", "required-files", "versions", "required-tools", "toolchain-preconditions", "frontend-dependencies",
    "typecheck", "test-appearance", "frontend-build", "test-help", "check-help", "help-assets",
    "core-format", "core-clippy", "core-tests", "core-build",
    "tauri-format", "native-build-dependencies", "tauri-clippy", "tauri-tests", "tauri-build",
)
AFTER_TOOLS = (
    "test-build", "test-run", "test-debug", "test-tauri-toolchain", "test-course", "test-release-contract",
    "desktop-package", "artifacts", "stage-release", "native-smoke",
    "source-unchanged", "candidate-unchanged",
)
TESTS = {"test-build": 2, "test-run": 3, "test-debug": 3, "msys2-read-only": 1, "test-tauri-toolchain": 5}
APPEARANCE_RESULT = {"tests": 5, "passed": 5, "failed": 0, "cancelled": 0, "skipped": 0, "todo": 0}
COURSE_RESULT = "Verified 17 chapters, 51 reading blocks, 68 core questions and 6 challenges with matching solutions, and 17 compiled and executed C programs."
REQUIRED_TOOLS = ("git", "node", "npm", "rustc", "cargo", "rustfmt", "clippy", "python", "markdown", "gcc", "gdb")


def steps_for(target):
    return BASE_STEPS + (("msys2-read-only", "prepare-gdb") if target == "windows-x64" else ()) + (
        "toolchain-versions",) + AFTER_TOOLS


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def redact_error(error):
    return safe_error(error)


def command(args, *, cwd=ROOT, env=None, capture=False, timeout=1800):
    print(f"Executing {Path(args[0]).name}", flush=True)
    return run_process(args, cwd=cwd, env=env, capture=capture, timeout=timeout)


def version_line(args, env=None):
    text = command(args, env=env, capture=True, timeout=30)
    line = text.splitlines()[0].strip() if text.splitlines() else ""
    require(public_line(line), "Missing or path-bearing tool version")
    return line


def trusted_tool(name, value):
    if not value:
        raise Blocked(f"Required {name} absolute executable path unavailable")
    path = Path(value)
    if not path.is_absolute() or not path.is_file():
        raise Blocked(f"Required {name} path is not an existing absolute executable")
    if os.name != "nt" and not os.access(path, os.X_OK):
        raise Blocked(f"Required {name} path is not executable")
    return str(path.resolve())


def toolchain_preconditions(target, env):
    if target == "windows-x64":
        location = env.get("CODELEARN_TEST_MSYS2")
        if not location or not Path(location).is_absolute():
            raise Blocked("Disposable MSYS2 location unavailable")
        if env.get("RUNNER_ENVIRONMENT") != "github-hosted" or env.get("GITHUB_ACTIONS") != "true":
            raise Blocked("Full Windows acceptance requires a disposable GitHub-hosted runner")
        bin_dir = Path(location) / "ucrt64/bin"
        env["CODELEARN_TEST_GCC"] = trusted_tool("GCC", str(bin_dir / "gcc.exe"))
        require(not (bin_dir / "gdb.exe").exists(), "GDB must be absent before read-only query")
    else:
        env["CODELEARN_TEST_GCC"] = trusted_tool("GCC", env.get("CODELEARN_TEST_GCC"))
        env["CODELEARN_TEST_GDB"] = trusted_tool("GDB", env.get("CODELEARN_TEST_GDB"))


def native_build_dependencies(target, env):
    if target == "linux-x64":
        if not shutil.which("pkg-config"):
            raise Blocked("Native pkg-config tool unavailable")
        for name in ("gobject-2.0", "gio-2.0", "gtk+-3.0", "webkit2gtk-4.1"):
            result = subprocess.run(["pkg-config", "--exists", name], env=env, timeout=10)
            if result.returncode:
                raise Blocked(f"Native development library unavailable: {name}")


def files_present(root):
    for path in REQUIRED_FILES:
        require((root / path).exists(), f"Missing required file: {path}")
        plain_file(root / path)
    licenses = set(git(root, "ls-files", "--", "licenses").splitlines())
    require(bool(licenses), "Missing third-party license inventory")
    notices = (root / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    references = set(re.findall(r"(?<![\w/])licenses/[^\s;#|]+", notices))
    require(bool(references), "Missing third-party license references")
    for path in sorted(references | licenses):
        relative = Path(path)
        require(re.fullmatch(r"licenses/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+", path)
                and not any(part in {".", ".."} for part in path.split("/")),
                "Unsafe third-party license reference")
        require(path in licenses, f"Missing tracked third-party license reference: {path}")
        check_chain((root / relative).parent, root)
        require((root / relative).exists(), f"Missing required license file: {path}")
        plain_file(root / relative)


def required_tools(target, env):
    if sys.version_info < (3, 11):
        raise Blocked("Python 3.11 or newer is required")
    results = {"python": platform.python_version()}
    for name, args in (
        ("git", ["git", "--version"]), ("node", ["node", "--version"]),
        ("npm", ["npm", "--version"]), ("rustc", ["rustc", "--version"]),
        ("cargo", ["cargo", "--version"]), ("rustfmt", ["rustfmt", "--version"]),
        ("clippy", ["cargo", "clippy", "--version"]),
    ):
        if shutil.which(args[0]) is None:
            raise Blocked(f"Required tool {name} unavailable")
        results[name] = version_line(args, env)
    require(results["node"].startswith("v24."), "Node.js 24 is required")
    try:
        results["markdown"] = importlib.metadata.version("Markdown")
    except importlib.metadata.PackageNotFoundError as error:
        raise Blocked("Locked Help dependency Markdown unavailable") from error
    expected_md = (ROOT / "scripts/requirements-help.txt").read_text().strip()
    require(expected_md == "Markdown==" + results["markdown"], "Help dependency version mismatch")
    target_triple = "x86_64-pc-windows-msvc" if target == "windows-x64" else "x86_64-unknown-linux-gnu"
    rust = command(["rustc", "-vV"], env=env, capture=True, timeout=30)
    targets = command(["rustup", "target", "list", "--installed"], env=env, capture=True, timeout=30)
    require(f"host: {target_triple}" in rust.splitlines() and target_triple in targets.splitlines(),
            "Rust native target mismatch")
    if target == "windows-x64":
        results["powershell"] = version_line(["pwsh", "--version"], env)
    return results


def cargo_test(args, env, minimum=1, expected=None, expected_ignored=None, *, allow_filtered=False):
    out = command(args, env=env, capture=True)
    # Rust's libtest summaries cover every test executable; zero-test auxiliary
    # binaries may exist but every required group must run nonzero real tests.
    lines = re.findall(r"(?m)^test result:.*$", out)
    summaries = [re.fullmatch(
        r"test result: ok\. ([0-9]+) passed; ([0-9]+) failed; ([0-9]+) ignored; "
        r"([0-9]+) measured; ([0-9]+) filtered out; finished in [0-9]+(?:\.[0-9]+)?s", line
    ) for line in lines]
    require(bool(summaries) and all(summaries), "Missing, failed or malformed Rust test result summary")
    passed = sum(int(row[1]) for row in summaries)
    failed = sum(int(row[2]) for row in summaries)
    ignored = sum(int(row[3]) for row in summaries)
    measured = sum(int(row[4]) for row in summaries)
    filtered = sum(int(row[5]) for row in summaries)
    require(measured == 0, "Unexpected measured Rust benchmark count")
    # Only the explicitly enumerated real-toolchain/ignored groups may filter
    # ordinary tests; baseline Cargo checks must not silently omit any tests.
    require(not allow_filtered or (expected is not None and expected_ignored == 0),
            "Filtered Rust groups require an exact opt-in test count")
    require(allow_filtered or filtered == 0, "Baseline Rust test group filtered out required tests")
    require(failed == 0 and passed >= minimum, "Required Rust test group executed zero or failed tests")
    require(expected is None or passed == expected, "Unexpected required Rust test count")
    require(expected_ignored is None or ignored == expected_ignored,
            "Ignored Rust tests do not match explicit opt-in validation groups")
    print(f"Rust test summary: {passed} passed, {ignored} ignored, {measured} measured, {filtered} filtered out")
    return {"passed": passed, "ignored": ignored, "measured": measured, "filtered": filtered}


def node_tests(env):
    out = command(["node", "--test", "tests/appearance.test.mjs"], cwd=ROOT / DESKTOP,
                  env=env, capture=True)
    # Node 24 reporters use the same counters under spec (ℹ) and TAP (#).
    # A zero exit code alone permits skip, todo and filtered/empty suites.
    names = {"tests": "tests", "pass": "passed", "fail": "failed",
             "cancelled": "cancelled", "skipped": "skipped", "todo": "todo"}
    result = {}
    reporter = None
    for line in out.splitlines():
        match = re.fullmatch(r"\s*([#ℹ])\s*(" + "|".join(names) + r")\b(.*)", line)
        if not match:
            continue
        marker, name, count = match.groups()
        key = names[name]
        require((reporter is None or reporter == marker) and key not in result and
                re.fullmatch(r"[ \t]+[0-9]+[ \t]*", count),
                "Duplicate, mixed or malformed appearance test summary")
        reporter = marker
        result[key] = int(count)
    require(result == APPEARANCE_RESULT,
            "Appearance tests must execute all five tests with no failures, cancellations, skips or todos")
    return result


def python_tests(script, env):
    out = command([sys.executable, "-B", script], env=env, capture=True)
    counts = re.findall(r"(?m)^Ran (.*)$", out)
    outcomes = re.findall(r"(?m)^(?:OK|FAILED)\b.*$", out)
    count = re.fullmatch(r"([0-9]+) tests? in [0-9.]+s", counts[0]) if len(counts) == 1 else None
    require(count and int(count[1]) > 0 and outcomes == ["OK"],
            "Required Python tests did not execute successfully without skips")
    return {"passed": int(count[1])}


def check_help_assets():
    for name in ("desktop.html", "desktop.zh-TW.html", "help.css"):
        source, built = ROOT / HELP / name, ROOT / DESKTOP / "dist/help" / name
        require(digest(source) == digest(built), f"Frontend Help asset mismatch: {name}")


def course_check(env):
    out = command([sys.executable, "-B", "scripts/check_c_foundations.py"], env=env, capture=True)
    require(out.strip() == COURSE_RESULT,
            "Incomplete curriculum checker result")
    return {"programs": 17, "questions": 74}


class Report:
    def __init__(self, target, run_id, attempt):
        self.data = {"kind": KIND, "schema_version": SCHEMA, "source_commit": None,
                     "platform": target, "architecture": "x64", "project_version": None,
                     "run_id": run_id, "attempt": attempt, "os_version": platform.platform(),
                     "started_at": timestamp(), "finished_at": None, "ok": False,
                     "tool_versions": {}, "artifact": None, "candidate": None, "smoke": None,
                     "failure": None, "cleanup_errors": [], "verification_level": "automated",
                     "manual_gui": "NOT RUN", "upload": "NOT RUN",
                     "steps": [{"name": n, "status": "NOT RUN", "duration_ms": 0}
                               for n in steps_for(target)]}

    def step(self, name, action):
        item = next(item for item in self.data["steps"] if item["name"] == name)
        print(f"== {name} ==", flush=True)
        start = time.monotonic()
        try:
            result = action()
            item["status"] = "PASS"
            if isinstance(result, dict):
                item["result"] = result
            return result
        except BaseException as error:
            item["status"] = "BLOCKED" if isinstance(error, Blocked) else "FAIL"
            item["error"] = redact_error(error)
            self.data["failure"] = {"step": name, "error": item["error"], "status": item["status"]}
            raise
        finally:
            item["duration_ms"] = int((time.monotonic() - start) * 1000)

    def write(self, path):
        self.data["finished_at"] = timestamp()
        (path / "report.json").write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (path / "summary.md").write_text(summary_text(self.data), encoding="utf-8")


def summary_text(data):
    summary = [f"# CodeLearn release acceptance ({data['platform']})", "",
               f"- Source commit: {data['source_commit'] or 'unavailable'}",
               f"- Project version: {data['project_version'] or 'unavailable'}",
               f"- Architecture: {data['architecture']}",
               f"- Run: {data['run_id']} / attempt {data['attempt']}",
               f"- OS: {data['os_version']}",
               f"- Result: {'PASS' if data['ok'] else 'NOT ACCEPTED'}",
               f"- Started: {data['started_at']}; finished: {data['finished_at']}",
               "- Manual GUI: NOT RUN; Actions upload: NOT RUN (performed after gate)", "",
               "| Step | Result | Duration (ms) | Reason |", "|---|---|---:|---|"]
    for item in data["steps"]:
        summary.append(f"| {item['name']} | {item['status']} | {item['duration_ms']} | {item.get('error', '').replace('|', '/')} |")
    for key in ("tool_versions", "artifact", "smoke", "failure", "cleanup_errors"):
        summary.extend(("", f"- {key}: {json.dumps(data[key], ensure_ascii=False)}"))
    return "\n".join(summary) + "\n"


def verify_upload(expected_head, run_id, attempt, *, emit=True):
    target = current_platform()
    head, short = identity(ROOT, expected_head)
    version = project_version(ROOT)
    path = ROOT / report_relative(target, run_id, attempt)
    check_chain(path, ROOT)
    require(path.is_dir() and not path.is_symlink(), "Missing current evidence directory")
    require(set(p.name for p in path.iterdir()) == {"report.json", "summary.md"},
            "Evidence directory contains unexpected or missing files")
    plain_file(path / "report.json", single_link=True)
    plain_file(path / "summary.md", single_link=True)
    report = json.loads((path / "report.json").read_text(encoding="utf-8"))
    require(isinstance(report, dict) and set(report) == set(Report(target, run_id, attempt).data),
            "Report schema fields mismatch")
    expected = {"kind": KIND, "schema_version": SCHEMA, "source_commit": head, "platform": target,
                "architecture": "x64", "project_version": version, "run_id": run_id,
                "attempt": attempt, "ok": True, "failure": None, "cleanup_errors": [],
                "manual_gui": "NOT RUN", "upload": "NOT RUN", "verification_level": "automated"}
    require(all(type(report.get(key)) is type(value) and report.get(key) == value
                for key, value in expected.items()), "Report identity or success mismatch")
    required = steps_for(target)
    steps = report["steps"]
    require(isinstance(steps, list) and [s["name"] for s in steps] == list(required),
            "Incomplete report step list")
    for item in steps:
        require(set(item) in ({"name", "status", "duration_ms"},
                              {"name", "status", "duration_ms", "result"}), "Unexpected report step fields")
        require(item["status"] == "PASS" and not item.get("error") and
                type(item["duration_ms"]) is int and item["duration_ms"] >= 0, "Report contains nonpassing step")
    tools = report["tool_versions"]
    tool_names = set(REQUIRED_TOOLS + (("powershell",) if target == "windows-x64" else ()))
    require(isinstance(tools, dict) and set(tools) == tool_names and all(public_line(value) for value in tools.values()),
            "Incomplete or unsafe tool versions")
    for field in ("os_version", "started_at", "finished_at"):
        require(public_line(report.get(field)), "Incomplete or unsafe report metadata")
    try:
        require(datetime.fromisoformat(report["finished_at"]) >= datetime.fromisoformat(report["started_at"]),
                "Report timestamps are not ordered")
    except (ValueError, TypeError) as error:
        raise ValueError("Invalid report timestamps") from error
    for item in steps:
        name = item["name"]
        result = item.get("result")
        if name == "required-tools":
            require(result == tools, "Report tool-step result mismatch")
        elif name in {"artifacts", "stage-release", "candidate-unchanged"}:
            require(result == report["artifact"], "Report artifact-step result mismatch")
        elif name not in {*TESTS, "test-course", "core-tests", "tauri-tests", "test-appearance",
                          "test-help", "test-release-contract", "native-smoke"}:
            require("result" not in item, "Unexpected report step result")
        count = result.get("passed", 0) if isinstance(result, dict) else 0
        if name in {*TESTS, "core-tests", "tauri-tests"}:
            require(isinstance(result, dict) and set(result) == {"passed", "ignored", "measured", "filtered"}
                    and all(type(value) is int and value >= 0 for value in result.values())
                    and count > 0 and result["measured"] == 0, "Invalid Rust test result counts")
        if name in TESTS:
            require(count == TESTS[name] and result["ignored"] == 0, "Required test count mismatch")
        elif name == "test-course":
            require(isinstance(result, dict) and result == {"programs": 17, "questions": 74}
                    and all(type(value) is int for value in result.values()), "Curriculum report incomplete")
        elif name == "test-appearance":
            require(isinstance(result, dict) and result == APPEARANCE_RESULT
                    and all(type(value) is int for value in result.values()), "Appearance test report incomplete")
        elif name in {"core-tests", "tauri-tests", "test-help", "test-release-contract"}:
            require(type(count) is int and count > 0, "Zero required tests in report")
            if name in {"core-tests", "tauri-tests"}:
                require(result["filtered"] == 0, "Baseline Rust test report filtered out required tests")
                expected_ignored = 5 if name == "tauri-tests" else (9 if target == "windows-x64" else 8)
                require(type(result.get("ignored")) is int and result["ignored"] == expected_ignored, "Unreconciled ignored tests in report")
            else:
                require(set(result) == {"passed"}, "Unexpected test result fields")
    candidate = candidate_relative(version, target, head, run_id, attempt)
    require(report["candidate"] == candidate.as_posix(), "Report candidate path mismatch")
    check_chain(ROOT / candidate, ROOT)
    actual = artifact(ROOT, target)
    metadata = verify_candidate(actual, ROOT / candidate, target, report["artifact"])
    smoke_result = smoke_evidence(target, metadata["sha256"])
    native_step = next(item for item in steps if item["name"] == "native-smoke")
    require(report["smoke"] == smoke_result and native_step.get("result") == smoke_result,
            "Report smoke platform/evidence/artifact mismatch")
    summary = (path / "summary.md").read_text(encoding="utf-8")
    require(summary == summary_text(report), "Report summary mismatch")
    if emit:
        outputs(short_sha=short, candidate_dir=candidate.as_posix(), evidence_dir=path.relative_to(ROOT).as_posix())
    print(f"Verified acceptance gate: {target} {short}")


def accept(expected_head=None):
    target = current_platform()
    run_id, attempt = run_identity()
    report = Report(target, run_id, attempt)
    path = ROOT / report_relative(target, run_id, attempt)
    # Exclusive per-attempt path. Never overwrite or borrow earlier evidence.
    check_chain(path, ROOT)
    path.mkdir(parents=True, exist_ok=False)
    candidate = None
    candidate_created = False
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env.pop("CARGO_TARGET_DIR", None)
    env.pop("CARGO_BUILD_TARGET", None)
    if target == "windows-x64":
        env["RUSTUP_TOOLCHAIN"] = "stable-x86_64-pc-windows-msvc"
    test_temp = None
    try:
        def pin_source():
            actual, _ = identity(ROOT, clean=False)
            report.data["source_commit"] = actual
            return identity(ROOT, expected_head)
        head, _ = report.step("git-source", pin_source)
        if os.getenv("CODELEARN_RELEASE_PREPARATION_FAILED") == "true":
            raise Blocked("Runner preparation failed before release acceptance")
        report.step("required-files", lambda: files_present(ROOT))
        version = report.step("versions", lambda: project_version(ROOT))
        report.data["project_version"] = version
        report.data["tool_versions"] = report.step("required-tools", lambda: required_tools(target, env))
        report.step("toolchain-preconditions", lambda: toolchain_preconditions(target, env))
        test_temp = tempfile.TemporaryDirectory(prefix="codelearn-release-tests-")
        temp_root = Path(test_temp.name).resolve()
        require(not temp_root.is_relative_to(ROOT.resolve()), "Test temporary root is in source tree")
        env.update(TMPDIR=str(temp_root), TEMP=str(temp_root), TMP=str(temp_root))
        run = lambda args, cwd=ROOT: command(args, cwd=cwd, env=env)
        report.step("frontend-dependencies", lambda: run(["npm", "ci"], ROOT / DESKTOP))
        report.step("typecheck", lambda: run(["npm", "run", "typecheck"], ROOT / DESKTOP))
        report.step("test-appearance", lambda: node_tests(env))
        report.step("frontend-build", lambda: run(["npm", "run", "build"], ROOT / DESKTOP))
        report.step("test-help", lambda: python_tests("scripts/test_generate_help.py", env))
        report.step("check-help", lambda: run([sys.executable, "-B", "scripts/generate_help.py", "--check"]))
        report.step("help-assets", check_help_assets)
        report.step("core-format", lambda: run(["cargo", "fmt", "--all", "--check"]))
        report.step("core-clippy", lambda: run(["cargo", "clippy", "--workspace", "--all-targets", "--all-features", "--locked", "--", "-D", "warnings"]))
        report.step("core-tests", lambda: cargo_test(["cargo", "test", "--workspace", "--locked"], env,
                                                     expected_ignored=9 if target == "windows-x64" else 8))
        report.step("core-build", lambda: run(["cargo", "build", "--workspace", "--locked"]))
        manifest = ["--manifest-path", str(TAURI / "Cargo.toml")]
        report.step("tauri-format", lambda: run(["cargo", "fmt", *manifest, "--check"]))
        report.step("native-build-dependencies", lambda: native_build_dependencies(target, env))
        report.step("tauri-clippy", lambda: run(["cargo", "clippy", "--locked", *manifest, "--all-targets", "--", "-D", "warnings"]))
        report.step("tauri-tests", lambda: cargo_test(["cargo", "test", "--locked", *manifest], env, expected_ignored=5))
        report.step("tauri-build", lambda: run(["cargo", "build", "--locked", *manifest]))
        if target == "windows-x64":
            def msys2_preflight():
                location = env.get("CODELEARN_TEST_MSYS2")
                if not location or not Path(location).is_absolute():
                    raise Blocked("Disposable MSYS2 location unavailable")
                bin_dir = Path(location) / "ucrt64/bin"
                env["CODELEARN_TEST_GCC"] = trusted_tool("GCC", str(bin_dir / "gcc.exe"))
                require(not (bin_dir / "gdb.exe").exists(), "GDB must be absent before read-only query")
                return cargo_test(["cargo", "test", "--workspace", "--locked", "--test", "toolchain_setup",
                                   "--", "--ignored", "--nocapture"], env, expected=1, expected_ignored=0, allow_filtered=True)
            report.step("msys2-read-only", msys2_preflight)

            def prepare_gdb():
                location = Path(env["CODELEARN_TEST_MSYS2"])
                if env.get("RUNNER_ENVIRONMENT") != "github-hosted" or env.get("GITHUB_ACTIONS") != "true":
                    raise Blocked("GDB provisioning is restricted to the disposable GitHub-hosted MSYS2")
                setup_env = dict(env, MSYSTEM="UCRT64", CHERE_INVOKING="1")
                command([str(location / "usr/bin/bash.exe"), "-lc",
                         "pacman -S --needed --noconfirm mingw-w64-ucrt-x86_64-gdb"], env=setup_env)
                env["CODELEARN_TEST_GDB"] = trusted_tool("GDB", str(location / "ucrt64/bin/gdb.exe"))
            report.step("prepare-gdb", prepare_gdb)

        def toolchain_versions():
            gcc = trusted_tool("GCC", env.get("CODELEARN_TEST_GCC"))
            gdb = trusted_tool("GDB", env.get("CODELEARN_TEST_GDB"))
            env.update(CODELEARN_TEST_GCC=gcc, CODELEARN_TEST_GDB=gdb, CODELEARN_TEST_REQUIRE_PATH="1")
            bins = list(dict.fromkeys((str(Path(gcc).parent), str(Path(gdb).parent))))
            env["PATH"] = os.pathsep.join([*bins, env["PATH"]])
            for name, tool in (("gcc", gcc), ("gdb", gdb)):
                resolved = shutil.which(name, path=env["PATH"])
                require(resolved and Path(resolved).resolve() == Path(tool).resolve(), f"PATH does not resolve selected {name}")
                report.data["tool_versions"][name] = version_line([tool, "--version"], env)
        report.step("toolchain-versions", toolchain_versions)
        for name in ("build", "run", "debug"):
            report.step("test-" + name, lambda name=name: cargo_test(
                ["cargo", "test", "--workspace", "--locked", "--test", name, "--", "--ignored", "--nocapture"],
                env, expected=TESTS["test-" + name], expected_ignored=0, allow_filtered=True))
        report.step("test-tauri-toolchain", lambda: cargo_test(
            ["cargo", "test", "--locked", *manifest, "--", "--ignored", "--nocapture"],
            env, expected=TESTS["test-tauri-toolchain"], expected_ignored=0, allow_filtered=True))
        report.step("test-course", lambda: course_check(env))
        report.step("test-release-contract", lambda: python_tests("scripts/test_release.py", env))
        source = report.step("desktop-package", lambda: build(ROOT, target, install=False))
        report.data["artifact"] = report.step("artifacts", lambda: artifact_metadata(source, target))
        metadata = report.data["artifact"]
        candidate = ROOT / candidate_relative(version, target, head, run_id, attempt)
        check_chain(candidate, ROOT)
        require(not candidate.exists() and not candidate.is_symlink(), "Current candidate directory already exists")
        report.step("stage-release", lambda: stage_candidate(source, candidate, target))
        candidate_created = True
        report.data["candidate"] = candidate.relative_to(ROOT).as_posix()
        report.data["smoke"] = report.step("native-smoke", lambda: smoke(candidate / source.name, metadata["sha256"], ROOT, target))
        report.step("source-unchanged", lambda: identity(ROOT, head))
        report.step("candidate-unchanged", lambda: verify_candidate(source, candidate, target, metadata))
        test_temp.cleanup()
        test_temp = None
        report.data["ok"] = True
    except BaseException as error:
        if report.data["failure"] is None:
            report.data["failure"] = {"step": "acceptance", "status": "BLOCKED" if isinstance(error, Blocked) else "FAIL", "error": redact_error(error)}
        print("Acceptance not passed:", redact_error(error), file=sys.stderr)
    finally:
        if test_temp is not None:
            try:
                test_temp.cleanup()
            except OSError:
                report.data["cleanup_errors"].append("Test temporary directory cleanup unsuccessful")
        if report.data["cleanup_errors"]:
            report.data["ok"] = False
        if not report.data["ok"] and candidate_created and candidate is not None and candidate.exists():
            try:
                shutil.rmtree(candidate)
            except OSError:
                report.data["cleanup_errors"].append("Candidate cleanup unsuccessful")
        try:
            report.write(path)
        except BaseException as error:
            if report.data["ok"] and candidate_created:
                try:
                    shutil.rmtree(candidate)
                except OSError:
                    raise RuntimeError("Report write failed; candidate cleanup also failed") from error
            raise
    if not report.data["ok"]:
        outputs(evidence_dir=path.relative_to(ROOT).as_posix())
        return 1
    # Separate process in workflow verifies again before upload; local gate also
    # refuses any invalid success report. Never rebuild after smoke.
    try:
        verify_upload(expected_head, run_id, attempt, emit=False)
    except BaseException as error:
        report.data["ok"] = False
        report.data["failure"] = {"step": "upload-gate", "status": "FAIL", "error": redact_error(error)}
        if candidate_created:
            try:
                shutil.rmtree(candidate)
            except OSError:
                report.data["cleanup_errors"].append("Candidate cleanup unsuccessful")
        report.write(path)
        outputs(evidence_dir=path.relative_to(ROOT).as_posix())
        print("Acceptance gate rejected:", redact_error(error), file=sys.stderr)
        return 1
    outputs(evidence_dir=path.relative_to(ROOT).as_posix())
    return 0


def record_gate_rejection(expected_head, run_id, attempt, error):
    """Record current gate failure without trusting/rewriting the rejected report."""
    target = current_platform()
    report = Report(target, run_id, attempt)
    try:
        report.data["source_commit"] = identity(ROOT, clean=False)[0]
        report.data["project_version"] = project_version(ROOT)
    except Exception:
        pass  # unavailable source/version is not invented
    report.data["failure"] = {"step": "upload-gate", "status": "FAIL", "error": redact_error(error)}
    # Use a fresh, explicit gate-rejection directory even when the originally
    # produced JSON was malformed, foreign, stale or inconsistent. Its steps
    # remain NOT RUN because a rejected report's statuses are not trusted.
    original = ROOT / report_relative(target, run_id, attempt)
    path = original.with_name(original.name + "-gate-rejected")
    check_chain(path, ROOT)
    path.mkdir(parents=True, exist_ok=False)
    report.write(path)
    outputs(evidence_dir=path.relative_to(ROOT).as_posix())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-head", default=os.getenv("GITHUB_SHA"))
    parser.add_argument("--verify-upload", action="store_true")
    parser.add_argument("--run-id")
    parser.add_argument("--attempt")
    args = parser.parse_args()
    if args.verify_upload:
        run_id, attempt = run_identity()
        selected_run, selected_attempt = args.run_id or run_id, args.attempt or attempt
        try:
            verify_upload(args.expected_head, selected_run, selected_attempt)
        except Exception as error:
            # The hosted current attempt owns its new rejection record. An
            # explicit local/foreign verification must never alter its evidence.
            if os.getenv("GITHUB_RUN_ID") and (selected_run, selected_attempt) == (run_id, attempt):
                try:
                    record_gate_rejection(args.expected_head, run_id, attempt, error)
                except Exception as report_error:
                    print("Gate rejection evidence failed:", redact_error(report_error), file=sys.stderr)
            raise
        return 0
    require(args.run_id is None and args.attempt is None, "Explicit run ID only valid for gate")
    return accept(args.expected_head)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print("Acceptance failed:", redact_error(error), file=sys.stderr)
        sys.exit(1)
