"""Release identity, source/version and byte-level candidate checks (stdlib only)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import struct
import subprocess
import tomllib
import uuid

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = Path("apps/desktop")
TAURI = DESKTOP / "src-tauri"
CORE = Path("crates/codelearn-tool-core")
HELP = DESKTOP / "public/help"
COURSE = Path("courses/c-foundations")
PRODUCT = "codelearn-tool"
EXE = "CodeLearn Tool.exe"
CHECKSUMS = "checksums.txt"
SCHEMA = 1


def require(condition, message):
    if not condition:
        raise ValueError(message)


def public_line(value, limit=250):
    """Single public metadata/error line; no absolute paths (even quoted or //)."""
    return (isinstance(value, str) and bool(value.strip()) and len(value) <= limit
            and not any(ord(character) < 32 or ord(character) == 127 for character in value)
            and "\\" not in value
            and not re.search(r"(?:^|[^\w/])/|[A-Za-z]:[/\\]", value))


def safe_error(error):
    """Path-free report errors; never serialize raw OS filenames or argv."""
    if isinstance(error, subprocess.CalledProcessError):
        return f"Command exited with code {error.returncode}"
    if isinstance(error, subprocess.TimeoutExpired):
        return "Command timed out"
    if isinstance(error, OSError):
        return f"OS operation failed ({type(error).__name__}, errno={error.errno})"
    if isinstance(error, (ValueError, RuntimeError)):
        text = str(error)
        if not public_line(text, limit=500):
            return "Validation failed; inspect live command output"
        return text
    return f"Validation failed ({type(error).__name__})"


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, check=True,
                            capture_output=True, text=True, encoding="utf-8")
    return result.stdout.strip()


def identity(root=ROOT, expected=None, *, clean=True):
    require(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root.resolve(),
            "Expected the CodeLearn repository root")
    # Authorize only this project identity, including local clones without origin.
    require((root / "Cargo.toml").is_file() and (root / CORE / "Cargo.toml").is_file(),
            "Expected CodeLearn workspace manifests")
    require(tomllib.loads((root / CORE / "Cargo.toml").read_text(encoding="utf-8"))
            ["package"]["name"] == "codelearn-tool-core", "Wrong repository")
    head = git(root, "rev-parse", "HEAD")
    require(re.fullmatch(r"[0-9a-f]{40}", head), "Invalid source HEAD")
    require(expected is None or head == expected, "Checkout HEAD mismatch")
    short = git(root, "rev-parse", "--short=7", "HEAD")
    require(re.fullmatch(r"[0-9a-f]{7,40}", short) and head.startswith(short),
            "Invalid short HEAD")
    if clean:
        require(not git(root, "status", "--porcelain=v1", "--untracked-files=all"),
                "Source is not clean (tracked, staged, or unexpected untracked files)")
    return head, short


def current_platform():
    require(platform.machine().lower() in {"amd64", "x86_64"}, "Expected x64 host")
    require(platform.system() in {"Windows", "Linux"}, "Unsupported host OS")
    return platform.system().lower() + "-x64"


def run_identity():
    run_id, attempt = os.getenv("GITHUB_RUN_ID"), os.getenv("GITHUB_RUN_ATTEMPT")
    if run_id is None and attempt is None:
        return "local-" + uuid.uuid4().hex, "1"
    require(bool(run_id and re.fullmatch(r"[0-9]+", run_id) and
                 attempt and re.fullmatch(r"[0-9]+", attempt)), "Invalid Actions run identity")
    return run_id, attempt


def validate_run(run_id, attempt):
    require(isinstance(run_id, str) and re.fullmatch(r"(?:[0-9]+|local-[a-f0-9]{32})", run_id),
            "Invalid run ID")
    require(isinstance(attempt, str) and re.fullmatch(r"[0-9]+", attempt), "Invalid attempt")


def json_file(root, path):
    return json.loads((root / path).read_text(encoding="utf-8"))


def toml_file(root, path):
    return tomllib.loads((root / path).read_text(encoding="utf-8"))


