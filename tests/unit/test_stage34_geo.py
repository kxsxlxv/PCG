import unittest

from stage34 import geo


class TestGeoContract(unittest.TestCase):
    def setUp(self):
        # synthetic large anchor: northing > 6e6 m, EPSG:32637 (Adler zone)
        self.frame = geo.GeoFrame("EPSG:32637", "WGS84_Ellipsoid",
                                  500000.0, 6100000.0, 12.0)

    def test_roundtrip_near_origin_within_tolerances(self):
        lon, lat = self.frame.unproject(500006.0, 6100006.0)
        p = geo.roundtrip_probe(self.frame, lon, lat, 12.0)
        self.assertTrue(p["local_pass"], p)
        self.assertTrue(p["global_pass"], p)
        self.assertLessEqual(p["local_error_m"], geo.LOCAL_POSITION_TOL_M)
        self.assertLessEqual(p["global_error_m"], geo.GLOBAL_RESTORE_TOL_M)

    def test_float32_local_precision_small_coords(self):
        # local coords of a few metres survive float32 well below 1 mm
        self.assertLess(abs(geo.f32(6.123456) - 6.123456), 1e-4)

    def test_two_building_distance_25m(self):
        d = geo.distance_probe(self.frame, (500025.0, 6100000.0),
                               (0, 0, 0), (25, 0, 0), 25.0)
        self.assertTrue(d["pass"], d)
        self.assertAlmostEqual(d["utm_distance_m"], 25.0, places=6)
        self.assertAlmostEqual(d["local_distance_m"], 25.0, places=6)

    def test_anchor_consistency(self):
        d = geo.distance_probe(self.frame, (500025.0, 6100000.0),
                               (0, 0, 0), (25, 0, 0), 25.0)
        self.assertLessEqual(d["anchor_consistency_error_m"], 1e-6)

    def test_vertical_datum_must_be_explicit(self):
        with self.assertRaises(ValueError):
            geo.GeoFrame("EPSG:32637", "unknown", 0, 0, 0)

    def test_geographic_crs_rejected(self):
        with self.assertRaises(ValueError):
            geo.GeoFrame("EPSG:4326", "WGS84_Ellipsoid", 0, 0, 0)

    def test_lonlat_order_roundtrip(self):
        lon, lat = 39.9, 43.4
        e, n = self.frame.project_lonlat(lon, lat)
        lon2, lat2 = self.frame.unproject(e, n)
        self.assertAlmostEqual(lon, lon2, places=9)
        self.assertAlmostEqual(lat, lat2, places=9)


if __name__ == "__main__":
    unittest.main()
