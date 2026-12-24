"""Windows Job Object containment for supervised launcher processes.

This module manages process-tree termination only. It does not provide
filesystem, network, syscall or identity isolation.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes


class WindowsJobObjectUnavailable(RuntimeError):
    """Raised when Windows cannot create or assign a Job Object."""


class _BasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_longlong),
        ("PerJobUserTimeLimit", ctypes.c_longlong),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class WindowsJobObject:
    """Own a kill-on-close Job Object containing one supervised process tree."""

    _KILL_ON_JOB_CLOSE = 0x00002000
    _EXTENDED_LIMIT_INFORMATION = 9
    _RESUME_THREAD_FAILED = 0xFFFFFFFF

    def __init__(self) -> None:
        if not hasattr(ctypes, "WinDLL"):
            raise WindowsJobObjectUnavailable("Windows Job Objects require Windows")
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel32.TerminateJobObject.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
        ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
        ntdll.NtResumeProcess.restype = ctypes.c_long
        self._ntdll = ntdll
        self._kernel32 = kernel32
        self._handle = kernel32.CreateJobObjectW(None, None)
        if not self._handle:
            raise self._error("CreateJobObjectW failed")
        info = _ExtendedLimitInformation()
        info.BasicLimitInformation.LimitFlags = self._KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
            self._handle, self._EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info), ctypes.sizeof(info),
        ):
            error = self._error("SetInformationJobObject failed")
            self.close()
            raise error

    @staticmethod
    def _error(message: str) -> WindowsJobObjectUnavailable:
        return WindowsJobObjectUnavailable(
            f"{message} (Windows error {ctypes.get_last_error()})"
        )

    def assign(self, process_handle: int) -> None:
        if not self._handle:
            raise WindowsJobObjectUnavailable("Job Object is already closed")
        if not self._kernel32.AssignProcessToJobObject(
            self._handle, wintypes.HANDLE(process_handle)
        ):
            raise self._error("AssignProcessToJobObject failed")

    def resume_suspended_process(self, process_handle: int) -> None:
        """Resume the suspended launcher only after it has joined this Job Object."""
        if not self._handle:
            raise WindowsJobObjectUnavailable("Job Object is already closed")
        if not process_handle:
            raise WindowsJobObjectUnavailable("suspended launcher has no process handle")
        status = self._ntdll.NtResumeProcess(wintypes.HANDLE(process_handle))
        if status < 0:
            raise WindowsJobObjectUnavailable(
                f"NtResumeProcess failed (NTSTATUS 0x{status & 0xFFFFFFFF:08X})"
            )

    def terminate(self, exit_code: int = 1) -> None:
        if self._handle and not self._kernel32.TerminateJobObject(
            self._handle, exit_code
        ):
            error = ctypes.get_last_error()
            # ERROR_ACCESS_DENIED can mean the job is already terminating.
            if error != 5:
                raise self._error("TerminateJobObject failed")

    def close(self) -> None:
        handle, self._handle = self._handle, None
        if handle:
            self._kernel32.CloseHandle(handle)

    def __enter__(self) -> WindowsJobObject:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
