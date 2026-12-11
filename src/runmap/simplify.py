"""Shrink tracks so thousands of runs still load fast in the browser."""
from __future__ import annotations

import math


def _perp_dist(p, a, b) -> float:
    # local equirectangular projection, metres
    k = math.cos(math.radians(a[0]))
    ax, ay = a[1] * k, a[0]
    bx, by = b[1] * k, b[0]
    px, py = p[1] * k, p[0]
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return math.hypot(px - ax, py - ay) * 111_320
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy)) * 111_320


def rdp(points: list[tuple[float, float]], tol_m: float = 5.0) -> list[tuple[float, float]]:
    """Ramer–Douglas–Peucker, iterative (no recursion limit on long runs)."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        dmax, idx = 0.0, -1
        for k in range(i + 1, j):
            d = _perp_dist(points[k], points[i], points[j])
            if d > dmax:
                dmax, idx = d, k
        if dmax > tol_m:
            keep[idx] = True
            stack += [(i, idx), (idx, j)]
    return [p for p, k in zip(points, keep) if k]


def trim_ends(points, metres: float):
    """Drop the first/last `metres` of a track (privacy: hides your front door)."""
    if metres <= 0 or len(points) < 3:
        return points
    from .parse import haversine

    def cut(pts):
        acc = 0.0
        for i in range(1, len(pts)):
            acc += haversine(pts[i - 1], pts[i])
            if acc >= metres:
                return pts[i:]
        return []

    trimmed = cut(points)
    trimmed = cut(trimmed[::-1])[::-1]
    return trimmed if len(trimmed) >= 2 else []
