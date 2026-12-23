"""Builds 24 optical systems from the literature with the add-on's components and compares the results.

Blender --background --factory-startup --python tests/literature_test.py -- [result.json] [scenes.blend]
Kind of reference: P = published number (catalog/prescription/observation), F = textbook formula.
"""
import json
import math
import os
import sys
import traceback

import bpy
from mathutils import Euler

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import optical_table as om
from optical_table import optics as o, runtime

D_LINE, F_LINE, C_LINE = 587.6, 486.1, 656.3
ROWS, OVERRIDE, SPECIAL = [], {}, set()
TABLE = None

# Media with a constant index, used only in this test
for name, n in {"n1.5": 1.5, "WATER": 4 / 3, "LAK9*": 1.69100, "SF5*": 1.67270}.items():
    o.GLASSES[name] = ["SELLMEIER", n * n - 1, 0.0]

_make = runtime.make_element


def make_element(obj, mm):
    e = _make(obj, mm)
    return OVERRIDE[obj.name](e) if obj.name in OVERRIDE else e


runtime.make_element = make_element


def row(no, system, quantity, got, want, tol, unit, kind, ref):
    ok = abs(got - want) <= tol
    ROWS.append(dict(no=no, system=system, quantity=quantity, got=got, want=want, tol=tol,
                     unit=unit, kind=kind, ref=ref, ok=ok))
    print("%s %2d %-30s %-34s %14.6f %14.6f  diff %+.2e  (limit %.1e)" % (
        "PASSED" if ok else "FAILED", no, system, quantity, got, want, got - want, tol))


class Bench:
    def __init__(self, name, wl=D_LINE):
        global TABLE
        self.sc = bpy.data.scenes.new(name)
        self.sc.unit_settings.length_unit = "MILLIMETERS"
        self.sc.view_settings.view_transform = "Standard"
        if TABLE is None:
            TABLE = om.add_component(self.sc, "TABLE", "Table")
        else:
            self.sc.collection.objects.link(TABLE)
        self.src = self.add("SOURCE", "Source", -200, wavelength=wl)

    def add(self, kind, name=None, x=0.0, y=0.0, angle=0.0, **kw):
        return om.add_component(self.sc, kind, name, x, y, angle=angle, **kw)

    def lens(self, x_front, r1, r2, ct, dia, glass="N-BK7", name="Lens", **kw):
        """Lens with its front vertex at x_front; returns the position of the back vertex."""
        special = glass not in {g[0] for g in om.GLASS_ITEMS}
        obj = self.add("LENS", name, x_front + ct / 2, shape="CUSTOM", r1=r1, r2=r2, thickness=ct,
                       diameter=dia, glass="N-BK7" if special else glass, **kw)
        a, b = r1 or o.INF, r2 or o.INF
        if special:
            SPECIAL.add(self.sc.name)
            OVERRIDE[obj.name] = lambda e: o.Lens(e.name, a, b, ct, dia, glass, e.coated, pos=e.pos, rot=e.rot)
        else:
            R1, R2, t, _ = obj.optical.lens_design()
            assert abs(t - ct) < 1e-5 and abs(1 / R1 - 1 / a) + abs(1 / R2 - 1 / b) < 1e-8, "the dimensions changed"
        return x_front + ct

    def aim(self, x=None, y=None, z=None, angle=None, wl=None):
        for i, v in enumerate((x, y, z)):
            if v is not None:
                self.src.location[i] = v / 1000
        if angle is not None:
            self.src.rotation_euler.z = math.radians(angle)
        if wl is not None:
            self.src.optical.wavelength = wl

    def run(self):
        self.sc.view_layers[0].update()
        runtime.flush(self.sc)
        return runtime.result

    def last(self, **aim):
        """Last ray segment: (start, direction)."""
        self.aim(**aim)
        s = self.run().segments[-1]
        return s.p0, o.norm(o.add(s.p1, s.p0, -1.0))

    def focus(self, y=0.2, **aim):
        """x where the ray at height y crosses the axis, and the effective focal length."""
        p, d = self.last(y=y, **aim)
        return p[0] - p[1] * d[0] / d[1], -y * d[0] / d[1]


