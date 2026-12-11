"""Group activities into city bubbles.

Works offline: reverse_geocoder ships GeoNames' list of places with 1000+ people, so no
coordinates leave the machine. That list often names a neighbourhood (Eixample, Westmount)
rather than the city, so places close together are merged into one bubble.
"""
from __future__ import annotations

from collections import Counter

from .parse import Run, haversine

MERGE_M = 12_000  # places closer than this share a bubble


def available() -> bool:
    try:
        import reverse_geocoder  # noqa: F401
    except ImportError:
        return False
    return True


def lookup(points: list[tuple[float, float]]) -> list[dict]:
    import reverse_geocoder as rg
    return rg.search(points, mode=1, verbose=False)  # mode=1: no multiprocessing (Windows-safe)


def group(runs: list[Run], places: list[dict] | None = None) -> tuple[list[dict], list[int]]:
    """Return (cities, city index of each run), cities biggest first.

    places: the geocoder result for each run's start; looked up when not given.
    """
    if not runs:
        return [], []
    if places is None:
        places = lookup([r.points[0] for r in runs])
    # coordinates in the key: one region can hold two places with the same name
    keys = [(p["name"], p["admin1"], p["cc"], p["lat"], p["lon"]) for p in places]
    info = dict(zip(keys, places))
    count = Counter(keys)
    uniq = list(count)
    coord = [(float(info[k]["lat"]), float(info[k]["lon"])) for k in uniq]

    parent = list(range(len(uniq)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(uniq)):
        for j in range(i):
            if haversine(coord[i], coord[j]) < MERGE_M:
                parent[find(i)] = find(j)

    groups: dict[int, list[int]] = {}
    for i in range(len(uniq)):
        groups.setdefault(find(i), []).append(i)

    cities, city_of = [], {}
    for members in sorted(groups.values(), key=lambda m: -sum(count[uniq[i]] for i in m)):
        members.sort(key=lambda i: -count[uniq[i]])
        n = sum(count[uniq[i]] for i in members)
        # Name the bubble after the city itself when it is among the places: it is the one
        # its neighbourhoods list as their region (Montreal, Istanbul); otherwise the busiest.
        regions = {info[uniq[i]][f] for i in members for f in ("admin1", "admin2")}
        best = max(members, key=lambda i: (uniq[i][0] in regions, count[uniq[i]]))
        cities.append({
            "name": uniq[best][0],
            "cc": uniq[best][2],
            "lat": round(sum(coord[i][0] * count[uniq[i]] for i in members) / n, 4),
            "lon": round(sum(coord[i][1] * count[uniq[i]] for i in members) / n, 4),
            "places": [uniq[i][0] for i in members],
        })
        for i in members:
            city_of[uniq[i]] = len(cities) - 1
    return cities, [city_of[k] for k in keys]
