"""Write the runs to a single self-contained HTML map."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from .parse import Run
from .simplify import rdp, trim_ends


def to_payload(runs: list[Run], tol_m: float = 5.0, trim_m: float = 0.0) -> list[dict]:
    out = []
    for r in runs:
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
            "pts": [[round(a, 5), round(b, 5)] for a, b in pts],
        })
    return out


def write_html(runs: list[Run], out: Path, title: str = "All my runs", **kw) -> int:
    payload = to_payload(runs, **kw)
    tpl = resources.files("runmap").joinpath("template.html").read_text("utf-8")
    html = (tpl.replace("__TITLE__", title)
               .replace("__DATA__", json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")))
    Path(out).write_text(html, "utf-8")
    return len(payload)