def paraxial(surfaces, wl=D_LINE):
    """y-nu calculation, independent of the engine: (EFL, BFL). surfaces: (R, thickness, glass|None)."""
    y, u, n = 1.0, 0.0, 1.0
    for i, (R, t, glass) in enumerate(surfaces):
        m = o.index(glass, wl) if glass else 1.0
        u = (n * u - (y * (m - n) / R if R else 0.0)) / m
        n = m
        if i < len(surfaces) - 1:
            y += t * u
    return -1 / u, -y / u


# The reference value also disagrees with an independent calculation from the given surface dimensions.
SOURCE_MISMATCH = {(3, "back focus (BFL)"), (20, "effective focus"), (20, "image distance")}


def minimize(f, a, b, steps=60):
    g = (math.sqrt(5) - 1) / 2
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(steps):
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
        if b - a < 1e-5:
            break
    return (a + b) / 2, min(fc, fd)


def bisect(f, a, b, steps=45):
    fa = f(a)
    for _ in range(steps):
        m = (a + b) / 2
        fm = f(m)
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
    return (a + b) / 2


def ang(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, o.dot(u, v)))))


def systems():
    n = o.index("N-BK7", D_LINE)

    # 1 - plane-parallel plate
    b = Bench("01 Parallel plate")
    b.add("LENS", "Plate", angle=45, shape="CUSTOM", r1=0, r2=0, thickness=10, diameter=60)
    p, _ = b.last()
    t = math.radians(45)
    row(1, "Tilted glass plate", "lateral shift", abs(p[1]),
        10 * math.sin(t) * (1 - math.cos(t) / math.sqrt(n * n - math.sin(t) ** 2)), 1e-4, "mm", "F", "Snell's law")

    # 2-3 - catalog lenses
    b = Bench("02 Thorlabs LA1509")
    v = b.lens(0, 51.5, 0, 3.6, 25.4)
    x, f = b.focus()
    row(2, "Thorlabs LA1509", "effective focus (EFL)", f, 100.0, 0.5, "mm", "P", "catalog")
    row(2, "Thorlabs LA1509", "back focus (BFL)", x - v, 97.3, 0.05, "mm", "P", "catalog")
    fF, fC = b.focus(wl=F_LINE)[1], b.focus(wl=C_LINE)[1]
    b2 = Bench("03 Thorlabs LB1676")
    v = b2.lens(0, 102.4, -102.4, 3.6, 25.4)
    x, f2 = b2.focus()
    row(3, "Thorlabs LB1676", "effective focus (EFL)", f2, 100.0, 0.5, "mm", "P", "catalog")
    row(3, "Thorlabs LB1676", "back focus (BFL)", x - v, 98.8, 0.05, "mm", "P", "catalog")
    row(3, "Thorlabs LB1676", "BFL, independent calculation", x - v,
        paraxial([(102.4, 3.6, "N-BK7"), (-102.4, 0, None)])[1], 2e-3, "mm", "F", "y-nu trace")

    # 4 - color error of a single lens: Δf/f = 1/V
    row(4, "Color error of a single lens", "Δf(C-F)/f", (fC - fF) / f, 1 / 64.17, 2e-4, "", "F", "1/V, N-BK7 V=64.17")

    # 5 - spherical aberration and lens orientation (n=1.5)
    for tag, r1, r2, k in (("curved side first", 100, 0, 7 / 6), ("flat side first", 0, -100, 4.5)):
        b = Bench("05 Spherical aberration " + tag)
        b.lens(0, r1, r2, 1.25, 12, "n1.5")
        got = (b.focus(0.2)[0] - b.focus(4.0)[0]) * 200 / 16
        row(5, "Plano-convex lens", "spherical aberration, " + tag, got, k, 0.03 * k, "y²/f", "F", "3rd order, n=1.5")

    # 6 - ball lens
    b = Bench("06 Ball lens")
    v = b.lens(0, 5, -5, 10, 9.8)
    x, f = b.focus(0.02)
    row(6, "Ball lens 10 mm", "back focus (BFL)", x - v, n * 10 / (4 * (n - 1)) - 5, 1e-3, "mm", "F", "nD/4(n-1) - D/2")

    # 7 - spherical mirror, off-axis ray (exact solution)
    b = Bench("07 Concave mirror")
    b.add("MIRROR", diameter=100, mirror_radius=200, thickness=10)
    row(7, "Concave mirror R=200", "focus near the axis", -b.focus(0.2)[0], 100, 1e-3, "mm", "F", "f = R/2")
    row(7, "Concave mirror R=200", "focus at 40 mm height", -b.focus(40)[0],
        200 - 100 / math.cos(math.asin(0.2)), 1e-3, "mm", "F", "R - R/(2cosθ)")

    # 8 - astigmatism of a tilted concave mirror
    b = Bench("08 Tilted concave mirror")
    b.add("MIRROR", angle=20, diameter=50, mirror_radius=400)
    p0, d0 = b.last(y=0, z=75)
    c = math.cos(math.radians(20))
    for tag, aim, i, want in (("tangential focus", dict(y=0.1, z=75), 1, 200 * c), ("sagittal focus", dict(y=0, z=75.1), 2, 200 / c)):
        p, d = b.last(**aim)
        # distance of the closest approach to the central ray
        w, k = o.add(p, p0, -1), o.dot(d, d0)
        s = (o.dot(w, d0) - k * o.dot(w, d)) / (1 - k * k)
        row(8, "Tilted concave mirror (20°)", tag, s, want, 0.2, "mm", "F", "Coddington equations")

    # 9 - pair of mirrors at 45° (optical square / pentaprism principle)
    b = Bench("09 Optical square")
    b.add("MIRROR", "Mirror 1", 0, 0, angle=-22.5, diameter=50)
    p1, d1 = b.last()
    q = o.add(p1, d1, 100)
    # The second mirror is at 45° to the first
    m2 = b.add("MIRROR", "Mirror 2", q[0], q[1], angle=-22.5 + 135 + 180, diameter=80)
    if len(b.run().segments) != 3 or ang((1, 0, 0), b.last()[1]) < 1:
        m2.rotation_euler.z = math.radians(-22.5 + 135)
    for a in (0, 3):
        y = -200 * math.tan(math.radians(a))
        d = b.last(y=y, angle=a)[1]
        inn = (math.cos(math.radians(a)), math.sin(math.radians(a)), 0)
        assert len(runtime.result.segments) == 3
        row(9, "Pair of mirrors at 45°", "deviation, input %d°" % a, ang(inn, d), 90, 1e-3, "°", "F", "2 × 45°, independent of the input")

    # 10 - corner cube
    b = Bench("10 Corner cube")
    H = 200
    for name, pos, rot in (("Mirror X", (0, -35, H - 35), (0, 0, 0)), ("Mirror Y", (-35, 0, H - 35), (0, 0, 90)),
                           ("Mirror Z", (-35, -35, H), (0, -90, 0))):
        m = b.add("MIRROR", name, diameter=100)
        m.location = [v / 1000 for v in pos]
        m.rotation_euler = [math.radians(v) for v in rot]
    worst = 180.0
    for el, az in ((35.26, 45), (30, 40), (42, 50)):
        e, a = math.radians(el), math.radians(az)
        d = (math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))
        st = o.add((-20, -23, H - 30), d, -120)
        b.src.location = [v / 1000 for v in st]
        b.src.rotation_euler = (0, -e, a)
        res = b.run()
        refl = [i for i, ev in enumerate(res.events) if ev.action == "reflected"]
        assert len(refl) == 3, [ev.element + ev.action for ev in res.events]
        s = res.segments[3]
        worst = min(worst, ang(d, o.norm(o.add(s.p1, s.p0, -1))))
    row(10, "Corner cube (3 mirrors)", "return, worst of 3 directions", worst, 180, 1e-3, "°", "F", "retroreflection")

    # 11 - refractive index by the method of minimum deviation
    b = Bench("11 Prism spectrometer")
    P = b.add("PRISM", side=40, height=40)

    def deviation(rot):
        P.rotation_euler.z = math.radians(rot)
        d = b.last()[1]
        return ang((1, 0, 0), d) if len(runtime.result.segments) == 3 else 180.0
    for wl, want in ((D_LINE, 1.51680), (F_LINE, 1.52238), (C_LINE, 1.51432)):
        b.aim(wl=wl)
        _, dm = minimize(deviation, -25, -5)
        got = math.sin(math.radians(60 + dm) / 2) / 0.5
        row(11, "Prism spectrometer", "N-BK7 index, %.1f nm" % wl, got, want, 2e-5, "", "P", "SCHOTT catalog index")

    # 12 - critical angle
    b = Bench("12 Critical angle")
    b.add("PRISM", prism="RIGHT", side=40, height=40)

    def internal(a):
        b.last(y=-200 * math.tan(math.radians(a)), angle=a)
        return next(e for e in runtime.result.events[1:])
    a = bisect(lambda a: 1 if internal(a).action == "total internal reflection" else -1, 0, 12, 30)
    row(12, "Total reflection in a right prism", "critical angle", internal(a).angle, math.degrees(math.asin(1 / n)), 1e-3, "°", "F", "asin(1/n)")

    # 13 - Porro prism
    b = Bench("13 Porro prism")
    b.add("PRISM", prism="RIGHT", side=50, height=40, angle=139)
    b.aim(y=10)
    d = b.last()[1]
    assert sum(e.action == "total internal reflection" for e in runtime.result.events) == 2
    row(13, "Porro prism (tilted 4°)", "return angle", ang((1, 0, 0), d), 180, 1e-3, "°", "F", "two total reflections")

    # 14 - rainbow: water drop
    b = Bench("14 Rainbow")
    SPECIAL.add(b.sc.name)
    drop = b.add("LENS", "Drop", shape="CUSTOM", r1=10, r2=-10, thickness=20, diameter=19, coated=False)
    OVERRIDE[drop.name] = lambda e: o.Lens(e.name, 10, -10, 20, 19.99998, "WATER", False, pos=e.pos, rot=e.rot)
    b.sc.optical.ghosts = True

    def bow(y, branch):
        b.aim(y=y)
        res = b.run()
        ev = [e for e in res.events if e.branch == branch and e.action == "left glass"]
        for e in ev:
            for s in res.segments:
                if s.p0 == e.point and math.dist(s.p0, s.p1) > 900:
                    return ang((-1, 0, 0), o.norm(o.add(s.p1, s.p0, -1)))
        return None
    # Branch of internal reflections: 1 reflection "r", 2 reflections "rr"
    _, v1 = minimize(lambda y: -(bow(y, "r") or 0), 7.5, 9.5)
    _, v2 = minimize(lambda y: bow(y, "rr") or 180, 9.0, 9.85)
    for tag, got, obs, k in (("primary bow", -v1, 42, 1), ("secondary bow", v2, 51, 2)):
        i = math.acos(math.sqrt(((4 / 3) ** 2 - 1) / (k * k + 2 * k)))
        r = math.asin(math.sin(i) * 0.75)
        th = abs(180 - abs(math.degrees(2 * (i - r) + k * (math.pi - 2 * r))))
        row(14, "Rainbow (water, n=4/3)", tag + ", observation", got, obs, 0.5, "°", "P", "observed radius")
        row(14, "Rainbow (water, n=4/3)", tag + ", theory", got, th, 5e-3, "°", "F", "Descartes, minimum deviation")

    # 15-16 - telescopes
    for no, name, r1, ct1, f1, want in ((15, "Galilean beam expander", -50, 3, -50, 3), (16, "Keplerian telescope", 50, 4, 50, -3)):
        b = Bench("%d %s" % (no, name))
        k = n - 1
        v = b.lens(0, r1 * k, 0, ct1, 15, name="Lens 1")
        L2 = b.add("LENS", "Lens 2", 150 + f1, shape="CUSTOM", r1=0, r2=-150 * k, thickness=5, diameter=30)

        def slope(x):
            L2.location.x = x / 1000
            p, d = b.last(y=0.5)
            return d[1]
        bisect(slope, 150 + f1 - 15, 150 + f1 + 15, 30)
        p, d = b.last(y=0.5)
        row(no, name, "beam magnification", p[1] / 0.5, want, 3e-3, "×", "F", "-f2/f1")

    # 17 - 2f-2f imaging
    b = Bench("17 2f-2f imaging")
    v = b.lens(0, 102.4, -102.4, 3.6, 25.4)
    hp = v - (b.focus()[0] - 0) + f2      # the back principal plane is inside the vertex: H' = focus - f
    hp = b.focus()[0] - f2
    h = 3.6 - hp
    ob = h - 2 * f2
    lines = [b.last(x=ob, y=1.0, angle=a) for a in (0.2, -0.2)]
    (p, d), (q, e) = lines
    s = ((q[1] - p[1]) - (q[0] - p[0]) * e[1] / e[0]) / (d[1] / d[0] - e[1] / e[0])
    row(17, "2f-2f imaging", "image distance / f", (p[0] + s - hp) / f2, 2, 2e-3, "", "F", "1/s + 1/s' = 1/f")
    row(17, "2f-2f imaging", "magnification", p[1] + s * d[1] / d[0], -1, 2e-3, "×", "F", "-s'/s")

    # 18 - Huygens eyepiece
    b = Bench("18 Huygens eyepiece")
    k, c1, c2 = n - 1, 3.0, 3.0
    v = b.lens(0, 60 * k, 0, c1, 20, name="Field lens")
    b.lens(v - c1 / n + 45, 30 * k, 0, c2, 12, name="Eye lens")
    f = b.focus()[1]
    row(18, "Huygens eyepiece", "effective focus", f, 40, 0.02, "mm", "F", "2f1f2/(f1+f2)")
    row(18, "Huygens eyepiece", "Δf(C-F)/f (single lens: 0.0156)", (b.focus(wl=C_LINE)[1] - b.focus(wl=F_LINE)[1]) / f,
        0, 1e-3, "", "F", "condition d=(f1+f2)/2")

    # 19 - Cooke triplet (Geiser OE, Sasian OPTI 517)
    b = Bench("19 Cooke triplet")
    v = b.lens(0, 23.713, 7331.288, 4.831, 14, "LAK9*", "L1")
    v = b.lens(v + 5.86, -24.456, 21.896, 0.975, 11, "SF5*", "L2")
    v = b.lens(v + 4.822, 86.759, -20.4942, 3.127, 12, "LAK9*", "L3")
    x, f = b.focus(0.1)
    row(19, "Cooke triplet (Geiser)", "effective focus", f, 50, 0.5, "mm", "P", "Sasian OPTI 517, p. 7")
    row(19, "Cooke triplet (Geiser)", "back focus (BFL)", x - v, 41.10346, 0.4, "mm", "P", "Sasian OPTI 517, p. 7")

    # 20 - triplet from stock lenses
    b = Bench("20 Stock lens triplet")
    v = b.lens(0, 20.67, 0, 5.6, 17.9, name="L1")
    v = b.lens(v + 3.1109, -64.84, 0, 2, 17.2, name="L2")
    v = b.lens(v + 1.8011, 0, 19.62, 3.5, 17.1, "N-SF11", "L3")
    v = b.lens(v + 8.6343, 40.42, -40.42, 5.3, 24.9, name="L4")
    x, f = b.focus(0.1)
    row(20, "Stock lens triplet f/9", "effective focus", f, 96, 1.0, "mm", "P", "Sasian OPTI 517, p. 12")
    row(20, "Stock lens triplet f/9", "image distance", x - v, 80.07258, 0.8, "mm", "P", "Sasian OPTI 517, p. 12")
    want = paraxial([(20.67, 5.6, "N-BK7"), (0, 3.1109, None), (-64.84, 2, "N-BK7"), (0, 1.8011, None),
                     (0, 3.5, "N-SF11"), (19.62, 8.6343, None), (40.42, 5.3, "N-BK7"), (-40.42, 0, None)])
    row(20, "Stock lens triplet f/9", "effective focus, independent calculation", f, want[0], 2e-3, "mm", "F", "y-nu trace")
    row(20, "Stock lens triplet f/9", "image, independent calculation", x - v, want[1], 2e-3, "mm", "F", "y-nu trace")

    # 21 - Herriott multipass cell
    b = Bench("21 Herriott cell")
    R, A, N = 1000.0, 10.0, 10
    th = 2 * math.pi / N
    dist = R * (1 - math.cos(th))
    b.add("MIRROR", "Mirror 1", 0, 0, angle=180, diameter=18.5, mirror_radius=R)
    b.add("MIRROR", "Mirror 2", dist, 0, diameter=40, mirror_radius=R)
    b.sc.optical.max_length = 200
    sl = (A * math.cos(th) - A) / dist
    res = None
    b.last(x=-10, y=A - 10 * sl, angle=math.degrees(math.atan(sl)))
    res = runtime.result
    pts = [e.point for e in res.events if e.action == "reflected"]
    err = max(abs(p[1] - A * math.cos(i * th)) for i, p in enumerate(pts, 1))
    row(21, "Herriott cell", "number of passes", len(pts) + 1, N, 0, "", "F", "d = 2f(1-cosθ), θ=2π/N")
    row(21, "Herriott cell", "largest error of the spot positions", err, 0, 0.02, "mm", "F", "x = A·cos(iθ)")
    s = res.segments[-1]
    d = o.norm(o.add(s.p1, s.p0, -1))
    row(21, "Herriott cell", "exit position (entrance hole)", s.p0[1] - s.p0[0] * d[1] / d[0], A, 0.02, "mm", "F", "re-entrance condition")

    # 22 — Michelson
    b = Bench("22 Michelson", 632.8)
    b.add("SPLITTER")
    b.add("MIRROR", "Mirror 1", 150.1, 0)
    b.add("MIRROR", "Mirror 2", 0, 150, angle=90)
    b.add("SCREEN", "Screen M", 0, -150, angle=-90)

    def opds(name):
        v = sorted(h.opl for h in next(v for k, v in b.run().hits.items() if k.startswith(name)))
        assert len(v) == 2, v
        return v[1] - v[0]
    row(22, "Michelson", "path difference (mirror 0.1 mm)", opds("Screen M"), 0.2, 1e-4, "mm", "F", "2Δd")

    # 23 — Mach-Zehnder
    b = Bench("23 Mach-Zehnder", 632.8)
    b.add("SPLITTER", "Splitter 1")
    b.add("MIRROR", "Mirror 1", 200, 0, angle=-45)
    b.add("MIRROR", "Mirror 2", 0, 200, angle=45)
    m = {k: next(ob for ob in b.sc.objects if ob.name.startswith(k)) for k in ("Mirror 1", "Mirror 2")}
    m["Mirror 2"].rotation_euler.z = math.radians(135)
    b.add("SPLITTER", "Splitter 2", 200, 200)
    b.add("SCREEN", "Screen MZ", 350, 200)
    row(23, "Mach-Zehnder", "path difference with equal arms", opds("Screen MZ"), 0, 1e-4, "mm", "F", "symmetry")
    b.add("SPLITTER", "Glass plate", 100, 0, splitter="PLATE", split=0, thickness=5, glass="FUSED_SILICA")
    row(23, "Mach-Zehnder", "with 5 mm of silica added", opds("Screen MZ"), 5 * (1.45702 - 1), 1e-4, "mm", "P", "(n-1)t, Malitson n(632.8)=1.45702")

    # 24 - transmittance of an uncoated plate
    b = Bench("24 Fresnel plate")
    b.add("LENS", "Plate F", shape="CUSTOM", r1=0, r2=0, thickness=5, diameter=30, coated=False)
    b.add("SCREEN", "Screen F", 100)
    b.sc.optical.ghosts = True
    sp = sum(h.power for h in next(iter(b.run().hits.values())))
    row(24, "Uncoated glass plate", "transmitted power ratio", sp, 2 * n / (n * n + 1), 1e-4, "", "F", "2n/(n²+1)")


