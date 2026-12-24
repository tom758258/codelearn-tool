"""Native packaged startup and normal-close smoke; not full GUI acceptance."""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w
import os
import json
from pathlib import Path
import shutil
import signal
import sys
import subprocess
import tempfile
import time

from release_package import COURSE, digest, require, safe_error
from release_process import group_alive, run_linux_command

TITLE = "CodeLearn Tool"
IDENTIFIER = "io.github.tom758258.codelearn-tool"
NATIVE_EVIDENCE = {
    "windows-x64": "Native Windows WM_NULL, normal close in private Job",
    "linux-x64": "Native X11 _NET_WM_PING, normal close; AppImage extract-and-run",
}
WEBVIEW_EVIDENCE = "Native responsive main window and real frontend course initialization; visual WebView content not independently verified"


def smoke_evidence(target, sha256):
    return {"sha256": sha256, "evidence": NATIVE_EVIDENCE[target],
            "webview": WEBVIEW_EVIDENCE, "manual_gui": "NOT RUN"}


class Blocked(RuntimeError):
    """Required native environment unavailable."""


def until(predicate, seconds, message):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := predicate():
            return result
        time.sleep(0.1)
    raise RuntimeError(message)


def merge_errors(primary, cleanup):
    if primary and cleanup:
        safe_cleanup = "; ".join(safe_error(RuntimeError(reason)) for reason in cleanup)
        raise RuntimeError(f"{safe_error(primary)}; cleanup also failed: {safe_cleanup}") from primary
    if primary:
        raise primary
    if cleanup:
        raise RuntimeError("Cleanup failed: " + "; ".join(safe_error(RuntimeError(reason)) for reason in cleanup))


def process_group_member(pid, group):
    if not pid.isdecimal() or int(pid) <= 0:
        return False
    try:
        return os.getpgid(int(pid)) == group
    except ProcessLookupError:
        return False


def bind(library, name, args, result):
    fn = getattr(library, name)
    fn.argtypes, fn.restype = args, result
    return fn


def x11_ping(window):
    # _NET_WM_PING is echoed by the client, unlike a geometry query to X.
    class Message(ctypes.Structure):
        _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong),
                    ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                    ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                    ("format", ctypes.c_int), ("data", ctypes.c_long * 5)]

    class Event(ctypes.Union):
        _fields_ = [("client", Message), ("padding", ctypes.c_long * 24)]

    x = ctypes.CDLL("libX11.so.6")
    ptr, ulong, integer = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
    for name, args, result in [
        ("XOpenDisplay", [ctypes.c_char_p], ptr), ("XDefaultRootWindow", [ptr], ulong),
        ("XInternAtom", [ptr, ctypes.c_char_p, integer], ulong),
        ("XSelectInput", [ptr, ulong, ctypes.c_long], integer),
        ("XSendEvent", [ptr, ulong, integer, ctypes.c_long, ctypes.POINTER(Event)], integer),
        ("XFlush", [ptr], integer), ("XPending", [ptr], integer),
        ("XNextEvent", [ptr, ctypes.POINTER(Event)], integer), ("XCloseDisplay", [ptr], integer),
    ]:
        bind(x, name, args, result)
    display = x.XOpenDisplay(None)
    if not display:
        raise Blocked("X11 display unavailable")
    try:
        root = x.XDefaultRootWindow(display)
        protocols = x.XInternAtom(display, b"WM_PROTOCOLS", 0)
        ping = x.XInternAtom(display, b"_NET_WM_PING", 0)
        x.XSelectInput(display, root, 1 << 19)
        stamp = int(time.monotonic() * 1000) & 0x7fffffff or 1
        event = Event()
        event.client = Message(33, 0, 1, display, window, protocols, 32,
                               (ctypes.c_long * 5)(ping, stamp, window, 0, 0))
        require(x.XSendEvent(display, window, 0, 0, ctypes.byref(event)), "X11 ping send failed")
        x.XFlush(display)

        def response():
            while x.XPending(display):
                x.XNextEvent(display, ctypes.byref(event))
                c = event.client
                if (c.type == 33 and c.message_type == protocols and c.data[0] == ping
                        and c.data[1] == stamp and c.data[2] == window):
                    return True
            return False

        until(response, 8, "Native window did not respond to _NET_WM_PING")
    finally:
        x.XCloseDisplay(display)


