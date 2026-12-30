"""Measure local response time for GET /health. Read-only. No secrets."""

from __future__ import annotations

import argparse
import statistics
import time
import urllib.request

from localhost import add_base_url, local_base_url


def measure(base_url: str, samples: int) -> list[float]:
    url = f"{local_base_url(base_url)}/health"
    timings: list[float] = []
    for _ in range(samples):
        started = time.perf_counter()
        with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 — host is checked as 127.0.0.1
            if response.status != 200:
                raise RuntimeError(f"health status {response.status}")
            response.read()
        timings.append((time.perf_counter() - started) * 1000)
    return timings


def main() -> int:
    parser = argparse.ArgumentParser(description="Local response-time probe")
    add_base_url(parser)
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    timings = measure(args.base_url, args.samples)
    print(
        f"samples={len(timings)} min_ms={min(timings):.2f} "
        f"median_ms={statistics.median(timings):.2f} max_ms={max(timings):.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
