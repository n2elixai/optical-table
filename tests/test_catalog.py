"""Tests of the glass catalog, Zemax reader, cemented lenses and library."""
import json
import math
import os
import tempfile
import unittest

import test_optics  # noqa: F401  (registers the package)
from optical_table import glasses, library, optics as o, zemax

ND_VD = {
    "N-BK7": (1.51680, 64.17), "N-SF11": (1.78472, 25.68), "N-BAF10": (1.67003, 47.11), "N-SF5": (1.67271, 32.25),
    "SF5": (1.67270, 32.21), "N-SF6": (1.80518, 25.36), "SF10": (1.72825, 28.41), "N-SF10": (1.72828, 28.53),
    "SF2": (1.64769, 33.85), "F2": (1.62004, 36.37), "N-SF8": (1.68894, 31.31), "N-LAK22": (1.65113, 55.89),
    "N-LAK9": (1.69100, 54.71), "N-BAK4": (1.56883, 55.98), "N-SK16": (1.62041, 60.32), "N-SSK5": (1.65844, 50.88),
    "N-LASF44": (1.80420, 46.50),
}

# Thorlabs achromats: radii, thicknesses, glasses, diameter, catalog focal length, design wavelength
DOUBLETS = {
    "AC254-100-A": ((62.8, -45.7, -128.2), (4.0, 2.5), ("N-BK7", "SF5"), 25.4, 100.1, 587.6),
    "AC254-050-A": ((33.3, -22.3, -291.1), (9.0, 2.5), ("N-BAF10", "N-SF10"), 25.4, 50.2, 587.6),
    "AC254-200-A": ((77.4, -87.6, 291.1), (4.0, 2.5), ("N-SSK5", "LAFN7"), 25.4, 200.2, 587.6),
    "AC254-100-B": ((66.68, -53.7, -259.41), (4.0, 1.5), ("N-LAK22", "N-SF6HT"), 25.4, 100.0, 880.0),
    "AC127-050-A": ((27.4, -22.5, -91.8), (3.5, 1.5), ("N-BK7", "SF2"), 12.7, 50.0, 587.6),
}


def surfaces(name):
    R, t, g = DOUBLETS[name][:3]
    return list(zip(R, (*t, 0.0), (*g, None)))


def zmx(name="AC254-100-A", unit="MM", k=1.0, extra="", tail="", type_="STANDARD"):
    s = surfaces(name)
    out = ["VERS 140124 258 36214", "MODE SEQ", "NAME " + name, "UNIT %s X W X CM MR CPMM" % unit, "ENPD 10",
           "WAVM 1 0.4861327 1", "WAVM 2 0.5875618 1", "WAVM 3 0.6562725 1", "PWAV 2",
           "SURF 0", "  TYPE STANDARD", "  CURV 0.0 0 0 0 0 \"\"", "  DISZ INFINITY", "  DIAM 0 0 0 0 1 \"\"",
           "SURF 1", "  STOP", "  TYPE STANDARD", "  CURV 0.0", "  DISZ %r" % (5 / k), "  DIAM 5"]
    for i, (R, t, g) in enumerate(s, 2):
        out += ["SURF %d" % i, "  TYPE " + type_, "  CURV %r 0 0 0 0 \"\"" % (k / R)]
        if g:
            out += ["  GLAS %s 0 0 1.6 40.0 0 0 0 0 0 0" % g]
        out += ["  DISZ %r" % ((t if g else 97.0) / k), "  DIAM %r 1 0 0 1 \"\"" % (12.0 / k), "  MEMA %r 0 0 0 1 \"\"" % (12.7 / k)]
        if i == 2:
            out += [extra] if extra else []
    out += [tail] if tail else []
    out += ["SURF 9", "  TYPE STANDARD", "  CURV 0.0", "  DISZ 0", "  DIAM 0.1"]
    return "\r\n".join(out)


