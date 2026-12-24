"""Bounded ownership of release subprocesses; never terminate by image name."""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w
import os
import re
import sys
from pathlib import Path, PureWindowsPath
import signal
import time

from release_package import require


def group_alive(pid):
    # Only live members of our new process group; zombies need no signal.
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
            if int(fields[2]) == pid and fields[0] != "Z":
                return True
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return False


WINDOWS_DRAIN_SECONDS = 5  # Provisional bounded grace; native runner timing must be measured.


def wait_empty(active, seconds):
    end = time.monotonic() + seconds
    while active():
        if time.monotonic() >= end:
            return False
        time.sleep(0.05)
    return True


class WindowsCommandJob:
    """Assign a suspended command to a private kill-on-close Job before resume."""

    def __init__(self):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k = self.k
        H, D, ptr = w.HANDLE, w.DWORD, ctypes.c_void_p

        class BasicLimit(ctypes.Structure):
            _fields_ = [("per_process", ctypes.c_longlong), ("per_job", ctypes.c_longlong),
                        ("flags", D), ("minimum", ctypes.c_size_t), ("maximum", ctypes.c_size_t),
                        ("active", D), ("affinity", ctypes.c_size_t), ("priority", D), ("scheduling", D)]

        class ExtendedLimit(ctypes.Structure):
            _fields_ = [("basic", BasicLimit), ("io", ctypes.c_ulonglong * 6),
                        *[(n, ctypes.c_size_t) for n in ("process_limit", "job_limit", "peak_process", "peak_job")]]

        class Accounting(ctypes.Structure):
            _fields_ = [*[(n, ctypes.c_longlong) for n in ("user", "kernel", "period_user", "period_kernel")],
                        ("faults", D), ("total", D), ("active", D), ("terminated", D)]

        class ThreadEntry(ctypes.Structure):
            _fields_ = [("size", D), ("usage", D), ("tid", D), ("owner", D),
                        ("base_priority", w.LONG), ("delta_priority", w.LONG), ("flags", D)]

        self.Accounting = Accounting
        self.ThreadEntry = ThreadEntry
        for name, args, result in [
            ("CreateJobObjectW", [ptr, w.LPCWSTR], H),
            ("SetInformationJobObject", [H, ctypes.c_int, ptr, D], w.BOOL),
            ("AssignProcessToJobObject", [H, H], w.BOOL),
            ("QueryInformationJobObject", [H, ctypes.c_int, ptr, D, ptr], w.BOOL),
            ("TerminateJobObject", [H, w.UINT], w.BOOL),
            ("TerminateProcess", [H, w.UINT], w.BOOL),
            ("WaitForSingleObject", [H, D], D),
            ("OpenProcess", [D, w.BOOL, D], H),
            ("IsProcessInJob", [H, H, ctypes.POINTER(w.BOOL)], w.BOOL),
            ("QueryFullProcessImageNameW", [H, D, w.LPWSTR, ctypes.POINTER(D)], w.BOOL),
            ("CreateToolhelp32Snapshot", [D, D], H),
            ("Thread32First", [H, ctypes.POINTER(ThreadEntry)], w.BOOL),
            ("Thread32Next", [H, ctypes.POINTER(ThreadEntry)], w.BOOL),
            ("OpenThread", [D, w.BOOL, D], H),
            ("ResumeThread", [H], D),
            ("CloseHandle", [H], w.BOOL),
        ]:
            fn = getattr(k, name)
            fn.argtypes, fn.restype = args, result
        self.handle = k.CreateJobObjectW(None, None)
        self.assigned = False
        require(self.handle, "Unable to create private command Job")
        limits = ExtendedLimit()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            reason = "Unable to enable command Job kill-on-close"
            try:
                self.close()
            except BaseException as error:
                from release_package import safe_error
                raise RuntimeError(f"{reason}; command Job close also failed: {safe_error(error)}") from error
            raise RuntimeError(reason)

    def assign_and_resume(self, pid):
        k = self.k
        # PROCESS_SET_QUOTA | PROCESS_TERMINATE, as required by AssignProcessToJobObject.
        process = k.OpenProcess(0x101, False, pid)
        require(process, "Unable to open suspended command")
        try:
            require(k.AssignProcessToJobObject(self.handle, process),
                    "Unable to own suspended command tree")
            self.assigned = True
        finally:
            k.CloseHandle(process)
        # subprocess.Popen closes its CreateProcess thread handle. Enumerate
        # the still-suspended process's single initial thread using documented Win32 APIs.
        snapshot = k.CreateToolhelp32Snapshot(0x4, 0)  # TH32CS_SNAPTHREAD
        require(snapshot and snapshot != ctypes.c_void_p(-1).value,
                "Unable to enumerate suspended command thread")
        try:
            entry = self.ThreadEntry()
            entry.size = ctypes.sizeof(entry)
            threads = []
            more = k.Thread32First(snapshot, ctypes.byref(entry))
            while more:
                if entry.owner == pid:
                    threads.append(entry.tid)
                entry.size = ctypes.sizeof(entry)
                more = k.Thread32Next(snapshot, ctypes.byref(entry))
            require(len(threads) == 1, "Unexpected suspended command thread count")
            thread = k.OpenThread(0x2, False, threads[0])  # THREAD_SUSPEND_RESUME
            require(thread, "Unable to open suspended command thread")
            try:
                require(k.ResumeThread(thread) == 1, "Unable to resume command in private Job")
            finally:
                k.CloseHandle(thread)
        finally:
            k.CloseHandle(snapshot)

    def active_count(self):
        info = self.Accounting()
        require(self.k.QueryInformationJobObject(self.handle, 1, ctypes.byref(info),
                                                  ctypes.sizeof(info), None),
                "Unable to inspect owned command processes")
        return info.active

    def active(self):
        return self.active_count() > 0

    def basenames(self):
        # Query only PIDs in this Job, and revalidate membership after opening
        # a handle. A PID may exit/recycle during the snapshot. Names are
        # optional diagnostic evidence, never the criterion for success.
        capacity = 256
        class Pids(ctypes.Structure):
            _fields_ = [("assigned", w.DWORD), ("listed", w.DWORD),
                        ("pids", ctypes.c_size_t * capacity)]
        info = Pids()
        if not self.k.QueryInformationJobObject(self.handle, 3, ctypes.byref(info),
                                                ctypes.sizeof(info), None):
            return ["unavailable"]
        names = []
        for pid in info.pids[:min(info.listed, capacity)]:
            handle = self.k.OpenProcess(0x1000, False, pid)
            if not handle:
                continue
            try:
                owned = w.BOOL()
                if not self.k.IsProcessInJob(handle, self.handle, ctypes.byref(owned)) or not owned.value:
                    continue
                buf = ctypes.create_unicode_buffer(32768)
                size = w.DWORD(len(buf))
                if self.k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    name = Path(buf.value).name
                    if re.fullmatch(r"[A-Za-z0-9_. -]{1,100}", name):
                        names.append(name)
            finally:
                self.k.CloseHandle(handle)
        return sorted(set(names)) or ["unavailable"]

    def _complete_pids(self):
        # Unlike diagnostic basenames, this snapshot is a precondition for
        # successful cleanup. Incomplete/truncated/changing lists fail closed.
        capacity = 256
        class Pids(ctypes.Structure):
            _fields_ = [("assigned", w.DWORD), ("listed", w.DWORD),
                        ("pids", ctypes.c_size_t * capacity)]
        info = Pids()
        require(self.k.QueryInformationJobObject(self.handle, 3, ctypes.byref(info),
                                                ctypes.sizeof(info), None),
                "Unable to enumerate command Job for MSVC helper cleanup")
        require(info.assigned == info.listed <= capacity,
                "Incomplete command Job process list")
        pids = set(info.pids[:info.listed])
        require(0 not in pids and len(pids) == info.listed == self.active_count(),
                "Command Job process list changed")
        return pids

    def _owned_live(self, handle):
        owned = w.BOOL()
        require(self.k.IsProcessInJob(handle, self.handle, ctypes.byref(owned)) and owned.value,
                "Unable to confirm MSVC helper belongs to command Job")
        require(self.k.WaitForSingleObject(handle, 0) == 258,  # WAIT_TIMEOUT: still live
                "Command Job process changed during MSVC helper verification")

    def retire_msvc_helpers(self, verify):
        """Only successful command's exclusively verified MSVC helpers may be retired."""
        pids = self._complete_pids()
        if not pids:
            return True
        handles = []
        primary = None
        verified = set()
        verification_end = time.monotonic() + 30
        try:
            for pid in sorted(pids):
                # Keep exact process handles open through proof and termination.
                # QUERY_LIMITED_INFORMATION | SYNCHRONIZE | TERMINATE.
                handle = self.k.OpenProcess(0x101001, False, pid)
                require(handle, "Unable to open command Job process for verification")
                handles.append(handle)
                self._owned_live(handle)
                buf = ctypes.create_unicode_buffer(32768)
                size = w.DWORD(len(buf))
                require(self.k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)),
                        "Unable to verify command Job executable")
                if PureWindowsPath(buf.value).name.lower() != "vctip.exe":
                    return False
                if buf.value not in verified:
                    require(time.monotonic() < verification_end, "MSVC helper source verification timed out")
                    if not verify(buf.value):
                        print("Command Job: MSVC helper source could not be verified", file=sys.stderr, flush=True)
                        return False
                    verified.add(buf.value)
            require(time.monotonic() < verification_end, "MSVC helper source verification timed out")
            # Validate the entire residual set before killing any helper.
            require(self._complete_pids() == pids, "Command Job changed during MSVC helper verification")
            for handle in handles:
                self._owned_live(handle)
            for handle in handles:
                require(self.k.TerminateProcess(handle, 1), "Unable to terminate verified MSVC helper")
            cleanup_end = time.monotonic() + 5
            for handle in handles:
                milliseconds = max(0, int((cleanup_end - time.monotonic()) * 1000))
                require(self.k.WaitForSingleObject(handle, milliseconds) == 0,
                        "MSVC helper termination was not confirmed")
            require(not self.active(), "Live processes remain after MSVC helper cleanup")
        except BaseException as error:
            primary = error
            raise
        finally:
            closed = [self.k.CloseHandle(handle) for handle in handles]
            if not all(closed):
                reason = "Unable to close verified MSVC helper process handles"
                if primary is not None:
                    from release_package import safe_error
                    raise RuntimeError(f"{safe_error(primary)}; {reason}") from primary
                raise RuntimeError(reason)
        print(f"Command Job: verified and retired {len(handles)} MSVC vctip.exe helper(s); active=0",
              file=sys.stderr, flush=True)
        return True

    def terminate(self):
        require(self.k.TerminateJobObject(self.handle, 1), "Unable to terminate command Job")

    def close(self):
        if self.handle:
            handle, self.handle = self.handle, None
            require(self.k.CloseHandle(handle), "Unable to close command Job handle")


