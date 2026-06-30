"""Command line entry point for the latency probe."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from rpclat import store
from rpclat.probe import load_endpoints, probe_endpoint, staleness


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rpclat",
        description="Measure JSON-RPC latency and block freshness across endpoints.",
    )
    parser.add_argument("endpoints", help="file with one 'name url' pair per line")
    parser.add_argument("--samples", type=int, default=5, help="requests per endpoint (default 5)")
    parser.add_argument("--timeout", type=float, default=4.0, help="per-request timeout in seconds")
    parser.add_argument("--db", default="rpclat.sqlite3", help="sqlite file used to store runs")
    parser.add_argument("--json", action="store_true", help="print a JSON report instead of a table")
    return parser


def render_table(samples, lags) -> str:
    rows = ["endpoint                     ok   p50     p95     block      lag"]
    for sample in samples:
        block = "-" if sample.block is None else str(sample.block)
        rows.append(
            "%-28s %-4s %7.1f %7.1f %10s %4d"
            % (
                sample.endpoint[:28],
                "yes" if sample.ok else "no",
                sample.p50(),
                sample.p95(),
                block,
                lags.get(sample.endpoint, 0),
            )
        )
    return "\n".join(rows)


def build_report(run_id, created_at, samples, lags) -> dict:
    return {
        "run_id": run_id,
        "created_at": created_at,
        "endpoints": [
            {
                "endpoint": sample.endpoint,
                "url": sample.url,
                "ok": sample.ok,
                "samples": len(sample.latencies),
                "p50_ms": round(sample.p50(), 2),
                "p95_ms": round(sample.p95(), 2),
                "block": sample.block,
                "lag": lags.get(sample.endpoint, 0),
                "error": sample.error,
            }
            for sample in samples
        ],
    }


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.samples < 1:
        print("rpclat: --samples must be at least 1", file=sys.stderr)
        return 2
    try:
        endpoints = load_endpoints(args.endpoints)
    except OSError as exc:
        print("rpclat: cannot read %s (%s)" % (args.endpoints, exc.strerror or exc), file=sys.stderr)
        return 2
    if not endpoints:
        print("rpclat: no endpoints found in %s" % args.endpoints, file=sys.stderr)
        return 2
    samples = [
        probe_endpoint(item, samples=args.samples, timeout=args.timeout) for item in endpoints
    ]
    lags = staleness({item.endpoint: item.block for item in samples})
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%S%f")
    created_at = now.isoformat(timespec="seconds")
    connection = store.connect(args.db)
    store.init_db(connection)
    for sample in samples:
        store.record_sample(connection, run_id, created_at, sample)
    connection.close()
    if args.json:
        print(json.dumps(build_report(run_id, created_at, samples, lags), indent=2))
    else:
        print(render_table(samples, lags))
    return 0 if all(sample.ok for sample in samples) else 1


if __name__ == "__main__":
    sys.exit(main())