def linux_smoke(exe, cwd, env, ready):
    if not os.getenv("DISPLAY") or not shutil.which("wmctrl"):
        raise Blocked("Native X11 display/window manager tools unavailable")
    if subprocess.run(["wmctrl", "-m"], capture_output=True, timeout=5).returncode:
        raise Blocked("Native X11 window manager unavailable")
    proc = None
    primary, cleanup = None, []
    try:
        proc = subprocess.Popen([str(exe)], cwd=cwd, env=env, start_new_session=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def window():
            require(proc.poll() is None, "Packaged desktop exited during startup")
            rows = subprocess.run(["wmctrl", "-lp"], check=True, capture_output=True,
                                  text=True, timeout=5).stdout.splitlines()
            matches = [int(col[0], 16) for row in rows if len(col := row.split(maxsplit=4)) == 5
                       and process_group_member(col[2], proc.pid) and col[4] == TITLE]
            require(len(matches) <= 1, "Unexpected duplicate main windows")
            return matches[0] if matches else None

        hwnd = until(window, 45, "Packaged main window did not appear")
        x11_ping(hwnd)
        until(ready, 30, "Bundled lesson initialization did not complete")
        time.sleep(2)
        require(window() == hwnd, "Packaged desktop crashed")
        subprocess.run(["wmctrl", "-ic", hex(hwnd)], check=True, timeout=5)
        require(proc.wait(timeout=25) == 0, "Packaged desktop exit was nonzero")
        until(lambda: not group_alive(proc.pid), 10, "Packaged descendants did not exit")
    except subprocess.TimeoutExpired:
        primary = RuntimeError("Native startup or normal close timed out")
    except OSError as error:
        primary = RuntimeError(f"Native OS operation failed (errno={error.errno})")
    except BaseException as error:
        primary = error
    finally:
        if proc is not None and (proc.poll() is None or group_alive(proc.pid)):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=5)
                until(lambda: not group_alive(proc.pid), 5, "Descendant force cleanup timed out")
            except BaseException:
                cleanup.append("native process-group cleanup unsuccessful")
    merge_errors(primary, cleanup)