def wait_windows_drain(job, code, *, seconds=WINDOWS_DRAIN_SECONDS, label="command"):
    """Observe the exact command Job; never treat query failure as empty."""
    label = label if re.fullmatch(r"[A-Za-z0-9_. -]{1,100}", label) else "command"
    began = time.monotonic()
    old_boundary_logged = False
    first = True
    while True:
        try:
            count = job.active_count()
        except BaseException:
            print(f"Command Job {label}: exit={code}, waited={time.monotonic() - began:.3f}s, active=unavailable",
                  file=sys.stderr, flush=True)
            raise
        elapsed = time.monotonic() - began
        final = count == 0 or elapsed >= seconds
        old_boundary = elapsed >= 1 and not old_boundary_logged
        if first or old_boundary or final:
            stage = "final" if final else "leader-exit" if first else "old-one-second-boundary"
            names = job.basenames() if count else []
            print(f"Command Job {label} {stage}: exit={code}, waited={elapsed:.3f}s, "
                  f"active={count}, names={', '.join(names) or 'none'}", file=sys.stderr, flush=True)
            first = False
            old_boundary_logged |= old_boundary
        if final:
            return count == 0
        time.sleep(min(0.05, max(0, seconds - elapsed)))


def _reap_while_running(primary_pid):
    """Reap adopted direct children only; Popen exclusively owns its PID."""
    owner = os.getpid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal() or int(entry.name) == primary_pid:
            continue
        try:
            fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
            if int(fields[1]) == owner and fields[0] == "Z":
                os.waitpid(int(entry.name), os.WNOHANG)
        except (FileNotFoundError, ProcessLookupError, PermissionError, ChildProcessError):
            continue


