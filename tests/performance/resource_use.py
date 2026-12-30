"""Sample local process memory and CPU with the standard library. No database credentials."""

from __future__ import annotations

import argparse
import os
import time

from localhost import add_base_url, local_base_url


def _windows_sample(pid: int) -> str:
    import ctypes
    from ctypes import wintypes

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        raise OSError("could not open process")
    try:
        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            raise OSError("could not read process memory")
        rss_mb = counters.WorkingSetSize / (1024 * 1024)
        return f"pid={pid} rss_mb={rss_mb:.1f}"
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description="Local resource sample")
    add_base_url(parser)
    parser.add_argument("--pid", type=int, default=os.getpid())
    args = parser.parse_args()
    local_base_url(args.base_url)
    started = time.perf_counter()
    if os.name == "nt":
        sample = _windows_sample(args.pid)
    else:
        sample = f"pid={args.pid} rss_mb=unavailable"
    elapsed_ms = (time.perf_counter() - started) * 1000
    print(f"{sample} sample_ms={elapsed_ms:.2f} connections=not_queried")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
