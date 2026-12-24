"""Shared build entry point: normal build and release acceptance use identical packaging."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

from release_package import (DESKTOP, ROOT, TAURI, artifact, current_platform, identity,
                             ordinary_paths, plain_file, require, git, safe_error)
from release_process import WindowsCommandJob, run_linux_command, wait_empty, wait_windows_drain


def run(args, cwd=ROOT, env=None, *, capture=False, timeout=3600):
    if os.name != "nt":
        return run_linux_command(args, cwd, env, capture=capture, timeout=timeout)
    # Windows npm is an executable command file. No shell interpretation of
    # caller-controlled project paths or flags.
    if args[0] == "npm":
        args = ["npm.cmd", *args[1:]]
    # Capture into an anonymous temporary file rather than a pipe. Inherited
    # writer handles must not hide leader exit or postpone the bounded Job drain.
    captured = tempfile.TemporaryFile() if capture else None
    return _run_windows_capture(args, cwd, env, captured=captured, timeout=timeout)


def _run_windows_capture(args, cwd, env, *, captured, timeout):
    primary = None
    try:
        return _run_windows(args, cwd, env, captured=captured, timeout=timeout)
    except BaseException as error:
        primary = error
        raise
    finally:
        if captured is not None:
            try:
                captured.close()
            except BaseException as error:
                if primary is None:
                    raise RuntimeError(f"Capture file close failed: {safe_error(error)}") from error
                raise RuntimeError(f"{safe_error(primary)}; capture file close also failed: {safe_error(error)}") from primary


def _run_windows(args, cwd, env, *, captured, timeout):
    job = WindowsCommandJob()
    proc, primary, cleanup_failed = None, None, False
    try:
        startup = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | 0x4}
        proc = subprocess.Popen(args, cwd=cwd, env=env, **startup,
                                stdout=captured, stderr=subprocess.STDOUT if captured else None)
        job.assign_and_resume(proc.pid)
        code = proc.wait(timeout=timeout)
        if code:
            # Nonzero must remain nonzero, regardless of natural drain.
            raise subprocess.CalledProcessError(code, args)
        require(wait_windows_drain(job, code, label=Path(args[0]).name), "Command exited successfully but left live descendants")
    except BaseException as error:
        primary = error
    finally:
        if proc is not None and primary is not None:
            try:
                if job.assigned:
                    if job.active():
                        job.terminate()
                    require(wait_empty(job.active, 5), "Command Job cleanup timed out")
                else:
                    # Assignment failed before the suspended process could run.
                    proc.kill()
                proc.wait(timeout=10)
            except BaseException:
                cleanup_failed = True
                try:
                    proc.kill()
                    proc.wait(timeout=5)
                except BaseException:
                    pass
        try:
            job.close()  # kill-on-close also covers command-tree cleanup failures
        except BaseException as error:
            if primary is None:
                primary = error
            else:
                cleanup_failed = True
    stdout = None
    capture_error = None
    if captured is not None:
        try:
            captured.seek(0)
            stdout = captured.read().decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        except BaseException as error:
            capture_error = error
    if primary is not None:
        if isinstance(primary, subprocess.CalledProcessError):
            primary.output = stdout
            if stdout:
                print(stdout, flush=True)
        if cleanup_failed or capture_error is not None:
            reason = safe_error(primary)
            if cleanup_failed:
                reason += "; process-tree cleanup also failed"
            if capture_error is not None:
                reason += f"; capture read also failed: {safe_error(capture_error)}"
            raise RuntimeError(reason) from primary
        raise primary
    if capture_error is not None:
        raise RuntimeError(f"Capture read failed: {safe_error(capture_error)}") from capture_error
    return stdout


def clean_output(root, target):
    # Only remove existing selected build outputs, never recursively delete build
    # directories or unrelated files. Check directory components before unlinking.
    for relative in (TAURI / "target", TAURI / "target/release",
                     TAURI / "target/release/bundle", TAURI / "target/release/bundle/appimage"):
        directory = root / relative
        if directory.exists() or directory.is_symlink():
            require(directory.is_dir() and not directory.is_symlink() and
                    not getattr(directory.lstat(), "st_file_attributes", 0) & 0x400,
                    "Build output directory is not an ordinary directory")
    for path in ordinary_paths(root, target):
        if path.exists() or path.is_symlink():
            # An empty old output may be legitimately left by interrupted build.
            info = path.lstat()
            import stat
            require(stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
                    "Unexpected linked/non-regular build output")
            path.unlink()


def build(root, target, *, install=True):
    require(current_platform() == target, "Build cannot target a different operating system")
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(root / TAURI / "target")
    env.pop("CARGO_BUILD_TARGET", None)
    if target == "windows-x64":
        env["RUSTUP_TOOLCHAIN"] = "stable-x86_64-pc-windows-msvc"
    if install:
        run(["npm", "ci"], root / DESKTOP, env)
    clean_output(root, target)
    mode = ["--no-bundle"] if target == "windows-x64" else ["--bundles", "appimage"]
    run(["npm", "run", "tauri", "--", "build", *mode, "--", "--locked"],
        root / DESKTOP, env)
    return artifact(root, target)


def outputs(**values):
    destination = os.getenv("GITHUB_OUTPUT")
    if destination:
        with open(destination, "a", encoding="utf-8", newline="\n") as stream:
            for key, value in values.items():
                require("\n" not in str(value) and "\r" not in str(value), "Invalid output value")
                stream.write(f"{key}={value}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["build", "release-acceptance"], default="build")
    parser.add_argument("--expected-head", default=os.getenv("GITHUB_SHA"))
    args = parser.parse_args()
    if args.mode == "release-acceptance":
        from release_acceptance import accept
        return accept(expected_head=args.expected_head)
    head, short = identity(ROOT, args.expected_head, clean=False)
    target = current_platform()
    path = build(ROOT, target)
    require(identity(ROOT, head, clean=False)[0] == head, "HEAD changed during build")
    outputs(short_sha=short, artifact_path=path.relative_to(ROOT).as_posix())
    print(f"Built {path.name} ({target}, {short})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"Build failed: {error}", file=sys.stderr)
        sys.exit(1)
