"""Tests of realistic sources, beam bodies, measured curves, and the CODE V and ZIP readers."""
import io
import math
import os
import tempfile
import unittest
import zipfile

import test_optics  # noqa: F401  (registers the package)
from optical_table import codev, glasses, library, optics as o, sources, zemax

ID = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
HENE = 632.8


def wide(src, elements, z, size=400):
    """D4σ widths on a screen at the distance z."""
    res = o.trace([*elements, o.Screen("P", size, size, pos=(z, 0, 0))], [src])
    return o.spot(res.hits["P"])["wide"]


def gauss(d=0.48, d2=0.0, div=(0.0, 0.0), m2=1.0, wl=HENE, n=201, pos=(0, 0, 0)):
    return o.Source("L", pos, ID, (wl,), 1.0, count=n, model="GAUSS", size=(d, d2), spread=div, m2=m2)


class Laser(unittest.TestCase):
    def test_free_space(self):
        """w(z) = w0 √(1 + (z/zR)²)"""
        for d, m2, wl in ((0.48, 1.0, HENE), (1.0, 1.0, 1064.0), (0.8, 1.5, 532.0)):
            zr = math.pi * (d / 2) ** 2 / (m2 * wl * 1e-6)
            for z in (10.0, 500.0, 5000.0):
                for w in wide(gauss(d, m2=m2, wl=wl), [], z):
                    self.assertAlmostEqual(w, d * math.sqrt(1 + (z / zr) ** 2), 6)

    def test_datasheet_divergence(self):
        a, b = wide(gauss(3.0, 1.0, (0.002, 0.0045)), [], 2000.0)
        self.assertAlmostEqual(a, math.hypot(3.0, 2000 * 0.002), 5)
        self.assertAlmostEqual(b, math.hypot(1.0, 2000 * 0.0045), 5)

    def test_focus_spot(self):
        """Waist 4λf/(πD) behind a lens; the rays do not meet in one point (diffraction limit)."""
        f, d = 200.0, 5.0
        R1, R2, ct, _ = o.design_lens("PLANOCONVEX", f, 25.4, 5.0, "N-BK7", HENE)
        lens = o.Lens("M", R1, R2, ct, 25.4, "N-BK7", pos=(50, 0, 0))
        spots = [wide(gauss(d), [lens], 240 + i * 0.25)[0] for i in range(60)]
        self.assertAlmostEqual(min(spots) / (4 * HENE * 1e-6 * f / (math.pi * d)), 1.0, delta=0.02)

    def test_second_moments_any_count(self):
        for n in (13, 41, 201, 401):
            self.assertAlmostEqual(wide(gauss(n=n), [], 1000.0)[0], wide(gauss(n=201), [], 1000.0)[0], 9)

    def test_power_is_conserved(self):
        r = o.trace([o.cube_splitter("B", 25.4, "N-BK7", 0.3, True, pos=(100, 0, 0))], [gauss()])
        self.assertAlmostEqual(r.absorbed + r.escaped + r.dropped, 1.0)

    def test_diode_and_led(self):
        src = o.Source("D", (0, 0, 0), ID, (650.0,), 1.0, count=401, model="DIODE", spread=(math.radians(8), math.radians(30)))
        rays = list(src.rays())
        for axis, full in ((1, 8.0), (2, 30.0)):
            sigma = math.sqrt(sum(math.atan(r.dir[axis] / r.dir[0]) ** 2 for r in rays) / len(rays))
            self.assertAlmostEqual(math.degrees(sigma) * 2.3548, full, 3)
        for view in (20.0, 60.0, 120.0):            # power inside the half-intensity angle: 1 - (1/2)·cos(θ½)
            src = o.Source("E", (0, 0, 0), ID, (HENE,), 1.0, count=401, model="LED", size=(2.0, 0), spread=(math.radians(view / 2), 0))
            rays, half = list(src.rays()), math.cos(math.radians(view / 2))
            inside = sum(r.dir[0] > half for r in rays) / len(rays)
            self.assertAlmostEqual(inside, 1 - half / 2, delta=0.02)
            self.assertLessEqual(max(math.hypot(r.pos[1], r.pos[2]) for r in rays), 1.0)
            self.assertAlmostEqual(math.hypot(*(sum(r.dir[i] for r in rays) / len(rays) for i in (1, 2))), 0, delta=0.03)

    def test_center_ray_first(self):
        for model in ("GAUSS", "DIODE", "LED"):
            src = o.Source("L", (0, 0, 0), ID, (500.0, 600.0), 2.0, model=model, count=100, size=(1.0, 0), spread=(0.1, 0.1))
            rays = list(src.rays())
            self.assertAlmostEqual(sum(r.power for r in rays), 2.0)
            for r in rays:
                if r.sample == 0:
                    self.assertAlmostEqual(o.dot(r.dir, (1, 0, 0)), 1.0, 9)

    def test_ideal_unchanged(self):
        src = o.Source("L", (0, 0, 0), ID, (HENE,), 1.0, 10.0, 0.0, 7, "LINE")
        rays = list(src.rays())
        self.assertEqual((len(rays), rays[0].bundle), (7, False))


