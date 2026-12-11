"""runmap CLI: runmap build <export.zip | folder | files...> -o runs.html"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .parse import load
from .render import write_html


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="runmap", description="Put all your runs on one map.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build the HTML map")
    b.add_argument("sources", nargs="+", type=Path,
                   help="Strava export .zip, an unzipped export folder, a folder of GPX/FIT/TCX files, or files")
    b.add_argument("-o", "--out", type=Path, default=Path("runs.html"))
    b.add_argument("--title", default="All my runs")
    b.add_argument("--all-sports", action="store_true", help="include rides, hikes, etc.")
    b.add_argument("--tolerance", type=float, default=5.0,
                   help="simplification tolerance in metres (higher = smaller file)")
    b.add_argument("--trim", type=float, default=0.0,
                   help="hide the first/last N metres of every run (privacy)")
    a = ap.parse_args(argv)

    runs = load(a.sources, runs_only=not a.all_sports)
    if not runs:
        print("No runs with GPS data found.", file=sys.stderr)
        return 1
    n = write_html(runs, a.out, title=a.title, tol_m=a.tolerance, trim_m=a.trim)
    km = sum(r.distance_km for r in runs)
    print(f"Wrote {a.out}: {n} runs, {km:,.0f} km")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
