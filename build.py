#!/usr/bin/env python3
"""Build the daily list of healthy public DNS resolvers.

Steps:
  1. Fetch candidate resolver lists from public sources.
  2. Keep globally routable IPv4 addresses only, deduplicated.
  3. Vet every candidate with dnscheck (paced probes, success-rate scoring,
     poisoning and NXDOMAIN-hijack detection, uncached latency).
  4. Publish the lists, unless the run looks broken (see publish_floor).
  5. Append the day to history.csv and redraw the README and its chart.

Published files:
  resolvers.txt          every clean resolver, fastest first
  faster-resolvers.txt   clean, answered every probe, low median latency
  measurements.txt       "ip : min ms : max ms : mean ms", same order as resolvers.txt
  resolvers.json         the clean resolvers with their full measurements
  history.csv            one row per day
"""
from __future__ import annotations

import argparse
import csv
import ipaddress
import json
import subprocess
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

UA = "resolvers-builder (+https://github.com/dogasantos/resolvers)"

SOURCES = [
    ("massdns", "https://raw.githubusercontent.com/blechschmidt/massdns/master/lists/resolvers.txt"),
    ("trickest", "https://raw.githubusercontent.com/trickest/resolvers/main/resolvers.txt"),
    ("blacklanternsecurity", "https://raw.githubusercontent.com/blacklanternsecurity/public-dns-servers/master/nameservers.txt"),
    ("public-dns.info", "https://public-dns.info/nameservers-all.txt"),
    ("proabiral", "https://raw.githubusercontent.com/proabiral/Fresh-Resolvers/master/resolvers.txt"),
]

VERDICTS = ["clean", "unstable", "refused", "filtered", "poisoned", "nxdomain", "unreachable"]

HISTORY_FIELDS = [
    "date", "candidates", "clean", "fast", "unstable", "refused", "filtered",
    "poisoned", "nxdomain", "unreachable", "median_latency_ms", "published",
]

FAST_MAX_MS = 100   # median latency ceiling for faster-resolvers.txt
FAST_MIN = 25       # always publish at least this many fast resolvers


# ---------------------------------------------------------------- candidates

def parse_candidates(text: str) -> list[str]:
    """Return the globally routable IPv4 addresses in a resolver list."""
    out = []
    for line in text.splitlines():
        token = line.strip().split("#", 1)[0].strip()
        if not token:
            continue
        token = token.split()[0]
        try:
            ip = ipaddress.ip_address(token)
        except ValueError:
            continue
        if ip.version == 4 and ip.is_global and not ip.is_multicast:
            out.append(str(ip))
    return out


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8", "replace")


def gather(sources) -> tuple[list[str], dict[str, int]]:
    seen: set[str] = set()
    per_source: dict[str, int] = {}
    for name, url in sources:
        try:
            ips = parse_candidates(fetch(url))
        except Exception as exc:  # noqa: BLE001 - one dead source must not stop the run
            print(f"warning: {name}: {exc}", file=sys.stderr)
            per_source[name] = 0
            continue
        per_source[name] = len(set(ips))
        seen.update(ips)
    ordered = sorted(seen, key=lambda s: tuple(int(p) for p in s.split(".")))
    return ordered, per_source


# ---------------------------------------------------------------- vetting

def run_dnscheck(binary: str, candidates_file: Path, workers: int) -> list[dict]:
    cmd = [binary, "-l", str(candidates_file), "-w", str(workers), "-json", "-all"]
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