class Body(unittest.TestCase):
    def groups(self, src, elements):
        out = {}
        for s in o.trace(elements, [src]).segments:
            out.setdefault(s.key, []).append(s)
        return list(out.values())

    def test_size_and_mirror_plane(self):
        c = math.sqrt(0.5)
        mirror = o.Mirror("A", 50, 6, 0.0, 1.0, pos=(300, 0, 0), rot=((c, -c, 0), (c, c, 0), (0, 0, 1)))
        first, second = self.groups(gauss(10.0), [mirror])
        b = sources.body(first)
        for p in b["rings"][0]:
            self.assertAlmostEqual(math.hypot(p[1], p[2]), 5.0 * sources.EDGE, 3)
        for p in b["rings"][-1]:                    # the end lies on the face of the tilted mirror
            self.assertAlmostEqual(o.dot(o.add(p, (300, 0, 0), -1.0), (c, c, 0)), 0.0, 4)
        ends, starts = b["rings"][-1], sources.body(second)["rings"][0]
        for one, other in ((ends, starts), (starts, ends)):         # rounding can change the order: match with the nearest
            for p in one:
                self.assertAlmostEqual(min(math.dist(p, q) for q in other), 0.0, 3)

    def test_narrows_to_waist(self):
        R1, R2, ct, _ = o.design_lens("PLANOCONVEX", 100, 25.4, 5.0, "N-BK7", HENE)
        last = self.groups(gauss(4.0), [o.Lens("M", R1, R2, ct, 25.4, "N-BK7", pos=(50, 0, 0))])[-1]
        width = sources.body(last)["width"]
        self.assertLess(min(width), 0.03)           # thin in the focus, thick on both sides
        self.assertGreater(width[0], 1.5)
        self.assertGreater(width[-1], 1.5)

    def test_not_a_beam(self):
        wide_led = o.Source("E", (0, 0, 0), ID, (HENE,), 1.0, count=201, model="LED", size=(1, 0), spread=(math.radians(60), 0))
        self.assertIsNone(sources.body(self.groups(wide_led, [])[0]))
        small = o.Screen("P", 4, 4, pos=(100, 0, 0))    # rays past the rim form an empty ring
        found = [sources.body(g) for g in self.groups(gauss(8.0), [small]) if not g[0].target]
        self.assertEqual(found, [None])


def xlsx(rows):
    texts, body = [], ""
    for i, row in enumerate(rows, 1):
        cells = ""
        for col, v in zip("GHIJ", row):
            if isinstance(v, str):
                texts.append(v)
                cells += '<c r="%s%d" t="s"><v>%d</v></c>' % (col, i, len(texts) - 1)
            else:
                cells += '<c r="%s%d"><v>%r</v></c>' % (col, i, v)
        body += '<row r="%d">%s</row>' % (i, cells)
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/sharedStrings.xml", "<sst %s>%s</sst>" % (ns, "".join("<si><t>%s</t></si>" % t for t in texts)))
        z.writestr("xl/worksheets/sheet1.xml", "<worksheet %s><sheetData>%s</sheetData></worksheet>" % (ns, body))
    return out.getvalue()


