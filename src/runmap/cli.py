"""runmap CLI: runmap build <export.zip | folder | files...> -o runs.html"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .cities import available as cities_available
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
    b.add_argument("--walks", action="store_true", help="include walks (drawn in their own colour)")
    b.add_argument("--all-sports", action="store_true", help="include rides, hikes, etc.")
    b.add_argument("--tolerance", type=float, default=5.0,
                   help="simplification tolerance in metres (higher = smaller file)")
    b.add_argument("--trim", type=float, default=0.0,
                   help="hide the first/last N metres of every run (privacy)")
    b.add_argument("--no-cities", action="store_true",
                   help="skip the city bubbles (sized by number of activities)")
    a = ap.parse_args(argv)

    runs = load(a.sources, runs_only=not a.all_sports, walks=a.walks)
    if not runs:
        print("No runs with GPS data found.", file=sys.stderr)
        return 1
    with_cities = not a.no_cities
    if with_cities and not cities_available():
        print("City bubbles skipped: pip install 'runmap[cities]' to add them.", file=sys.stderr)
        with_cities = False
    n = write_html(runs, a.out, title=a.title, tol_m=a.tolerance, trim_m=a.trim,
                   with_cities=with_cities)
    km = sum(r.distance_km for r in runs)
    what = "runs" if not (a.walks or a.all_sports) else "activities"
    print(f"Wrote {a.out}: {n} {what}, {km:,.0f} km")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
