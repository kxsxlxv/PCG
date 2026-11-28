"""Geo anchor contract for stage34: double anchors + float32 local mesh.

CRS: projected east/north metres (EPSG:32637 for the Adler synthetic fixture).
Vertical datum is explicit (WGS84 ellipsoid heights); no geoid is assumed.
Lon/lat order is always lon,lat (OGC:CRS84) via always_xy transformers.
PROJ network is disabled; everything is offline.
"""
from __future__ import annotations

import math
import os
import struct
from dataclasses import dataclass

os.environ.setdefault("PROJ_NETWORK", "OFF")

from pyproj import CRS, Transformer

LOCAL_POSITION_TOL_M = 1e-3   # 1 mm horizontal local round-trip
GLOBAL_RESTORE_TOL_M = 1e-2   # 1 cm global reconstruction
FLOAT32_EPS_NOTE = "local mesh vertices are float32; anchors stay double"


@dataclass(frozen=True)
class GeoFrame:
    horizontal_crs: str
    vertical_datum: str
    origin_easting: float
    origin_northing: float
    origin_height: float
    axis_order: str = "east_north_up"
    units: str = "m"
    lonlat_order: str = "lon,lat"

    def __post_init__(self):
        crs = CRS.from_user_input(self.horizontal_crs)
        if not crs.is_projected:
            raise ValueError("horizontal_crs must be projected")
        axes = crs.axis_info
        if tuple(a.direction for a in axes) != ("east", "north"):
            raise ValueError("expected east/north axis order")
        if self.vertical_datum.lower() in ("unknown", "none", ""):
            raise ValueError("vertical datum must be explicit")

    def _fwd(self):
        return Transformer.from_crs("OGC:CRS84", self.horizontal_crs,
                                    always_xy=True, allow_ballpark=False)

    def _inv(self):
        return Transformer.from_crs(self.horizontal_crs, "OGC:CRS84",
                                    always_xy=True, allow_ballpark=False)

    def project_lonlat(self, lon: float, lat: float) -> tuple[float, float]:
        e, n = self._fwd().transform(lon, lat, errcheck=True)
        return float(e), float(n)

    def unproject(self, easting: float, northing: float) -> tuple[float, float]:
        lon, lat = self._inv().transform(easting, northing, errcheck=True)
        return float(lon), float(lat)

    def local(self, easting: float, northing: float, height: float) -> tuple[float, float, float]:
        return (easting - self.origin_easting,
                northing - self.origin_northing,
                height - self.origin_height)

    def reconstruct(self, local_x: float, local_y: float, local_z: float) -> tuple[float, float, float]:
        return (self.origin_easting + local_x,
                self.origin_northing + local_y,
                self.origin_height + local_z)


def f32(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


def roundtrip_probe(frame: GeoFrame, lon: float, lat: float, height: float = 0.0) -> dict:
    """lonlat -> UTM double -> local double -> float32 local -> reconstruct -> lonlat."""
    e, n = frame.project_lonlat(lon, lat)
    lx, ly, lz = frame.local(e, n, height)
    fx, fy, fz = f32(lx), f32(ly), f32(lz)
    re_, rn, rh = frame.reconstruct(fx, fy, fz)
    lon2, lat2 = frame.unproject(re_, rn)
    e2, n2 = frame.project_lonlat(lon2, lat2)
    local_err = math.hypot(fx - lx, fy - ly)
    global_err = math.hypot(e2 - e, n2 - n)
    return {
        "input_lonlat": [lon, lat],
        "utm_double": [e, n],
        "local_double": [lx, ly, lz],
        "local_float32": [fx, fy, fz],
        "reconstructed_utm": [re_, rn, rh],
        "restored_lonlat": [lon2, lat2],
        "local_error_m": local_err,
        "global_error_m": global_err,
        "local_pass": local_err <= LOCAL_POSITION_TOL_M,
        "global_pass": global_err <= GLOBAL_RESTORE_TOL_M,
    }


def distance_probe(frame: GeoFrame, anchor_b: tuple,
                   local_a: tuple, local_b: tuple, expected_m: float) -> dict:
    """Two buildings in a COMMON local frame (origin = frame.origin).

    building_a UTM = frame.origin + local_a; building_b UTM = frame.origin +
    local_b. anchor_b must equal building_b UTM (anchor/local consistency),
    and the reconstructed UTM distance must equal the local distance.
    """
    ea, na, _ = frame.reconstruct(*local_a)
    eb, nb, _ = frame.reconstruct(*local_b)
    utm_dist = math.hypot(eb - ea, nb - na)
    local_dist = math.hypot(local_b[0] - local_a[0], local_b[1] - local_a[1])
    anchor_err = math.hypot(anchor_b[0] - eb, anchor_b[1] - nb)
    return {
        "utm_distance_m": utm_dist,
        "local_distance_m": local_dist,
        "expected_m": expected_m,
        "utm_error_m": abs(utm_dist - expected_m),
        "local_error_m": abs(local_dist - expected_m),
        "anchor_consistency_error_m": anchor_err,
        "pass": abs(utm_dist - expected_m) <= LOCAL_POSITION_TOL_M
                and abs(local_dist - expected_m) <= LOCAL_POSITION_TOL_M
                and anchor_err <= LOCAL_POSITION_TOL_M,
    }
