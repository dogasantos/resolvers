#!/usr/bin/env python3
"""Draw the README and its history chart from the build metadata.

Called by build.py at the end of every run. The chart is a self-contained SVG
with its own light panel, so it reads the same in GitHub's light and dark
themes.
"""
from __future__ import annotations

import html
from pathlib import Path

INK = "#1b2b2a"
MUTED = "#5b6b6a"
GRID = "#d7e2e1"
PANEL = "#ffffff"
BAR = "#0f6e69"
HELD = "#d98c2b"
MARK = "#8a9a99"

RAW = "https://raw.githubusercontent.com/dogasantos/resolvers/main"


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def history_svg(history: list[dict]) -> str:
    rows = [r for r in history if r.get("date")]
    if not rows:
        rows = [{"date": "", "clean": 0}]
    vals = [_int(r.get("clean")) for r in rows]
    vmax = max(vals + [1])
    # round the axis up to a tidy number
    step = 10 ** max(len(str(vmax)) - 1, 1)
    vmax = ((vmax + step - 1) // step) * step

    left, right, top, plot_h = 56, 20, 74, 220
    width = 920
    plot_w = width - left - right
    height = top + plot_h + 64
    n = len(rows)
    slot = plot_w / n
    bar_w = max(slot - 1, 1)

    def sy(v):
        return top + plot_h - (v / vmax) * plot_h

    p = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI,Helvetica,Arial,sans-serif">',
        f'<rect width="{width}" height="{height}" rx="14" fill="{PANEL}"/>',
        f'<text x="24" y="32" font-size="17" font-weight="700" fill="{INK}">'
        f'Healthy resolvers found per day</text>',
        f'<text x="24" y="52" font-size="12" fill="{MUTED}">'
        f'Clean resolvers each run. Amber marks a run held back by the safety floor.</text>',
    ]
    for frac in (0, 0.25, 0.5, 0.75, 1):
        gy = top + plot_h - frac * plot_h
        p.append(f'<line x1="{left}" y1="{gy:.1f}" x2="{width - right}" y2="{gy:.1f}" '
                 f'stroke="{GRID}" stroke-width="1"/>')
        p.append(f'<text x="{left - 8}" y="{gy + 4:.1f}" font-size="10" fill="{MUTED}" '
                 f'text-anchor="end">{int(vmax * frac):,}</text>')

    first_new = next((i for i, r in enumerate(rows) if r.get("candidates")), None)
    for i, r in enumerate(rows):
        v = vals[i]
        x = left + i * slot
        y = sy(v)
        fill = HELD if r.get("published") == "held" else BAR
        p.append(f'<rect x="{x:.2f}" y="{y:.1f}" width="{bar_w:.2f}" '
                 f'height="{top + plot_h - y:.1f}" fill="{fill}">'
                 f'<title>{esc(r["date"])}: {v:,}</title></rect>')

    if first_new is not None and first_new > 0:
        x = left + first_new * slot
        p.append(f'<line x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{top + plot_h}" '
                 f'stroke="{MARK}" stroke-width="1.5" stroke-dasharray="4 3"/>')
        p.append(f'<text x="{x - 6:.1f}" y="{top - 10}" font-size="11" fill="{MUTED}" '
                 f'text-anchor="end">new checker</text>')

    # x labels: first, middle, last date
    for idx in sorted({0, n // 2, n - 1}):
        x = left + idx * slot + bar_w / 2
        anchor = "start" if idx == 0 else ("end" if idx == n - 1 else "middle")
        p.append(f'<text x="{x:.1f}" y="{top + plot_h + 18}" font-size="11" fill="{MUTED}" '
                 f'text-anchor="{anchor}">{esc(rows[idx]["date"])}</text>')
    p.append("</svg>")
    return "\n".join(p)


def readme(meta: dict, history: list[dict], published: bool) -> str:
    v = meta["verdicts"]
    total = max(meta["candidates"], 1)

    def pct(n):
        return f"{100 * n / total:.1f}%"

    verdict_rows = "\n".join(
        f"| `{k}` | {v.get(k, 0):,} | {pct(v.get(k, 0))} | {desc} |"
        for k, desc in [
            ("clean", "answered at least 80% of probes, never wrongly; published"),
            ("unstable", "answered correctly, but too few probes"),
            ("refused", "will not recurse for us (REFUSED, SERVFAIL, ...)"),
            ("filtered", "no address for a name that exists"),
            ("poisoned", "wrong address for a name with a fixed answer"),
            ("nxdomain", "an address for a name that does not exist"),
            ("unreachable", "no reply"),
        ]
    )
    source_rows = "\n".join(
        f"| {name} | {count:,} |" for name, count in meta.get("sources", {}).items()
    ) or "| (results reused) | |"
    held = "" if published else (
        "\n> The last run fell below the safety floor, so the lists below are from the "
        "previous good run.\n"
    )
    day = meta["generated_at"][:10]

    return f"""# resolvers

A list of public DNS resolvers that work, rebuilt every day. Each candidate is
probed with names whose answer is known, so the list keeps resolvers that are
reachable, reliable and honest, and drops the ones that time out, refuse, filter
or lie.

[![update](https://github.com/dogasantos/resolvers/actions/workflows/update.yml/badge.svg)](https://github.com/dogasantos/resolvers/actions/workflows/update.yml)
[![release](https://img.shields.io/github/v/release/dogasantos/resolvers?label=latest)](https://github.com/dogasantos/resolvers/releases/latest)

<!-- stats:start -->
**{meta['clean']:,} clean resolvers** · **{meta['fast']:,} fast** ·
median latency {meta['median_latency_ms']} ms · {meta['candidates']:,} candidates vetted

<sub>Last run on {day}.</sub>
<!-- stats:end -->
{held}
![Healthy resolvers found per day](assets/history.svg)

## Download

| File | What it holds |
|---|---|
| [`resolvers.txt`]({RAW}/resolvers.txt) | every clean resolver, one per line, fastest first |
| [`faster-resolvers.txt`]({RAW}/faster-resolvers.txt) | clean, answered every probe, median under 100 ms |
| [`resolvers.json`]({RAW}/resolvers.json) | the clean resolvers with latency and success rate |
| [`measurements.txt`]({RAW}/measurements.txt) | `ip : min ms : max ms : mean ms`, same order as `resolvers.txt` |
| [`history.csv`]({RAW}/history.csv) | one row per run |

```sh
curl -sO {RAW}/resolvers.txt
puredns resolve hosts.txt -r resolvers.txt
massdns -r resolvers.txt -t A -o S -w out.txt hosts.txt
dnsx -l hosts.txt -r resolvers.txt
```

Every run is also published as a [release](https://github.com/dogasantos/resolvers/releases)
with the files attached.

## Today's run

| Verdict | Resolvers | Share | Meaning |
|---|---:|---:|---|
{verdict_rows}

## Sources

Candidates are merged from these lists, reduced to globally routable IPv4
addresses and deduplicated.

| Source | Candidates |
|---|---:|
{source_rows}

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
"""


def render(root: Path, meta: dict, history: list[dict], published: bool) -> None:
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "history.svg").write_text(history_svg(history))
    (root / "README.md").write_text(readme(meta, history, published))