class Catalog(unittest.TestCase):
    def test_builtin_glasses(self):
        for g, (nd, vd) in ND_VD.items():
            self.assertAlmostEqual(o.index(g, 587.5618), nd, delta=1.1e-5, msg=g)
            self.assertAlmostEqual(glasses.abbe(g), vd, delta=0.012, msg=g)

    def test_other_names_of_fused_silica(self):
        for name in ("SILICA", "silica", "F_SILICA"):
            self.assertEqual(glasses.find(name), "FUSED_SILICA")

    def test_ndvd_model(self):
        m = ["NDVD", 1.5168, 64.17]
        self.assertAlmostEqual(glasses.abbe(m), 64.17, places=6)
        self.assertAlmostEqual(o.index(m, 632.8), o.index("N-BK7", 632.8), delta=2e-4)

    def test_agf(self):
        c = glasses.GLASSES["N-BK7"][1:]
        text = ("CC test\nNM N-TEST 2 517642.251 1.5168 64.17 0 1\nCD %s 0 0\n"
                "NM OLD 1 1 1.5 60\nCD 2.2718929 -1.0108077e-2 1.0592509e-2 2.0816965e-4 -7.6472538e-6 4.9240991e-7\n"
                "NM ODD 9 1 1.5 60\nCD 1 2 3\nNM BAD 2 x\nCD a b") % " ".join(map(repr, c))
        got, skipped = glasses.parse_agf(text)
        self.assertAlmostEqual(o.index(got["N-TEST"], 587.6), 1.5168, delta=1e-5)
        self.assertAlmostEqual(o.index(got["OLD"], 587.6), 1.5168, delta=2e-5)   # old BK7, Schott formula
        self.assertEqual((len(got), skipped), (2, 2))

    def test_thorlabs_doublets_focal(self):
        for name, d in DOUBLETS.items():
            self.assertEqual(o.check_stack(surfaces(name), d[3]), [], name)
            f = o.paraxial(surfaces(name), d[5])[0]
            self.assertAlmostEqual(f / d[4], 1, delta=0.005, msg="%s %.3f" % (name, f))

    def test_stack_trace_matches_paraxial(self):
        for name, d in DOUBLETS.items():
            s = surfaces(name)
            e = o.Stack(name, s, d[3])
            for flip in (False, True):
                if flip:
                    s2 = [(-s[2][0], s[1][1], s[1][2]), (-s[1][0], s[0][1], s[0][2]), (-s[0][0], 0, None)]
                    e = o.Stack(name, s, d[3], rot=((-1.0, 0, 0), (0, -1.0, 0), (0, 0, 1.0)))
                else:
                    s2 = s
                seg = o.trace([e], [o.Source("S", (-50.0, 0.01, 0.0), test_optics.ID, (d[5],))]).segments[-1]
                v = o.norm(o.add(seg.p1, seg.p0, -1))
                bfl = seg.p0[0] - 0.01 * 0 - seg.p0[1] * v[0] / v[1] - (s[0][1] + s[1][1]) / 2
                self.assertAlmostEqual(bfl, o.paraxial(s2, d[5])[1], delta=2e-3, msg=name)

    def test_doublet_is_achromatic(self):
        s = surfaces("AC254-100-A")
        f = [o.paraxial(s, w)[0] for w in (486.1, 656.3)]
        n = [o.index("N-BK7", w) for w in (486.1, 587.6, 656.3)]
        singlet = (n[0] - n[2]) / (n[1] - 1)                          # single N-BK7 lens: 1/V
        self.assertLess(abs(f[1] - f[0]) / 100, singlet / 10)

    def test_two_surface_stack_equals_lens(self):
        a = o.Lens("L", 51.5, o.INF, 3.6, 25.4, "N-BK7", coated=False)
        b = o.Stack("L", [(51.5, 3.6, "N-BK7"), (o.INF, 0, None)], 25.4, coated=False)
        src = [o.Source("S", (-50.0, 1.0, 0.0), test_optics.ID, count=9, pattern="DISC", diameter=20)]
        ra, rb = (o.trace([e], src, ghosts=True) for e in (a, b))
        self.assertEqual([s.p1 for s in ra.segments], [s.p1 for s in rb.segments])
        self.assertAlmostEqual(rb.absorbed + rb.escaped + rb.dropped, rb.launched, places=9)

    def test_best_focus(self):
        s = surfaces("AC254-100-A")
        small = o.best_focus(s, 25.4, 0.2, [(587.6, 1.0)])
        self.assertAlmostEqual(small, o.paraxial(s, 587.6)[1], delta=1e-3)
        wide = o.best_focus(s, 25.4, 22.86, [(486.1, 1.0), (587.6, 1.0), (656.3, 1.0)])
        self.assertLess(wide, small)                                  # spherical aberration shortens the focus

    def test_check_stack(self):
        self.assertTrue(o.check_stack([(20, 1, "N-BK7"), (-20, 0, None)], 25.4))
        self.assertTrue(o.check_stack([(10, 5, "N-BK7"), (o.INF, 0, None)], 25.4))