def dress():
    """Fills the scenes with beams for display after the measurement."""
    fans = {"02": 20, "03": 20, "05": 8, "06": 4, "07": 36, "08": 20, "15": 6, "16": 6, "18": 8, "19": 10, "20": 10}
    for sc in bpy.data.scenes:
        src = next((x for x in sc.objects if x.optical.kind == "SOURCE"), None)
        if not src:
            continue
        p = src.optical
        p.wavelength = 632.8
        if sc.name[:2] in fans:
            src.location.y, src.location.z = 0, 0.075
            src.rotation_euler = (0, 0, 0)
            p.pattern, p.ray_count, p.beam_diameter = "LINE", 9, fans[sc.name[:2]]
        if sc.name.startswith("14"):
            src.location.y = 0.005
            p.pattern, p.ray_count, p.beam_diameter = "LINE", 25, 9.6
        sc.optical.max_length = min(sc.optical.max_length, 300)
        sc.view_layers[0].update()
        runtime.flush(sc)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                sp = area.spaces.active
                sp.clip_start, sp.shading.type = 0.005, "MATERIAL"
                sp.shading.use_scene_lights = sp.shading.use_scene_world = False
                sp.region_3d.view_perspective = "PERSP"
                sp.region_3d.view_location = (0, 0, 0.05)
                sp.region_3d.view_distance = 0.8
                sp.region_3d.view_rotation = Euler((math.radians(45), 0, 0)).to_quaternion()


