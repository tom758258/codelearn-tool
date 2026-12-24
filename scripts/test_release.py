"""Focused release contracts: no real builds, tools, GUI or user data."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import sys
from unittest.mock import patch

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
                    smoke={"sha256": metadata["sha256"], "manual_gui": "NOT RUN",
                           "evidence": "Native fixture evidence", "webview": "fixture"})
        data["tool_versions"] = {name: "fixture" for name in ra.REQUIRED_TOOLS + ("powershell",)}
        for part in data["steps"]:
            info = {"passed": ra.TESTS.get(part["name"], 2)}
            if part["name"] in {"core-tests", "tauri-tests"}:
                info["ignored"] = 5 if part["name"] == "tauri-tests" else (9 if target == "windows-x64" else 8)
            elif part["name"] == "test-course":
                info = {"programs": 17, "questions": 74}
            part.update(status="PASS", result=info)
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
            report.data = baseline
            report.write(directory)
            (directory / "summary.md").write_text("inconsistent")
            with self.assertRaises(ValueError):
                ra.verify_upload(HEAD, RUN, ATTEMPT, emit=False)
            with self.assertRaises((OSError, ValueError)):
                ra.verify_upload(HEAD, RUN, "9", emit=False)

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

    def test_number_of_required_tests(self):
        with patch.object(ra, "command", return_value="test result: ok. 0 passed; 0 failed; 0 ignored;"):
            with self.assertRaises(ValueError):
                ra.cargo_test(["cargo", "test"], {}, expected=3)
        with patch.object(ra, "command", return_value="test result: ok. 3 passed; 0 failed; 1 ignored;"):
            with self.assertRaises(ValueError):
                ra.cargo_test(["cargo", "test"], {}, expected=3, expected_ignored=0)


if __name__ == "__main__":
    unittest.main()
