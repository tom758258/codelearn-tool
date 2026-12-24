"""Focused release contracts: no real builds, tools, GUI or user data."""
from __future__ import annotations

import json
import errno
import ctypes
import signal
import time
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import sys
from unittest.mock import patch, MagicMock
from release_process import group_alive, wait_windows_drain, WINDOWS_DRAIN_SECONDS
import release_process as processes

sys.dont_write_bytecode = True

import build_desktop as build
import release_acceptance as ra
import release_package as package
import release_smoke as gui

HEAD = "a" * 40
RUN, ATTEMPT = "123456", "2"


def fake_artifact(path, target):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = bytearray(128)
    if target == "windows-x64":
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 60, 64)
        data[64:70] = b"PE\0\0\x64\x86"
    else:
        data[:7] = b"\x7fELF\x02\x01\x01"
        data[8:11] = b"AI\x02"
        data[18:20] = b"\x3e\0"
    path.write_bytes(data)
    path.chmod(0o755)
    return path


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="codelearn 合約 ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        paths = ("Cargo.toml", "Cargo.lock", package.CORE / "Cargo.toml",
                 package.TAURI / "Cargo.toml", package.TAURI / "Cargo.lock",
                 package.TAURI / "tauri.conf.json", package.DESKTOP / "package.json",
                 package.DESKTOP / "package-lock.json", package.COURSE / "course.json")
        for relative in paths:
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(package.ROOT / relative, destination)
        self.version = package.project_version(self.root)

    def mutate_json(self, relative, transform):
        path = self.root / relative
        value = json.loads(path.read_text(encoding="utf-8"))
        transform(value)
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_version_sources_and_course_independent(self):
        self.assertEqual(package.project_version(self.root), self.version)
        for relative in (package.DESKTOP / "package.json", package.TAURI / "tauri.conf.json",
                         package.DESKTOP / "package-lock.json", package.COURSE / "course.json"):
            with self.subTest(relative=relative):
                previous = (self.root / relative).read_bytes()
                self.mutate_json(relative, lambda value: value.update(version="9.9.9"))
                with self.assertRaises(ValueError):
                    package.project_version(self.root)
                (self.root / relative).write_bytes(previous)
        for relative in ("Cargo.lock", package.TAURI / "Cargo.lock",
                         package.CORE / "Cargo.toml", package.TAURI / "Cargo.toml"):
            with self.subTest(relative=relative):
                path = self.root / relative
                previous = path.read_bytes()
                path.write_bytes(previous.replace(f'version = "{self.version}"'.encode(), b'version = "9.9.9"'))
                with self.assertRaises(ValueError):
                    package.project_version(self.root)
                path.write_bytes(previous)

    def test_current_artifact_and_format(self):
        for target, rel in (("windows-x64", package.TAURI / "target/release" / package.EXE),
                            ("linux-x64", package.TAURI / "target/release/bundle/appimage/CodeLearn Tool.AppImage")):
            with self.subTest(target=target):
                with self.assertRaises((OSError, ValueError)):
                    package.artifact(self.root, target)
                exe = fake_artifact(self.root / rel, target)
                self.assertEqual(package.artifact(self.root, target), exe)
                exe.write_bytes(b"")
                with self.assertRaises(ValueError):
                    package.artifact(self.root, target)
                fake_artifact(exe, target)
                if target == "linux-x64":
                    fake_artifact(exe.with_name("second.AppImage"), target)
                    with self.assertRaises(ValueError):
                        package.artifact(self.root, target)
                    exe.with_name("second.AppImage").unlink()
                data = exe.read_bytes()
                exe.write_bytes(b"bad" + data[3:])
                with self.assertRaises(ValueError):
                    package.artifact(self.root, target)
                fake_artifact(exe, target)
                build.clean_output(self.root, target)
                self.assertFalse(exe.exists())
                with self.assertRaises((OSError, ValueError)):
                    package.artifact(self.root, target)

    def test_candidate_checksums_and_pollution(self):
        for target, name in (("windows-x64", package.EXE), ("linux-x64", "CodeLearn Tool.AppImage")):
            exe = fake_artifact(self.root / target / name, target)
            dest = self.root / package.candidate_relative(self.version, target, HEAD, RUN, ATTEMPT)
            original = package.stage_candidate(exe, dest, target)
            self.assertEqual(package.verify_candidate(exe, dest, target, original), original)
            extra = dest / "extra.txt"
            extra.write_text("unexpected")
            with self.assertRaises(ValueError):
                package.verify_candidate(exe, dest, target, original)
            extra.unlink()
            (dest / name).unlink()
            os.link(exe, dest / name)
            with self.assertRaisesRegex(ValueError, "Hard-linked"):
                package.verify_candidate(exe, dest, target, original)
            (dest / name).unlink()
            shutil.copy2(exe, dest / name)
            external = self.root / (target + "-checksums.txt")
            shutil.copyfile(dest / package.CHECKSUMS, external)
            (dest / package.CHECKSUMS).unlink()
            os.link(external, dest / package.CHECKSUMS)
            with self.assertRaisesRegex(ValueError, "Hard-linked"):
                package.verify_candidate(exe, dest, target, original)
            (dest / package.CHECKSUMS).unlink()
            shutil.copyfile(external, dest / package.CHECKSUMS)
            (dest / package.CHECKSUMS).write_text("wrong")
            with self.assertRaises(ValueError):
                package.verify_candidate(exe, dest, target, original)
            (dest / package.CHECKSUMS).write_text(f"{original['sha256']}  {name}\n", encoding="utf-8", newline="\n")
            with (dest / name).open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaises(ValueError):
                package.verify_candidate(exe, dest, target, original)
            shutil.copy2(exe, dest / name)
            with exe.open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaises(ValueError):
                package.verify_candidate(exe, dest, target, original)
            with self.assertRaises(FileExistsError):
                package.stage_candidate(exe, dest, target)

    def test_source_changed_or_dirty(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
        git("init")
        git("add", ".")
        git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "fixture")
        head, _ = package.identity(self.root)
        self.assertEqual(package.identity(self.root, head)[0], head)
        (self.root / "untracked.txt").write_text("dirty")
        with self.assertRaisesRegex(ValueError, "Source is not clean"):
            package.identity(self.root, head)
        (self.root / "untracked.txt").unlink()
        with self.assertRaisesRegex(ValueError, "HEAD mismatch"):
            package.identity(self.root, "0" * 40)

    def test_report_gate_exact_current_identity_and_fail_closed(self):
        target = package.current_platform()
        relative = package.TAURI / "target/release"
        exe = fake_artifact(self.root / relative / package.EXE if target == "windows-x64" else
                            self.root / relative / "bundle/appimage/CodeLearn Tool.AppImage", target)
        candidate = package.candidate_relative(self.version, target, HEAD, RUN, ATTEMPT)
        metadata = package.stage_candidate(exe, self.root / candidate, target)
        report = ra.Report(target, RUN, ATTEMPT)
        data = report.data
        data.update(source_commit=HEAD, project_version=self.version, artifact=metadata, ok=True,
                    candidate=candidate.as_posix(),
                    smoke=gui.smoke_evidence(target, metadata["sha256"]))
        data["tool_versions"] = {name: "fixture" for name in ra.REQUIRED_TOOLS + (("powershell",) if target == "windows-x64" else ())}
        for part in data["steps"]:
            name = part["name"]
            part["status"] = "PASS"
            if name in ra.TESTS:
                part["result"] = {"passed": ra.TESTS[name], "ignored": 0, "measured": 0, "filtered": 15}
            elif name in {"core-tests", "tauri-tests"}:
                part["result"] = {"passed": 2, "ignored": 5 if name == "tauri-tests" else (9 if target == "windows-x64" else 8), "measured": 0, "filtered": 0}
            elif name == "test-appearance":
                part["result"] = dict(ra.APPEARANCE_RESULT)
            elif name in {"test-help", "test-release-contract"}:
                part["result"] = {"passed": 2}
            elif name == "test-course":
                part["result"] = {"programs": 17, "questions": 74}
            elif name == "native-smoke":
                part["result"] = dict(data["smoke"])
            elif name == "required-tools":
                part["result"] = data["tool_versions"]
            elif name in {"artifacts", "stage-release", "candidate-unchanged"}:
                part["result"] = metadata
        directory = self.root / package.report_relative(target, RUN, ATTEMPT)
        directory.mkdir(parents=True)
        report.write(directory)
        with patch.object(ra, "ROOT", self.root), patch.object(ra, "identity", return_value=(HEAD, HEAD[:7])):
            ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            baseline = json.loads((directory / "report.json").read_text(encoding="utf-8"))
            for field, value in (("source_commit", "b" * 40), ("platform", "wrong"),
                                 ("run_id", "123"), ("attempt", "1"), ("ok", False),
                                 ("failure", {"step": "native-smoke"})):
                with self.subTest(field=field):
                    report.data = dict(baseline, **{field: value})
                    report.write(directory)
                    with self.assertRaises(ValueError):
                        ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            report.data = json.loads(json.dumps(baseline))
            next(s for s in report.data["steps"] if s["name"] == "test-debug")["result"]["passed"] = 0
            report.write(directory)
            with self.assertRaises(ValueError):
                ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            for group, field, value in (
                ("core-tests", "filtered", 1), ("tauri-tests", "filtered", 1),
                ("core-tests", "measured", 1), ("test-debug", "measured", 1),
                ("test-debug", "filtered", -1), ("test-debug", "filtered", False),
                ("test-debug", "filtered", None), ("core-tests", "filtered", "0"),
            ):
                with self.subTest(rust_group=group, field=field, value=value):
                    report.data = json.loads(json.dumps(baseline))
                    result = next(s for s in report.data["steps"] if s["name"] == group)["result"]
                    if value is None:
                        result.pop(field)
                    else:
                        result[field] = value
                    report.write(directory)
                    with self.assertRaises(ValueError):
                        ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            for field, value in (("tests", 4), ("passed", 4), ("failed", 1),
                                 ("cancelled", 1), ("skipped", 1), ("todo", 1),
                                 ("skipped", False), ("tests", "5"), ("passed", 5.0),
                                 ("skipped", None)):
                with self.subTest(appearance_field=field, value=value):
                    report.data = json.loads(json.dumps(baseline))
                    result = next(s for s in report.data["steps"] if s["name"] == "test-appearance")["result"]
                    if value is None:
                        result.pop(field)
                    else:
                        result[field] = value
                    report.write(directory)
                    with self.assertRaisesRegex(ValueError, "Appearance test report incomplete"):
                        ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            for field, value in (("webview", None), ("evidence", "Native wrong-platform"),
                                 ("manual_gui", "PASS")):
                with self.subTest(smoke_field=field):
                    report.data = json.loads(json.dumps(baseline))
                    if value is None:
                        report.data["smoke"].pop(field)
                    else:
                        report.data["smoke"][field] = value
                    next(x for x in report.data["steps"] if x["name"] == "native-smoke")["result"] = report.data["smoke"]
                    report.write(directory)
                    with self.assertRaises(ValueError):
                        ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            report.data = json.loads(json.dumps(baseline))
            next(x for x in report.data["steps"] if x["name"] == "native-smoke")["result"]["evidence"] = "Native wrong-platform"
            report.write(directory)
            with self.assertRaises(ValueError):
                ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            report.data = json.loads(json.dumps(baseline))
            report.data["tool_versions"]["npm"] = "fixture '//synthetic/private/double'"
            next(x for x in report.data["steps"] if x["name"] == "required-tools")["result"] = report.data["tool_versions"]
            report.write(directory)
            with self.assertRaisesRegex(ValueError, "unsafe tool versions"):
                ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            report.data = baseline
            report.write(directory)
            (directory / "summary.md").write_text("inconsistent")
            with self.assertRaises(ValueError):
                ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            with self.assertRaises((OSError, ValueError)):
                ra.verify_upload(HEAD, RUN, "9", emit=False)

    def test_dirty_failure_records_actual_head(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
        git("init")
        git("add", ".")
        git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "fixture")
        head, _ = package.identity(self.root)
        (self.root / "dirty.txt").write_text("marker")
        with patch.object(ra, "ROOT", self.root), patch.object(ra, "run_identity", return_value=(RUN, ATTEMPT)), patch.object(ra, "outputs"):
            self.assertEqual(ra.accept(head), 1)
        d = self.root / package.report_relative(package.current_platform(), RUN, ATTEMPT)
        report = json.loads((d / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["source_commit"], head)
        self.assertEqual(report["failure"]["step"], "git-source")
        self.assertFalse(report["ok"])

    def test_notice_reference_must_remain_tracked(self):
        for relative in ra.REQUIRED_FILES:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text("fixture", encoding="utf-8")
        notice = self.root / "THIRD_PARTY_NOTICES.txt"
        notice.write_text("A: licenses/first/LICENSE.txt #ab1234; licenses/dependency-texts.txt #cd5678\n",
                          encoding="utf-8")
        first = self.root / "licenses/first/LICENSE.txt"
        first.parent.mkdir(parents=True)
        first.write_text("license", encoding="utf-8")
        second = self.root / "licenses/dependency-texts.txt"
        second.write_text("license", encoding="utf-8")
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
        git("init")
        git("add", ".")
        git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "fixture")
        ra.files_present(self.root)
        git("rm", "licenses/dependency-texts.txt")
        git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "remove cited file")
        with self.assertRaisesRegex(ValueError, "Missing tracked third-party license reference"):
            ra.files_present(self.root)
        notice.write_text("licenses/../Cargo.toml\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsafe third-party license reference"):
            ra.files_present(self.root)

    def test_gate_rejection_new_evidence_never_rewrites_original(self):
        target = package.current_platform()
        original = self.root / package.report_relative(target, RUN, ATTEMPT)
        original.mkdir(parents=True)
        (original / "report.json").write_text("tampered current report {", encoding="utf-8")
        (original / "summary.md").write_text("misleading PASS", encoding="utf-8")
        raw = (original / "report.json").read_bytes()
        summary = (original / "summary.md").read_bytes()
        output = self.root / "gate-output"
        with patch.object(ra, "ROOT", self.root), patch.object(ra, "identity", return_value=(HEAD, HEAD[:7])), patch.dict(os.environ, {"GITHUB_RUN_ID":RUN, "GITHUB_RUN_ATTEMPT":ATTEMPT,"GITHUB_OUTPUT":str(output)}), patch.object(sys, "argv", ["release_acceptance.py", "--verify-upload", "--expected-head", HEAD]):
            with self.assertRaises(ValueError):
                ra.main()
        self.assertEqual((original / "report.json").read_bytes(), raw)
        self.assertEqual((original / "summary.md").read_bytes(), summary)
        rejected = original.with_name(original.name + "-gate-rejected")
        failure = json.loads((rejected / "report.json").read_text(encoding="utf-8"))
        self.assertFalse(failure["ok"])
        self.assertEqual(failure["source_commit"], HEAD)
        self.assertEqual(failure["failure"]["step"], "upload-gate")
        self.assertTrue(all(step["status"] == "NOT RUN" for step in failure["steps"]))
        self.assertIn(f"evidence_dir={rejected.relative_to(self.root).as_posix()}", output.read_text())
        self.assertNotIn("candidate_dir=", output.read_text())
        old_output = output.read_bytes()
        with patch.object(ra, "ROOT", self.root), patch.object(ra, "identity", return_value=(HEAD, HEAD[:7])), patch.dict(os.environ, {"GITHUB_RUN_ID":RUN, "GITHUB_RUN_ATTEMPT":ATTEMPT,"GITHUB_OUTPUT":str(output)}), patch.object(sys, "argv", ["release_acceptance.py", "--verify-upload", "--expected-head", HEAD, "--attempt", "1"]):
            with self.assertRaises(ValueError):
                ra.main()
        self.assertEqual(output.read_bytes(), old_output)
        self.assertFalse((original.parent / f"{target}-{RUN}-1-gate-rejected").exists())

    def test_path_bearing_primary_and_cleanup_errors_are_safe(self):
        private = self.root / "private user data.txt"
        with self.assertRaises(RuntimeError) as result:
            gui.merge_errors(FileNotFoundError(errno.ENOENT, "Missing", str(private)),
                             ["isolated cleanup unsuccessful"])
        error = ra.redact_error(result.exception)
        self.assertIn("FileNotFoundError", error)
        self.assertIn("cleanup also failed", error)
        self.assertNotIn(str(private), error)
        self.assertNotIn("private user data", ra.redact_error(RuntimeError("failure: '/private user data/a'")))
        with self.assertRaises(RuntimeError) as result:
            gui.merge_errors(FileNotFoundError(errno.ENOENT, "Missing", str(private)),
                             ["cleanup '//synthetic/private/quoted'"])
        error = ra.redact_error(result.exception)
        self.assertIn("FileNotFoundError", error)
        self.assertIn("cleanup also failed", error)
        self.assertNotIn("synthetic/private", error)

    def test_public_version_line_uses_same_privacy_contract(self):
        for value in ("11.21.3 '/synthetic/private/quoted'",
                      "fixture '//synthetic/private/double'", "tool C:/private/file",
                      r"tool \\server\private", "tool\x1b[31m"):
            self.assertFalse(package.public_line(value), value)
            with patch.object(ra, "command", return_value=value):
                with self.assertRaisesRegex(ValueError, "path-bearing tool version"):
                    ra.version_line(["tool"])
        for value in ("git version 2.56.1", "GNU gdb (Debian 16.3-1) 16.3",
                      "rustc 1.100.1 (20ddd0171 2026-11-25)", "11.21.3"):
            self.assertTrue(package.public_line(value), value)
            with patch.object(ra, "command", return_value=value + "\n"):
                self.assertEqual(ra.version_line(["tool"]), value)


    def test_windows_simultaneous_command_cleanup_capture_failures(self):
        private = OSError(errno.EIO, "synthetic I/O", str(self.root / "private.txt"))
        proc = MagicMock()
        proc.wait.return_value = 63
        job = MagicMock()
        job.assigned = True
        job.active.side_effect = RuntimeError("synthetic cleanup fault")
        for operation in ("seek", "read"):
            captured = MagicMock()
            getattr(captured, operation).side_effect = private
            captured.close.side_effect = private
            with self.subTest(operation=operation), patch.object(build, "WindowsCommandJob", return_value=job), \
                    patch.object(subprocess, "Popen", return_value=proc), \
                    patch.object(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, create=True):
                with self.assertRaises(RuntimeError) as result:
                    build._run_windows_capture(["fixture"], self.root, {}, captured=captured, timeout=1)
            reason = str(result.exception)
            for marker in ("code 63", "process-tree cleanup also failed", "capture read also failed",
                           "capture file close also failed"):
                self.assertIn(marker, reason)
            self.assertNotIn(str(self.root), reason)
            captured.close.assert_called_once()
            job.close.assert_called()
        for error, marker in ((None, "Capture file close failed"), (RuntimeError("original failure"), "original failure; capture file close also failed")):
            captured = MagicMock()
            captured.close.side_effect = private
            with patch.object(build, "_run_windows", side_effect=error, return_value="output"):
                with self.assertRaisesRegex(RuntimeError, marker):
                    build._run_windows_capture(["fixture"], self.root, {}, captured=captured, timeout=1)
        job.active.side_effect = None
        proc.wait.return_value = 0
        captured = MagicMock()
        captured.read.side_effect = private
        with patch.object(build, "WindowsCommandJob", return_value=job), \
                patch.object(subprocess, "Popen", return_value=proc), \
                patch.object(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, create=True), \
                patch.object(build, "wait_windows_drain", return_value=True):
            with self.assertRaisesRegex(RuntimeError, "Capture read failed"):
                build._run_windows_capture(["fixture"], self.root, {}, captured=captured, timeout=1)
        captured.close.assert_called_once()

    def test_windows_job_setup_and_close_failure_preserve_both(self):
        kernel = MagicMock()
        kernel.CreateJobObjectW.return_value = 123
        kernel.SetInformationJobObject.return_value = False
        kernel.CloseHandle.return_value = False
        with patch.object(ctypes, "WinDLL", return_value=kernel, create=True):
            with self.assertRaisesRegex(RuntimeError, "enable command Job kill-on-close.*Job close also failed"):
                processes.WindowsCommandJob()
        kernel.CloseHandle.assert_called_once_with(123)

    def test_linux_interrupt_requires_valid_cleanup_evidence_and_preserves_timeout(self):
        timeout = subprocess.TimeoutExpired(["fixture"], 1)
        invalid = ({}, {"kind": "unknown", "cleanup_ok": True},
                   {"kind": "success"}, {"kind": "success", "cleanup_ok": False},
                   {"kind": "error", "cleanup_ok": True},
                   {"kind": "nonzero", "cleanup_ok": True, "code": True, "reason": "invalid"},
                   {"kind": "error", "cleanup_ok": False, "reason": "cleanup also failed"})
        valid = ({"kind": "success", "cleanup_ok": True},
                 {"kind": "error", "cleanup_ok": True, "reason": "Command interrupted"},
                 {"kind": "nonzero", "cleanup_ok": True, "code": 23, "reason": "Command exited with code 23"})
        for result in (*invalid, *valid, b"{bad json"):
            fake = MagicMock()
            fake.poll.return_value = 0
            fake.returncode = 0
            fake.communicate.side_effect = [timeout, ("", None)]
            def spawn(*args, **kwargs):
                raw = result if isinstance(result, bytes) else json.dumps(result).encode()
                os.write(kwargs["pass_fds"][0], raw)
                return fake
            with self.subTest(result=result), patch.object(subprocess, "Popen", side_effect=spawn):
                if result in valid:
                    with self.assertRaises(subprocess.TimeoutExpired):
                        processes.run_linux_command(["fixture"], self.root, {}, capture=True, timeout=1)
                else:
                    with self.assertRaisesRegex(RuntimeError, "Command timed out; process-tree cleanup also failed"):
                        processes.run_linux_command(["fixture"], self.root, {}, capture=True, timeout=1)
        for operation in ("kill", "wait"):
            fake = MagicMock()
            fake.poll.return_value = None
            fake.communicate.side_effect = [timeout, RuntimeError("synthetic cleanup failure")]
            getattr(fake, operation).side_effect = OSError(errno.EIO, "private", str(self.root))
            with self.subTest(operation=operation), patch.object(subprocess, "Popen", return_value=fake):
                with self.assertRaises(RuntimeError) as result:
                    processes.run_linux_command(["fixture"], self.root, {}, capture=True, timeout=1)
            self.assertIn("Command timed out; process-tree cleanup also failed", str(result.exception))
            self.assertIn("supervisor force cleanup also failed", str(result.exception))
            self.assertNotIn(str(self.root), str(result.exception))

    def test_windows_drain_deadline_and_query_failure(self):
        # Deterministic monotonic clock; Win32 native exercise remains separate.
        from contextlib import redirect_stderr
        from io import StringIO
        class Job:
            def __init__(self, until):
                self.until = until
            def active_count(self):
                return int(clock[0] < self.until)
            def basenames(self):
                return ["fixture.exe"]
        for exit_at, limit, expected in ((0, 5, True), (1.5, 5, True), (4.9, 5, True), (5.1, 5, False)):
            clock = [0.0]
            log = StringIO()
            with self.subTest(exit_at=exit_at), patch("release_process.time.monotonic", side_effect=lambda: clock[0]), \
                    patch("release_process.time.sleep", side_effect=lambda dt: clock.__setitem__(0, clock[0] + dt)), redirect_stderr(log):
                self.assertEqual(wait_windows_drain(Job(exit_at), 0, seconds=limit), expected)
            self.assertLessEqual(clock[0], limit + .001)
            if exit_at == 0:
                self.assertEqual(clock[0], 0)
            else:
                self.assertIn("fixture.exe", log.getvalue())
            self.assertIn("final", log.getvalue())
        class Broken(Job):
            def active_count(self):
                raise ValueError("Unable to inspect owned command processes")
        with self.assertRaisesRegex(ValueError, "Unable to inspect"):
            wait_windows_drain(Broken(0), 0)

    if os.name == "nt":
        def test_windows_natural_drain_with_inherited_capture(self):
            script = ("import subprocess,sys; "
                      "subprocess.Popen([sys.executable,'-c','import time;time.sleep(1.5);print(42)']); "
                      "print(17,flush=True)")
            for capture in (True, False):
                with self.subTest(capture=capture):
                    start = time.monotonic()
                    result = build.run([sys.executable, "-c", script], cwd=self.root, capture=capture, timeout=10)
                    self.assertGreater(time.monotonic() - start, 1)
                    if capture:
                        self.assertEqual(result.splitlines(), ["17", "42"])

        def test_windows_nonzero_exit_with_live_descendant(self):
            script = ("import subprocess,sys; "
                      "subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)']); "
                      "sys.exit(23)")
            with self.assertRaises(subprocess.CalledProcessError) as error:
                build.run([sys.executable, "-c", script], cwd=self.root, capture=True, timeout=10)
            self.assertEqual(error.exception.returncode, 23)

    def test_successful_parent_with_live_child_is_not_success(self):
        marker = self.root / "child.pid"
        script = ("import subprocess,sys,pathlib; "
                  "child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']); "
                  "pathlib.Path(sys.argv[1]).write_text(str(child.pid))")
        with self.assertRaisesRegex(ValueError, "left live descendants"):
            build.run([sys.executable, "-c", script, str(marker)], cwd=self.root, timeout=10)
        pid = int(marker.read_text())
        if os.name == "nt":
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
            k.OpenProcess.restype = ctypes.c_void_p
            k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            k.CloseHandle.argtypes = [ctypes.c_void_p]
            handle = k.OpenProcess(0x1000, False, pid)
            if handle:
                code = ctypes.c_ulong()
                try:
                    self.assertTrue(k.GetExitCodeProcess(handle, ctypes.byref(code)))
                    self.assertNotEqual(code.value, 259, "Owned Windows child still active")
                finally:
                    k.CloseHandle(handle)
        else:
            try:
                fields = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
                self.assertEqual(fields[0], "Z", "Owned Linux child still active")
            except FileNotFoundError:
                pass

    if sys.platform == "linux":
        def test_linux_reap_adopted_before_primary_finishes(self):
            # The primary must see the adopted orphan disappear while still
            # running, without stealing its own child's Popen exit status.
            inner = ("import subprocess,sys; "
                     "child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(.15)'],"
                     "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True); "
                     "print(child.pid,flush=True)")
            primary = """import os,sys,subprocess,time,pathlib,signal
orphan=int(subprocess.check_output([sys.executable,"-c",sys.argv[1]],text=True))
live=subprocess.Popen([sys.executable,"-c","import time,sys;time.sleep(.8);sys.exit(17)"])
start=time.monotonic()
while pathlib.Path(f"/proc/{orphan}").exists() and time.monotonic()-start<2:
    time.sleep(.02)
assert not pathlib.Path(f"/proc/{orphan}").exists(), "adopted orphan unreaped while primary active"
assert live.poll() is None, "live primary-owned child was disturbed"
assert live.wait()==17
print("orphan reaped before main exit",flush=True)
if sys.argv[2]=="signal": os.kill(os.getpid(),signal.SIGTERM)
sys.exit(int(sys.argv[2]))
"""
            for outcome in ("0", "23", "signal"):
                with self.subTest(outcome=outcome):
                    args = [sys.executable, "-c", primary, inner, outcome]
                    if outcome == "0":
                        self.assertIn("orphan reaped before main exit", build.run(args, cwd=self.root, capture=True, timeout=5))
                    else:
                        with self.assertRaises(subprocess.CalledProcessError) as error:
                            build.run(args, cwd=self.root, capture=True, timeout=5)
                        self.assertEqual(error.exception.returncode, -signal.SIGTERM if outcome == "signal" else 23)
                        self.assertIn("orphan reaped before main exit", error.exception.output)

        def test_linux_subreaper_owns_cross_session_descendants(self):
            unrelated = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(30)"],
                                         start_new_session=True)
            try:
                for detach in ("start_new_session=True", "process_group=0"):
                    for outcome in ("success", "nonzero", "timeout"):
                        with self.subTest(detach=detach, outcome=outcome):
                            marker = self.root / (detach.split("=")[0] + "-" + outcome)
                            parent = (
                                "import subprocess,sys,pathlib,time; "
                                f"child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)'],{detach}); "
                                "pathlib.Path(sys.argv[1]).write_text(str(child.pid)); "
                                + ("time.sleep(20)" if outcome == "timeout" else
                                   "sys.exit(23)" if outcome == "nonzero" else "sys.exit(0)"))
                            expected = (subprocess.TimeoutExpired if outcome == "timeout" else
                                        subprocess.CalledProcessError if outcome == "nonzero" else ValueError)
                            with self.assertRaises(expected) as error:
                                build.run([sys.executable, "-c", parent, str(marker)],
                                          cwd=self.root, timeout=.5 if outcome == "timeout" else 5)
                            if outcome == "nonzero":
                                self.assertEqual(error.exception.returncode, 23)
                            child_id = int(marker.read_text())
                            self.assertFalse((Path("/proc") / str(child_id)).exists(),
                                             "Owned child was not terminated and reaped")
                            self.assertIsNone(unrelated.poll(), "Unrelated sibling was signaled")
                # A child which forks again and exits before its own parent
                # creates an adopted grandchild outside the original session.
                marker = self.root / "double-fork"
                child = ("import subprocess,sys,pathlib; "
                         "child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)'],start_new_session=True); "
                         "pathlib.Path(sys.argv[1]).write_text(str(child.pid))")
                leader = ("import subprocess,sys; "
                          "subprocess.run([sys.executable,'-c',sys.argv[1],sys.argv[2]],start_new_session=True,check=True)")
                with self.assertRaisesRegex(ValueError, "left live descendants"):
                    build.run([sys.executable, "-c", leader, child, str(marker)], cwd=self.root, timeout=5)
                self.assertFalse((Path("/proc") / marker.read_text()).exists(), "Adopted grandchild still exists")
                self.assertIsNone(unrelated.poll())
                self.assertEqual(build.run([sys.executable, "-c", "print('normal')"], cwd=self.root,
                                           capture=True, timeout=5), "normal\n")
            finally:
                unrelated.terminate()
                unrelated.wait(timeout=5)

    def test_failure_report_preserves_unrun_dependencies(self):
        report = ra.Report("linux-x64", RUN, ATTEMPT)
        with self.assertRaises(gui.Blocked):
            report.step("native-smoke", lambda: (_ for _ in ()).throw(gui.Blocked("Missing native GUI")))
        self.assertEqual(report.data["failure"]["status"], "BLOCKED")
        self.assertFalse(report.data["ok"])
        self.assertEqual(report.data["steps"][-1]["status"], "NOT RUN")
        report.write(self.root)
        self.assertFalse(json.loads((self.root / "report.json").read_text())["ok"])
        with self.assertRaisesRegex(RuntimeError, "primary.*cleanup"):
            gui.merge_errors(RuntimeError("primary"), ["cleanup"])
        with self.assertRaisesRegex(RuntimeError, "cleanup"):
            gui.merge_errors(None, ["cleanup"])

    def test_appearance_summary_requires_all_five_and_no_nonpassing_results(self):
        fields = {"tests": 5, "pass": 5, "fail": 0, "cancelled": 0, "skipped": 0, "todo": 0}
        for marker in ("ℹ", "#"):
            good = "\n".join(f"{marker} {key} {value}" for key, value in fields.items())
            with patch.object(ra, "command", return_value=good):
                self.assertEqual(ra.node_tests({}), ra.APPEARANCE_RESULT)
            bad = [
                good.replace(f"{marker} pass 5", f"{marker} pass 4"),
                good.replace(f"{marker} tests 5", f"{marker} tests 0"),
                good.replace(f"{marker} tests 5", f"{marker} tests 6"),
                good + f"\n{marker} pass 5",
                good + f"\n{marker} fail 7",
                good.replace(f"{marker} skipped 0", f"{marker} skipped bogus"),
                good.replace(f"{marker} todo 0", "ℹ todo 0" if marker == "#" else "# todo 0"),
            ]
            for key in fields:
                bad.append(good.replace(f"{marker} {key} {fields[key]}", ""))
            for key in ("fail", "cancelled", "skipped", "todo"):
                bad.append(good.replace(f"{marker} {key} 0", f"{marker} {key} 1"))
            for output in bad:
                with self.subTest(output=output), patch.object(ra, "command", return_value=output):
                    with self.assertRaises(ValueError):
                        ra.node_tests({})

    def test_python_summary_rejects_skip_and_contradictory_totals(self):
        good = "Ran 10 tests in 0.012s\n\nOK\n"
        with patch.object(ra, "command", return_value=good):
            self.assertEqual(ra.python_tests("fixture.py", {}), {"passed": 10})
        for output in (good.replace("OK", "OK (skipped=1)"), good.replace("OK", "OK (expected failures=1)"),
                       good.replace("10", "0"), good + "Ran 1 test in 0.1s\n",
                       good + "FAILED (failures=1)\n", good + "OK\n"):
            with self.subTest(output=output), patch.object(ra, "command", return_value=output):
                with self.assertRaises(ValueError):
                    ra.python_tests("fixture.py", {})

    def test_course_rejects_optimized_python_and_malformed_completion(self):
        env = dict(os.environ, PYTHONOPTIMIZE="1")
        report = ra.Report(package.current_platform(), RUN, ATTEMPT)
        with self.assertRaises(subprocess.CalledProcessError):
            report.step("test-course", lambda: ra.course_check(env))
        self.assertEqual(report.data["failure"]["step"], "test-course")
        self.assertEqual(report.data["failure"]["status"], "FAIL")
        self.assertFalse(report.data["ok"])
        with patch.object(ra, "command", return_value=ra.COURSE_RESULT + "\n"):
            self.assertEqual(ra.course_check({}), {"programs": 17, "questions": 74})
        for output in ("prefix " + ra.COURSE_RESULT, ra.COURSE_RESULT + "\nextra",
                       ra.COURSE_RESULT + "\n" + ra.COURSE_RESULT, ""):
            with self.subTest(output=output), patch.object(ra, "command", return_value=output):
                with self.assertRaises(ValueError):
                    ra.course_check({})

    def test_number_of_required_tests(self):
        def summary(passed=3, failed=0, ignored=0, measured=0, filtered=0):
            return (f"test result: ok. {passed} passed; {failed} failed; {ignored} ignored; "
                    f"{measured} measured; {filtered} filtered out; finished in 0.01s")
        cases = [
            (summary(passed=0), {"expected": 3}),
            (summary(ignored=1), {"expected": 3, "expected_ignored": 0}),
            (summary(failed=1), {}),
            (summary(measured=1), {}),
            (summary(filtered=1, ignored=1, passed=1), {"expected_ignored": 1}),
            (summary(filtered=1), {"allow_filtered": True}),
            (summary() + "\ntest result: FAILED. 0 passed; 1 failed; 0 ignored;", {}),
            (summary() + "\ntest result: malformed", {}),
            ("test result: ok. 1 passed; 0 failed; 1 ignored; garbage", {}),
            ("test result: ok. 1 passed; 0 failed; 1 ignored;", {}),
            (summary().replace("finished in 0.01s", "finished in bogus"), {}),
        ]
        for output, kwargs in cases:
            with self.subTest(output=output, kwargs=kwargs), patch.object(ra, "command", return_value=output):
                with self.assertRaises(ValueError):
                    ra.cargo_test(["cargo", "test"], {}, **kwargs)
        with patch.object(ra, "command", return_value=summary(ignored=1) + "\n" + summary(passed=0)):
            self.assertEqual(ra.cargo_test(["cargo", "test"], {}, expected_ignored=1),
                             {"passed": 3, "ignored": 1, "measured": 0, "filtered": 0})
        with patch.object(ra, "command", return_value=summary(filtered=12)):
            self.assertEqual(ra.cargo_test(["cargo", "test", "--", "--ignored"], {}, expected=3,
                                           expected_ignored=0, allow_filtered=True),
                             {"passed": 3, "ignored": 0, "measured": 0, "filtered": 12})


if __name__ == "__main__":
    unittest.main()
