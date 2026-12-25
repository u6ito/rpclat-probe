# rpclat-probe

A small probe that measures JSON-RPC latency and block freshness across a list of endpoints. I built it while comparing public nodes: raw timing alone hides the fact that one endpoint can be several blocks behind the rest.

## What it does

- Reads a text file with one `name url` pair per line; a bare URL is accepted too
- Sends `eth_blockNumber` N times per endpoint and times every round trip
- Reports p50 and p95 latency in milliseconds plus the head block it observed
- Computes `lag` as the gap between an endpoint head and the highest head in the run
- Stores every sample in SQLite so later runs can be compared

## Edge cases

- Blank lines and lines starting with `#` are skipped
- Duplicate names keep the first entry and drop the later one
- A failed request stops sampling for that endpoint and records the error text
- Exit code is 0 when all endpoints answered, 1 when any failed, 2 on bad arguments

## Usage

```
rpclat endpoints.txt --samples 5
```

```
endpoint      ok   p50    p95    block      lag
alpha         yes  41.2   88.4   18200441     0
beta          yes  63.9  121.0   18200439     2
```

## Store

Every sample lands in SQLite, so old runs stay queryable:

```
sqlite3 rpclat.sqlite3 "select endpoint, p50_ms, block from runs order by created_at desc limit 5;"
```

## Caveats

- Timing includes TLS setup, so the first sample is usually the slowest
- Public endpoints rate limit; large `--samples` values mostly measure 429 responses
- There is no retry logic on purpose: a failure should stay visible

## Tests

```
python -m unittest discover -s tests
```

Source: https://github.com/u6ito/rpclat-probe
