import argparse
import json
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = int(round((len(ordered) - 1) * p))
    idx = max(0, min(idx, len(ordered) - 1))
    return ordered[idx]


def try_login(base_url: str, username: str, password: str) -> str | None:
    try:
        resp = requests.post(
            f"{base_url.rstrip('/')}/api/v1/auth/login",
            json={"username": username, "password": password},
            timeout=10,
        )
        if resp.status_code >= 400:
            return None
        return resp.json().get("access_token")
    except Exception:
        return None


def run_stress(
    base_url: str,
    endpoint: str,
    duration: int,
    concurrency: int,
    timeout: float,
    token: str | None,
) -> dict:
    url = f"{base_url.rstrip('/')}{endpoint}"
    stop_at = time.time() + duration
    lock = threading.Lock()
    latencies: list[float] = []
    status_counter: dict[int, int] = {}
    errors = 0

    def worker() -> None:
        nonlocal errors
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        while time.time() < stop_at:
            started = time.perf_counter()
            try:
                resp = requests.get(url, headers=headers, timeout=timeout)
                cost_ms = (time.perf_counter() - started) * 1000
                with lock:
                    latencies.append(cost_ms)
                    status_counter[resp.status_code] = status_counter.get(resp.status_code, 0) + 1
            except Exception:
                with lock:
                    errors += 1

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(worker) for _ in range(concurrency)]
        for f in futures:
            f.result()

    total = len(latencies) + errors
    success = sum(v for k, v in status_counter.items() if 200 <= k < 300)
    p50 = percentile(latencies, 0.50)
    p95 = percentile(latencies, 0.95)
    p99 = percentile(latencies, 0.99)
    avg = statistics.mean(latencies) if latencies else 0.0
    rps = (len(latencies) / duration) if duration > 0 else 0.0

    return {
        "base_url": base_url,
        "endpoint": endpoint,
        "duration_seconds": duration,
        "concurrency": concurrency,
        "total_requests": total,
        "success_2xx": success,
        "errors": errors,
        "status_distribution": status_counter,
        "latency_ms": {
            "avg": round(avg, 2),
            "p50": round(p50, 2),
            "p95": round(p95, 2),
            "p99": round(p99, 2),
            "max": round(max(latencies) if latencies else 0.0, 2),
        },
        "throughput_rps": round(rps, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch10 stress test runner")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--endpoint", default="/api/v1/health/live")
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--timeout", type=float, default=3.0)
    parser.add_argument("--username", default="admin")
    parser.add_argument("--password", default="admin123")
    parser.add_argument("--need-auth", action="store_true")
    parser.add_argument("--skip-if-unreachable", action="store_true")
    args = parser.parse_args()

    try:
        probe = requests.get(f"{args.base_url.rstrip('/')}/api/v1/health/live", timeout=3)
        reachable = probe.status_code < 500
    except Exception:
        reachable = False

    if not reachable:
        if args.skip_if_unreachable:
            print(json.dumps({"skipped": True, "reason": "backend unreachable"}, ensure_ascii=False, indent=2))
            return
        raise RuntimeError("backend unreachable, please start service first")

    token = None
    if args.need_auth:
        token = try_login(args.base_url, args.username, args.password)
        if not token:
            raise RuntimeError("login failed for stress test")

    result = run_stress(
        base_url=args.base_url,
        endpoint=args.endpoint,
        duration=args.duration,
        concurrency=args.concurrency,
        timeout=args.timeout,
        token=token,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