def load_results(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def summarize(results: list[dict]) -> dict:
    counts = Counter(r.get("verdict", "unreachable") for r in results)
    clean = sorted(
        (r for r in results if r.get("ok")),
        key=lambda r: (r["latency_ms"], tuple(int(p) for p in r["resolver"].split("."))),
    )
    fast = [r for r in clean if r.get("success_rate", 0) >= 1 and r["latency_ms"] <= FAST_MAX_MS]
    if len(fast) < FAST_MIN:
        perfect = [r for r in clean if r.get("success_rate", 0) >= 1]
        fast = perfect[:FAST_MIN]
    lat = [r["latency_ms"] for r in clean]
    median = sorted(lat)[len(lat) // 2] if lat else 0
    return {
        "counts": {v: counts.get(v, 0) for v in VERDICTS},
        "clean": clean,
        "fast": fast,
        "median_latency_ms": median,
    }


def publish_floor(previous: int) -> int:
    """Smallest clean count that may replace the published lists.

    A run whose yield collapses (an upstream outage, a network fault on the
    runner) would otherwise overwrite a good list with a handful of entries,
    which is how the old pipeline ended up publishing one resolver on some
    days. Below the floor the previous lists stay in place for another day.
    """
    return max(100, int(previous * 0.4))


# ---------------------------------------------------------------- outputs

def count_lines(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text().splitlines() if line.strip())


def write_lists(root: Path, summary: dict, meta: dict) -> None:
    clean, fast = summary["clean"], summary["fast"]
    (root / "resolvers.txt").write_text("".join(r["resolver"] + "\n" for r in clean))
    (root / "faster-resolvers.txt").write_text("".join(r["resolver"] + "\n" for r in fast))
    (root / "measurements.txt").write_text("".join(
        f'{r["resolver"]} : {r["latency_min_ms"]} ms : {r["latency_max_ms"]} ms : {r["latency_mean_ms"]} ms\n'
        for r in clean
    ))
    doc = {
        "metadata": meta,
        "resolvers": [
            {
                "ip": r["resolver"],
                "latency_ms": r["latency_ms"],
                "latency_min_ms": r["latency_min_ms"],
                "latency_max_ms": r["latency_max_ms"],
                "latency_mean_ms": r["latency_mean_ms"],
                "success_rate": r["success_rate"],
            }
            for r in clean
        ],
    }
    (root / "resolvers.json").write_text(json.dumps(doc, indent=1) + "\n")


def read_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_history(path: Path, rows: list[dict]) -> None:
    rows = sorted({r["date"]: r for r in rows}.values(), key=lambda r: r["date"])
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in HISTORY_FIELDS})


def write_release_notes(root: Path, meta: dict, summary: dict, published: bool) -> None:
    c = summary["counts"]
    lines = [
        f"Vetted {meta['candidates']:,} candidates from {len(meta['sources'])} sources.",
        "",
        f"- clean: {c['clean']:,} (median latency {summary['median_latency_ms']} ms)",
        f"- fast: {len(summary['fast']):,}",
        f"- unstable {c['unstable']:,} · refused {c['refused']:,} · filtered {c['filtered']:,}"
        f" · poisoned {c['poisoned']:,} · nxdomain {c['nxdomain']:,} · unreachable {c['unreachable']:,}",
    ]
    if not published:
        lines += ["", "The yield fell below the safety floor, so the previous lists were kept."]
    (root / "release_notes.md").write_text("\n".join(lines) + "\n")


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the daily healthy-resolver lists.")
    ap.add_argument("--dnscheck", default="dnscheck", help="path to the dnscheck binary")
    ap.add_argument("--workers", type=int, default=200, help="dnscheck workers")
    ap.add_argument("--root", default=".", help="repository directory to write into")
    ap.add_argument("--results", help="reuse a saved dnscheck -json -all output (skips fetch and vetting)")
    ap.add_argument("--date", help="override the run date (YYYY-MM-DD)")
    args = ap.parse_args(argv)

    root = Path(args.root)
    today = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if args.results:
        results = load_results(Path(args.results))
        candidates, per_source = [r["resolver"] for r in results], {}
    else:
        candidates, per_source = gather(SOURCES)
        cand_file = root / ".candidates.txt"
        cand_file.write_text("\n".join(candidates) + "\n")
        results = run_dnscheck(args.dnscheck, cand_file, args.workers)
        cand_file.unlink()

    summary = summarize(results)
    previous = count_lines(root / "resolvers.txt")
    floor = publish_floor(previous)
    clean_n = summary["counts"]["clean"]
    published = clean_n >= floor

    meta = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "candidates": len(candidates),
        "sources": per_source,
        "clean": clean_n,
        "fast": len(summary["fast"]),
        "median_latency_ms": summary["median_latency_ms"],
        "verdicts": summary["counts"],
    }
    if published:
        write_lists(root, summary, meta)
    else:
        print(f"warning: {clean_n} clean is below the floor of {floor} "
              f"(previous list had {previous}); keeping the previous lists", file=sys.stderr)

    history = read_history(root / "history.csv")
    history.append({
        "date": today,
        "candidates": len(candidates),
        "clean": clean_n,
        "fast": len(summary["fast"]),
        **{v: summary["counts"][v] for v in VERDICTS if v != "clean"},
        "median_latency_ms": summary["median_latency_ms"],
        "published": "yes" if published else "held",
    })
    write_history(root / "history.csv", history)
    write_release_notes(root, meta, summary, published)

    import render
    render.render(root, meta, read_history(root / "history.csv"), published)

    print(f"{clean_n} clean of {len(candidates)} candidates, {len(summary['fast'])} fast, "
          f"median {summary['median_latency_ms']} ms, published={published}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