def _wait_primary(proc, timeout):
    import subprocess
    end = time.monotonic() + timeout
    while True:
        code = proc.poll()
        if code is not None:
            return code
        _reap_while_running(proc.pid)
        remaining = end - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        time.sleep(min(0.05, remaining))


def _reap_adopted():
    """Only called in the per-command supervisor; all direct children are ours."""
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return False
        if pid == 0:
            return True


def _terminate_adopted(primary=None):
    # The dedicated subreaper's children cannot be reaped by outsiders.
    # pidfds keep the signal target tied to the exact observed child, even
    # if its PID would otherwise be recycled after exit. Reaping and killing
    # repeated generations handles setsid(), process_group(0), and double fork.
    end = time.monotonic() + 8
    owner = os.getpid()
    while True:
        if primary is not None and primary.poll() is None:
            _reap_while_running(primary.pid)
        elif not _reap_adopted():
            return
        if time.monotonic() >= end:
            raise RuntimeError("Owned descendant tree cleanup timed out")
        for entry in Path("/proc").iterdir():
            if not entry.name.isdecimal():
                continue
            try:
                fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
                if int(fields[1]) != owner or fields[0] == "Z":
                    continue
                # A direct child that exits remains a zombie until our next
                # waitpid, so its numeric PID cannot be recycled in this window.
                descriptor = os.pidfd_open(int(entry.name))
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
            try:
                try:
                    signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            finally:
                os.close(descriptor)
        time.sleep(0.05)


