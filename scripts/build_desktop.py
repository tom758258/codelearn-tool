"""Shared build entry point: normal build and release acceptance use identical packaging."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True

from release_package import (DESKTOP, ROOT, TAURI, artifact, current_platform, identity,
                             ordinary_paths, plain_file, require, git, safe_error)
from release_process import WindowsCommandJob, group_alive, kill_group, wait_empty


def run(args, cwd=ROOT, env=None, *, capture=False, timeout=3600):
    # Windows npm is an executable command file. No shell interpretation of
    # caller-controlled project paths or flags.
    if os.name == "nt" and args[0] == "npm":
        args = ["npm.cmd", *args[1:]]
    job = WindowsCommandJob() if os.name == "nt" else None
    proc, stdout, primary, cleanup_failed = None, None, None, False
    try:
        startup = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | 0x4} if job else {"start_new_session": True}
        proc = subprocess.Popen(args, cwd=cwd, env=env, **startup,
                                stdout=subprocess.PIPE if capture else None,
                                stderr=subprocess.STDOUT if capture else None,
                                text=True, encoding="utf-8", errors="replace")
        if job:
            job.assign_and_resume(proc.pid)
        stdout, _ = proc.communicate(timeout=timeout)
        if proc.returncode:
            if capture and stdout:
                print(stdout, flush=True)
            raise subprocess.CalledProcessError(proc.returncode, args, output=stdout)
        active = job.active if job else lambda: group_alive(proc.pid)
        # A successful leader exit is insufficient if it abandoned its child
        # processes. Allow a brief drain; unexpected residue still fails even
        # if the forced cleanup succeeds.
        require(wait_empty(active, 1), "Command exited successfully but left live descendants")
    except BaseException as error:
        primary = error
    finally:
        if proc is not None and primary is not None:
            try:
                if job:
                    if job.assigned:
                        if job.active():
                            job.terminate()
                        require(wait_empty(job.active, 5), "Command Job cleanup timed out")
                    else:
                        # Assignment failed before the suspended process could run.
                        proc.kill()
                else:
                    if group_alive(proc.pid):
                        kill_group(proc.pid)
                    require(wait_empty(lambda: group_alive(proc.pid), 5), "Command group cleanup timed out")
                proc.communicate(timeout=10)
            except BaseException:
                cleanup_failed = True
                try:
                    proc.kill()
                    proc.wait(timeout=5)
                except BaseException:
                    pass
        if job:
            job.close()  # kill-on-close also covers command-tree cleanup failures
    if primary is not None:
        if cleanup_failed:
            raise RuntimeError(f"{safe_error(primary)}; process-tree cleanup also failed") from primary
        raise primary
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