class Curves(unittest.TestCase):
    def test_formats(self):
        want = [(400.0, 98.0), (500.5, 97.5), (600.0, 96.25)]
        for raw in (b"Wavelength (nm),Reflectance (%)\n400,98\n500.5,97.5\n600,96.25\n",
                    b"# note\n400\t98\n500.5\t97.5\n600\t96.25\n", b"nm;%R\n400;98\n500,5;97,5\n600;96,25\n",
                    b"400 98\n500.5 97.5\n600 96.25", b"600 96.25\n500.5 97.5\n400 98",
                    "0.4;98\n0.5005;97.5\n0.6;96.25".encode("utf-16"),
                    xlsx([["Wavelength", "R% AOI=0"], [400, 98], [500.5, 97.5], [600, 96.25]])):
            (_name, pts, percent), = sources.read_table(raw)
            self.assertTrue(percent)
            for (a, b), (c, d) in zip(pts, want):
                self.assertAlmostEqual(a, c, 6)
                self.assertAlmostEqual(b, d, 6)

    def test_columns(self):
        t = sources.read_table(xlsx([["Wavelength", "R 0", "R 45"], [400, 0.98, 0.9], [600, 0.96, 0.8]]))
        self.assertEqual([(n, p[-1], pc) for n, p, pc in t], [("R 0", (600.0, 0.96), False), ("R 45", (600.0, 0.8), False)])

    def test_bad_files(self):
        for raw in (b"", b"PK\x03\x04garbage", b"hello\nworld", b"1,2\n", xlsx([["a", "b"]]), os.urandom(500)):
            with self.assertRaises(sources.CurveError):
                sources.read_table(raw)

    def test_spectrum(self):
        pts = [(w, math.exp(-4 * math.log(2) * ((w - 525) / 30) ** 2)) for w in range(450, 601)]
        waves = sources.spectrum(pts, 9)
        self.assertAlmostEqual(waves[4], 525.0, 1)
        self.assertEqual(waves, tuple(sorted(waves)))
        self.assertAlmostEqual(sources.band(525, 30, 9)[0], waves[0], 0)
        self.assertEqual(sources.spectrum([(400, 0), (500, 0)]), ())

    def test_mirror_splitter_lens(self):
        src = lambda wl: o.Source("L", (0, 0, 0), ID, (wl,), 1.0)  # noqa: E731
        m = o.Mirror("A", 25, 6, 0.0, 1.0, pos=(100, 0, 0), rot=ID)
        m.curve = ("R", [(400.0, 0.5), (600.0, 0.9)])
        self.assertAlmostEqual(o.trace([m], [src(500.0)]).absorbed, 0.3)
        b = o.PlateSplitter("B", 3, 25, "N-BK7", 0.5, True, pos=(100, 0, 0))
        for curve in (("R", [(400.0, 0.1), (600.0, 0.3)]), ("T", [(400.0, 0.9), (600.0, 0.7)])):
            b.curve = curve
            powers = sorted(s.power for s in o.trace([b], [src(500.0)]).segments)
            self.assertAlmostEqual(powers[0], 0.2)
        lens = o.Lens("M", 50.0, -50.0, 5.0, 25.0, "N-BK7", pos=(100, 0, 0))
        lens.curve = ("T", [(400.0, 0.8), (600.0, 0.8)])
        r = o.trace([lens], [src(500.0)])
        self.assertAlmostEqual(r.escaped, 0.8)
        self.assertAlmostEqual(r.absorbed, 0.2)
        lens.curve = ("R", [(400.0, 0.1), (600.0, 0.1)])        # coating reflectance per surface
        self.assertAlmostEqual(o.trace([lens], [src(500.0)]).escaped, 0.81)

    def test_library_keeps_curve(self):
        part = {"format": 2, "name": "A", "kind": "MIRROR", "diameter": 25, "radius": 0, "curve": ["R", [[400, 0.9], [500, 0.8]]], "curve_name": "x"}
        self.assertEqual(library.clean(part)["curve"], ["R", [[400.0, 0.9], [500.0, 0.8]]])
        with self.assertRaises(ValueError):
            library.clean({**part, "curve": ["R", [[400, 9], [500, 0.8]]]})


SEQ = """RDM;LEN "VERSION: 11.2"
TITLE 'Test Doublet'
EPD 25.4
DIM {unit}
WL 656.3 587.6 486.1
REF 2
WTW 1 1 1
SO 0.0 0.1e14
S {r1} {t1} NSSK8_SCHOTT
  STO
  CIR {c}      ! comment; not a command
S {r2} {t2} NSF56_SCHOTT
S {r3} {b}
  CIR {c}; PIM
SI 0.0 0.0
GO
"""