def picture(prefix, path, center, width):
    sc = next(s for s in bpy.data.scenes if s.name.startswith(prefix))
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    cam.data.type, cam.data.ortho_scale, cam.data.clip_start = "ORTHO", width / 1000, 0.01
    cam.location = (center[0] / 1000, center[1] / 1000, 0.6)
    sc.collection.objects.link(cam)
    sc.camera = cam
    lamp = bpy.data.objects.new("Light", bpy.data.lights.new("Light", "SUN"))
    lamp.data.energy = 1.5
    sc.collection.objects.link(lamp)
    radius, sc.optical.ray_radius = sc.optical.ray_radius, width / 1500
    runtime.flush(sc)
    sc.render.resolution_x, sc.render.resolution_y, sc.render.filepath = 1200, 600, path
    bpy.ops.render.render(write_still=True, scene=sc.name)
    sc.optical.ray_radius = radius


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    om.register()
    systems()
    bad = [r for r in ROWS if not r["ok"] and (r["no"], r["quantity"]) not in SOURCE_MISMATCH]
    known = sum(not r["ok"] for r in ROWS) - len(bad)
    print("RESULT: %d systems, %d comparisons, %d failed, %d reference differences" % (
        len({r["no"] for r in ROWS}), len(ROWS), len(bad), known))
    if args:
        with open(args[0], "w", encoding="utf-8") as fh:
            json.dump(ROWS, fh, ensure_ascii=False, indent=1)
    if len(args) > 1:
        dress()
        folder = os.path.dirname(os.path.abspath(args[1]))
        picture("14", os.path.join(folder, "rainbow.png"), (-15, -15), 100)
        picture("19", os.path.join(folder, "cooke-triplet.png"), (28, 0), 80)
        picture("21", os.path.join(folder, "herriott-cell.png"), (95, 0), 230)
        first = None
        for sc in list(bpy.data.scenes):
            if sc.name in SPECIAL or sc.name == "Scene":
                continue
            first = first or sc
        bpy.context.window.scene = first
        for sc in list(bpy.data.scenes):
            if sc.name in SPECIAL or sc.name == "Scene":     # those that use glasses missing from the panel
                bpy.data.scenes.remove(sc)
        bpy.data.orphans_purge(do_recursive=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args[1]), compress=True)
    sys.stdout.flush()
    os._exit(1 if bad else 0)


try:
    main()
except Exception:
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(2)
