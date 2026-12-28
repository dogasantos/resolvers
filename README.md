# resolvers

A list of public DNS resolvers that work, rebuilt every day. Each candidate is
probed with names whose answer is known, so the list keeps resolvers that are
reachable, reliable and honest, and drops the ones that time out, refuse, filter
or lie.

[![update](https://github.com/dogasantos/resolvers/actions/workflows/update.yml/badge.svg)](https://github.com/dogasantos/resolvers/actions/workflows/update.yml)
[![release](https://img.shields.io/github/v/release/dogasantos/resolvers?label=latest)](https://github.com/dogasantos/resolvers/releases/latest)

<!-- stats:start -->
**2,284 clean resolvers** · **772 fast** ·
median latency 161 ms · 20,993 candidates vetted

<sub>Last run on 2026-12-28.</sub>
<!-- stats:end -->

> The last run fell below the safety floor, so the lists below are from the previous good run.

![Healthy resolvers found per day](assets/history.svg)

## Download

| File | What it holds |
|---|---|
| [`resolvers.txt`](https://raw.githubusercontent.com/dogasantos/resolvers/main/resolvers.txt) | every clean resolver, one per line, fastest first |
| [`faster-resolvers.txt`](https://raw.githubusercontent.com/dogasantos/resolvers/main/faster-resolvers.txt) | clean, answered every probe, median under 100 ms |
| [`resolvers.json`](https://raw.githubusercontent.com/dogasantos/resolvers/main/resolvers.json) | the clean resolvers with latency and success rate |
| [`measurements.txt`](https://raw.githubusercontent.com/dogasantos/resolvers/main/measurements.txt) | `ip : min ms : max ms : mean ms`, same order as `resolvers.txt` |
| [`history.csv`](https://raw.githubusercontent.com/dogasantos/resolvers/main/history.csv) | one row per run |

```sh
curl -sO https://raw.githubusercontent.com/dogasantos/resolvers/main/resolvers.txt
puredns resolve hosts.txt -r resolvers.txt
massdns -r resolvers.txt -t A -o S -w out.txt hosts.txt
dnsx -l hosts.txt -r resolvers.txt
```

Every run is also published as a [release](https://github.com/dogasantos/resolvers/releases)
with the files attached.

## Today's run

| Verdict | Resolvers | Share | Meaning |
|---|---:|---:|---|
| `clean` | 2,284 | 10.9% | answered at least 80% of probes, never wrongly; published |
| `unstable` | 408 | 1.9% | answered correctly, but too few probes |
| `refused` | 638 | 3.0% | will not recurse for us (REFUSED, SERVFAIL, ...) |
| `filtered` | 28 | 0.1% | no address for a name that exists |
| `poisoned` | 2 | 0.0% | wrong address for a name with a fixed answer |
| `nxdomain` | 3 | 0.0% | an address for a name that does not exist |
| `unreachable` | 17,630 | 84.0% | no reply |

## Sources

Candidates are merged from these lists, reduced to globally routable IPv4
addresses and deduplicated.

| Source | Candidates |
|---|---:|
| massdns | 8,477 |
| trickest | 12,123 |
| blacklanternsecurity | 4,608 |
| public-dns.info | 8,708 |
| proabiral | 4,475 |

## How a resolver is judged

Each candidate is vetted by [dnscheck](https://github.com/dogasantos/dnscheck):

- Ten probes, each a fresh random label under `localtest.me`, which always
  resolves to `127.0.0.1`. The random label defeats caches, so every answer is a
  real recursive lookup and its time is a fair latency sample.
- Probes are paced and sent over one UDP socket per resolver, and a missed probe
  is retried once. A resolver passes when it answers at least 80% of the probes
  correctly. One wrong address rejects it on the spot.
- A name that does not exist must come back as NXDOMAIN. A resolver that answers
  it with an address is hijacking and is rejected.

A run whose clean count falls below 40% of the previous list (or below 100) is
held: the previous lists stay published, and the run is recorded in
`history.csv` as `held`. One bad night on the runner can no longer replace a good
list with a handful of entries.

The vantage point is a GitHub Actions runner. Some resolvers rate-limit or block
cloud networks, so a resolver missing here can still work from elsewhere, and
the latency figures describe the path from that runner.

## Credits & license

Built and maintained by [dogasantos](https://github.com/dogasantos). Candidate
lists come from [massdns](https://github.com/blechschmidt/massdns),
[trickest/resolvers](https://github.com/trickest/resolvers),
[blacklanternsecurity/public-dns-servers](https://github.com/blacklanternsecurity/public-dns-servers),
[public-dns.info](https://public-dns.info) and
[proabiral/Fresh-Resolvers](https://github.com/proabiral/Fresh-Resolvers). The
`localtest.me` wildcard is run by [Scott Forsyth](https://readme.localtest.me/).

The build code is released under the MIT License. See `LICENSE`.
