"""Endpoint parsing, JSON-RPC calls, and latency summaries."""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

DEFAULT_TIMEOUT = 4.0
BLOCK_METHOD = "eth_blockNumber"


@dataclass
class Endpoint:
    """A named JSON-RPC URL loaded from the endpoints file."""

    name: str
    url: str


@dataclass
class Sample:
    """Latency observations and head block for one endpoint."""

    endpoint: str
    url: str
    latencies: list = field(default_factory=list)
    block: Optional[int] = None
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.latencies)

    def p50(self) -> float:
        return percentile(self.latencies, 50)

    def p95(self) -> float:
        return percentile(self.latencies, 95)


def parse_endpoint_line(line: str) -> Optional[Endpoint]:
    """Parse a name/url pair or a bare URL; comments and blanks return None."""
    text = line.strip()
    if not text or text.startswith("#"):
        return None
    parts = text.split()
    if len(parts) == 1:
        url = parts[0]
        host = url.split("//")[-1].split("/")[0]
        return Endpoint(name=host or url, url=url)
    return Endpoint(name=parts[0], url=parts[1])


def load_endpoints(path) -> list:
    """Read the endpoints file, keeping the first entry for each name."""
    seen = set()
    endpoints = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        endpoint = parse_endpoint_line(line)
        if endpoint is None or endpoint.name in seen:
            continue
        seen.add(endpoint.name)
        endpoints.append(endpoint)
    return endpoints


def percentile(values, q: float) -> float:
    """Linear-interpolated percentile; empty input returns 0.0."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (len(ordered) - 1) * (q / 100.0)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def rpc_call(url, method, params=None, timeout=DEFAULT_TIMEOUT, request_id=1):
    """POST one JSON-RPC request and return its result field."""
    body = json.dumps(
        {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or []}
    ).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if payload.get("error"):
        message = payload["error"].get("message", "rpc error")
        raise RuntimeError(str(message))
    return payload.get("result")


def probe_endpoint(endpoint: Endpoint, samples: int = 5, timeout: float = DEFAULT_TIMEOUT) -> Sample:
    """Time a number of requests, then read the head block once."""
    sample = Sample(endpoint=endpoint.name, url=endpoint.url)
    for _ in range(max(1, samples)):
        started = time.perf_counter()
        try:
            rpc_call(endpoint.url, BLOCK_METHOD, timeout=timeout)
        except Exception as exc:
            sample.error = "%s: %s" % (type(exc).__name__, exc)
            return sample
        sample.latencies.append((time.perf_counter() - started) * 1000.0)
    try:
        head = rpc_call(endpoint.url, BLOCK_METHOD, timeout=timeout)
        sample.block = int(str(head), 16)
    except Exception as exc:
        sample.error = "block: %s" % type(exc).__name__
    return sample


def staleness(blocks) -> dict:
    """Gap in blocks between each endpoint head and the highest head seen."""
    heads = {name: head for name, head in blocks.items() if head is not None}
    if not heads:
        return {}
    newest = max(heads.values())
    return {name: newest - head for name, head in heads.items()}
