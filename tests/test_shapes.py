"""Tests of aspheric and cylindrical surfaces: cases with a known closed solution."""
import math
import random
import unittest

from test_optics import ID
from optical_table import optics as o

SPH = ("ASPH", 0.0, ())


def slopes(seg):
    d = o.add(seg.p1, seg.p0, -1)
    return d[1] / d[0], d[2] / d[0]


class Shapes(unittest.TestCase):
    def test_numeric_matches_analytic_sphere(self):
        rnd = random.Random(1)
        hits = 0
        for _ in range(4000):
            R = rnd.choice((-1, 1)) * rnd.uniform(13, 200)
            s = o.Surface(1.5, R, SPH, 25.4)
            p = (rnd.uniform(-30, 30), rnd.uniform(-15, 15), rnd.uniform(-15, 15))
            d = o.norm((rnd.uniform(-1, 1), rnd.uniform(-.7, .7), rnd.uniform(-.7, .7)))
            a, b = o._cap(p, d, 1.5, R, 12.7), s.intersect(p, d)
            self.assertEqual(a is None, b is None, (R, p, d))
            if a:
                hits += 1
                self.assertAlmostEqual(a[0], b[0], places=8)
                for u, v in zip(a[1], b[1]):
                    self.assertAlmostEqual(u, v, places=8)
        self.assertGreater(hits, 500)

    def test_hyperbola_is_stigmatic(self):
        """Flat entrance, exit with k = -n²: parallel rays meet in one point (Descartes surface)."""
        n, f = o.index("N-BK7", 632.8), 25.0
        s = [(o.INF, 12.0, "N-BK7"), (-f * (n - 1), 0, None, ("ASPH", -n * n, ()))]
        self.assertEqual(o.check_stack(s, 25.0), [])
        e = [o.Stack("L", s, 25.0), o.Screen("P", 60, 60, pos=(6 + f, 0, 0))]
        src = o.Source("S", (-50, 0, 0), ID, count=101, pattern="DISC", diameter=24)
        hits = o.trace(e, [src]).hits["P"]
        self.assertEqual(len(hits), 101)
        self.assertLess(o.spot(hits)["rms"], 1e-9)
        opl = [h.opl for h in hits]
        self.assertLess(max(opl) - min(opl), 1e-9)                       # Fermat: equal optical paths
        self.assertGreater(o.spot(o.trace([o.Stack("L", [s[0], (-20.0, 0, None)], 25.0), e[1]], [src]).hits["P"])["rms"], 0.1)

    def test_polynomial_matches_conic(self):
        """The series of a parabola is the single term r²/2R."""
        a = [(40.0, 6.0, "N-BK7", ("ASPH", -1.0, ())), (o.INF, 0, None)]
        b = [(o.INF, 6.0, "N-BK7", ("ASPH", 0.0, (1 / 80.0,))), (o.INF, 0, None)]
        self.assertAlmostEqual(o.paraxial(a, 550)[0], o.paraxial(b, 550)[0])
        src = [o.Source("S", (-50, 1, 2), ID, count=21, pattern="DISC", diameter=18)]
        ra, rb = (o.trace([o.Stack("L", s, 25.4)], src).segments for s in (a, b))
        for p, q in zip(ra, rb):
            for u, v in zip(p.p1, q.p1):
                self.assertAlmostEqual(u, v, places=7)

    def test_cylinder_focuses_one_plane(self):
        s = [(51.68, 5.0, "N-BK7", ("CYL", 0.0, ())), (o.INF, 0, None)]
        for deg in (0, 90, 30):
            e = o.Stack("L", s, 25.4, rot=o.rolled(ID, deg))
            seg = o.trace([e], [o.Source("S", (-50.0, 0.05, 0.02), ID, (587.6,))]).segments[-1]
            my, mz = slopes(seg)
            c, q = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            m = -(0.05 * c + 0.02 * q) / 100.0                            # only the height in the curved direction is refracted
            self.assertAlmostEqual(my, m * c, delta=1e-6)
            self.assertAlmostEqual(mz, m * q, delta=1e-6)
        # same as a spherical lens in the curved plane
        ball = [(51.68, 5.0, "N-BK7"), (o.INF, 0, None)]
        a, b = (o.trace([o.Stack("L", t, 25.4)], [o.Source("S", (-50.0, 9.0, 0.0), ID)]).segments[-1] for t in (s, ball))
        self.assertAlmostEqual(slopes(a)[0], slopes(b)[0], places=9)

    def test_rectangular_aperture(self):
        s = [(51.68, 5.0, "N-BK7", ("CYL", 0.0, ())), (o.INF, 0, None)]
        e = o.Stack("L", s, 20.0, length=40.0)
        go = lambda y, z, a=0.0: o.trace([e], [o.Source("S", (-50.0, y, z), ID)])  # noqa: E731
        self.assertEqual(len(go(9.9, 19.9).segments), 3)
        for y, z in ((10.1, 0), (0, 20.1), (10.1, 20.1)):
            self.assertEqual(len(go(y, z).segments), 1)
        side = o.Source("S", (0.5, 30.0, 0.0), ((0, 1.0, 0), (-1.0, 0, 0), (0, 0, 1.0)))
        self.assertGreater(o.trace([e], [side]).absorbed, 0.99)           # the ground edge absorbs

    def test_energy_is_conserved(self):
        s = [(15.5, 7.6, "S-LAH64", ("ASPH", -1.35, (0, 2.36e-5, -1.1e-8))), (o.INF, 0, None)]
        rnd = random.Random(2)
        for length in (0.0, 22.0):
            e = o.Stack("L", s, 22.0, coated=False, length=length)
            for _ in range(60):
                src = o.Source("S", (-20.0, rnd.uniform(-9, 9), rnd.uniform(-9, 9)), ID, count=9, pattern="DISC",
                               half_angle=0.6)
                r = o.trace([e], [src], ghosts=True)
                self.assertAlmostEqual(r.absorbed + r.escaped + r.dropped, r.launched, places=9)

    def test_impossible_shapes_are_reported(self):
        self.assertTrue(o.check_stack([(10, 9, "N-BK7", ("CYL", 0.0, ())), (o.INF, 0, None)], 25.4))
        self.assertTrue(o.check_stack([(o.INF, 2, "N-BK7", ("ASPH", 0.0, (0.05,))), (o.INF, 0, None)], 25.4))
        self.assertEqual(o.check_stack([(10, 12, "N-BK7", ("ASPH", -1.0, ())), (o.INF, 0, None)], 25.4), [])


if __name__ == "__main__":
    unittest.main()