def windows_smoke(exe, cwd, env, ready):
    # Create suspended, assign private Job, resume: no descendant creation race.
    k, u = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)
    ptr, H, D = ctypes.c_void_p, w.HANDLE, w.DWORD
    desktop = bind(u, "OpenInputDesktop", [D, w.BOOL, D], H)(0, False, 1)
    if not desktop:
        raise Blocked("Native Windows interactive desktop unavailable")
    bind(u, "CloseDesktop", [H], w.BOOL)(desktop)

    class Startup(ctypes.Structure):
        _fields_ = [("cb", D), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                    *[(n, D) for n in ("x", "y", "xs", "ys", "xc", "yc", "fill", "flags")],
                    ("show", w.WORD), ("reserved2size", w.WORD), ("reserved2", ptr),
                    ("stdin", H), ("stdout", H), ("stderr", H)]

    class Process(ctypes.Structure):
        _fields_ = [("process", H), ("thread", H), ("pid", D), ("tid", D)]

    class BasicLimit(ctypes.Structure):
        _fields_ = [("per_process", ctypes.c_longlong), ("per_job", ctypes.c_longlong),
                    ("flags", D), ("minimum", ctypes.c_size_t), ("maximum", ctypes.c_size_t),
                    ("active", D), ("affinity", ctypes.c_size_t), ("priority", D), ("scheduling", D)]

    class ExtendedLimit(ctypes.Structure):
        _fields_ = [("basic", BasicLimit), ("io", ctypes.c_ulonglong * 6),
                    *[(n, ctypes.c_size_t) for n in ("process_limit", "job_limit", "peak_process", "peak_job")]]

    class Accounting(ctypes.Structure):
        _fields_ = [*( (n, ctypes.c_longlong) for n in ("user", "kernel", "period_user", "period_kernel")),
                    ("faults", D), ("total", D), ("active", D), ("terminated", D)]

    callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    for lib, name, args, result in [
        (k, "CreateJobObjectW", [ptr, w.LPCWSTR], H),
        (k, "AssignProcessToJobObject", [H, H], w.BOOL),
        (k, "SetInformationJobObject", [H, ctypes.c_int, ptr, D], w.BOOL),
        (k, "TerminateJobObject", [H, w.UINT], w.BOOL),
        (k, "QueryInformationJobObject", [H, ctypes.c_int, ptr, D, ptr], w.BOOL),
        (k, "CreateProcessW", [w.LPCWSTR, w.LPWSTR, ptr, ptr, w.BOOL, D, ptr, w.LPCWSTR,
                               ctypes.POINTER(Startup), ctypes.POINTER(Process)], w.BOOL),
        (k, "ResumeThread", [H], D), (k, "GetExitCodeProcess", [H, ctypes.POINTER(D)], w.BOOL),
        (k, "WaitForSingleObject", [H, D], D), (k, "TerminateProcess", [H, w.UINT], w.BOOL),
        (k, "CloseHandle", [H], w.BOOL), (u, "EnumWindows", [callback, w.LPARAM], w.BOOL),
        (u, "GetWindowThreadProcessId", [w.HWND, ctypes.POINTER(D)], D),
        (u, "GetWindowTextW", [w.HWND, w.LPWSTR, ctypes.c_int], ctypes.c_int),
        (u, "IsWindowVisible", [w.HWND], w.BOOL),
        (u, "SendMessageTimeoutW", [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT,
                                   ctypes.POINTER(ctypes.c_size_t)], ctypes.c_ssize_t),
        (u, "PostMessageW", [w.HWND, w.UINT, w.WPARAM, w.LPARAM], w.BOOL),
    ]:
        bind(lib, name, args, result)
    job = k.CreateJobObjectW(None, None)
    require(job, "Unable to create private native process Job")
    process, startup = Process(), Startup()
    startup.cb = ctypes.sizeof(startup)
    primary, cleanup, assigned = None, [], False

    def active():
        info = Accounting()
        require(k.QueryInformationJobObject(job, 1, ctypes.byref(info), ctypes.sizeof(info), None),
                "Unable to inspect native Job processes")
        return info.active

    try:
        limits = ExtendedLimit()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        require(k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)),
                "Unable to enable native Job kill-on-close")
        block = ctypes.create_unicode_buffer("\0".join(f"{key}={env[key]}" for key in sorted(env, key=str.casefold)) + "\0\0")
        command = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(exe)]))
        require(k.CreateProcessW(str(exe), command, None, None, False, 0x404, block, str(cwd),
                                 ctypes.byref(startup), ctypes.byref(process)), "Packaged desktop startup failed")
        require(k.AssignProcessToJobObject(job, process.process), "Unable to own packaged process tree")
        assigned = True
        require(k.ResumeThread(process.thread) != 0xffffffff, "Unable to resume packaged desktop")

        def window():
            require(k.WaitForSingleObject(process.process, 0) == 258, "Packaged desktop exited during startup")
            found = []

            @callback
            def visit(hwnd, _):
                pid = D()
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                title = ctypes.create_unicode_buffer(256)
                u.GetWindowTextW(hwnd, title, len(title))
                if pid.value == process.pid and title.value == TITLE and u.IsWindowVisible(hwnd):
                    found.append(hwnd)
                return True

            u.EnumWindows(visit, 0)
            require(len(found) <= 1, "Unexpected duplicate main windows")
            return found[0] if found else None

        hwnd = until(window, 45, "Packaged main window did not appear")
        response = ctypes.c_size_t()
        require(u.SendMessageTimeoutW(hwnd, 0, 0, 0, 2, 5000, ctypes.byref(response)),
                "Packaged native main window not responsive")
        until(ready, 30, "Bundled lesson initialization did not complete")
        time.sleep(2)
        require(window() == hwnd, "Packaged desktop crashed")
        require(u.PostMessageW(hwnd, 0x10, 0, 0), "Normal native close request failed")
        require(k.WaitForSingleObject(process.process, 25000) == 0, "Packaged desktop close timed out")
        exitcode = D()
        require(k.GetExitCodeProcess(process.process, ctypes.byref(exitcode)) and exitcode.value == 0,
                "Packaged desktop exit was nonzero")
        until(lambda: active() == 0, 10, "Packaged native child processes did not exit")
    except BaseException as error:
        primary = error
    finally:
        try:
            if assigned and active():
                require(k.TerminateJobObject(job, 1), "Unable to terminate native Job")
                until(lambda: active() == 0, 5, "Native Job force cleanup timed out")
            elif process.process and not assigned:
                require(k.TerminateProcess(process.process, 1), "Unowned suspended process cleanup failed")
                require(k.WaitForSingleObject(process.process, 5000) == 0, "Suspended process cleanup timed out")
        except BaseException:
            cleanup.append("native Windows process-tree cleanup unsuccessful")
        for handle in (process.thread, process.process, job):
            if handle:
                k.CloseHandle(handle)
    merge_errors(primary, cleanup)


def windows_roots():
    # Windows Tauri uses known folders, not APPDATA overrides.
    if os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" or os.getenv("GITHUB_ACTIONS") != "true":
        raise Blocked("Windows smoke requires a disposable GitHub-hosted runner user")
    shell = ctypes.WinDLL("shell32")
    roots = []
    for folder in (0x1a, 0x1c):
        buffer = ctypes.create_unicode_buffer(32768)
        require(shell.SHGetFolderPathW(None, folder, None, 0, buffer) == 0,
                "Unable to resolve disposable user application directories")
        path = Path(buffer.value) / IDENTIFIER
        if path not in roots:
            roots.append(path)
    if any(p.exists() or p.is_symlink() for p in roots):
        raise Blocked("Existing CodeLearn data in disposable profile; refusing smoke")
    return roots