def project_version(root=ROOT):
    def local_lock(path, name):
        packages = [p for p in toml_file(root, path)["package"]
                    if p["name"] == name and "source" not in p]
        require(len(packages) == 1, f"{path}: expected exactly one local {name}")
        return packages[0]["version"]

    package = json_file(root, DESKTOP / "package.json")
    version = package["version"]
    require(isinstance(version, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?", version),
            "Invalid Desktop package.json version")
    npm_lock = json_file(root, DESKTOP / "package-lock.json")
    config = json_file(root, TAURI / "tauri.conf.json")
    desktop = toml_file(root, TAURI / "Cargo.toml")
    core = toml_file(root, CORE / "Cargo.toml")
    require(package["name"] == desktop["package"]["name"] == "codelearn-tool-desktop",
            "Desktop package identity mismatch")
    require(npm_lock["packages"][""]["name"] == package["name"] and npm_lock["name"] == package["name"],
            "package-lock.json root package identity mismatch")
    require(core["package"]["name"] == "codelearn-tool-core", "Core package identity mismatch")
    require(config["mainBinaryName"] == "CodeLearn Tool" and
            config["identifier"] == "io.github.tom758258.codelearn-tool", "Desktop product identity mismatch")
    versions = {
        "package-lock.json version": npm_lock["version"],
        "package-lock.json packages root": npm_lock["packages"][""]["version"],
        "tauri.conf.json": config["version"],
        "Desktop Cargo.toml": desktop["package"]["version"],
        "Desktop Cargo.lock Desktop": local_lock(TAURI / "Cargo.lock", "codelearn-tool-desktop"),
        "Core Cargo.toml": core["package"]["version"],
        "root Cargo.lock Core": local_lock(Path("Cargo.lock"), "codelearn-tool-core"),
        "Desktop Cargo.lock Core": local_lock(TAURI / "Cargo.lock", "codelearn-tool-core"),
    }
    for name, actual in versions.items():
        require(actual == version, f"Version mismatch: {name}")
    require(json_file(root, COURSE / "course.json")["version"] == "1.0",
            "Bundled curriculum must remain version 1.0")
    return version


def ordinary_paths(root, target):
    release = root / TAURI / "target/release"
    if target == "windows-x64":
        return [release / EXE]
    require(target == "linux-x64", "Unsupported target platform")
    return sorted((release / "bundle/appimage").glob("*.AppImage"))


def plain_file(path, *, single_link=False):
    info = path.lstat()
    # Reject junction/reparse points as well as symlinks.
    require(stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400
            and info.st_size > 0, f"Missing, empty or non-regular file: {path.name}")
    require(not single_link or info.st_nlink == 1, f"Hard-linked candidate/evidence file: {path.name}")
    return info


def executable(path, target):
    info = plain_file(path)
    with path.open("rb") as stream:
        header = stream.read(64)
        if target == "windows-x64":
            require(path.name == EXE and len(header) == 64 and header[:2] == b"MZ",
                    "Expected Windows EXE format")
            offset = struct.unpack_from("<I", header, 60)[0]
            require(64 <= offset <= info.st_size - 6, "Invalid PE offset")
            stream.seek(offset)
            require(stream.read(6) == b"PE\0\0\x64\x86", "Expected Windows x64 PE")
        else:
            require(target == "linux-x64" and path.suffix == ".AppImage" and
                    len(header) >= 20 and header[:7] == b"\x7fELF\x02\x01\x01" and
                    header[8:11] == b"AI\x02" and header[18:20] == b"\x3e\0",
                    "Expected Linux x64 type-2 AppImage")
            if os.name != "nt":
                require(bool(info.st_mode & 0o111), "AppImage must be executable")
    return info.st_size


def artifact(root, target):
    output_parent = root / TAURI / "target/release"
    if target == "linux-x64":
        output_parent /= "bundle/appimage"
    check_chain(output_parent, root)
    paths = ordinary_paths(root, target)
    require(len(paths) == 1 and paths[0].exists(), "Expected exactly one current desktop artifact")
    executable(paths[0], target)
    return paths[0]


def digest(path):
    plain_file(path)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def artifact_metadata(path, target):
    return {"name": path.name, "size": executable(path, target), "sha256": digest(path)}


def report_relative(target, run_id, attempt):
    validate_run(run_id, attempt)
    require(target in {"windows-x64", "linux-x64"}, "Invalid platform")
    return Path("reports/release-acceptance") / f"{target}-{run_id}-{attempt}"


def candidate_relative(version, target, head, run_id, attempt):
    validate_run(run_id, attempt)
    require(target in {"windows-x64", "linux-x64"}, "Invalid platform")
    require(re.fullmatch(r"[0-9a-f]{40}", head), "Invalid source commit")
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?", version),
            "Invalid version")
    return Path("release") / f"{PRODUCT}-{version}-{target}-{head[:8]}-{run_id}-{attempt}"


def ordinary_directory(path):
    if path.exists() or path.is_symlink():
        require(path.is_dir() and not path.is_symlink() and
                not getattr(path.lstat(), "st_file_attributes", 0) & 0x400,
                "Expected ordinary output directory")


def check_chain(path, root):
    # Validate existing directory components within the caller-owned root.
    require(path.is_relative_to(root), "Output path is outside repository")
    for parent in (path, *path.parents):
        if parent == root:
            break
        ordinary_directory(parent)


def stage_candidate(source, candidate, target):
    metadata = artifact_metadata(source, target)
    candidate.mkdir(parents=True, exist_ok=False)
    try:
        shutil.copy2(source, candidate / source.name)
        (candidate / CHECKSUMS).write_text(f"{metadata['sha256']}  {source.name}\n",
                                          encoding="utf-8", newline="\n")
        return verify_candidate(source, candidate, target, metadata)
    except BaseException as error:
        # Only the invocation which created this directory may remove it.
        try:
            shutil.rmtree(candidate)
        except OSError as cleanup:
            raise RuntimeError("Candidate staging failed; cleanup also failed") from error
        raise


def verify_candidate(source, candidate, target, expected):
    require(candidate.is_dir() and not candidate.is_symlink() and
            not getattr(candidate.lstat(), "st_file_attributes", 0) & 0x400,
            "Candidate directory is missing or linked")
    require(set(p.name for p in candidate.iterdir()) == {source.name, CHECKSUMS},
            "Candidate contains unexpected files or is incomplete")
    data = artifact_metadata(source, target)
    require(data == expected, "Source artifact changed or mismatched metadata")
    plain_file(candidate / source.name, single_link=True)
    require(artifact_metadata(candidate / source.name, target) == expected,
            "Candidate artifact changed")
    checksum = candidate / CHECKSUMS
    plain_file(checksum, single_link=True)
    require(checksum.read_bytes() == f"{expected['sha256']}  {source.name}\n".encode("utf-8"),
            "Candidate checksum mismatch")
    return data
