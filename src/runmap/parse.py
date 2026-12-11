"""Read GPS tracks from GPX / FIT / TCX files (optionally .gz) and Strava exports."""
from __future__ import annotations

import csv
import gzip
import io
import math
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator
import xml.etree.ElementTree as ET

import fitdecode
import gpxpy

SUFFIXES = (".gpx", ".fit", ".tcx")
SEMICIRCLE = 180 / 2**31  # FIT stores lat/lon in semicircles


@dataclass
class Run:
    id: str
    name: str
    start: datetime | None
    points: list[tuple[float, float]] = field(default_factory=list)
    sport: str | None = None

    @property
    def distance_km(self) -> float:
        return sum(haversine(a, b) for a, b in zip(self.points, self.points[1:])) / 1000


def haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def _kind(name: str) -> str | None:
    n = name.lower().removesuffix(".gz")
    return next((s for s in SUFFIXES if n.endswith(s)), None)


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_bytes(data: bytes, name: str) -> Run | None:
    """Parse one activity file's bytes. Returns None if it has no GPS points."""
    if name.lower().endswith(".gz"):
        data = gzip.decompress(data)
    kind = _kind(name)
    stem = Path(name).name.split(".")[0]
    if kind == ".gpx":
        run = _parse_gpx(data, stem)
    elif kind == ".fit":
        run = _parse_fit(data, stem)
    elif kind == ".tcx":
        run = _parse_tcx(data, stem)
    else:
        return None
    return run if run and len(run.points) >= 2 else None


def _parse_gpx(data: bytes, stem: str) -> Run:
    gpx = gpxpy.parse(io.StringIO(data.decode("utf-8", errors="replace").lstrip()))
    pts, start, sport = [], None, None
    for trk in gpx.tracks:
        sport = sport or trk.type
        for seg in trk.segments:
            for p in seg.points:
                pts.append((p.latitude, p.longitude))
                start = start or p.time
    name = (gpx.tracks[0].name if gpx.tracks and gpx.tracks[0].name else None) or gpx.name or stem
    return Run(stem, name, start, pts, sport)


def _parse_fit(data: bytes, stem: str) -> Run:
    pts, start, sport = [], None, None
    with fitdecode.FitReader(io.BytesIO(data), check_crc=fitdecode.CrcCheck.DISABLED) as fit:
        for frame in fit:
            if not isinstance(frame, fitdecode.FitDataMessage):
                continue
            if frame.name == "sport" and frame.has_field("sport"):
                sport = str(frame.get_value("sport"))
            elif frame.name == "session" and frame.has_field("sport") and not sport:
                sport = str(frame.get_value("sport"))
            elif frame.name == "record":
                lat = frame.get_value("position_lat", fallback=None)
                lon = frame.get_value("position_long", fallback=None)
                if lat is None or lon is None:
                    continue
                pts.append((lat * SEMICIRCLE, lon * SEMICIRCLE))
                if start is None:
                    start = frame.get_value("timestamp", fallback=None)
    return Run(stem, stem, start, pts, sport)


def _parse_tcx(data: bytes, stem: str) -> Run:
    root = ET.fromstring(data.decode("utf-8", errors="replace").strip().encode())
    pts, start, sport = [], None, None
    for el in root.iter():
        tag = _strip_ns(el.tag)
        if tag == "Activity" and not sport:
            sport = el.get("Sport")
        elif tag == "Trackpoint":
            vals = {_strip_ns(c.tag): c for c in el.iter()}
            if "LatitudeDegrees" in vals and "LongitudeDegrees" in vals:
                pts.append((float(vals["LatitudeDegrees"].text), float(vals["LongitudeDegrees"].text)))
                if start is None and "Time" in vals:
                    start = datetime.fromisoformat(vals["Time"].text.replace("Z", "+00:00"))
    return Run(stem, stem, start, pts, sport)


# ---------- Strava bulk export ----------

def _read_strava_csv(text: str) -> dict[str, dict]:
    """Map 'activities/123.gpx' -> metadata from activities.csv (first column of each name wins)."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    idx = {}
    for i, h in enumerate(header):
        idx.setdefault(h.strip(), i)  # Strava repeats some column names; keep the first
    out = {}
    for row in reader:
        get = lambda k: row[idx[k]] if k in idx and idx[k] < len(row) else ""
        fn = get("Filename").strip()
        if fn:
            out[fn] = {
                "id": get("Activity ID"),
                "name": get("Activity Name"),
                "type": get("Activity Type"),
                "date": get("Activity Date"),
            }
    return out


def _parse_strava_date(s: str) -> datetime | None:
    for fmt in ("%b %d, %Y, %I:%M:%S %p", "%d %b %Y, %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s.strip(), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def _apply_meta(run: Run, meta: dict | None) -> Run:
    if meta:
        run.id = meta["id"] or run.id
        run.name = meta["name"] or run.name
        run.sport = meta["type"] or run.sport
        run.start = run.start or _parse_strava_date(meta["date"])
    return run


def iter_source(path: Path) -> Iterator[Run]:
    """Yield runs from a Strava export .zip, an unzipped export folder, a folder of files, or one file."""
    path = Path(path)
    if path.is_file() and path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            csv_name = next((n for n in names if n.endswith("activities.csv")), None)
            meta = _read_strava_csv(z.read(csv_name).decode("utf-8-sig")) if csv_name else {}
            prefix = csv_name[: -len("activities.csv")] if csv_name else ""
            for n in names:
                if _kind(n):
                    run = parse_bytes(z.read(n), n)
                    if run:
                        yield _apply_meta(run, meta.get(n[len(prefix):]))
    elif path.is_dir():
        csv_path = next(path.rglob("activities.csv"), None)
        meta = _read_strava_csv(csv_path.read_text("utf-8-sig")) if csv_path else {}
        base = csv_path.parent if csv_path else path
        for f in sorted(path.rglob("*")):
            if f.is_file() and _kind(f.name):
                run = parse_bytes(f.read_bytes(), f.name)
                if run:
                    try:
                        key = f.relative_to(base).as_posix()
                    except ValueError:
                        key = f.name
                    yield _apply_meta(run, meta.get(key))
    elif path.is_file():
        run = parse_bytes(path.read_bytes(), path.name)
        if run:
            yield run
    else:
        raise FileNotFoundError(path)


RUN_SPORTS = {"run", "running", "trail run", "trail_running", "virtualrun", "treadmill"}
WALK_SPORTS = {"walk", "walking"}


def kind(run: Run) -> str:
    """'run', 'walk' or 'other'. Unknown sport counts as a run (plain GPX often has no type)."""
    if not run.sport:
        return "run"
    s = run.sport.lower().replace("sport.", "").strip()
    if s in RUN_SPORTS or "run" in s:
        return "run"
    if s in WALK_SPORTS:
        return "walk"
    return "other"


def is_run(run: Run) -> bool:
    return kind(run) == "run"


def load(paths: Iterable[Path], runs_only: bool = True, walks: bool = False) -> list[Run]:
    """Load activities. runs_only=False keeps every sport; walks=True adds walks to the runs."""
    keep = {"run", "walk"} if walks else {"run"}
    seen, runs = set(), []
    for p in paths:
        for r in iter_source(p):
            if runs_only and kind(r) not in keep:
                continue
            first = r.points[0]
            key = (r.start, round(first[0], 3), round(first[1], 3))
            if key in seen:  # same activity from Strava and Garmin
                continue
            seen.add(key)
            runs.append(r)
    runs.sort(key=lambda r: r.start or datetime.min.replace(tzinfo=timezone.utc))
    return runs
