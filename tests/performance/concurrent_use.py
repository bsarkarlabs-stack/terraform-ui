"""Concurrent local GET /health calls. Read-only. Cleans up its own threads."""

from __future__ import annotations

import argparse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from localhost import add_base_url, local_base_url


def _one(url: str) -> int:
    with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 — host is checked as 127.0.0.1
        response.read()
        return int(response.status)


def run(base_url: str, workers: int, calls: int) -> tuple[int, int]:
    url = f"{local_base_url(base_url)}/health"
    ok = 0
    failed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_one, url) for _ in range(calls)]
        for future in as_completed(futures):
            try:
                if future.result() == 200:
                    ok += 1
                else:
                    failed += 1
            except Exception:
                failed += 1
    return ok, failed


def main() -> int:
    parser = argparse.ArgumentParser(description="Local concurrent health probe")
    add_base_url(parser)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--calls", type=int, default=8)
    args = parser.parse_args()
    ok, failed = run(args.base_url, args.workers, args.calls)
    print(f"ok={ok} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
