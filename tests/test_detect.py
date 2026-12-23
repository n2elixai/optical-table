"""Diffraction grating, parabolic mirror, camera and power meter: results are compared with closed formulas."""
import math
import unittest

import numpy as np

import test_optics  # noqa: F401  (registers the package)
from optical_table import optics as o, waves
from test_waves import L, WL, laser, rot, screen


def way(res, k=-1):
    s = res.segments[k]
    return o.norm(o.add(s.p1, s.p0, -1.0))


def ideal(wl=WL, x=0.0, y=0.0, deg=0.0, **kw):
    return o.Source("L", (x, y, 0.0), rot(deg), (wl,), **kw)


def seen(res, name, src, elem, **kw):
    return waves.detect(res.hits[name], res.around[name], {src.name: src}, elem.sensor, elem.round, **kw)


class Gratings(unittest.TestCase):
    def test_equation(self):
        """sin β = sin α + m·λ/d; reflection and transmission gratings, several angles of incidence and orders."""
        for reflects in (True, False):
            for deg in (0, 15, -30):
                for m in (-1, 1, 2):
                    g = o.Grating("G", 50, 50, 6, 600, m, 1.0, 0.0, reflects, pos=(100, 0, 0), rot=rot(deg))
                    res = o.trace([g], [ideal()])
                    want = math.sin(math.radians(-deg)) + m * L * 600
                    if abs(want) > 1:
                        self.assertIn("G", res.no_order)
                        continue
                    d = g.dir_local(way(res))
                    self.assertAlmostEqual(d[1], want, 12)
                    self.assertEqual(d[0] < 0, reflects)
                    self.assertAlmostEqual(res.escaped, 1.0, 9)

    def test_conical(self):
        """At out-of-plane incidence the component along the lines is preserved."""
        g = o.Grating("G", 50, 50, 6, 1200, -1, 1.0)
        d = o.norm((1.0, 0.3, 0.2))
        out = g.diffract(d, -1, 500.0)
        self.assertAlmostEqual(out[2], d[2], 15)
        self.assertAlmostEqual(out[1], d[1] - 0.6, 12)
        self.assertAlmostEqual(o.dot(out, out), 1.0, 12)

    def test_littrow(self):
        a = math.degrees(math.asin(L * 1200 / 2))
        g = o.Grating("G", 50, 50, 6, 1200, -1, 1.0, pos=(100, 0, 0), rot=rot(-a))
        d = way(o.trace([g], [ideal()]))
        self.assertAlmostEqual(d[0], -1.0, 12)

    def test_power(self):
        g = o.Grating("G", 50, 50, 6, 600, 1, 0.7, 0.1, pos=(100, 0, 0))
        res = o.trace([g], [ideal()])
        self.assertAlmostEqual(res.escaped, 0.8, 12)
        self.assertAlmostEqual(res.absorbed, 0.2, 12)
        g.curve = ("R", [(400.0, 0.4), (800.0, 0.4)])
        self.assertAlmostEqual(o.trace([g], [ideal()]).escaped, 0.5, 12)

    def test_beam_width_changes(self):
        """The width of a parallel beam behind the grating changes by cos β / cos α; along the lines it stays the same."""
        a = math.radians(50)
        g = o.Grating("G", 80, 80, 6, 1200, -1, 1.0, pos=(100, 0, 0), rot=rot(-50))
        b = math.asin(math.sin(a) - L * 1200)
        d = g.dir_world((-math.cos(b), math.sin(b), 0.0))
        s = o.Screen("S", 80, 80, pos=o.add(g.pos, d, 100.0), rot=rot(math.degrees(math.atan2(d[1], d[0]))))
        w = o.spot(o.trace([g, s], [laser(size=(4.0, 0.0))]).hits["S"])["wide"]
        self.assertAlmostEqual(w[0], 4.0 * math.cos(b) / math.cos(a), 1)
        self.assertAlmostEqual(w[1], 4.0, 1)

    def test_phase(self):
        """A shift of the grating by one line spacing changes the phase between the orders -1 and +1 by 2·(2π); at a quarter spacing the pattern is inverted.

        Two transmission gratings: instead of joining the orders ±1 at a second grating, the phases are compared directly.
        """
        def shift(y, m):
            g = o.Grating("G", 50, 50, 6, 100, m, 1.0, 0.0, False, pos=(100, y, 0))
            res = o.trace([g, screen(x=200, size=80)], [laser()])
            return next(h for h in res.hits["S"] if h.sample == 0).shift
        d = 0.01
        self.assertAlmostEqual((shift(d, 1) - shift(0, 1)) / L, -1.0, 9)
        self.assertAlmostEqual((shift(d, -1) - shift(0, -1)) / L, 1.0, 9)

    def test_fringes_between_orders(self):
        """The orders 0 and 1 overlap near the grating: the fringe spacing is the line spacing."""
        class Two(o.Grating):
            def orders(self, wl):
                return [(0, 0.5), (1, 0.5)]
        src = laser(size=(4.0, 0.0), count=201)
        g = Two("G", 50, 50, 6, 10, reflects=False, pos=(100, 0, 0))
        res = o.trace([g, screen(x=110)], [src])
        p = waves.pattern(res.hits["S"], {"L": src})
        self.assertAlmostEqual(p.spacing, 0.1, 3)
        self.assertGreater(p.contrast, 0.98)

    def test_polarization_stays_transverse(self):
        g = o.Grating("G", 50, 50, 6, 1200, -1, 1.0, pos=(100, 0, 0), rot=rot(-40))
        s = o.Screen("S", 400, 400, pos=(0, 60, 0), rot=rot(120))
        hits = o.trace([g, s], [laser(polarization="LEFT")]).hits["S"]
        self.assertTrue(hits)
        for h in hits[:5]:
            self.assertLess(abs(o.dot(h.pol[0], h.dir)), 1e-9)
            self.assertAlmostEqual(sum(abs(c) ** 2 for c in h.pol[0]), 1.0, 9)


