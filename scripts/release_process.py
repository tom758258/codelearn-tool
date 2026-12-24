"""Bounded ownership of release subprocesses; never terminate by image name."""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w
import os
from pathlib import Path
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


def wait_empty(active, seconds):
    end = time.monotonic() + seconds
    while active():
        if time.monotonic() >= end:
            return False
        time.sleep(0.05)
    return True


def kill_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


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
            ("OpenProcess", [D, w.BOOL, D], H),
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
            self.close()
            raise RuntimeError("Unable to enable command Job kill-on-close")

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

    def active(self):
        info = self.Accounting()
        require(self.k.QueryInformationJobObject(self.handle, 1, ctypes.byref(info),
                                                  ctypes.sizeof(info), None),
                "Unable to inspect owned command processes")
        return info.active > 0

    def terminate(self):
        require(self.k.TerminateJobObject(self.handle, 1), "Unable to terminate command Job")

    def close(self):
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None
