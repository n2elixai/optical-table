"""Compares the engine with known formulas: python3 -m unittest discover tests"""
import math
import os
import sys
import unittest

import types

# Register the package without running __init__ (Blender)
_pkg = types.ModuleType("optical_table")
_pkg.__path__ = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "optical_table")]
sys.modules.setdefault("optical_table", _pkg)
import optical_table.optics as o

ID = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def rz(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def src(pos=(-100.0, 0.0, 0.0), rot=ID, **kw):
    return o.Source("S", pos, rot, **kw)


def direction(seg):
    return o.norm(o.add(seg.p1, seg.p0, -1.0))


class Optics(unittest.TestCase):
    def test_catalog_indices(self):
        for glass, nd in {"N-BK7": 1.51680, "FUSED_SILICA": 1.45846, "N-SF11": 1.78472,
                          "N-BAF10": 1.67003, "CAF2": 1.43385}.items():
            self.assertAlmostEqual(o.index(glass, 587.56), nd, delta=2e-5, msg=glass)

    def test_mirror_45(self):
        r = o.trace([o.Mirror("M", 25, 6, rot=rz(45))], [src()])
        d = direction(r.segments[-1])
        self.assertAlmostEqual(abs(d[1]), 1.0, places=12)
        self.assertAlmostEqual(r.events[0].angle, 45.0, places=9)

    def test_mirror_tilt_doubles(self):
        r = o.trace([o.Mirror("M", 25, 6, rot=rz(0.5))], [src()])
        d = direction(r.segments[-1])
        self.assertAlmostEqual(math.degrees(math.atan2(abs(d[1]), -d[0])), 1.0, places=9)

    def test_mirror_back_blocks(self):
        r = o.trace([o.Mirror("M", 25, 6, rot=rz(180))], [src()])
        self.assertEqual(r.events[-1].action, "absorbed")

    def test_concave_mirror_focus(self):
        r = o.trace([o.Mirror("M", 25, 6, radius=200)], [src((-50.0, 0.01, 0.0))])
        s = r.segments[-1]
        d = direction(s)
        x = s.p0[0] - s.p0[1] * d[0] / d[1]
        self.assertAlmostEqual(x, -100.0, delta=1e-3)

    def test_plate_displacement(self):
        th, t = 40.0, 10.0
        n = o.index("N-BK7", 632.8)
        plate = o.Lens("P", o.INF, o.INF, t, 100, "N-BK7", rot=rz(th))
        r = o.trace([plate], [src()])
        a = math.radians(th)
        want = t * math.sin(a) * (1 - math.cos(a) / math.sqrt(n * n - math.sin(a) ** 2))
        self.assertAlmostEqual(abs(r.segments[-1].p0[1]), want, places=9)
        self.assertAlmostEqual(direction(r.segments[-1])[0], 1.0, places=12)

    def _focus(self, lens, y=0.01):
        s = o.trace([lens], [src((-100.0, y, 0.0), wavelengths=(587.56,))]).segments[-1]
        d = direction(s)
        return s.p0[0] - s.p0[1] * d[0] / d[1]

    def test_lens_shapes_reach_requested_focal(self):
        n = o.index("N-BK7", 587.56)
        for shape, sign in (("BICONVEX", 1), ("PLANOCONVEX", 1),
                            ("BICONCAVE", -1), ("PLANOCONCAVE", -1)):
            R1, R2, ct, _ = o.design_lens(shape, 100, 25.4, 4, "N-BK7")
            f = o.efl(R1, R2, ct, n)
            self.assertAlmostEqual(f, sign * 100, places=6, msg=shape)
            bfl = f * (1 - (n - 1) * ct / (n * R1))
            lens = o.Lens("L", R1, R2, ct, 25.4, "N-BK7")
            self.assertAlmostEqual(self._focus(lens), ct / 2 + bfl, delta=1e-3, msg=shape)

    def test_lens_design_stays_manufacturable(self):
        for shape in ("BICONVEX", "PLANOCONVEX", "BICONCAVE", "PLANOCONCAVE"):
            for f in (5, 15, 30, 200):
                R1, R2, ct, _ = o.design_lens(shape, f, 25.4, 0.5, "N-BK7")
                L = o.Lens("L", R1, R2, ct, 25.4, "N-BK7")
                self.assertGreaterEqual(L.rim[1] - L.rim[0], o.MIN_EDGE - 1e-6)
                self.assertGreaterEqual(ct, o.MIN_EDGE)

    def test_spherical_aberration_sign(self):
        R1, R2, ct, _ = o.design_lens("BICONVEX", 50, 25.4, 6, "N-BK7")
        lens = o.Lens("L", R1, R2, ct, 25.4, "N-BK7")
        self.assertLess(self._focus(lens, 10.0), self._focus(lens) - 0.5)

    def test_prism_minimum_deviation(self):
        for wl in (486.1, 656.3):
            n = o.index("N-SF11", wl)
            i = math.asin(n * 0.5)
            want = 2 * i - math.radians(60)
            # Equilateral prism: the normal of the left face is at 150°
            best = None
            for sgn in (1, -1):
                ang = math.radians(150) - math.pi + sgn * i
                d = (math.cos(ang), math.sin(ang), 0.0)
                P = o.prism("P", "EQUILATERAL", 30, 30, "N-SF11")
                face = (-30 / math.sqrt(3) * 0.5 * math.cos(math.radians(30)),
                        30 / math.sqrt(3) * 0.5 * 0.5, 0.0)
                r = o.trace([P], [src(o.add(face, d, -100), rz(math.degrees(ang)),
                                      wavelengths=(wl,))])
                dev = math.acos(o.dot(d, direction(r.segments[-1])))
                if len(r.segments) == 3 and (best is None or abs(dev - want) < abs(best - want)):
                    best = dev
            self.assertAlmostEqual(best, want, places=7)

    def test_right_prism_total_reflection(self):
        P = o.prism("P", "RIGHT", 20, 20, "N-BK7")
        r = o.trace([P], [src((-100.0, -3.0, 0.0))])
        self.assertIn("total internal reflection", [e.action for e in r.events])
        self.assertAlmostEqual(direction(r.segments[-1])[1], -1.0, places=9)

    def test_fresnel_normal(self):
        n = o.index("N-BK7", 632.8)
        self.assertAlmostEqual(o.fresnel(1.0, 1.0, n), ((n - 1) / (n + 1)) ** 2, places=12)

    def test_cube_splitter(self):
        r = o.trace([o.cube_splitter("B", 25, "N-BK7", R=0.3)], [src(power=2.0)])
        ends = [s for s in r.segments if max(map(abs, s.p1)) > 500]
        by = {round(s.power, 9): direction(s) for s in ends}
        self.assertAlmostEqual(by[0.6][1], 1.0, places=9)
        self.assertAlmostEqual(by[1.4][0], 1.0, places=9)

    def test_optical_path(self):
        n = o.index("N-BK7", 632.8)
        lens = o.Lens("P", o.INF, o.INF, 10, 25, "N-BK7")
        r = o.trace([lens, o.Screen("E", 50, 50, pos=(100.0, 0, 0))], [src()])
        h = r.hits["E"][0]
        self.assertAlmostEqual(h.length, 200.0, places=9)
        self.assertAlmostEqual(h.opl, 190 + 10 * n, places=9)

    def test_iris(self):
        s = src(diameter=10, count=101, pattern="DISC")
        els = [o.Iris("I", 5, 40), o.Screen("E", 50, 50, pos=(50.0, 0, 0))]
        sp = o.spot(o.trace(els, [s]).hits["E"])
        self.assertAlmostEqual(sp["power"], 0.25, delta=0.03)

    def test_energy_conservation_with_ghosts(self):
        els = [o.Lens("L", 50, -50, 6, 25, "N-SF11", coated=False),
               o.PlateSplitter("B", 3, 25, "N-BK7", coated=False, pos=(40.0, 0, 0), rot=rz(45)),
               o.Mirror("M", 25, 6, R=0.95, pos=(90.0, 0, 0)),
               o.cube_splitter("C", 20, "N-BK7", coated=False, pos=(65.0, 0, 0))]
        r = o.trace(els, [src(diameter=5, count=9, pattern="LINE")], ghosts=True)
        self.assertAlmostEqual(r.absorbed + r.escaped + r.dropped, r.launched, places=9)
        self.assertFalse(r.truncated)
        self.assertGreater(len(r.segments), 100)


if __name__ == "__main__":
    unittest.main()