class Parabolas(unittest.TestCase):
    def test_perfect_focus(self):
        """Every ray parallel to the axis passes through the same point, with the same optical path to the focus."""
        for deg in (0, 30, 60, 90):
            m = o.Parabola("M", 25.4, 10, 100.0, math.radians(deg), pos=(300, 0, 0))
            f = m.to_world(m.focus)
            paths = []
            for y, z in ((0, 0), (10, 0), (-12, 3), (4, -11), (0, 12)):
                src = o.Source("L", (0, y, z), rot(0), (WL,))
                res = o.trace([m], [src])
                s = res.segments[1]
                d = o.norm(o.add(s.p1, s.p0, -1.0))
                t = o.dot(o.add(f, s.p0, -1.0), d)
                self.assertLess(math.dist(o.add(s.p0, d, t), f), 1e-10)
                paths.append(s.p0[0] + t)
            self.assertLess(max(paths) - min(paths), 1e-10)

    def test_centre_ray(self):
        m = o.Parabola("M", 25.4, 10, 50.8, math.radians(90), pos=(100, 0, 0))
        res = o.trace([m], [ideal()])
        d = way(res)
        self.assertAlmostEqual(d[1], 1.0, 12)
        self.assertAlmostEqual(math.dist(m.focus, (0, 0, 0)), 50.8, 12)
        self.assertAlmostEqual(m.f, 25.4, 12)               # at 90° the parent focal length is half of the reflected one

    def test_collimates(self):
        """Light from the focus returns parallel to the axis."""
        m = o.Parabola("M", 25.4, 10, 50.8, math.radians(90), pos=(0, 0, 0))
        for k in (-8, 0, 5):
            res = o.trace([m], [ideal(x=m.focus[0], y=m.focus[1], deg=-90 + k)])
            self.assertAlmostEqual(way(res)[0], -1.0, 12)

    def test_back_blocks(self):
        m = o.Parabola("M", 25.4, 10, 50.8, math.radians(90), pos=(0, 0, 0))
        self.assertAlmostEqual(o.trace([m], [ideal(x=100, deg=180)]).absorbed, 1.0, 12)

    def test_gaussian_focus(self):
        """Waist diameter in the focus 4·λ·f/(π·D)."""
        m = o.Parabola("M", 50, 10, 200.0, math.radians(90), pos=(300, 0, 0))
        s = screen(x=300, y=200, deg=90, size=20)
        got = o.spot(o.trace([m, s], [laser(size=(5.0, 0.0), count=401)]).hits["S"])["wide"]
        want = 4 * L * 200 / (math.pi * 5.0)
        for w in got:
            self.assertLess(abs(w / want - 1), 0.02)


