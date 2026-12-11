"""Write the runs to a single self-contained HTML map."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from . import cities
from .parse import Run, kind
from .simplify import rdp, trim_ends


def to_payload(runs: list[Run], tol_m: float = 5.0, trim_m: float = 0.0,
               city_of: list[int] | None = None) -> list[dict]:
    out = []
    for i, r in enumerate(runs):
        dist = r.distance_km
        pts = trim_ends(r.points, trim_m)
        pts = rdp(pts, tol_m)
        if len(pts) < 2:
            continue
        out.append({
            "id": r.id,
            "name": r.name,
            "date": r.start.date().isoformat() if r.start else None,
            "km": round(dist, 2),
            "kind": kind(r),
            "pts": [[round(a, 5), round(b, 5)] for a, b in pts],
            "city": city_of[i] if city_of else None,
        })
    return out


def _js(obj) -> str:
    return json.dumps(obj, separators=(",", ":")).replace("</", "<\\/")


def write_html(runs: list[Run], out: Path, title: str = "All my runs", with_cities: bool = True,
               **kw) -> int:
    city_list, city_of = cities.group(runs) if with_cities else ([], None)
    payload = to_payload(runs, city_of=city_of, **kw)
    tpl = resources.files("runmap").joinpath("template.html").read_text("utf-8")
    html = (tpl.replace("__TITLE__", title)
               .replace("__CITIES__", _js(city_list))
               .replace("__DATA__", _js(payload)))
    Path(out).write_text(html, "utf-8")
    return len(payload)