class Zemax(unittest.TestCase):
    def test_doublet(self):
        r = zemax.parse(zmx())
        self.assertEqual((r["name"], len(r["parts"]), r["warnings"]), ("AC254-100-A", 1, []))
        self.assertAlmostEqual(r["design_wl"], 587.5618)
        p = r["parts"][0]
        self.assertAlmostEqual(p["diameter"], 25.4)
        for got, (R, t, g) in zip(p["surfaces"], surfaces("AC254-100-A")):
            self.assertAlmostEqual(got["radius"], R)
            self.assertAlmostEqual(got["thickness"], t)
            self.assertEqual(got["glass"], g or "")

    def test_vendor_style_file(self):
        """Format seen in real manufacturer files: long NAME, part number in COMM, nd/Vd = 0."""
        t = zmx().replace("NAME AC254-100-A", "NAME AC254-100-A AC254-100-A POSITIVE VISIBLE ACHROMATS: Infinite 100")
        t = t.replace("1.6 40.0", "0 0").replace("SURF 2\r\n", "SURF 2\r\n  COMM AC254-100-A\r\n  COAT THORA\r\n")
        r = zemax.parse(t)
        self.assertEqual((r["name"], r["warnings"]), ("AC254-100-A", []))
        self.assertAlmostEqual(r["parts"][0]["file_bfl"], 97.0)

    def test_inch_and_encodings(self):
        text = zmx(unit="IN", k=25.4)
        with tempfile.TemporaryDirectory() as d:
            for enc in ("utf-16", "utf-16-le", "utf-8", "cp1252"):
                path = os.path.join(d, "a.zmx")
                with open(path, "wb") as fh:
                    fh.write(text.encode(enc))
                p = zemax.load(path)["parts"][0]
                self.assertAlmostEqual(p["surfaces"][0]["radius"], 62.8)
                self.assertAlmostEqual(p["diameter"], 25.4)

    def test_refuses_what_it_cannot_model(self):
        for kw in ({"type_": "ODDASPHE"}, {"type_": "TOROIDAL", "extra": "  PARM 1 50"},
                   {"type_": "TOROIDAL", "extra": "  XDAT 1 3"}, {"type_": "EVENASPH", "extra": "  PARM 2 x"},
                   {"tail": "SURF 8\n  TYPE COORDBRK\n  DISZ 0"}, {"extra": "  DISZ abc"}, {"extra": "  DISZ -3"}):
            with self.assertRaises(zemax.ZemaxError, msg=str(kw)):
                zemax.parse(zmx(**kw))
        for bad in ("", "hello", "SURF 0\n CURV 0\n DISZ 1"):
            with self.assertRaises(zemax.ZemaxError):
                zemax.parse(bad)

    def test_aspheric_and_cylindrical(self):
        s = zemax.parse(zmx(type_="EVENASPH", extra="  PARM 2 1e-5\n  PARM 4 -2e-9\n  CONI -0.6"))["parts"][0]["surfaces"]
        self.assertEqual((s[0]["form"], s[0]["conic"], s[0]["coefs"]), ("ASPH", -0.6, [0.0, 1e-5, 0.0, -2e-9]))
        self.assertNotIn("form", s[1])                       # EVENASPH without terms is a sphere
        s = zemax.parse(zmx(type_="TOROIDAL", extra="  PARM 3 1e-5\n  SQAP 16 15 0"))["parts"][0]
        self.assertEqual((s["diameter"], s["length"]), (30, 32))
        self.assertEqual((s["surfaces"][0]["form"], s["surfaces"][0]["coefs"]), ("CYL", [0.0, 1e-5]))
        # in an inch file the r^4 coefficient is converted with 25.4^-3
        s = zemax.parse(zmx(unit="IN", k=25.4, type_="EVENASPH", extra="  PARM 2 1.0"))["parts"][0]["surfaces"]
        self.assertAlmostEqual(s[0]["coefs"][1], 25.4 ** -3)
        with self.assertRaises(zemax.ZemaxError):            # no parabolic mirrors yet
            zemax.parse("SURF 0\n DISZ INFINITY\nSURF 1\n CURV -0.01\n CONI -1\n GLAS MIRROR\n DIAM 10\n DISZ -50")

    def test_placeholder_index_is_not_used(self):
        for flag, want in (("0", None), ("1", ["NDVD", 1.5, 40.0])):
            r = zemax.parse(zmx().replace("GLAS SF5 0 0 1.6 40.0", "GLAS XYZ %s 0 1.5 4.0E+1" % flag))
            self.assertEqual(r["parts"][0]["surfaces"][1]["model"], want)

    def test_cover_window(self):
        win = "SURF 6\n CURV 0\n GLAS BK7 0 0 0 0\n DISZ 0.25\n DIAM 1\nSURF 7\n CURV 0\n DISZ 1.5\n DIAM 1"
        r = zemax.parse(zmx(tail=win))
        self.assertEqual((len(r["parts"]), len(r["warnings"])), (1, 1))
        p = r["parts"][0]
        self.assertEqual((len(p["file_rows"]), p["file_rows"][2]["thickness"]), (5, 97.0))
        self.assertAlmostEqual(p["file_bfl"], 1.5)

    def test_unknown_glass_uses_file_index(self):
        r = zemax.parse(zmx().replace("GLAS SF5 0 0 1.6 40.0", "GLAS QQ-ZF2 0 0 1.6727 32.17"))
        self.assertEqual(r["parts"][0]["surfaces"][1]["model"], ["NDVD", 1.6727, 32.17])
        self.assertEqual(len(r["warnings"]), 1)
        r = zemax.parse(zmx().replace("GLAS SF5 0 0 1.6 40.0", "GLAS QQ-ZF2 0 0 0 0"))
        self.assertIsNone(r["parts"][0]["surfaces"][1]["model"])

    def test_groups_and_mirror(self):
        tail = ("SURF 6\n CURV 0.02\n GLAS N-BK7 0 0 1.5 64\n DISZ 3\n DIAM 10\nSURF 7\n CURV 0\n DISZ 20\n DIAM 10\n"
                "SURF 8\n CURV -0.005\n GLAS MIRROR 0 0 0 0\n DISZ -50\n DIAM 15")
        p = zemax.parse(zmx(tail=tail))["parts"]
        self.assertEqual([q["kind"] for q in p], ["LENS", "LENS", "MIRROR"])
        self.assertAlmostEqual(p[1]["offset"], 6.5 + 97)
        self.assertAlmostEqual(p[2]["offset"], 6.5 + 97 + 3 + 20)
        self.assertAlmostEqual(p[2]["radius"], 200)       # concave = plus


