"""Aperture diffraction: patterns are compared with closed formulas."""
import math
import unittest

import numpy as np

import test_optics  # noqa: F401  (registers the package)
from optical_table import optics as o, waves
from test_waves import L, WL, laser, rot, screen

WIDE = (20.0, 0.0)          # beam so wide that it counts as a plane wave next to the opening
I0 = 2 / (math.pi * 100)    # 1 mW, w = 10 mm: intensity in the middle (mW/mm²)


def bessel1(x):
    t = (np.arange(400) + 0.5) * math.pi / 400
    return np.cos(t - np.multiply.outer(x, np.sin(t))).mean(axis=-1)


def run(elements, src):
    return o.trace(elements, [src], max_length=1e5, min_fraction=1e-6, diffract=waves.diffract)


def wave(elements, src=None, name="S"):
    src = src or laser(size=WIDE)
    res = run(elements, src)
    found = waves.beams(res.hits[name], {"L": src})
    return found[0], res


def iris(d, x=100.0, **kw):
    return o.Iris("I", d, 60, pos=(x, 0, 0), **kw)


def line(w, y, z=0.0):
    return w.intensity(np.array([y, y]), np.array([[z] * len(y), [z] * len(y)]) * 1.0)[0]


class Diffraction(unittest.TestCase):
    def close(self, got, want, rel):
        self.assertLess(abs(got - want), rel * abs(want), (got, want))

    def test_airy(self):
        d, z = 0.2, 1000.0
        w, _ = wave([iris(d), screen(x=1100)])
        self.assertIsInstance(w, waves.Wave)
        r = np.linspace(0.05, 14, 200)
        x = math.pi * d * r / (L * z)
        # Fraunhofer: the Fresnel number is 0.016, so the difference is a few parts per thousand
        want = I0 * (math.pi * d * d / 4 / (L * z)) ** 2 * (2 * bessel1(x) / x) ** 2
        self.assertLess(abs(line(w, r) - want).max(), 0.005 * want.max())
        self.assertLess(float(w.intensity(1.21967 * L * z / d, 0.0)), 1e-3 * want.max())

    def test_slits(self):
        for count, pitch in ((1, 0.0), (2, 0.25), (5, 0.25)):
            s, z = 0.05, 20000.0
            w, _ = wave([iris(1, form="SLIT", width=s, height=20, count=count, pitch=pitch), screen(x=20100, size=2000)])
            y = np.linspace(-400, 400, 801) + 0.1
            a, b = math.pi * s * y / (L * z), math.pi * pitch * y / (L * z)
            want = np.sinc(a / math.pi) ** 2 * (np.sin(count * b) / np.sin(b) / count if count > 1 else 1.0) ** 2
            got = line(w, y)
            self.assertLess(abs(got / got.max() - want / want.max()).max(), 0.02, count)

    def test_fresnel_zones(self):
        """On the axis behind a round opening: I = 4·I0·sin²(πN/2)."""
        d = 2.0
        for n in (0.5, 1.0, 2.0, 3.0, 4.5, 9.0):
            z = (d / 2) ** 2 / (L * n)
            w, _ = wave([iris(d), screen(x=100 + z)])
            self.assertAlmostEqual(float(w.intensity(0.0, 0.0)) / I0, 4 * math.sin(math.pi * n / 2) ** 2, delta=0.12)

    def test_poisson_spot(self):
        """The exact center of the shadow of a round obstacle is as bright as without the obstacle."""
        src = laser(size=(8.0, 0.0))
        w, _ = wave([iris(2.0, form="DISC"), screen(x=1600)], src)
        free = 2 / (math.pi * 16)
        self.close(float(w.intensity(0.0, 0.0)), free * math.exp(-2 / 16), 0.05)
        self.assertLess(float(w.intensity(0.45, 0.0)), 0.25 * free)

    def test_lens_focus(self):
        """Opening + lens: Airy spot in the focus, full width at half maximum 1.029·λf/D."""
        rows = [(math.inf, 5.0, "N-BK7", None), (-100 * (o.index("N-BK7", WL) - 1), 0.0, None, None)]
        for d in (1.0, 2.0):
            w, _ = wave([iris(d), o.Stack("M", rows, 25.0, pos=(150, 0, 0)), screen(x=152.5 + 100)])
            y = np.linspace(-0.3, 0.3, 2001)
            self.close(waves._half_width(line(w, y), y[1] - y[0]), 1.029 * L * 100 / d, 0.01)

    def test_image_of_the_opening(self):
        """2f-2f: with B = 0 in the ray matrix, a sharp inverted image of the opening appears."""
        rows = [(math.inf, 4.0, "N-BK7", None), (-50 * (o.index("N-BK7", WL) - 1), 0.0, None, None)]
        src = laser(size=(1.0, 0.0))
        w, _ = wave([iris(1, form="SLIT", width=0.4, height=0.8), o.Stack("M", rows, 25.0, pos=(199.36, 0, 0)), screen(x=301.36)], src)
        y = np.linspace(-0.6, 0.6, 1201)
        self.close(waves._half_width(line(w, y), y[1] - y[0]), 0.4, 0.05)

    def test_energy(self):
        for form, kw in (("ROUND", {}), ("SLIT", {"width": 0.3, "height": 1.0, "count": 2, "pitch": 0.6}), ("DISC", {})):
            for z in (30.0, 300.0, 3000.0):
                src = laser(size=(1.5, 0.0))
                w, res = wave([iris(1.0, form=form, **kw), screen(x=100 + z, size=400)], src)
                lo, hi = w.box(30.0)
                half = max(hi - lo) / 2
                a = (np.arange(500) + 0.5) / 250 - 1
                y, zz = np.meshgrid(*((lo + hi)[:, None] / 2 + half * a))
                self.close(w.intensity(y, zz).sum() * (half / 250) ** 2, w.opening.power, 0.03)
                self.close(sum(h.power for h in res.hits["S"]), w.opening.power, 1e-6)
                self.assertAlmostEqual(res.absorbed, 1.0, 6)            # opening + screen

    def test_power_through_pinhole(self):
        """The power through a hole so small that no ray hits it must be right, too."""
        w, _ = wave([iris(0.05), screen(x=600)], laser(size=(5.0, 0.0)))
        self.close(w.opening.power, 1 - math.exp(-2 * 0.025 ** 2 / 2.5 ** 2 * (1 - (100 * L / math.pi / 2.5 ** 2) ** 2)), 0.01)

    def test_wide_iris_changes_nothing(self):
        for d in (10.0, 5.6):
            _, res = wave([iris(d), screen(x=600)], laser())
            self.assertIsNone(res.hits["S"][5].opening)
        self.assertIsNone(waves.pattern(res.hits["S"], {"L": laser()}))

    def test_weak_clipping_joins_smoothly(self):
        """A beam that is hardly cut must give the same field (with phase) as the free Gaussian beam."""
        src = laser(-100, size=(0.5, 0.0))
        lens = [o.Lens("M", 100.0, -100.0, 4, 25, "N-BK7", pos=(300, 0, 0))]
        for x in (100.0, 350.0, 390.0, 700.0):
            for extra in ([], lens):
                if extra and x < 300:
                    continue
                free = waves.beams(run([*extra, screen(x=x)], src).hits["S"], {"L": src})[0]
                cut, _ = wave([iris(1.13, x=0.0), *extra, screen(x=x)], src)
                self.assertIsInstance(cut, waves.Wave)
                y = np.linspace(-1, 1, 21) * math.sqrt(free.cov[0, 0]) * 2
                y, z = np.meshgrid(y, y)
                a = free.flat(y, z) * np.exp(2j * math.pi / L * free.path(y, z))
                b = cut.flat(y, z) * np.exp(2j * math.pi / L * cut.path(y, z))
                self.assertLess(abs(a - b).max(), 0.06 * abs(a).max(), (x, len(extra)))

    def test_spatial_filter(self):
        """A pinhole in the focus cleans the beam: the rings of the first opening vanish behind the second hole."""
        src = laser(size=(3.0, 0.0))
        n = o.index("N-BK7", WL) - 1
        first = o.Stack("A", [(math.inf, 3.0, "N-BK7", None), (-50 * n, 0.0, None, None)], 25.0, pos=(150, 0, 0))
        second = o.Stack("B", [(math.inf, 3.0, "N-BK7", None), (-50 * n, 0.0, None, None)], 25.0, pos=(253, 0, 0), rot=rot(180))
        spot = 1.22 * L * 50 / 2.0
        ripple = {}
        for hole in (None, 2 * spot):
            els = [iris(2.0), first, second, screen(x=600)]
            if hole:
                els.append(o.Iris("P", hole, 30, pos=(201.5, 0, 0)))
            w, res = wave(els, src)
            y = np.linspace(-3, 3, 1201)
            g = line(w, y)
            ripple[hole] = int(((g[1:-1] > g[:-2]) & (g[1:-1] > g[2:]) & (g[1:-1] > 0.01 * g.max())).sum())
            if hole:
                self.close(w.opening.power / w.opening.beam.opening.power, 0.85, 0.08)       # main Airy spot: 84% + Gaussian share
        self.assertEqual(ripple[2 * spot], 1)
        self.assertGreater(ripple[None], 3)

    def test_turned_slit_and_mirror(self):
        """When the slit turns by 30°, the pattern turns, too; a mirror only changes the direction."""
        c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
        turned = ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))
        kw = dict(form="SLIT", width=0.1, height=1.0)
        flat, _ = wave([iris(1, **kw), screen(x=1100)])
        tilt, _ = wave([iris(1, rot=turned, **kw), screen(x=1100)])
        bent, _ = wave([iris(1, rot=turned, **kw), o.Mirror("M", 50, 6, pos=(600, 0, 0), rot=rot(-45)), screen(x=600, y=500, deg=90)])
        axis = np.linspace(-8, 8, 200)
        y, z = np.meshgrid(axis, axis)
        want = abs(flat.flat(c * y + s * z, -s * y + c * z)) ** 2
        self.assertLess(abs(tilt.intensity(y, z) - want).max(), 0.03 * want.max())
        self.assertLess(min(abs(bent.intensity(k * y, z) - want).max() for k in (1, -1)), 0.05 * want.max())

    def test_beam_quality_blurs(self):
        """For a beam with high M² the slit pattern is blurred by the extra angle of the beam."""
        kw = dict(form="SLIT", width=0.2, height=5.0)
        y = np.linspace(-15, 15, 1501)
        dark = {}
        for m2 in (1.0, 20.0):
            w, _ = wave([iris(1, **kw), screen(x=2100)], laser(size=(4.0, 0.0), m2=m2))
            half = np.linspace(-15, 15, 401)
            g = w.intensity(*np.meshgrid(half, half))[200]
            dark[m2] = g[np.argmin(abs(half - L * 2000 / 0.2))] / g.max()
        self.assertLess(dark[1.0], 0.02)
        self.assertGreater(dark[20.0], 0.1)

    def test_interferometer_with_iris(self):
        """With an opening in one arm of a Mach-Zehnder, the total power of both outputs is preserved."""
        for shift in (0.0, L / 8, L / 4):
            src = laser(-100, size=(1.0, 0.0))
            res = run([o.cube_splitter("B1", 20, "N-BK7"), o.Mirror("M1", 25.4, 6, pos=(200, 0, 0), rot=rot(-45)),
                       o.Mirror("M2", 25.4, 6, pos=(0, 100 + shift, 0), rot=rot(135)),
                       o.cube_splitter("B2", 20, "N-BK7", pos=(200, 100, 0)), iris(0.8),
                       screen("A", 300, 100), screen("B", 200, 200, 90)], src)
            total = sum(waves.pattern(h, {"L": src}).power for h in res.hits.values())
            self.close(total, sum(h.power for v in res.hits.values() for h in v), 0.01)

    def test_camera_and_meter(self):
        d, z = 0.2, 1000.0
        src = laser(size=WIDE)
        res = run([iris(d), screen(x=1100)], src)
        power, pic = waves.detect(res.hits["S"], [], {"L": src}, (10.0, 10.0), pixel=0.01)
        self.assertTrue(pic.diffraction)
        self.close(pic.fwhm[0], 1.029 * L * z / d, 0.02)
        ring = 1.21967 * L * z / d                          # 83.8% of the power is inside the first dark ring
        inside = waves.detect(res.hits["S"], res.hits["S"][:1], {"L": src}, (ring, ring), True)[0]
        whole = waves.beams(res.hits["S"], {"L": src})[0].opening.power
        self.close(inside / whole, 0.838, 0.02)


if __name__ == "__main__":
    unittest.main()
