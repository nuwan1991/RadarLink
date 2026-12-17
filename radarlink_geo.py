#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Picture points <-> real positions (NM east / north of the radar)."""
import math

KN = 1 / 3600.0          # knots -> NM per second


def nm_per_px(geom):
    return geom["range_nm"] / geom["r"] if geom and geom.get("r") and geom.get("range_nm") else None


def _ref(own, orientation):
    if orientation == "H":
        return own.get("hdg")
    if orientation == "C":
        return own.get("crs") if own.get("crs") is not None else own.get("cog")
    return 0.0


def px_to_polar(x, y, geom, own):
    """Picture point -> (true bearing deg, distance NM) from the radar, or (None, None)."""
    k = nm_per_px(geom)
    ref = _ref(own, geom.get("orientation", "N"))
    if not k or ref is None:
        return None, None
    dx, dy = x - geom["cx"], y - geom["cy"]
    screen = math.degrees(math.atan2(dx, -dy))
    return (screen - geom.get("north_corr", 0) + ref) % 360, math.hypot(dx, dy) * k


def _turn(geom, own):
    """What to add to a true bearing to get the angle on the picture (radians). Heading not known: up = north."""
    ref = _ref(own, geom.get("orientation", "N")) or 0.0
    return math.radians(geom.get("north_corr", 0) - ref)


def en_to_px(e, n, geom, own):
    """NM east / north of the radar -> picture point."""
    k, t = geom["r"] / geom["range_nm"], _turn(geom, own)
    c, s = math.cos(t), math.sin(t)
    return geom["cx"] + k * (e * c + n * s), geom["cy"] - k * (n * c - e * s)


def px_to_en(x, y, geom, own):
    """Picture point -> NM east / north of the radar."""
    k, t = geom["range_nm"] / geom["r"], _turn(geom, own)
    c, s = math.cos(t), math.sin(t)
    r, u = (x - geom["cx"]) * k, (geom["cy"] - y) * k        # right, up
    return r * c - u * s, u * c + r * s


def offset_latlon(lat, lon, brg, dist_nm):
    """Flat-earth offset (fine within radar range)."""
    if lat is None or lon is None or (lat == 0 and lon == 0):
        return None, None
    a = math.radians(brg)
    dlat = dist_nm * math.cos(a) / 60.0
    dlon = dist_nm * math.sin(a) / (60.0 * max(0.01, math.cos(math.radians(lat))))
    return round(lat + dlat, 6), round(lon + dlon, 6)