def seq(unit="M", k=1.0, extra=""):
    v = {n: repr(x / k) for n, x in dict(r1=33.54, r2=-27.27, r3=-101.5, t1=8.0, t2=3.5, b=44.89, c=12.2).items()}
    return SEQ.format(unit=unit, **v).replace("  STO\n", "  STO\n" + extra)


class CodeV(unittest.TestCase):
    def test_doublet(self):
        """Published values: EFL 50.8, BFL 44.89 mm (achromat with 25.4 mm diameter)."""
        for unit, k in (("M", 1.0), ("I", 25.4), ("C", 10.0)):
            r = codev.parse(seq(unit, k))
            p, = r["parts"]
            rows = o.from_dicts(p["surfaces"])
            f, b = o.paraxial(rows, r["design_wl"])
            self.assertAlmostEqual(f, 50.80, 1)
            self.assertAlmostEqual(b, 44.89, 1)
            self.assertEqual([s["glass"] for s in p["surfaces"]], ["N-SSK8", "N-SF56", ""])
            self.assertAlmostEqual(p["diameter"], 24.4)
            self.assertEqual((r["design_wl"], p["file_paraxial"]), (587.6, True))

    def test_curvature_mode_and_asphere(self):
        text = seq(extra="  ASP\n  K -1.2; A 1e-5; B -2e-8\n").replace("RDM;", "RDM N;").replace("S 33.54 ", "S %r " % (1 / 33.54)).replace(
            "S -27.27 ", "S %r " % (-1 / 27.27)).replace("S -101.5 ", "S %r " % (-1 / 101.5))
        s = codev.parse(text)["parts"][0]["surfaces"]
        self.assertAlmostEqual(s[0]["radius"], 33.54, 6)
        self.assertEqual((s[0]["form"], s[0]["conic"], s[0]["coefs"]), ("ASPH", -1.2, [0.0, 1e-5, -2e-8]))

    def test_cylinder(self):
        s = codev.parse(seq(extra="  YTO\n  CUX 0.0\n  K 0.0\n"))["parts"][0]["surfaces"]
        self.assertEqual((s[0]["form"], s[1].get("form", "SPHERE")), ("CYL", "SPHERE"))
        with self.assertRaises(zemax.ZemaxError):
            codev.parse(seq(extra="  YTO\n  CUX 0.02\n"))

    def test_rejects(self):
        for bad in ("", "GO", seq(extra="  HOE\n"), seq(extra="  ADE 5\n"), seq().replace("DIM M", "DIM X"),
                    seq().replace("NSSK8_SCHOTT", "").replace("NSF56_SCHOTT", ""), seq().replace("S 33.54", "S 3x.54")):
            with self.assertRaises(zemax.ZemaxError):
                codev.parse(bad)

    def test_unknown_glass(self):
        r = codev.parse(seq().replace("NSSK8_SCHOTT", "MYGLASS_X"))
        self.assertIsNone(r["parts"][0]["surfaces"][0]["model"])
        r = codev.parse(seq().replace("NSSK8_SCHOTT", "517642"))
        self.assertEqual(r["parts"][0]["surfaces"][0]["model"], ["NDVD", 1.517, 64.2])

    def test_same_result_from_zip(self):
        with tempfile.TemporaryDirectory() as d:
            def make(files):
                path = os.path.join(d, "a.zip")
                with zipfile.ZipFile(path, "w") as z:
                    for name, data in files.items():
                        z.writestr(name, data)
                return path
            direct = os.path.join(d, "a.seq")
            with open(direct, "w") as fh:
                fh.write(seq())
            a, b = zemax.load(direct), zemax.load(make({"x/part.SEQ": seq(), "readme.txt": "hi"}))
            self.assertEqual(a, b)
            import test_catalog
            r = zemax.load(make({"p.ZMX": test_catalog.zmx(), "p.seq": seq()}))
            self.assertEqual((r["name"], len(r["warnings"])), ("AC254-100-A", 0))
            self.assertEqual(len(zemax.load(make({"p.zmx": test_catalog.zmx(), "q.zmx": seq()}))["warnings"]), 1)
            for files in ({"a.txt": "x"}, {"a.zmx": "0" * (zemax.LIMIT + 1)}):
                with self.assertRaises(zemax.ZemaxError):
                    zemax.load(make(files))
            path = os.path.join(d, "bad.zip")
            with open(path, "wb") as fh:
                fh.write(b"PK\x03\x04" + b"x" * 100)
            with self.assertRaises(zemax.ZemaxError):
                zemax.load(path)