class Detectors(unittest.TestCase):
    def measure(self, size, w, h, y=0.0, round_=False, src=None, **kw):
        src = src or laser(size=(size, 0.0), count=201)
        d = o.Detector("D", w, h, round_, pos=(100.0, y, 0.0))
        return seen(o.trace([d], [src]), "D", src, d, **kw)

    def test_power_through_round_sensor(self):
        """Round sensor in the center: P = 1 - exp(-2a²/w²); a: radius, w: 1/e² radius."""
        for a in (0.3, 0.7, 1.0, 1.6):
            p, _ = self.measure(2.0, 2 * a, 2 * a, round_=True)
            self.assertAlmostEqual(p, 1 - math.exp(-2 * a * a), delta=3e-3)

    def test_knife_edge(self):
        """If the edge of a square sensor cuts the beam in the middle, the power halves; it follows erf when shifted."""
        for x in (0.0, 0.3, -0.5):
            p, _ = self.measure(2.0, 10, 10, y=5.0 + x)
            self.assertAlmostEqual(p, 0.5 * (1 - math.erf(math.sqrt(2) * x)), delta=6e-3)

    def test_all_inside(self):
        p, _ = self.measure(2.0, 20, 20)
        self.assertAlmostEqual(p, 1.0, 9)

    def test_camera_gaussian(self):
        """Peak intensity 2P/πw², full width at half maximum w·√(2 ln 2), total power preserved."""
        for whole in (False, True):
            p, pic = self.measure(2.0, 8.0, 6.0, pixel=0.004, whole=whole)
            self.assertAlmostEqual(pic.peak, 2 / math.pi, delta=0.01)
            for w in pic.fwhm:
                self.assertAlmostEqual(w, math.sqrt(2 * math.log(2)), delta=0.02)
            self.assertAlmostEqual(pic.image.sum() * pic.cell ** 2, 1.0, delta=0.01)
            self.assertAlmostEqual(p, 1.0, 9)

    def test_spot_smaller_than_pixel(self):
        """A spot smaller than a pixel falls on a single pixel without losing power."""
        m = o.Parabola("M", 50, 10, 50.0, math.radians(90), pos=(100, 0, 0))
        src = laser(size=(10.0, 0.0), count=201)
        d = o.Detector("D", 8, 6, pos=(100.0, 50.0, 0.0), rot=rot(90))
        p, pic = seen(o.trace([m, d], [src]), "D", src, d, pixel=0.02)
        self.assertEqual(pic.image.shape, (24, 24))
        self.assertAlmostEqual(pic.image.sum() * pic.cell ** 2, 1.0, delta=0.02)

    def test_small_spots_in_wide_picture(self):
        """Two small spots far apart: the picture merges pixels, peak and width are measured on real pixels."""
        a = laser(-100, size=(0.3, 0.0))
        b = o.Source("K", (-100.0, 5.0, 0.0), rot(0), (WL,), 0.5, model="GAUSS", size=(0.3, 0.0), count=101)
        d = o.Detector("D", 12, 12, pos=(0.0, 2.5, 0.0))
        res = o.trace([d], [a, b])
        _, pic = waves.detect(res.hits["D"], res.around["D"], {"L": a, "K": b}, d.sensor, pixel=0.005)
        self.assertGreater(pic.cell, 0.005)
        want = o.spot([h for h in res.hits["D"] if h.source == "L"])["wide"][0]
        for w in pic.fwhm:
            self.assertAlmostEqual(w, want * math.sqrt(math.log(2) / 2), delta=0.003)
        self.assertAlmostEqual(pic.peak / (8 / (math.pi * want ** 2)), 1.0, delta=0.02)
        self.assertAlmostEqual(pic.image.sum() * pic.cell ** 2, 1.5, delta=0.03)

    def test_clipped_beam(self):
        """For a beam cut by an iris the picture comes from the rays: power, center and width match those of the rays."""
        src = laser(size=(4.0, 0.0), count=401)
        d = o.Detector("D", 12, 12, pos=(100.0, 0, 0))
        res = o.trace([o.Iris("I", 2.0, 30, pos=(50, 0.5, 0)), d], [src])
        s = o.spot(res.hits["D"])
        p, pic = seen(res, "D", src, d, pixel=0.01)
        self.assertAlmostEqual(p, s["power"], 9)
        n = pic.image.shape[0]
        axis = (np.arange(n) + 0.5) * pic.cell - pic.half + pic.center[0]
        col = pic.image.sum(axis=0)
        mean = (col * axis).sum() / col.sum()
        wide = 4 * math.sqrt((col * (axis - mean) ** 2).sum() / col.sum())
        self.assertAlmostEqual(mean, s["y"], delta=0.01)
        self.assertAlmostEqual(wide, s["wide"][0], delta=0.04)
        self.assertAlmostEqual(pic.image.sum() * pic.cell ** 2, s["power"], delta=0.01)

    def test_led_and_ideal(self):
        for src in (o.Source("L", (0, 0, 0), rot(0), (525.0,), model="LED", size=(1.0, 0.0), spread=(math.radians(5), 0.0), count=401),
                    ideal(), ideal(pattern="DISC", count=50, diameter=3.0)):
            d = o.Detector("D", 200, 200, pos=(100.0, 0, 0))
            res = o.trace([d], [src])
            p, pic = seen(res, "D", src, d, pixel=0.1)
            self.assertAlmostEqual(p, sum(h.power for h in res.hits["D"]), delta=0.01)
            self.assertAlmostEqual(pic.image.sum() * pic.cell ** 2, p, delta=0.02)

    def test_fringes_on_camera(self):
        """Fringe spacing and power on the camera equal those on a screen; a large pixel lowers the contrast by sinc."""
        src = laser(-200, count=201)
        parts = [o.cube_splitter("BS", 25.4, "N-BK7"), o.Mirror("M1", 25.4, 6, pos=(150, 0, 0)),
                 o.Mirror("M2", 25.4, 6, pos=(0, 150, 0), rot=rot(90.05))]
        res = o.trace([*parts, screen(y=-150, deg=-90)], [src])
        want = waves.pattern(res.hits["S"], {"L": src})
        d = o.Detector("D", 10, 10, pos=(0, -150, 0), rot=rot(-90))
        res = o.trace([*parts, d], [src])
        p, pic = seen(res, "D", src, d, pixel=0.005)
        self.assertTrue(pic.fringes)
        self.assertAlmostEqual(p, want.power, 6)
        self.assertAlmostEqual(pic.spacing, want.spacing, 9)
        self.assertAlmostEqual(pic.image.sum() * pic.cell ** 2, p, delta=0.01)

        def contrast(pixel):
            _, q = seen(res, "D", src, d, pixel=pixel)
            k = q.image.shape[0] // 2
            line = q.image[k][k - round(want.spacing / pixel):k + round(want.spacing / pixel)]
            return (line.max() - line.min()) / (line.max() + line.min())
        self.assertGreater(contrast(0.005), 0.9)
        self.assertLess(contrast(want.spacing * 0.98), 0.35)

    def test_back_and_missing(self):
        d = o.Detector("D", 5, 5, pos=(100.0, 0, 0), rot=rot(180))
        res = o.trace([d], [ideal()])
        self.assertFalse(res.hits["D"] or res.around["D"])
        self.assertEqual(waves.detect([], [], {}, d.sensor, pixel=0.01), (0.0, None))
        d = o.Detector("D", 2, 2, pos=(100.0, 6.0, 0))
        src = laser(size=(1.0, 0.0))
        p, pic = seen(o.trace([d], [src]), "D", src, d, pixel=0.01)
        self.assertEqual(p, 0.0)
        self.assertIsNone(pic)

    def test_profiler_view(self):
        _, pic = self.measure(2.0, 8.0, 6.0, pixel=0.004)
        self.assertEqual(waves.profiler(pic).shape, (240, 240, 3))


if __name__ == "__main__":
    unittest.main()