def course_ready(roots, expected_manifest_sha):
    workspaces = [root / "LearningWorkspace" for root in roots
                  if (root / "LearningWorkspace/Library/catalog.json").is_file()]
    if not workspaces:
        return False
    require(len(workspaces) == 1, "Unexpected multiple native workspaces")
    workspace = workspaces[0]
    library = json.loads((workspace / "Library/catalog.json").read_text(encoding="utf-8"))
    courses = library["courses"]
    require(len(courses) == 1 and not library["projects"] and courses[0]["id"] == "c-foundations"
            and courses[0]["version"] == "1.0", "Unexpected native initial course or project catalog")
    key = courses[0]["key"]
    require(isinstance(key, str) and key.startswith("item-") and Path(key).name == key,
            "Unexpected imported course key")
    require(digest(workspace / "Imported" / key / "course.json") == expected_manifest_sha,
            "Native bundled curriculum differs from source")
    require(not any((workspace / "Authored").iterdir()), "Unexpected native student files")
    return True


def smoke(source, expected_sha, root, target):
    primary, cleanup, directory, windows = None, [], None, []
    try:
        if target == "windows-x64":
            windows = windows_roots()
        directory = Path(tempfile.mkdtemp(prefix="codelearn-release-smoke-")).resolve()
        require(not directory.is_relative_to(root.resolve()), "Smoke root must be outside source tree")
        package = directory / "package"
        package.mkdir()
        copied = package / source.name
        shutil.copy2(source, copied)
        require(digest(copied) == expected_sha, "Smoke artifact copy mismatch")
        env = os.environ.copy()
        for key in ("HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
                    "TMPDIR", "TEMP", "TMP", "WEBVIEW2_USER_DATA_FOLDER"):
            isolated = directory / key.lower()
            isolated.mkdir()
            env[key] = str(isolated)
        env.pop("APPIMAGE", None)
        env.pop("APPDIR", None)
        expected_manifest_sha = digest(root / COURSE / "course.json")
        native_roots = windows if target == "windows-x64" else [Path(env["XDG_DATA_HOME"]) / IDENTIFIER]
        ready = lambda: course_ready(native_roots, expected_manifest_sha)
        if target == "linux-x64":
            env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
            # Own the native worker and every AppImage/WebKit descendant,
            # even those changing process group or starting a new session.
            try:
                run_linux_command([sys.executable, "-B", str(Path(__file__).resolve()),
                                   "--linux-native-worker", str(copied), str(package),
                                   str(native_roots[0]), expected_manifest_sha],
                                  package, env, capture=True, timeout=150)
            except subprocess.CalledProcessError as error:
                reason = safe_error(RuntimeError((error.output or "").strip()))
                if error.returncode == 75:
                    raise Blocked(reason) from error
                raise RuntimeError(reason) from error
        else:
            windows_smoke(copied, package, env, ready)
        require(ready(), "Native course initialization evidence missing after close")
        require(digest(copied) == digest(source) == expected_sha, "Artifact changed during smoke")
        require(set(p.name for p in package.iterdir()) == {copied.name}, "Unexpected package-adjacent data")
        data = smoke_evidence(target, expected_sha)
    except BaseException as error:
        primary = error
    finally:
        for path in ([directory] if directory else []) + windows:
            try:
                if path.exists() or path.is_symlink():
                    require(path.is_dir() and not path.is_symlink() and
                            not getattr(path.lstat(), "st_file_attributes", 0) & 0x400,
                            "Smoke data root replaced by link")
                    shutil.rmtree(path)
                    require(not path.exists(), "Smoke data cleanup incomplete")
            except BaseException:
                cleanup.append("isolated smoke directory cleanup unsuccessful")
    merge_errors(primary, cleanup)
    return data



if __name__ == "__main__":
    require(sys.platform == "linux" and len(sys.argv) == 6 and sys.argv[1] == "--linux-native-worker",
            "Only the internal Linux native smoke worker may be executed directly")
    try:
        exe, cwd, data_root = map(Path, sys.argv[2:5])
        linux_smoke(exe, cwd, os.environ.copy(), lambda: course_ready([data_root], sys.argv[5]))
    except Blocked as error:
        print(safe_error(error), flush=True)
        sys.exit(75)
    except BaseException as error:
        print(safe_error(error), flush=True)
        sys.exit(1)