def _linux_supervisor(args, timeout, control_fd):
    """Isolated worker: become subreaper before starting exactly one command."""
    import json
    import subprocess
    from release_package import safe_error

    report = {"kind": "error", "reason": "Linux command supervisor failed"}
    owned = False
    proc = None

    def interrupt(_signum, _frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    try:
        require(hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"),
                "Linux process-handle ownership unavailable")
        libc = ctypes.CDLL(None, use_last_error=True)
        require(libc.prctl(36, 1, 0, 0, 0) == 0, "Linux child-subreaper ownership unavailable")
        owned = True
        proc = subprocess.Popen(args, start_new_session=True, close_fds=True)
        code = _wait_primary(proc, timeout)
        if code:
            report = {"kind": "nonzero", "code": code, "reason": f"Command exited with code {code}"}
        elif wait_empty(_reap_adopted, 1):
            report = {"kind": "success"}
        else:
            report = {"kind": "residual", "reason": "Command exited successfully but left live descendants"}
    except subprocess.TimeoutExpired:
        report = {"kind": "timeout", "reason": "Command timed out"}
    except KeyboardInterrupt:
        report = {"kind": "error", "reason": "Command interrupted"}
    except BaseException as error:
        report = {"kind": "error", "reason": safe_error(error)}
    finally:
        # Do not interrupt our own bounded cleanup on a second termination signal.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if owned:
            try:
                _terminate_adopted(proc)
            except BaseException as error:
                report = {"kind": "error", "reason": report.get("reason", "Command ended") +
                          "; process-tree cleanup also failed: " + safe_error(error)}
                report["cleanup_ok"] = False
        report.setdefault("cleanup_ok", True)
        with os.fdopen(control_fd, "w", encoding="utf-8") as stream:
            json.dump(report, stream)


def _validate_supervisor_status(result):
    """Validate private status for normal and interrupted command paths."""
    require(isinstance(result, dict) and type(result.get("cleanup_ok")) is bool,
            "Missing Linux supervisor cleanup evidence")
    kind = result.get("kind")
    require(kind in ("success", "nonzero", "timeout", "residual", "error"),
            "Invalid Linux supervisor status")
    fields = {"kind", "cleanup_ok"} if kind == "success" else {"kind", "cleanup_ok", "reason"}
    if kind == "nonzero":
        fields.add("code")
        require(type(result.get("code")) is int and result["code"] != 0,
                "Invalid Linux supervisor exit code")
    require(set(result) == fields, "Incomplete Linux supervisor status")
    if kind != "success":
        require(isinstance(result["reason"], str) and bool(result["reason"].strip()),
                "Missing Linux supervisor failure reason")
    require(result["cleanup_ok"] or kind == "error", "Inconsistent Linux supervisor cleanup result")
    return result


def run_linux_command(args, cwd, env, *, capture, timeout):
    """Run through a private Linux subreaper; only its descendant tree is owned."""
    import json
    import subprocess
    import sys
    from release_package import safe_error

    # Separate the structured status from command stdout/stderr, which may
    # contain any synthetic test output. The target never inherits this fd.
    read_fd, write_fd = os.pipe()
    supervisor = None
    try:
        try:
            supervisor = subprocess.Popen(
                [sys.executable, "-B", str(Path(__file__).resolve()), "--linux-supervisor",
                 str(write_fd), str(timeout), *map(str, args)],
                cwd=cwd, env=env, start_new_session=True, pass_fds=(write_fd,),
                stdout=subprocess.PIPE if capture else None,
                stderr=subprocess.STDOUT if capture else None,
                text=True, encoding="utf-8", errors="replace")
        finally:
            os.close(write_fd)
        try:
            output, _ = supervisor.communicate(timeout=timeout + 15)
        except BaseException as error:
            try:
                if supervisor.poll() is None:
                    supervisor.terminate()
                supervisor.communicate(timeout=12)
                require(supervisor.returncode == 0, "Linux command supervisor exited without cleanup evidence")
                with os.fdopen(read_fd, "r", encoding="utf-8") as stream:
                    read_fd = None
                    interrupted = _validate_supervisor_status(json.load(stream))
                require(interrupted["cleanup_ok"], "Owned descendant cleanup unsuccessful")
            except BaseException:
                # The supervisor attempted a bounded owned-tree cleanup.
                # Never signal arbitrary system-wide descendants by name.
                fallback = ""
                try:
                    if supervisor.poll() is None:
                        supervisor.kill()
                        supervisor.wait(timeout=5)
                except BaseException as secondary:
                    fallback = f"; supervisor force cleanup also failed: {safe_error(secondary)}"
                raise RuntimeError(f"{safe_error(error)}; process-tree cleanup also failed{fallback}") from error
            raise
        require(supervisor.returncode == 0, "Linux command supervisor exited without cleanup evidence")
        with os.fdopen(read_fd, "r", encoding="utf-8") as stream:
            read_fd = None
            result = _validate_supervisor_status(json.load(stream))
        kind = result["kind"]
        if kind == "success":
            return output
        if kind == "nonzero":
            if capture and output:
                print(output, flush=True)
            raise subprocess.CalledProcessError(result["code"], args, output=output)
        if kind == "timeout":
            raise subprocess.TimeoutExpired(args, timeout, output=output)
        if kind == "residual":
            raise ValueError(result["reason"])
        raise RuntimeError(result.get("reason", "Linux command supervisor failed"))
    finally:
        if read_fd is not None:
            os.close(read_fd)


if __name__ == "__main__":
    import sys
    require(sys.platform == "linux" and len(sys.argv) >= 5 and sys.argv[1] == "--linux-supervisor",
            "Only the internal Linux command supervisor may be executed directly")
    _linux_supervisor(sys.argv[4:], float(sys.argv[3]), int(sys.argv[2]))