class Glasses(unittest.TestCase):
    def test_catalogs(self):
        """Published nd values from every manufacturer."""
        for name, nd in (("N-SSK8", 1.61773), ("N-SF56", 1.78470), ("S-LAH64", 1.78800), ("H-K9L", 1.51680),
                         ("BSC7", 1.51680), ("L-BAL35", 1.58913), ("N-LASF9", 1.85025), ("S-FPL53", 1.43875)):
            self.assertAlmostEqual(o.index(name, 587.5618), nd, 4, name)
        self.assertGreater(len(glasses.BUILTIN), 1500)
        for name in glasses.BUILTIN:
            self.assertIsNotNone(glasses.valid_model(glasses.GLASSES[name]), name)

    def test_names(self):
        for text, want in (("NBK7", "N-BK7"), ("lbal35", "L-BAL35"), ("N-BK7", "N-BK7"), ("SF10", "SF10"), ("XYZ", None), ("", None)):
            self.assertEqual(glasses.find(text), want)
        self.assertEqual(glasses.equivalent("BAFN10"), "N-BAF10")
        self.assertIsNone(glasses.equivalent("BAF10"))

    def test_outside_range_stops_light(self):
        lens = o.Lens("M", 50.0, -50.0, 5.0, 25.0, ["SELLMEIER", 1.5, 0.09], pos=(100, 0, 0))
        r = o.trace([lens], [o.Source("L", (0, 0, 0), ID, (290.0,), 1.0)])
        self.assertTrue(r.no_index)
        self.assertEqual(r.absorbed, 1.0)


class Focus(unittest.TestCase):
    def shift(self, elements, src, x, deg=0.0):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        scr = o.Screen("S", 60, 60, pos=(x, 0.0, 0.0), rot=((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))
        return o.focus_shift(o.trace([*elements, scr], [src]).hits["S"])

    def test_gaussian_waist(self):
        """The waist is where the Gaussian beam formula says: s' = f + (s-f)·f² / ((s-f)² + zR²), wherever the screen is."""
        src = o.Source("L", (0.0, 0.0, 0.0), ID, model="GAUSS", size=(1.0, 0.0), count=201)
        R1, R2, ct, _ = o.design_lens("BICONVEX", 200, 25.4, 0.5, "N-BK7", HENE)
        lens = o.Lens("F", R1, R2, ct, 25.4, "N-BK7", pos=(300.0, 0.0, 0.0))
        f, zr = o.efl(R1, R2, ct, o.index("N-BK7", HENE)), math.pi * 0.25 / (HENE * 1e-6)
        want = 300 + f + (300 - f) * f * f / ((300 - f) ** 2 + zr ** 2)
        for x in (350.0, 480.0, 700.0):
            self.assertAlmostEqual(x + self.shift([lens], src, x)[0], want, delta=0.6)      # difference: lens thickness

    def test_tilted_screen_moves_along_beam(self):
        src = o.Source("L", (0.0, 0.0, 0.0), ID, model="GAUSS", size=(1.0, 0.0), count=201)
        lens = o.Lens("F", *o.design_lens("BICONVEX", 100, 25.4, 3, "N-BK7", HENE)[:3], 25.4, "N-BK7", pos=(50.0, 0.0, 0.0))
        flat, _ = self.shift([lens], src, 200.0)
        tilt, way = self.shift([lens], src, 200.0, 30.0)
        self.assertAlmostEqual(tilt, flat, delta=0.05)
        self.assertAlmostEqual(way[0], math.cos(math.radians(30)), 4)

    def test_parallel_rays_have_no_focus(self):
        src = o.Source("L", (0.0, 0.0, 0.0), ID, (HENE,), 1.0, 5.0, 0.0, 21, "DISC")
        self.assertIsNone(self.shift([], src, 100.0))


if __name__ == "__main__":
    unittest.main()
