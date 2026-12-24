"""Shared build entry point: normal build and release acceptance use identical packaging."""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
import re
from pathlib import Path, PureWindowsPath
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


def _run_windows_capture(args, cwd, env, *, captured, timeout, allow_msvc_cleanup=True):
    primary = None
    try:
        return _run_windows(args, cwd, env, captured=captured, timeout=timeout,
                            allow_msvc_cleanup=allow_msvc_cleanup)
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


def _run_windows(args, cwd, env, *, captured, timeout, allow_msvc_cleanup=True):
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
        drained = wait_windows_drain(job, code, label=Path(args[0]).name)
        if not drained and allow_msvc_cleanup:
            drained = job.retire_msvc_helpers(_verify_msvc_helper)
        require(drained, "Command exited successfully but left live descendants")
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


def _installed_msvc_helper(image, installations):
    # Match exact installed toolset layout, never a basename or a PATH entry.
    # The signature is checked separately before calling this predicate.
    path = PureWindowsPath(image)
    if not path.is_absolute() or ".." in path.parts:
        return False
    for installation in installations:
        root = PureWindowsPath(installation)
        if not root.is_absolute() or ".." in root.parts:
            continue
        try:
            parts = path.relative_to(root).parts
        except ValueError:
            continue
        if (len(parts) == 8 and tuple(part.lower() for part in parts[:3]) == ("vc", "tools", "msvc")
                and re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", parts[3])
                and parts[4].lower() == "bin" and parts[5].lower() in {"hostx86", "hostx64"}
                and parts[6].lower() == "x64" and parts[7].lower() == "vctip.exe"):
            return True
    return False


def _verify_msvc_helper(image):
    """Confirm Microsoft-signed executable in an installed x64 MSVC toolset."""
    # Microsoft's installation discovery tool is at a fixed installer path.
    # Do not find either vswhere or PowerShell through caller-controlled PATH.
    # Allow only resolved, ordinary installation paths; no linked substitutes.
    path = Path(image)
    try:
        if not path.is_absolute() or path.resolve(strict=True) != path:
            return False
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        buf = ctypes.create_unicode_buffer(32768)
        k.GetSystemDirectoryW.argtypes = [wintypes.LPWSTR, wintypes.UINT]
        k.GetSystemDirectoryW.restype = wintypes.UINT
        length = k.GetSystemDirectoryW(buf, len(buf))
        if not 0 < length < len(buf):
            return False
        powershell = Path(buf.value) / "WindowsPowerShell/v1.0/powershell.exe"
        # Only the token and installation roots are returned. No diagnostic
        # output can include the image path. Use a literal argument, not shell
        # interpolation or an environment-specified PowerShell executable.
        script = r"""
$ErrorActionPreference = 'Stop'
$env:PSModulePath = $PSHOME + '\Modules'
try {
    Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1')
    $signature = Microsoft.PowerShell.Security\Get-AuthenticodeSignature -LiteralPath $env:CODELEARN_RELEASE_HELPER_IMAGE
    if ($signature.Status -ne 'Valid' -or
        $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -cne 'Microsoft Corporation') { exit 1 }
    if ((Get-Item -LiteralPath $env:CODELEARN_RELEASE_HELPER_IMAGE).VersionInfo.OriginalFilename -ine 'vctip.exe') { exit 1 }
    $programs = [Environment]::GetFolderPath('ProgramFiles')
    $programs86 = [Environment]::GetFolderPath('ProgramFilesX86')
    $vswhere = Join-Path $programs86 'Microsoft Visual Studio\Installer\vswhere.exe'
    $roots = @(& $vswhere -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
    if ($LASTEXITCODE -ne 0 -or $roots.Count -eq 0) { exit 1 }
    $installed = @($roots | Where-Object {
        $_.StartsWith($programs + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $_.StartsWith($programs86 + '\', [StringComparison]::OrdinalIgnoreCase)
    })
    @{ microsoft = $true; installations = $installed } | ConvertTo-Json -Compress
} catch { exit 1 }
"""
        # Windows environment names are case-insensitive, even though this
        # ordinary dict is not. Eliminate inherited spellings before setting
        # the helper-specific values; reset module discovery in the script too.
        environment = {key: value for key, value in os.environ.items()
                       if key.upper() not in {"CODELEARN_RELEASE_HELPER_IMAGE", "PSMODULEPATH"}}
        environment["CODELEARN_RELEASE_HELPER_IMAGE"] = str(path)
        environment["PSMODULEPATH"] = str(powershell.parent / "Modules")
        # Verification runs in a separate strict private Job too; it does not
        # receive a recursive exception or inherit the original command's cwd.
        output = _run_windows_capture(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
            powershell.parent, environment, captured=tempfile.TemporaryFile(), timeout=30,
            allow_msvc_cleanup=False)
        result = json.loads(output)
        if not isinstance(result, dict):
            return False
        installations = result["installations"]
        if result["microsoft"] is not True or not isinstance(installations, list):
            return False
        roots = []
        for item in installations:
            if not isinstance(item, str):
                return False
            root = Path(item)
            if root.is_absolute() and root.resolve(strict=True) == root:
                roots.append(item)
        return _installed_msvc_helper(image, roots)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        return False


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
