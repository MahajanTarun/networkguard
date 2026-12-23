# Decision 0001: per-client categories with AdGuard Home tags

- **Date:** 23 December 2026
- **Status:** accepted for design. S1 must be repeated on the Ubuntu server.
- **Tested:** AdGuard Home v1.0.3, Docker on an Apple M4 Pro, limited to 2 CPUs and 3 GB
- **Repeat with:** `tests/m0/run.sh` (raw output in `tests/m0/results/`)

## Decision

Use one AdGuard Home per node, with tagged lists for the optional categories. The fallback of one instance per profile is not needed.

## Results

| Test | Question | Result |
|---|---|---|
| S1 | Can it handle about 1.36 million rules? | **Yes on this Mac.** To be confirmed on the server. |
| S2 | Several tags on one client? | **Yes.** |
| S2 | Which client wins when CIDRs overlap? | **The narrowest**, in either creation order. An exact IP beats both. |
| S3 | Lists from `http://127.0.0.1:8080`? | **Yes.** |

Correctness: 2,200 lookups from each of four clients (Basic, Family, Strict, unregistered) matched the expected result, once the lists were in force.

| Measurement | Value across runs |
|---|---|
| Memory with no lists | About 35 MiB |
| Memory with all lists | About 240 to 430 MiB |
| **Peak memory while replacing a list** | **About 940 to 1,120 MiB** |
| Median latency at 1,000 queries/s | Under 1 ms, with or without lists |
| p99 latency at 1,000 queries/s | 0.6 to 194 ms, very variable |
| Changed list in force after a refresh | About 3 s, no lost queries |
| Container restart | About 2 s without DNS. No unfiltered answers afterwards. |

The p99 figures are **not conclusive**. The Mac was running other containers, and the client was a single Python process. Spikes also appeared with no lists loaded, though the largest came with lists. In the last run, p99 with every list loaded was 0.55 to 1.51 ms, which points to noise from the test machine. Use the server run to judge the latency target.

## What we learned

1. **"Loaded" does not mean "enforced".** The API reported a list, with its full rule count, up to 3 seconds before it took effect. One test run gave 655 wrong answers for this reason. In 8 further rounds every list did take effect. The reconciler must confirm with DNS probes, one per category, and retry for up to 30 seconds.
2. **The default rate limit is unsuitable.** It is 20 queries per second for each /24 subnet, so a whole home network would share it. The installer must change it.
3. **Memory must allow for the peak**, not normal use. Reserve at least 1.5 GB for AdGuard Home with all categories.
4. **Unregistered devices get only the baseline.** This confirms that every network needs a CIDR client.