class Library(unittest.TestCase):
    def test_roundtrip_and_no_overwrite(self):
        part = zemax.parse(zmx())["parts"][0]
        part.update(name="AC254/100 A", catalog_efl=100.1)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(library.save(d, part), "AC254/100 A")
            self.assertEqual(library.save(d, part), "AC254/100 A (2)")
            with open(os.path.join(d, "broken.json"), "w") as fh:
                fh.write("{\"format\": 1}")
            got = library.items(d)
            self.assertEqual(len(got), 2)
            self.assertEqual(next(iter(got.values()))["surfaces"][0]["model"], glasses.GLASSES["N-BK7"])

    def test_keeps_surface_form(self):
        part = zemax.parse(zmx(type_="TOROIDAL", extra="  CONI -1\n  PARM 3 1e-5\n  SQAP 16 15 0"))["parts"][0]
        part["name"] = "remove"
        with tempfile.TemporaryDirectory() as d:
            library.save(d, part)
            got = library.items(d)["remove.json"]
        self.assertEqual((got["format"], got["length"]), (2, 32))      # old versions must not take it for a sphere
        self.assertEqual(o.from_dicts(got["surfaces"]), o.from_dicts(part["surfaces"]))
        for bad in ({"form": "XX"}, {"form": "ASPH", "coefs": [math.inf]}, {"form": "CYL", "coefs": [0] * 11}):
            with self.assertRaises(ValueError):
                library.clean({**got, "surfaces": [{**got["surfaces"][0], **bad}, got["surfaces"][1]]})

    def test_rejects_bad_numbers(self):
        part = {"format": 1, "name": "x", "kind": "LENS", "diameter": math.nan, "surfaces": []}
        for d in (math.nan, -1, "a"):
            with self.assertRaises(ValueError):
                library.clean({**part, "diameter": d})
        json.dumps(part)


if __name__ == "__main__":
    unittest.main()
