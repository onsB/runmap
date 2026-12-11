import gzip
import json
import re
import zipfile

from runmap.cli import main
from runmap.parse import load
from runmap.simplify import rdp, trim_ends


def gpx(lat0, n=50, t="2024-05-01T10:00:00Z", typ="running"):
    pts = "".join(
        f'<trkpt lat="{lat0 + i * 1e-4}" lon="{-73.57 + i * 1e-4}"><time>{t}</time></trkpt>' for i in range(n))
    return (f'<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'
            f'<trk><name>Morning Run</name><type>{typ}</type><trkseg>{pts}</trkseg></trk></gpx>').encode()


def tcx(lat0, n=30):
    tps = "".join(
        f"<Trackpoint><Time>2023-03-02T07:00:{i:02d}Z</Time><Position><LatitudeDegrees>{lat0 + i * 1e-4}"
        f"</LatitudeDegrees><LongitudeDegrees>-73.6</LongitudeDegrees></Position></Trackpoint>" for i in range(n))
    return (f'<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
            f'<Activities><Activity Sport="Running"><Lap><Track>{tps}</Track></Lap></Activity></Activities>'
            f'</TrainingCenterDatabase>').encode()


def make_export(tmp_path):
    z = tmp_path / "export.zip"
    csv = ("Activity ID,Activity Date,Activity Name,Activity Type,Distance,Filename,Distance\n"
           '1,"May 1, 2024, 10:00:00 AM",Lunch run,Run,5.0,activities/1.gpx,5000\n'
           '2,"Mar 2, 2023, 7:00:00 AM",Tempo,Run,3.0,activities/2.tcx.gz,3000\n'
           '3,"Jun 1, 2024, 9:00:00 AM",Bike,Ride,20,activities/3.gpx,20000\n'
           '4,"Jun 2, 2024, 9:00:00 AM",Treadmill,Run,5,,5000\n')
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("export_123/activities.csv", csv)
        f.writestr("export_123/activities/1.gpx", gpx(45.50))
        f.writestr("export_123/activities/2.tcx.gz", gzip.compress(b"   " + tcx(45.52)))  # Strava pads TCX
        f.writestr("export_123/activities/3.gpx", gpx(45.54, typ="cycling"))
    return z


def test_strava_zip_filters_rides_and_uses_csv_names(tmp_path):
    runs = load([make_export(tmp_path)])
    assert [r.name for r in runs] == ["Tempo", "Lunch run"]  # sorted by date, ride dropped
    assert all(r.distance_km > 0.3 for r in runs)


def test_all_sports_keeps_rides(tmp_path):
    assert len(load([make_export(tmp_path)], runs_only=False)) == 3


def test_walks_are_opt_in_and_tagged(tmp_path):
    d = tmp_path / "acts"
    d.mkdir()
    (d / "run.gpx").write_bytes(gpx(45.50))
    (d / "walk.gpx").write_bytes(gpx(45.56, t="2024-05-02T10:00:00Z", typ="walking"))
    (d / "ride.gpx").write_bytes(gpx(45.58, t="2024-05-03T10:00:00Z", typ="cycling"))
    assert len(load([d])) == 1
    assert len(load([d], walks=True)) == 2

    out = tmp_path / "runs.html"
    assert main(["build", str(d), "--walks", "-o", str(out)]) == 0
    data = json.loads(re.search(r"const RUNS = (.*);\n", out.read_text()).group(1))
    assert sorted(r["kind"] for r in data) == ["run", "walk"]


def place(name, lat, lon, admin1="", admin2=""):
    return {"name": name, "lat": str(lat), "lon": str(lon), "admin1": admin1, "admin2": admin2, "cc": "XX"}


def test_city_groups_merge_neighbourhoods_and_prefer_the_city_name():
    from runmap.cities import group
    from runmap.parse import Run
    places = [place("Westmount", 45.483, -73.599, "Quebec"),       # neighbourhood listed first...
              place("Westmount", 45.483, -73.599, "Quebec"),
              place("Montreal", 45.509, -73.588, "Quebec", "Montreal"),  # ...but the city names the bubble
              place("Rome", 41.89, 12.48)]
    runs = [Run(str(i), "x", None, [(0.0, 0.0), (0.0, 0.001)]) for i in range(len(places))]
    cities, city_of = group(runs, places)
    assert [c["name"] for c in cities] == ["Montreal", "Rome"]
    assert cities[0]["places"] == ["Westmount", "Montreal"]
    assert city_of == [0, 0, 0, 1]


def test_duplicates_across_sources_are_dropped(tmp_path):
    d = tmp_path / "garmin"
    d.mkdir()
    (d / "a.gpx").write_bytes(gpx(45.50))
    (d / "b.gpx").write_bytes(gpx(45.50))
    assert len(load([d])) == 1


def test_rdp_straight_line_collapses():
    pts = [(45 + i * 1e-4, -73) for i in range(100)]
    assert rdp(pts, 1) == [pts[0], pts[-1]]


def test_trim_ends_removes_both_ends():
    pts = [(45 + i * 1e-4, -73) for i in range(100)]  # ~11 m apart, ~1.1 km total
    t = trim_ends(pts, 200)
    assert t[0][0] > pts[0][0] and t[-1][0] < pts[-1][0]
    assert trim_ends(pts, 5000) == []


def test_cli_writes_html(tmp_path, capsys):
    out = tmp_path / "runs.html"
    assert main(["build", str(make_export(tmp_path)), "-o", str(out)]) == 0
    html = out.read_text()
    data = json.loads(re.search(r"const RUNS = (.*);\n", html).group(1))
    assert len(data) == 2 and data[0]["date"] == "2023-03-02"
    assert "2 runs" in capsys.readouterr().out
