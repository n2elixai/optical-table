"""Polarization and interference: results are compared with closed formulas."""
import cmath
import math
import unittest

import numpy as np

import test_optics  # noqa: F401  (registers the package)
from optical_table import optics as o, sources, waves

WL = 632.8
L = WL * 1e-6


def rot(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def laser(x=0.0, y=0.0, deg=0.0, **kw):
    base = dict(model="GAUSS", size=(2.0, 0.0), count=101, wavelengths=(WL,))
    return o.Source("L", (x, y, 0.0), rot(deg), **{**base, **kw})


def run(elements, src):
    res = o.trace(elements, [src], min_fraction=1e-6)
    return res, {n: waves.pattern(h, {src.name: src}) for n, h in res.hits.items()}


def screen(name="S", x=0.0, y=0.0, deg=0.0, size=60.0):
    return o.Screen(name, size, size, pos=(x, y, 0.0), rot=rot(deg))


def michelson(shift=0.0, tilt=0.0, src=None, dist=-150.0):
    return run([o.cube_splitter("BS", 25.4, "N-BK7"), o.Mirror("M1", 25.4, 6, pos=(150 + shift, 0, 0)),
                o.Mirror("M2", 25.4, 6, pos=(0, 150, 0), rot=rot(90 + tilt)), screen(y=dist, deg=-90)],
               src or laser(-200))


def mach_zehnder(shift=0.0, extra=(), src=None):
    """Square layout; the length of the arm with M2 is changed by a mirror that moves by shift along x."""
    return run([o.cube_splitter("B1", 20, "N-BK7"), o.Mirror("M1", 25.4, 6, pos=(200, 0, 0), rot=rot(-45)),
                o.Mirror("M2", 25.4, 6, pos=(0, 100 + shift, 0), rot=rot(135)),
                o.cube_splitter("B2", 20, "N-BK7", pos=(200, 100, 0)),
                screen("A", 300, 100), screen("B", 200, 200, 90), *extra], src or laser(-100))


class Polarization(unittest.TestCase):
    def power(self, elements, src):
        res = o.trace([*elements, screen(x=500)], [src])
        s = o.spot(res.hits["S"])
        return s["power"] if s else 0.0

    def test_malus(self):
        for deg in (0, 20, 45, 77, 90):
            p = self.power([o.Polar("P", 25, math.radians(deg), pos=(50, 0, 0))],
                           laser(polarization="LINEAR", size=(0.5, 0.0)))
            self.assertAlmostEqual(p, math.cos(math.radians(deg)) ** 2, 6)

    def test_unpolarized_halves(self):
        p = o.Polar("P", 25, 0.3, pos=(50, 0, 0))
        self.assertAlmostEqual(self.power([p], laser()), 0.5, 9)
        q = o.Polar("Q", 25, 0.3 + math.pi / 2, pos=(60, 0, 0))
        self.assertLess(self.power([p, q], laser()), 1e-6)
        third = o.Polar("R", 25, 0.3 + math.pi / 4, pos=(55, 0, 0))     # three-polarizer experiment: 1/8
        self.assertAlmostEqual(self.power([p, third, q], laser()), 0.125, 5)

    def state(self, elements, **kw):
        res = o.trace([*elements, screen(x=500)], [laser(**kw)])
        return o.polarization_state(res.hits["S"][0].pol)

    def test_wave_plates(self):
        half = lambda a: o.Polar("H", 25, math.radians(a), 0.5, WL, pos=(50, 0, 0))     # noqa: E731
        quarter = lambda a: o.Polar("Q", 25, math.radians(a), 0.25, WL, pos=(60, 0, 0))     # noqa: E731
        dop, angle, ell = self.state([half(20)], polarization="LINEAR")
        self.assertAlmostEqual(angle, 40, 4)
        self.assertAlmostEqual(ell, 0, 6)
        # Hecht: vertical fast axis + linear at 45° -> right circular
        self.assertAlmostEqual(self.state([quarter(90)], polarization="LINEAR", pol_angle=math.pi / 4)[2], -1, 5)
        self.assertAlmostEqual(self.state([quarter(0)], polarization="LINEAR", pol_angle=math.pi / 4)[2], 1, 5)
        self.assertAlmostEqual(self.state([], polarization="RIGHT")[2], -1, 6)
        self.assertAlmostEqual(self.state([half(10)], polarization="RIGHT")[2], 1, 5)
        self.assertLess(self.state([half(10)])[0], 1e-6)
        # At half the design wavelength a half-wave plate becomes a full-wave plate
        res = o.trace([half(30), screen(x=500)], [laser(polarization="LINEAR", wavelengths=(WL / 2,))])
        self.assertAlmostEqual(min(a := o.polarization_state(res.hits["S"][0].pol)[1], 180 - a), 0, 4)

    def test_fresnel(self):
        n = o.index("N-BK7", WL)
        rs, rp = o.amplitudes(math.cos(math.atan(n)), 1.0, n)      # Brewster
        self.assertAlmostEqual(rp, 0, 12)
        self.assertAlmostEqual(rs ** 2, ((1 - n * n) / (1 + n * n)) ** 2, 12)
        a, b = o.amplitudes(1.0, 1.0, n)
        self.assertAlmostEqual(a, -b, 12)

    def test_brewster_window(self):
        """At the Brewster angle an uncoated plate passes p light without loss and weakens s light at both faces."""
        n = o.index("N-BK7", WL)
        q = math.degrees(math.atan(n))
        plate = o.Lens("W", o.INF, o.INF, 2, 60, "N-BK7", coated=False, pos=(100, 0, 0), rot=rot(q))
        rs = ((1 - n * n) / (1 + n * n)) ** 2
        small = dict(size=(0.5, 0.0), polarization="LINEAR")
        self.assertAlmostEqual(self.power([plate], laser(**small)), 1.0, 5)
        self.assertAlmostEqual(self.power([plate], laser(pol_angle=math.pi / 2, **small)), (1 - rs) ** 2, 4)

    def test_fresnel_rhomb(self):
        """Two total reflections at 54°37' in glass with n = 1.51 give a phase difference of 90° (Born & Wolf)."""
        a, b = o.amplitudes(math.cos(math.radians(54 + 37 / 60)), 1.51, 1.0)
        self.assertAlmostEqual(abs(a), 1, 12)
        self.assertAlmostEqual(abs(math.degrees(cmath.phase(b / a))), 45, 1)

    def test_polarizing_cube(self):
        cube = o.cube_splitter("PBS", 25.4, "N-BK7", (1.0, 0.0))
        for deg in (0, 30, 90):
            res = o.trace([cube, screen("T", 100), screen("R", 0, 100, 90)],
                          [laser(-100, polarization="LINEAR", pol_angle=math.radians(deg))])
            got = [sum(h.power for h in res.hits[k]) for k in "TR"]
            self.assertAlmostEqual(got[0], math.cos(math.radians(deg)) ** 2, 4)
            self.assertAlmostEqual(got[1], math.sin(math.radians(deg)) ** 2, 4)


class Interference(unittest.TestCase):
    def test_single_beam_has_no_pattern(self):
        self.assertIsNone(run([screen(x=100)], laser())[1]["S"])

    def test_michelson_power(self):
        """With equal arms the screen is bright; dark when the mirror moves by λ/4, bright again at λ/2."""
        for k in range(9):
            p = michelson(k * L / 16)[1]["S"]
            self.assertAlmostEqual(p.power, math.cos(math.pi * k / 8) ** 2, 4)
        self.assertAlmostEqual(p.contrast, 1.0, 4)
        self.assertEqual(p.spacing, math.inf)

    def test_tilt_spacing(self):
        """Mirror tilted by θ: fringe spacing λ / (2θ)."""
        for tilt in (0.02, 0.05, 0.1):
            p = michelson(tilt=tilt)[1]["S"]
            want = L / math.sin(2 * math.radians(tilt))
            self.assertAlmostEqual(p.spacing / want, 1, delta=0.01)     # the remaining difference is the curvature of the wavefront
            row = p.rgb[p.rgb.shape[0] // 2, :, 0]              # also count the peaks in the picture
            x = np.arange(len(row)) * 2 * p.half / len(row)
            env = np.exp(-2 * ((x - p.half) / (p.half / 1.6)) ** 2)
            keep = env > 0.1
            f = np.abs(np.fft.rfft((row / env)[keep] - (row / env)[keep].mean(), 16384))
            freq = np.fft.rfftfreq(16384, x[1])[np.argmax(f)]
            self.assertAlmostEqual(1 / freq / want, 1, 1)

    def test_mach_zehnder_conserves_energy(self):
        """The sum of both outputs equals the input power at every position."""
        seen = []
        for k in range(8):
            _, p = mach_zehnder(k * L / 8)
            self.assertAlmostEqual(p["A"].power + p["B"].power, 1.0, 5)
            seen.append(p["A"].power)
        self.assertLess(min(seen), 0.01)
        self.assertGreater(max(seen), 0.99)

    def test_picture_matches_power(self):
        res, p = michelson(0.13 * L, 0.03)
        found = waves.beams(res.hits["S"], {"L": laser(-200)})
        p = p["S"]
        y = np.linspace(-6, 6, 1201)
        yy, zz = np.meshgrid(y, y)
        k = 2 * math.pi / L
        field = sum(np.sqrt(b.intensity(yy, zz)) * np.exp(1j * (k * (b.path(yy, zz) - found[0].opl) + b.gouy)) for b in found)
        self.assertAlmostEqual(float((abs(field) ** 2).sum() * (y[1] - y[0]) ** 2), p.power, 4)

    def test_wave_is_gaussian_beam(self):
        """Curvature, width and Gouy phase of a single beam match the closed formula, also after passing a focus."""
        w0, zr = 0.25, math.pi * 0.25 ** 2 / L
        res = o.trace([screen(x=700)], [laser(size=(0.5, 0.0))])
        b = waves.beams(res.hits["S"], {"L": laser(size=(0.5, 0.0))})[0]
        self.assertAlmostEqual(2 * math.sqrt(b.cov[0, 0]), w0 * math.hypot(1, 700 / zr), 5)
        self.assertAlmostEqual(b.curve[0, 0] * (700 + zr ** 2 / 700), 1, 4)
        self.assertAlmostEqual(b.gouy, -math.atan(700 / zr), 4)

        src = laser(size=(4.0, 0.0))
        lens = o.Lens("F", *o.design_lens("BICONVEX", 200, 25.4, 3, "N-BK7", WL)[:3], 25.4, "N-BK7", pos=(100, 0, 0))
        res = o.trace([lens, screen(x=900)], [src])
        b = waves.beams(res.hits["S"], {"L": src})[0]
        f = o.efl(lens.R1, lens.R2, lens.ct, o.index("N-BK7", WL))
        q = 100 - 1j * math.pi * 4 / L
        amp = 1 - 1j * (100 / (math.pi * 4 / L)) * -1               # A + B/q0, free path
        q2 = 1 / (1 / q - 1 / f)
        amp2 = amp * (1 + 800 / q2)
        got, want = b.gouy, -np.angle(amp2)
        self.assertLess(abs((got - want + math.pi) % (2 * math.pi) - math.pi), 0.03)
        self.assertLess(b.gouy, -2.8)

    def test_rings_from_unequal_arms(self):
        """With unequal arms there are concentric rings: the radius of ring m is r² = 2mλ / |K1 - K2|."""
        src = laser(-20, size=(0.05, 0.0))
        res, p = michelson(20, src=src)
        a, b = waves.beams(res.hits["S"], {"L": src})
        zr = math.pi * 0.025 ** 2 / L
        air = lambda b: 1 / (b.curve[0, 0])     # noqa: E731
        self.assertAlmostEqual(abs(air(a) - air(b)), 40, 0)
        self.assertGreater(air(a), zr)

    def test_crossed_polarizations_do_not_interfere(self):
        plate = o.Polar("H", 25, math.pi / 4, 0.5, WL, pos=(100, 0, 0))
        _, p = mach_zehnder(0, [plate], laser(-100, polarization="LINEAR"))
        self.assertLess(p["A"].contrast, 1e-6)
        self.assertAlmostEqual(p["A"].power, 0.5, 4)
        # Quantum eraser: a polarizer at 45° brings the fringes back
        eraser = o.Polar("P", 25, math.pi / 4, pos=(250, 100, 0))
        _, p = mach_zehnder(0, [plate, eraser], laser(-100, polarization="LINEAR"))
        self.assertGreater(p["A"].contrast, 0.999)

    def test_unequal_arms_contrast(self):
        """V = 2√(I1·I2)/(I1+I2); a mirror that reflects 30% instead of an ND filter."""
        res, p = run([o.cube_splitter("BS", 25.4, "N-BK7"), o.Mirror("M1", 25.4, 6, R=0.3, pos=(150, 0, 0)),
                      o.Mirror("M2", 25.4, 6, pos=(0, 150, 0), rot=rot(90)), screen(y=-150, deg=-90)], laser(-200))
        self.assertAlmostEqual(p["S"].contrast, 2 * math.sqrt(0.3) / 1.3, 5)

    def test_coherence_length(self):
        p = michelson(50, src=laser(-200, coherence=100, size=(6.0, 0.0)))[1]["S"]
        self.assertAlmostEqual(p.contrast, math.exp(-1), 3)

    def test_spectral_width(self):
        """Gaussian spectrum: visibility exp(-(π·ΔL·Δλ/λ²)²/(4 ln 2)); the sum over 7 sampled wavelengths must give this."""
        src = laser(-200, wavelengths=sources.band(WL, 5.0), count=287)
        free = []
        for shift in (0.0, 0.01, 0.02, 0.05, 0.3):
            peak = [michelson(shift + k * L / 16, src=src)[1]["S"].power for k in range(8)]
            free.append(max(peak) - min(peak))
            want = math.exp(-(math.pi * 2 * shift * 1e6 * 5.0 / WL ** 2) ** 2 / (4 * math.log(2)))
            self.assertAlmostEqual(free[-1], want, delta=0.08)
        self.assertLess(free[-1], 5e-3)

    def test_sources_do_not_interfere(self):
        a, b = laser(-100), laser(-100)
        b.name = "K"
        res = o.trace([screen(x=100)], [a, b])
        self.assertIsNone(waves.pattern(res.hits["S"], {"L": a, "K": b}))


if __name__ == "__main__":
    unittest.main()
