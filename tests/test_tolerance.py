"""Tolerance analysis: results are compared with closed formulas."""
import math
import unittest

import test_optics  # noqa: F401  (registers the package)
from optical_table import optics as o, tolerance as t
from test_waves import WL, laser, rot, screen

ID = rot(0)


def part(elem, source=None, shift=0.0, angle=0.0):
    return t.Part(elem.name, elem, elem.rot, source, shift, angle)


def body(src):
    return o.Convex(src.name, o.box_planes(-120, 0, 20, 20), pos=src.pos, rot=src.rot)


def run(parts, trials=0, name="S", **kw):
    g = t.analyse(parts, name, trials, **kw)
    seen = []
    while True:
        try:
            seen.append(next(g))
        except StopIteration as end:
            assert not end.value.nominal.lit or seen[-1][0] == seen[-1][1], seen[-1]
            return end.value


def row(rep, name, axis):
    return next(r[3] for r in rep.rows if r[0] == name and r[1] == axis)


class Tolerance(unittest.TestCase):
    def test_mirror(self):
        """Mirror at 45°: rotation θ -> shift L·tan 2θ; shift d normal to the surface -> √2·d; forward tilt -> L·tan(..)·√2; in-plane shift has no effect."""
        src = laser(-100)
        a, d = math.radians(0.2), 0.3
        # The mirror sends the light to +Y: front face normal (-1, 1)/√2
        m = o.Mirror("M", 25.4, 6, rot=rot(-45))
        rep = run([part(body(src), src), part(m, shift=d, angle=a), part(screen(x=0, y=200, deg=90, size=60))])
        self.assertAlmostEqual(row(rep, "M", "turn").shift, 200 * math.tan(2 * a), 6)
        self.assertAlmostEqual(row(rep, "M", "tilt").shift, 200 * math.sqrt(2) * math.sin(a) * math.cos(a)
                               / (1 - math.sin(a) ** 2), 5)
        self.assertAlmostEqual(row(rep, "M", "along").shift, math.sqrt(2) * d, 9)
        for axis in ("side", "up", "roll"):
            self.assertAlmostEqual(row(rep, "M", axis).shift, 0.0, 9)

    def test_source(self):
        src = laser(-100)
        rep = run([part(body(src), src, 0.2, 0.01), part(screen(x=200))])
        self.assertAlmostEqual(row(rep, "L", "side").shift, 0.2, 9)
        self.assertAlmostEqual(row(rep, "L", "up").shift, 0.2, 9)
        self.assertAlmostEqual(row(rep, "L", "turn").shift / (300 * math.tan(0.01)), 1.0, 3)
        self.assertAlmostEqual(row(rep, "L", "tilt").shift / (300 * math.tan(0.01)), 1.0, 3)

    def test_lens_shift(self):
        """In a parallel beam a sideways shift of the lens shifts the focus by the same amount."""
        src = laser(-50, size=(1.0, 0.0))
        lens = o.Lens("F", 51.68, o.INF, 4.0, 25.4, "N-BK7")
        n = o.index("N-BK7", WL)
        rep = run([part(body(src), src), part(lens, shift=0.25), part(screen(x=51.68 / (n - 1) + 2.0 - 4.0 / n))])
        self.assertAlmostEqual(row(rep, "F", "side").shift, 0.25, 4)
        self.assertLess(row(rep, "F", "along").shift, 1e-9)

    def test_iris_power(self):
        """When a round sensor shifts sideways, the loss is the share of the Gaussian beam outside the shifted circle."""
        src = laser(-100, size=(2.0, 0.0), count=201)
        d = o.Detector("S", 2.0, 2.0, True)
        rep = run([part(body(src), src), part(d, shift=0.8)])

        def through(x0, n=400):
            w = 2.0 / 2 * math.sqrt(1 + (4 * WL * 1e-6 * 100 / (math.pi * 4)) ** 2)
            total = 0.0
            for i in range(n):
                for j in range(n):
                    y, z = (2 * i + 1) / n - 1, (2 * j + 1) / n - 1
                    if y * y + z * z <= 1:
                        total += math.exp(-2 * ((y + x0) ** 2 + z * z) / w ** 2)
            return total * (2 / n) ** 2 * 2 / (math.pi * w ** 2)
        self.assertAlmostEqual(row(rep, "S", "side").power, 1 - through(0.8) / through(0.0), delta=5e-3)

    def test_statistics(self):
        """Uniform error in one degree of freedom: |shift| is uniform, 50% -> a/2, 90% -> 0.9a. On both axes also by trials."""
        src = laser(-100, model="IDEAL", count=1)

        rep = run([part(body(src), src, 0.5), part(screen(x=100))], 4000)
        # y and z are independent: probability of |r| <= s is π·s²/(4a²) for s <= a
        a, s = 0.5, 0.4
        self.assertAlmostEqual(rep.passed("shift", s), math.pi * s * s / (4 * a * a), delta=0.025)
        self.assertAlmostEqual(rep.level("shift", 0.5), a * math.sqrt(2 / math.pi), delta=0.015)
        again = run([part(body(src), src, 0.5), part(screen(x=100))], 50)
        self.assertEqual([c.shift for c in again.trials], [c.shift for c in rep.trials[:50]])

    def test_contrast(self):
        """Tilted mirror in a Michelson: loss of contrast and light path equal those found by tilting the mirror by hand."""
        src = laser(-200)
        angle = math.radians(0.1)

        def table(extra=0.0):
            return [body(src), o.cube_splitter("BS", 25.4, "N-BK7"), o.Mirror("M1", 25.4, 6, pos=(150, 0, 0)),
                    o.Mirror("M2", 25.4, 6, pos=(0, 150, 0), rot=rot(90 + math.degrees(extra))), screen(y=-150, deg=-90)]
        parts = [part(e, src if e.name == "L" else None, 0.0, angle if e.name == "M2" else 0.0) for e in table()]
        rep = run(parts)
        self.assertGreater(rep.nominal.contrast, 0.98)
        a, b = (t.change(rep.nominal, t.measure(table(s * angle), [src], "S")) for s in (-1, 1))
        got = row(rep, "M2", "turn")
        self.assertAlmostEqual(got.contrast, max(a.contrast, b.contrast), 6)
        self.assertGreater(got.contrast, 0.0)

    def test_order_and_dark(self):
        src = laser(-100, model="IDEAL", count=1)
        parts = [part(body(src), src, 0.0, math.radians(20)), part(o.Mirror("M", 10, 6, rot=rot(-45)), shift=0.1),
                 part(screen(y=100, deg=90, size=10))]
        rep = run(parts, 60)
        self.assertEqual(rep.worst("shift")[0][0], "L")
        self.assertTrue(math.isinf(rep.worst("shift")[0][3].shift))
        self.assertEqual(rep.worst("power")[0][3].power, 1.0)
        self.assertGreater(rep.dark(), 0)
        self.assertLess(rep.passed("shift", 5.0), 1.0)
        self.assertTrue(math.isinf(rep.level("shift", 1.0)))

    def test_nothing_to_do(self):
        src = laser(-100)
        rep = run([part(body(src), src), part(screen(x=100))], 10)
        self.assertEqual((rep.rows, rep.trials), ([], []))
        rep = run([part(body(src), src, 1.0), part(screen(x=100, y=300))], 10)
        self.assertFalse(rep.nominal.lit)

    def test_rolled_lens_keeps_axes(self):
        """For a cylindrical lens turned by 90°, 'sideways' is still the horizontal direction on the table."""
        base = o.Stack("C", [(51.68, 5.0, "N-BK7", ("CYL", 0.0, ())), (0.0, 0.0, "", None)], 25.4, rot=o.rolled(ID, 90))
        p = t.Part("C", base, ID, None, 0.1)
        e, _ = t.moved(p, (0.0, 0.1, 0.0, 0.0, 0.0, 0.0))
        self.assertEqual([round(v, 12) for v in e.pos], [0.0, 0.1, 0.0])
        e, _ = t.moved(p, (0, 0, 0, 0.3, 0, 0))
        want = o.rolled(rot(math.degrees(0.3)), 90)
        for r, w in zip(e.rot, want):
            for x, y in zip(r, w):
                self.assertAlmostEqual(x, y, 12)


if __name__ == "__main__":
    unittest.main()
