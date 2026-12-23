"""Optical ray tracing engine. Does not depend on Blender.

Units: length mm, wavelength nm, power mW, angle radians.
Local axes: light reaches every component traveling along its local +X direction.
Sign of the radius of curvature (lens): R > 0 if the center is on the +X side. Flat surface: inf.
The medium is air (n = 1); catalog glass indices are relative to air already.
"""
import cmath
import math
from dataclasses import dataclass, field, replace

from . import sources
from .i18n import tr
from .glasses import GLASSES, index  # noqa: F401  (index and GLASSES are also used from here)

EPS = 1e-6
INF = math.inf

# --- vectors ---------------------------------------------------------------


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def add(a, b, s=1.0):
    """a + s*b"""
    return (a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2])


def norm(a):
    length = math.sqrt(dot(a, a))
    return (a[0] / length, a[1] / length, a[2] / length)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def reflect(d, n):
    return norm(add(d, n, -2.0 * dot(d, n)))


def refract(d, n, n1, n2):
    """Snell's law. n faces the incoming ray (d·n < 0). None at total internal reflection."""
    r = n1 / n2
    c = -dot(d, n)
    k = 1.0 - r * r * (1.0 - c * c)
    if k <= 0.0:
        return None
    return norm(add((d[0] * r, d[1] * r, d[2] * r), n, r * c - math.sqrt(k)))


# --- polarization ------------------------------------------------------------
# The field has the form exp(i(k·x - ωt)). pol of a ray is one or two complex 3D fields: one for polarized light,
# two orthogonal fields that do not interfere for unpolarized light. Their mean power is 1; the real power is in Ray.power.

def amplitudes(cos_i, n1, n2):
    """Fresnel reflection amplitudes (rs, rp); complex numbers of magnitude one at total internal reflection."""
    s2 = (n1 / n2) ** 2 * (1.0 - cos_i * cos_i)
    cos_t = math.sqrt(1.0 - s2) if s2 < 1.0 else 1j * math.sqrt(s2 - 1.0)
    return ((n1 * cos_i - n2 * cos_t) / (n1 * cos_i + n2 * cos_t),
            (n2 * cos_i - n1 * cos_t) / (n2 * cos_i + n1 * cos_t))


def fresnel(cos_i, n1, n2):
    """Reflectance for unpolarized light."""
    rs, rp = amplitudes(cos_i, n1, n2)
    return 0.5 * (abs(rs) ** 2 + abs(rp) ** 2)


def turn(a, b):
    """Rotation that turns the unit direction a into b by the shortest way (for real and complex vectors)."""
    w, k = cross(a, b), 1.0 / (1.0 + dot(a, b))

    def move(v):
        c = cross(w, v)
        e = cross(w, c)
        return (v[0] + c[0] + k * e[0], v[1] + c[1] + k * e[1], v[2] + c[2] + k * e[2])
    return move


def across(d, n):
    """Unit vector perpendicular to the plane of incidence (s direction); at normal incidence any direction perpendicular to the ray."""
    s = cross(d, n)
    if dot(s, s) < 1e-18:
        s = cross(d, (0.0, 0.0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0))
    return norm(s)


def project(pol, u0, v0, u1, v1, au, av):
    """Multiplies the u0 and v0 components of the field by au, av and moves them to the directions u1, v1: (power ratio, new pol)."""
    parts = [(au * dot(e, u0), av * dot(e, v0)) for e in pol]
    w = sum(abs(a) ** 2 + abs(b) ** 2 for a, b in parts) / len(pol)
    if w < 1e-30:
        return 0.0, pol
    k = 1.0 / math.sqrt(w)
    return w, tuple((k * (a * u1[0] + b * v1[0]), k * (a * u1[1] + b * v1[1]), k * (a * u1[2] + b * v1[2]))
                    for a, b in parts)


def stokes(pol):
    """(S0, S1, S2, S3) for a field that travels along local +X; S3 > 0 is left circular."""
    s = [0.0] * 4
    for e in pol:
        y, z, c = abs(e[1]) ** 2, abs(e[2]) ** 2, e[1].conjugate() * e[2]
        for i, v in enumerate((y + z, y - z, 2 * c.real, 2 * c.imag)):
            s[i] += v / len(pol)
    return tuple(s)


def polarization_state(pol):
    """(degree of polarization 0..1, angle to the horizontal 0..180°, axis ratio -1..1; +1 left circular)"""
    s0, s1, s2, s3 = stokes(pol)
    p = math.sqrt(s1 * s1 + s2 * s2 + s3 * s3)
    if p < 1e-9 * s0:
        return 0.0, 0.0, 0.0
    return (min(p / s0, 1.0), math.degrees(0.5 * math.atan2(s2, s1)) % 180.0,
            math.tan(0.5 * math.asin(min(max(s3 / p, -1.0), 1.0))))


# --- lens design ---------------------------------------------------------------

MIN_EDGE = 1.0


def sag(R, r):
    """Offset of the surface along x at the distance r from its vertex."""
    if math.isinf(R):
        return 0.0
    return R - math.copysign(math.sqrt(max(R * R - r * r, 0.0)), R)


# Surface row: (R, thickness to the next surface, glass | None[, form]).
# form: None = spherical/flat, or (type, conic constant, (a1, a2, ...)):
#   z(u) = c·u / (1 + √(1 - (1+k)·c²·u)) + a1·u + a2·u² + ...
#   "ASPH": u = y² + z²  (same as Zemax EVENASPH);  "CYL": u = y², curved along local Y only.

def form_of(row):
    return row[3] if len(row) > 3 else None


def from_dicts(rows):
    """Converts Zemax/library records to surface rows (radius 0 = flat)."""
    return [(r["radius"] or INF, r["thickness"], r["model"],
             (r["form"], r.get("conic", 0.0), tuple(r.get("coefs", ()))) if r.get("form", "SPHERE") != "SPHERE" else None)
            for r in rows]


def profile(R, form, u):
    """(sag, dsag/du); None if the surface is not defined at this distance."""
    k, coefs = (form[1], form[2]) if form else (0.0, ())
    c = 0.0 if math.isinf(R) else 1.0 / R
    q = 1.0 - (1.0 + k) * c * c * u
    if q <= 0.0:
        return None
    q = math.sqrt(q)
    s, ds, p = c * u / (1.0 + q), c / (2.0 * q), 1.0
    for i, a in enumerate(coefs, 1):
        ds += i * a * p
        p *= u
        s += a * p
    return s, ds


def sag_at(R, form, y, z):
    r = profile(R, form, y * y if form and form[0] == "CYL" else y * y + z * z)
    return None if r is None else r[0]


def outline(diameter, length=0.0, seg=48):
    """Outline of the lens [(y, z)]. length > 0: rectangle with diameter along Y and length along Z."""
    h = diameter / 2.0
    if length <= 0.0:
        return [(h * math.cos(2 * math.pi * i / seg), h * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
    w, m, out = length / 2.0, seg // 4, []
    for i in range(m):
        out.append((h, -w + 2 * w * i / m))
    for i in range(m):
        out.append((h - 2 * h * i / m, w))
    for i in range(m):
        out.append((-h, w - 2 * w * i / m))
    for i in range(m):
        out.append((-h + 2 * h * i / m, -w))
    return out


def efl(R1, R2, d, n):
    """Effective focal length of a thick lens."""
    p = (n - 1.0) * (1.0 / R1 - 1.0 / R2 + (n - 1.0) * d / (n * R1 * R2))
    return INF if abs(p) < 1e-12 else 1.0 / p


def design_lens(shape, focal, diameter, thickness, glass, design_wl=587.56,
                R1=INF, R2=INF):
    """Returns (R1, R2, thickness, warnings); corrects dimensions that cannot be made."""
    n = index(glass, design_wl)
    sd = diameter / 2.0
    rmin = sd * 1.02
    warnings = []
    focal = abs(focal)

    def radii(ct):
        if shape == "BICONVEX":
            R = focal * (n - 1) * (1 + math.sqrt(max(1 - ct / (n * focal), 0.0)))
            return R, -R
        if shape == "BICONCAVE":
            R = focal * (n - 1) * (1 + math.sqrt(1 + ct / (n * focal)))
            return -R, R
        if shape == "PLANOCONVEX":
            return focal * (n - 1), INF
        if shape == "PLANOCONCAVE":
            return -focal * (n - 1), INF
        return R1, R2

    def limit(R):
        return math.copysign(rmin, R) if abs(R) < rmin else R

    ct = thickness
    for _ in range(20):
        raw = radii(ct)
        a, b = limit(raw[0]), limit(raw[1])
        need = MIN_EDGE + sag(a, sd) - sag(b, sd)
        # The center, too, must stay at least MIN_EDGE thick.
        new = max(thickness, need, MIN_EDGE)
        if abs(new - ct) < 1e-10:
            break
        ct = new
    if (a, b) != raw:
        warnings.append(tr("Radius too small for this diameter; it was limited"))
    if ct > thickness + 1e-6:
        warnings.append(tr("Center thickness increased to %.2f mm", ct))
    return a, b, ct, warnings


def paraxial(surfaces, wavelength):
    """(effective focal length, back focal length) of surface rows; for cylinders in the plane that focuses.

    The thickness of the last surface is not used.
    """
    y, u, n = 1.0, 0.0, 1.0
    for i, row in enumerate(surfaces):
        R, t, glass = row[:3]
        form = form_of(row)
        curv = 1.0 / R + (2.0 * form[2][0] if form and form[2] else 0.0)
        m = index(glass, wavelength) if glass else 1.0
        u = (n * u - y * (m - n) * curv) / m
        n = m
        if i < len(surfaces) - 1:
            y += t * u
    return (INF, INF) if abs(u) < 1e-12 else (-1.0 / u, -y / u)


def check_stack(surfaces, diameter, length=0.0):
    """Can the stack be made with these dimensions? Returns error texts."""
    points = [(y * f / 10.0, z * f / 10.0) for y, z in outline(diameter, length, 16) for f in range(11)]
    sags = [[sag_at(s[0], form_of(s), y, z) for y, z in points] for s in surfaces]
    errors = []
    for i, (row, here) in enumerate(zip(surfaces, sags), 1):
        if None in here:
            errors.append(tr("Surface %d: radius too small for this diameter", i))
        elif i < len(surfaces) and None not in sags[i]:
            t = row[1]
            if t <= 0.0 or min(t + b - a for a, b in zip(here, sags[i])) < -1e-9:
                errors.append(tr("Surfaces %d and %d intersect inside the aperture", i, i + 1))
    return errors


# --- surfaces and components ---------------------------------------------------

@dataclass
class Hit:
    t: float
    normal: tuple            # local; for REFRACT it points out of the solid
    kind: str                # REFRACT | MIRROR | SPLIT | POLAR | GRATING | ABSORB
    R: float = 0.0           # reflectance of MIRROR/SPLIT; (Rs, Rp) for a polarizing splitter
    coated: bool = True      # REFRACT: anti-reflection coating
    interface: bool = True   # SPLIT: is this an air/glass boundary? (False = coating inside a cube)
    media: tuple = None      # REFRACT: medium (behind, in front of) the normal; None = air


def _plane_x(o, d, x):
    if abs(d[0]) < 1e-15:
        return None
    t = (x - o[0]) / d[0]
    return t if t > EPS else None


def _cap(o, d, xv, R, sd):
    """Spherical (or flat) surface with its vertex at xv: (t, normal)."""
    if math.isinf(R):
        t = _plane_x(o, d, xv)
        if t is None:
            return None
        p = add(o, d, t)
        return (t, (1.0, 0.0, 0.0)) if p[1] ** 2 + p[2] ** 2 <= sd * sd else None
    xc = xv + R
    oc = (o[0] - xc, o[1], o[2])
    b = dot(oc, d)
    disc = b * b - (dot(oc, oc) - R * R)
    if disc < 0.0:
        return None
    q = math.sqrt(disc)
    for t in (-b - q, -b + q):
        if t <= EPS:
            continue
        p = add(o, d, t)
        if (p[0] - xc) * R < 0.0 and p[1] ** 2 + p[2] ** 2 <= sd * sd:
            s = -1.0 / R
            return t, ((p[0] - xc) * s, p[1] * s, p[2] * s)   # faces +X
    return None


class Surface:
    """Aspheric/cylindrical surface: the intersection is solved numerically to about 1e-12 mm."""

    def __init__(self, x, R, form, diameter, length=0.0):
        self.x, self.R, self.form, self.cyl = x, R, form, form[0] == "CYL"
        self.hy, self.hz, self.rect = diameter / 2.0, length / 2.0, length > 0.0
        s = [sag_at(R, form, y * f / 24.0, z * f / 24.0)
             for y, z in outline(diameter, length, 16) for f in range(25)]
        s = [v for v in s if v is not None]
        pad = 0.01 + 0.05 * (max(s) - min(s))
        self.lo, self.hi = x + min(s) - pad, x + max(s) + pad

    def inside(self, p):
        return in_aperture(p, self.hy, self.hz if self.rect else 0.0)

    def _f(self, o, d, t):
        """(distance to the surface along x, its derivative by t) or None"""
        y, z = o[1] + t * d[1], o[2] + t * d[2]
        r = profile(self.R, self.form, y * y if self.cyl else y * y + z * z)
        if r is None:
            return None
        du = 2.0 * (y * d[1] if self.cyl else y * d[1] + z * d[2])
        return o[0] + t * d[0] - self.x - r[0], d[0] - r[1] * du

    def intersect(self, o, d, samples=24):
        """Nearest (t, normal facing +X) or None."""
        t0, t1 = EPS, INF
        bound = math.hypot(self.hy, self.hz) if self.rect else self.hy
        if abs(d[0]) < 1e-15:
            if not self.lo <= o[0] <= self.hi:
                return None
        else:
            a, b = sorted(((self.lo - o[0]) / d[0], (self.hi - o[0]) / d[0]))
            t0, t1 = max(t0, a), min(t1, b)
        a = d[1] ** 2 + d[2] ** 2
        b, c = o[1] * d[1] + o[2] * d[2], o[1] ** 2 + o[2] ** 2 - bound * bound
        if a > 1e-18:
            disc = b * b - a * c
            if disc <= 0.0:
                return None
            q = math.sqrt(disc)
            t0, t1 = max(t0, (-b - q) / a - EPS), min(t1, (-b + q) / a + EPS)
        elif c > 0.0:
            return None
        if t0 >= t1:
            return None
        prev = None
        for i in range(samples + 1):
            t = t0 + (t1 - t0) * i / samples
            f = self._f(o, d, t)
            if f and prev and (f[0] > 0.0) != (prev[1] > 0.0):
                hit = self._root(o, d, prev[0], t, prev[1] > 0.0)
                p = add(o, d, hit)
                if hit > EPS and self.inside(p):
                    slope = 2.0 * profile(self.R, self.form, p[1] ** 2 if self.cyl else p[1] ** 2 + p[2] ** 2)[1]
                    return hit, norm((1.0, -slope * p[1], 0.0 if self.cyl else -slope * p[2]))
            prev = (t, f[0]) if f else None
        return None

    def _root(self, o, d, a, b, positive):
        t = 0.5 * (a + b)
        for _ in range(60):
            f, df = self._f(o, d, t)
            if (f > 0.0) == positive:
                a = t
            else:
                b = t
            new = t - f / df if df else a
            if not a < new < b:
                new = 0.5 * (a + b)
            if abs(new - t) < 1e-13 * max(1.0, abs(t)):
                return new
            t = new
        return t


def in_aperture(p, hy, hz=0.0):
    if hz > 0.0:
        return abs(p[1]) <= hy and abs(p[2]) <= hz
    return p[1] ** 2 + p[2] ** 2 <= hy * hy


def _edges(o, d, hy, hz=0.0):
    """Side surface intersections [(t, normal)]: a cylinder if hz = 0, else a rectangular box."""
    if hz > 0.0:
        out = []
        for ax, h, other, w in ((1, hy, 2, hz), (2, hz, 1, hy)):
            if abs(d[ax]) < 1e-15:
                continue
            for s in (1.0, -1.0):
                t = (s * h - o[ax]) / d[ax]
                if t > EPS and abs(o[other] + t * d[other]) <= w:
                    out.append((t, (0.0, s, 0.0) if ax == 1 else (0.0, 0.0, s)))
        return out
    a = d[1] ** 2 + d[2] ** 2
    b = o[1] * d[1] + o[2] * d[2]
    disc = b * b - a * (o[1] ** 2 + o[2] ** 2 - hy * hy)
    if a < 1e-18 or disc < 0.0:
        return []
    q = math.sqrt(disc)
    hits = [(t, add(o, d, t)) for t in ((-b - q) / a, (-b + q) / a) if t > EPS]
    return [(t, (0.0, p[1] / hy, p[2] / hy)) for t, p in hits]


def _rim(o, d, x0, x1, sd):
    a = d[1] ** 2 + d[2] ** 2
    if a < 1e-18:
        return None
    b = o[1] * d[1] + o[2] * d[2]
    disc = b * b - a * (o[1] ** 2 + o[2] ** 2 - sd * sd)
    if disc < 0.0:
        return None
    q = math.sqrt(disc)
    for t in ((-b - q) / a, (-b + q) / a):
        if t > EPS and x0 <= o[0] + t * d[0] <= x1:
            p = add(o, d, t)
            return t, (0.0, p[1] / sd, p[2] / sd)
    return None


class Element:
    glass = None
    curve = None             # ("R" | "T", [(nm, 0..1)]): reflectance or transmittance measured by the manufacturer

    def measured(self, wl, kind):
        """Reflectance/transmittance from the curve; None if there is no data of this kind."""
        if self.curve is None or self.curve[0] != kind:
            return None
        return min(max(sources.value(self.curve[1], wl), 0.0), 1.0)

    def __init__(self, name, pos=(0.0, 0.0, 0.0), rot=None):
        self.name = name
        self.pos = tuple(map(float, pos))
        # rows of rot; the columns are the world directions of the local axes
        self.rot = rot or ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

    def dir_world(self, v):
        r = self.rot
        return (dot(r[0], v), dot(r[1], v), dot(r[2], v))

    def dir_local(self, v):
        r = self.rot
        return tuple(r[0][i] * v[0] + r[1][i] * v[1] + r[2][i] * v[2] for i in range(3))

    def to_local(self, p):
        return self.dir_local(add(p, self.pos, -1.0))

    def to_world(self, p):
        return add(self.dir_world(p), self.pos)

    def intersect(self, o, d):
        """Nearest Hit for a local ray, or None."""
        raise NotImplementedError


def _nearest(hits):
    hits = [h for h in hits if h is not None]
    return min(hits, key=lambda h: h.t) if hits else None


class Lens(Element):
    """Tekli mercek; merkezi yerel orijinde."""

    def __init__(self, name, R1, R2, thickness, diameter, glass, coated=True, **kw):
        super().__init__(name, **kw)
        self.R1, self.R2, self.ct = R1, R2, thickness
        self.sd, self.glass, self.coated = diameter / 2.0, glass, coated
        self.x1, self.x2 = -thickness / 2.0, thickness / 2.0
        self.rim = (self.x1 + sag(R1, self.sd), self.x2 + sag(R2, self.sd))

    def intersect(self, o, d):
        hits = []
        c = _cap(o, d, self.x1, self.R1, self.sd)
        if c:
            n = c[1]
            hits.append(Hit(c[0], (-n[0], -n[1], -n[2]), "REFRACT", coated=self.coated))
        c = _cap(o, d, self.x2, self.R2, self.sd)
        if c:
            hits.append(Hit(c[0], c[1], "REFRACT", coated=self.coated))
        c = _rim(o, d, self.rim[0], self.rim[1], self.sd)
        if c:
            hits.append(Hit(c[0], c[1], "ABSORB"))
        return _nearest(hits)


class Stack(Element):
    """Cemented or air-spaced lens with several surfaces; the middle of the total thickness is at the local origin.

    surfaces: [(R, thickness to the next surface, glass of the next medium | None[, form])]; the last medium is air.
    length > 0: rectangular lens with diameter along Y and length along Z.
    """

    def __init__(self, name, surfaces, diameter, coated=True, length=0.0, **kw):
        super().__init__(name, **kw)
        self.sd, self.hz, self.surfs = diameter / 2.0, length / 2.0, []
        x, before = -sum(s[1] for s in surfaces[:-1]) / 2.0, None
        for i, row in enumerate(surfaces):
            R, t, glass = row[:3]
            form = form_of(row)
            if form is None and length > 0.0:
                form = ("ASPH", 0.0, ())        # with a rectangular aperture the sphere also takes the numerical path
            after = glass if i < len(surfaces) - 1 else None
            shape = Surface(x, R, form, diameter, length) if form else None
            # Anti-reflection coatings exist only on surfaces that face air.
            self.surfs.append((x, R, (before, after), coated and (before is None or after is None), shape))
            x, before = x + t, after
        a, b = self.surfs[0], self.surfs[-1]
        self.simple = not any(s[4] for s in self.surfs)
        self.rim = (a[0] + sag(a[1], self.sd), b[0] + sag(b[1], self.sd))

    def intersect(self, o, d):
        hits = []
        for x, R, media, coated, shape in self.surfs:
            c = shape.intersect(o, d) if shape else _cap(o, d, x, R, self.sd)
            if c:
                hits.append(Hit(c[0], c[1], "REFRACT", coated=coated, media=media))
        if self.simple:
            c = _rim(o, d, self.rim[0], self.rim[1], self.sd)
            if c:
                hits.append(Hit(c[0], c[1], "ABSORB"))
        else:
            for t, n in _edges(o, d, self.sd, self.hz):
                p = add(o, d, t)
                ends = [s[0] + (sag_at(s[1], s[4].form if s[4] else None, p[1], p[2]) or 0.0)
                        for s in (self.surfs[0], self.surfs[-1])]
                if ends[0] <= p[0] <= ends[1]:
                    hits.append(Hit(t, n, "ABSORB"))
        return _nearest(hits)


class PlateSplitter(Element):
    """Plate beam splitter with a coated front face (x=0); the back face is uncoated/AR."""

    def __init__(self, name, thickness, diameter, glass, R=0.5, coated=True, **kw):
        super().__init__(name, **kw)
        self.t, self.sd, self.glass = thickness, diameter / 2.0, glass
        self.R, self.coated = R, coated

    def intersect(self, o, d):
        hits = []
        c = _cap(o, d, 0.0, INF, self.sd)
        if c:
            hits.append(Hit(c[0], (-1.0, 0.0, 0.0), "SPLIT", R=self.R))
        c = _cap(o, d, self.t, INF, self.sd)
        if c:
            hits.append(Hit(c[0], (1.0, 0.0, 0.0), "REFRACT", coated=self.coated))
        c = _rim(o, d, 0.0, self.t, self.sd)
        if c:
            hits.append(Hit(c[0], c[1], "ABSORB"))
        return _nearest(hits)


class Mirror(Element):
    """Its front face looks to local -X. radius: 0 flat, >0 concave, <0 convex."""

    def __init__(self, name, diameter, thickness, radius=0.0, R=1.0, **kw):
        super().__init__(name, **kw)
        self.sd, self.R = diameter / 2.0, R
        self.Rs = INF if radius == 0 else -radius
        s = sag(self.Rs, self.sd)
        self.front_rim, self.back = s, thickness + max(0.0, s)

    def intersect(self, o, d):
        hits = []
        c = _cap(o, d, 0.0, self.Rs, self.sd)
        if c:
            # A ray from behind cannot reach the reflecting face.
            kind = "MIRROR" if dot(d, c[1]) > 0 else "ABSORB"
            hits.append(Hit(c[0], c[1], kind, R=self.R))
        c = _cap(o, d, self.back, INF, self.sd)
        if c:
            hits.append(Hit(c[0], c[1], "ABSORB"))
        c = _rim(o, d, self.front_rim, self.back, self.sd)
        if c:
            hits.append(Hit(c[0], c[1], "ABSORB"))
        return _nearest(hits)


class Parabola(Element):
    """Off-axis parabolic mirror. Collects parallel light traveling along +X in the focus, rfl away from the origin in the direction (-cos a, sin a).

    angle: off-axis angle between the incoming and the reflected beam (rad). The body is a cylinder parallel to the axis of the paraboloid.
    """

    def __init__(self, name, diameter, thickness, rfl, angle, R=1.0, **kw):
        super().__init__(name, **kw)
        self.sd, self.R = diameter / 2.0, R
        self.f = rfl * (1.0 + math.cos(angle)) / 2.0            # focal length of the parent parabola
        self.fy, self.xv = rfl * math.sin(angle), rfl * (1.0 - math.cos(angle)) / 2.0
        self.focus = (-rfl * math.cos(angle), self.fy, 0.0)
        self.back = thickness + self.surface(min(self.fy, self.sd), 0.0)

    def surface(self, y, z):
        return self.xv - ((y - self.fy) ** 2 + z * z) / (4.0 * self.f)

    def intersect(self, o, d):
        hits, y = [], o[1] - self.fy
        a = d[1] ** 2 + d[2] ** 2
        b = 2.0 * self.f * d[0] + y * d[1] + o[2] * d[2]
        c = 4.0 * self.f * (o[0] - self.xv) + y * y + o[2] ** 2
        disc = b * b - a * c
        if disc >= 0.0:
            q = -(b + math.copysign(math.sqrt(disc), b))
            for t in sorted(([q / a] if a > 1e-18 else []) + ([c / q] if q else [])):
                p = add(o, d, t)
                if t > EPS and in_aperture(p, self.sd):
                    n = norm((2.0 * self.f, p[1] - self.fy, p[2]))
                    hits.append(Hit(t, n, "MIRROR" if dot(d, n) > 0 else "ABSORB", R=self.R))
                    break
        c = _cap(o, d, self.back, INF, self.sd)
        if c:
            hits.append(Hit(c[0], c[1], "ABSORB"))
        for t, n in _edges(o, d, self.sd):
            p = add(o, d, t)
            if self.surface(p[1], p[2]) <= p[0] <= self.back:
                hits.append(Hit(t, n, "ABSORB"))
        return _nearest(hits)


class Convex(Element):
    """Convex solid, the intersection of half spaces: n·p <= h."""

    def __init__(self, name, planes, glass=None, coated=True, split=None, **kw):
        super().__init__(name, **kw)
        self.planes, self.glass, self.coated = planes, glass, coated
        self.split = split   # (normal, R): inner splitting plane through the origin

    def intersect(self, o, d):
        t0, t1, n0, n1 = -INF, INF, None, None
        for n, h in self.planes:
            dn = dot(d, n)
            dist = h - dot(o, n)
            if abs(dn) < 1e-15:
                if dist < 0.0:
                    return None
                continue
            t = dist / dn
            if dn < 0.0:
                if t > t0:
                    t0, n0 = t, n
            elif t < t1:
                t1, n1 = t, n
        if t0 > t1 - EPS or t1 <= EPS:
            return None
        entering = t0 > EPS
        t, n = (t0, n0) if entering else (t1, n1)
        if self.glass is None:
            return Hit(t, n, "ABSORB")
        hit = Hit(t, n, "REFRACT", coated=self.coated)
        if self.split and not entering:
            sn, R = self.split
            dn = dot(d, sn)
            if abs(dn) > 1e-12:
                ts = -dot(o, sn) / dn
                if EPS < ts < t:
                    return Hit(ts, sn, "SPLIT", R=R, interface=False)
        return hit


def box_planes(x0, x1, y, z):
    return [((-1.0, 0.0, 0.0), -x0), ((1.0, 0.0, 0.0), x1),
            ((0.0, -1.0, 0.0), y), ((0.0, 1.0, 0.0), y),
            ((0.0, 0.0, -1.0), z), ((0.0, 0.0, 1.0), z)]


def cube_splitter(name, side, glass, R=0.5, coated=True, **kw):
    s, q = side / 2.0, math.sqrt(0.5)
    return Convex(name, box_planes(-s, s, s, s), glass, coated, ((-q, q, 0.0), R), **kw)


def prism_polygon(kind, side):
    """XY cross-section of the prism (counterclockwise)."""
    if kind == "RIGHT":
        s = side / 2.0
        return [(-s, -s), (s, -s), (-s, s)]
    r = side / math.sqrt(3.0)
    return [(r * math.cos(a), r * math.sin(a))
            for a in (math.radians(90), math.radians(210), math.radians(330))]


def prism(name, kind, side, height, glass, coated=True, **kw):
    poly = prism_polygon(kind, side)
    planes = [((0.0, 0.0, -1.0), height / 2.0), ((0.0, 0.0, 1.0), height / 2.0)]
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        n = norm((by - ay, ax - bx, 0.0))
        planes.append((n, n[0] * ax + n[1] * ay))
    return Convex(name, planes, glass, coated, **kw)


class Screen(Convex):
    """Absorbing screen with its front face at x=0; hits are recorded."""

    def __init__(self, name, width, height, **kw):
        super().__init__(name, box_planes(0.0, 2.0, width / 2.0, height / 2.0), **kw)
        self.hw, self.hh = width / 2.0, height / 2.0


class Detector(Screen):
    """Camera or power meter: measures only the light that hits the sensor in the middle of the front face."""

    def __init__(self, name, width, height, round_=False, body=40.0, **kw):
        side = max(width, height) / 2.0 + 8.0
        Convex.__init__(self, name, box_planes(0.0, body, side, side), **kw)
        self.hw = self.hh = side
        self.sensor, self.round = (width / 2.0, height / 2.0), round_

    def senses(self, y, z):
        if self.round:
            return y * y + z * z <= self.sensor[0] ** 2
        return abs(y) <= self.sensor[0] and abs(z) <= self.sensor[1]


class Grating(Element):
    """Flat diffraction grating; the lines run along local Z and spread the light along local Y. Front face at x = 0.

    Tangential wave vector: k_y' = k_y + order·λ·lines (unit: k). The chosen order and the zeroth order are traced,
    the remaining power counts as lost. The glass thickness of a transmission grating and the polarization dependence of the efficiency are not included.
    """

    def __init__(self, name, width, height, thickness, lines, order=1, efficiency=0.7, zero=0.0, reflects=True, **kw):
        super().__init__(name, **kw)
        self.hy, self.hz, self.lines, self.reflects = width / 2.0, height / 2.0, lines, reflects
        self.order, self.efficiency, self.zero = order, efficiency, min(zero, 1.0 - efficiency)
        self.body = Convex(name, box_planes(0.0, thickness, self.hy, self.hz)) if reflects else None

    def intersect(self, o, d):
        if self.body:
            h = self.body.intersect(o, d)
            if h and h.normal[0] < 0.0:
                h.kind = "GRATING"
            return h
        t = _plane_x(o, d, 0.0)
        return Hit(t, (1.0, 0.0, 0.0), "GRATING") if t and in_aperture(add(o, d, t), self.hy, self.hz) else None

    def orders(self, wl):
        """[(order, power ratio)]"""
        share = self.measured(wl, "R")
        share = self.measured(wl, "T") if share is None else share
        share = self.efficiency if share is None else share
        return [(self.order, share)] + ([(0, min(self.zero, 1.0 - share))] if self.order and self.zero else [])

    def diffract(self, d, order, wl):
        """Direction of a ray arriving along local d in this order; None if the order does not exist."""
        y = d[1] + order * wl * 1e-6 * self.lines
        rest = 1.0 - y * y - d[2] * d[2]
        if rest <= 1e-12:
            return None
        return (math.copysign(math.sqrt(rest), -d[0] if self.reflects else d[0]), y, d[2])


class Iris(Element):
    """Aperture. form: ROUND (round hole), SLIT (count vertical slits), DISC (round obstacle on glass).

    For laser rays every crossing of the plane is reported ("OPEN" or "ABSORB"); the wave calculation needs the whole beam.
    """

    def __init__(self, name, aperture, outer, form="ROUND", width=0.1, height=10.0, count=1, pitch=0.5, **kw):
        super().__init__(name, **kw)
        self.r0, self.r1, self.form = aperture / 2.0, outer / 2.0, form
        self.slit = (width / 2.0, min(height / 2.0, self.r1))
        self.centers = [(k - (count - 1) / 2.0) * pitch for k in range(count)] if form == "SLIT" else [0.0]

    def is_open(self, y, z):
        """Does light pass at this point? (inside the ring; accepts numbers or numpy arrays)"""
        if self.form == "SLIT":
            across = False
            for c in self.centers:
                across = across | (abs(y - c) <= self.slit[0])
            return across & (abs(z) <= self.slit[1])
        inside = y * y + z * z <= self.r0 * self.r0
        return inside if self.form == "ROUND" else inside ^ True

    def box(self):
        """Half sizes of the rectangle around the open area; None for an obstacle."""
        if self.form == "SLIT":
            return self.centers[-1] + self.slit[0], self.slit[1]
        return (self.r0, self.r0) if self.form == "ROUND" else None

    def feature(self):
        """Width of the opening that sets the spread of the diffraction (y, z)."""
        if self.form == "SLIT":
            return 2 * self.slit[0], 2 * self.slit[1]
        return (2 * self.r0, 2 * self.r0) if self.form == "ROUND" else (INF, INF)

    def intersect(self, o, d):
        c = _cap(o, d, 0.0, INF, 2 * self.r1)
        if not c:
            return None
        p = add(o, d, c[0])
        beside = p[1] ** 2 + p[2] ** 2 > self.r1 ** 2
        return Hit(c[0], c[1], "BESIDE" if beside else "OPEN" if self.is_open(p[1], p[2]) else "ABSORB")


class Polar(Element):
    """Thin polarizing element in the plane x=0. axis: angle from local Y toward Z (rad).

    If retard is None it is a linear polarizer (axis = transmission axis); otherwise a wave plate (axis = fast axis,
    retard = retardation in waves at design_wl).
    """

    def __init__(self, name, diameter, axis, retard=None, design_wl=632.8, **kw):
        super().__init__(name, **kw)
        self.sd, self.retard, self.design_wl = diameter / 2.0, retard, design_wl
        self.axis = self.dir_world((0.0, math.cos(axis), math.sin(axis)))

    def intersect(self, o, d):
        c = _cap(o, d, 0.0, INF, self.sd)
        return Hit(c[0], c[1], "POLAR") if c else None

    def apply(self, pol, d, wl):
        a = add(self.axis, d, -dot(self.axis, d))
        if dot(a, a) < 1e-12:
            return 0.0, pol
        a = norm(a)
        b = cross(d, a)
        delay = 0.0 if self.retard is None else cmath.exp(2j * math.pi * self.retard * self.design_wl / wl)
        return project(pol, a, b, a, b, 1.0, delay)


# --- source ----------------------------------------------------------------------

WHITE = (440.0, 480.0, 510.0, 560.0, 590.0, 620.0, 660.0)


@dataclass
class Source:
    name: str
    pos: tuple
    rot: tuple
    wavelengths: tuple = (632.8,)
    power: float = 1.0
    diameter: float = 0.0
    half_angle: float = 0.0
    count: int = 1
    pattern: str = "SINGLE"      # SINGLE | LINE | DISC
    model: str = "IDEAL"         # IDEAL | GAUSS | DIODE | LED
    size: tuple = (1.0, 0.0)     # GAUSS: 1/e² diameter (y, z); LED: diameter of the glowing surface
    spread: tuple = (0.0, 0.0)   # GAUSS: full 1/e² angle; DIODE: full angle at half intensity; LED: half angle (rad)
    m2: float = 1.0
    polarization: str = "NONE"   # NONE | LINEAR | LEFT | RIGHT
    pol_angle: float = 0.0       # LINEAR: angle from local Y toward Z (rad)
    coherence: float = 0.0       # path difference at which the fringe visibility drops to 1/e (mm); 0: unlimited

    def fields(self, d):
        """Fields of the ray that travels along local d (local)."""
        c, s = math.cos(self.pol_angle), math.sin(self.pol_angle)
        states = {"LINEAR": ((c, s),), "LEFT": ((1.0, 1j),), "RIGHT": ((1.0, -1j),)}.get(
            self.polarization, ((1.0, 0.0), (0.0, 1.0)))
        out = []
        for y, z in states:
            k = y * d[1] + z * d[2]
            e = (-k * d[0], y - k * d[1], z - k * d[2])
            k = 1.0 / math.sqrt(sum(abs(c) ** 2 for c in e))
            out.append((k * e[0], k * e[1], k * e[2]))
        return out

    def bundle(self):
        """Rays per wavelength of a realistic source: central ray + opposite pairs."""
        n = max(self.count, 13)
        if len(self.wavelengths) > 1:
            n = max(n // len(self.wavelengths), 41)
        return n | 1

    def samples(self):
        """Samples of the unit disk; sample 0 is always the central ray."""
        if self.pattern == "SINGLE" or self.count <= 1:
            return [(0.0, 0.0)]
        if self.pattern == "LINE":
            m = self.count // 2
            return [(0.0, 0.0)] + [(s * k / m, 0.0) for k in range(1, m + 1) for s in (1, -1)]
        golden = math.pi * (3.0 - math.sqrt(5.0))
        m = self.count - 1
        return [(0.0, 0.0)] + [(math.sqrt(k / m) * math.cos(k * golden),
                                math.sqrt(k / m) * math.sin(k * golden))
                               for k in range(1, m + 1)]

    def rays(self):
        frame = Element("", self.pos, self.rot)
        axis = frame.dir_world((1.0, 0.0, 0.0))
        if self.model != "IDEAL":
            n = self.bundle()
            axes = tuple(frame.dir_world(v) for v in ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))
            for wl in self.wavelengths:
                if self.model == "GAUSS":
                    rays = sources.gauss_rays(n, wl, *self.size, *self.spread, self.m2)
                elif self.model == "DIODE":
                    rays = sources.diode_rays(n, wl, *self.spread)
                else:
                    rays = sources.led_rays(n, self.size[0], self.spread[0])
                power = self.power / (len(rays) * len(self.wavelengths))
                for i, ((y, z), (my, mz)) in enumerate(rays):
                    d = norm((1.0, my, mz))
                    yield Ray(frame.to_world((0.0, y, z)), frame.dir_world(d), wl, power, self.name, i,
                              normal=axis, bundle=True, pol=tuple(map(frame.dir_world, self.fields(d))),
                              frame=axes if i == 0 else None)
            return
        samples = self.samples()
        power = self.power / (len(samples) * len(self.wavelengths))
        r, tan = self.diameter / 2.0, math.tan(self.half_angle)
        for wl in self.wavelengths:
            for i, (u, v) in enumerate(samples):
                d = norm((1.0, tan * u, tan * v))
                yield Ray(frame.to_world((0.0, r * u, r * v)), frame.dir_world(d), wl, power, self.name, i,
                          pol=tuple(map(frame.dir_world, self.fields(d))))


# --- tracing -----------------------------------------------------------------------

@dataclass
class Ray:
    pos: tuple
    dir: tuple
    wl: float
    power: float
    source: str
    sample: int
    n: float = 1.0
    length: float = 0.0      # geometric path
    opl: float = 0.0         # optical path
    depth: int = 0
    branch: str = ""         # R/T is added at every split
    normal: tuple = None     # normal of the surface the ray left
    trail: int = 0           # summary of the surfaces it crossed; equal ones are drawn as one beam
    bundle: bool = False     # ray of a realistic source
    pol: tuple = ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    frame: tuple = None      # transverse axes carried along with the central ray (orientation of the image); for the Gouy phase
    shift: float = 0.0       # phase added by diffraction gratings (as a path in mm)
    opening: object = None   # wave at the last opening it crossed (waves.Opening)


@dataclass
class Segment:
    p0: tuple
    p1: tuple
    wl: float
    power: float
    key: tuple = None        # beam identity for a realistic source
    sample: int = 0
    n0: tuple = None
    n1: tuple = None
    target: str = ""         # screen it reached


@dataclass
class Event:
    source: str
    branch: str
    wl: float
    element: str
    action: str
    point: tuple
    angle: float             # angle of incidence, degrees
    length: float
    opl: float
    power: float             # power that arrives at the surface


@dataclass
class ScreenHit:
    y: float
    z: float
    power: float
    wl: float
    source: str
    sample: int
    length: float
    opl: float
    key: tuple = None        # beam identity: (source, wavelength, trail)
    dir: tuple = None        # in the local axes of the screen
    pol: tuple = ()
    frame: tuple = None
    shift: float = 0.0
    opening: object = None


@dataclass
class Result:
    segments: list = field(default_factory=list)
    events: list = field(default_factory=list)
    hits: dict = field(default_factory=dict)     # screen name -> [ScreenHit]
    launched: float = 0.0
    absorbed: float = 0.0
    escaped: float = 0.0
    dropped: float = 0.0     # power that was not traced because of a threshold/limit
    truncated: bool = False
    patterns: dict = field(default_factory=dict)     # screen name -> waves.Pattern
    around: dict = field(default_factory=dict)       # camera/power meter name -> ScreenHits on the body, not measured
    readings: dict = field(default_factory=dict)     # camera/power meter name -> power on the sensor (mW)
    no_order: set = field(default_factory=set)       # gratings whose chosen order does not exist
    waiting: dict = None     # laser rays collected at an opening: (opening, beam) -> [(ray, hit, kind)]
    coherent: set = field(default_factory=set)       # sources with calculated diffraction
    no_index: bool = False   # the data of a glass does not cover the wavelength in use


def trace(elements, sources, max_length=1000.0, max_depth=60, min_fraction=1e-3,
          ghosts=False, max_segments=20000, diffract=None):
    """Traces all rays. ghosts: also follow reflections from uncoated surfaces.

    diffract: waves.diffract. If given, laser beams are collected at openings and continue from there diffracted.
    """
    res = Result()
    if diffract and any(isinstance(e, Iris) for e in elements):
        res.waiting = {}
        res.coherent = {s.name for s in sources if s.model in ("GAUSS", "DIODE")}
    for e in elements:
        if isinstance(e, Screen):
            res.hits[e.name] = []
            res.around[e.name] = []
    for src in sources:
        for ray in src.rays():
            res.launched += ray.power
            floor = ray.power * min_fraction
            stack = [ray]
            while stack:
                _step(stack.pop(), elements, res, stack, floor,
                      max_length, max_depth, ghosts, max_segments)
    by_name = {s.name: s for s in sources}
    for _ in range(200):
        if not res.waiting:
            break
        key = next(iter(res.waiting))
        for ray in _pass_opening(res.waiting.pop(key), res, by_name, diffract):
            stack = [ray]
            while stack:
                _step(stack.pop(), elements, res, stack, ray.power * min_fraction, max_length, max_depth, ghosts, max_segments)
    for group in (res.waiting or {}).values():
        res.truncated = True
        res.dropped += sum(ray.power for _, ray, _, _ in group)
    return res


def _pass_opening(group, res, by_name, diffract):
    """Rays that continue on the far side for the beam that reached the opening."""
    elem, first = group[0][0], group[0][1]
    hits = [h for _, _, h, _ in group]
    new = None
    if any(kind != "BESIDE" for *_, kind in group):
        new = diffract(elem, [r for _, r, _, _ in group], hits, by_name[first.source])
    out = list(new or [])
    for _, ray, h, kind in group:
        if kind == "BESIDE" or (kind == "OPEN" and new is None):
            out.append(replace(ray, trail=hash((ray.trail, elem.name, kind))))
        else:
            res.absorbed += ray.power
        if new is not None and ray.sample == 0 and kind != "BESIDE":
            res.events.append(Event(ray.source, ray.branch, ray.wl, elem.name, "diffracted", ray.pos,
                                    math.degrees(math.acos(min(abs(h.dir[0]), 1.0))), ray.length, ray.opl, ray.power))
    res.absorbed -= sum(r.power for r in new or [])
    return out


def _index(glass, wl, res):
    """None at a wavelength where the glass model is not valid: the ray ends there."""
    try:
        return index(glass, wl)
    except ValueError:
        res.no_index = True
        return None


def _step(ray, elements, res, stack, floor, max_length, max_depth, ghosts, max_segments):
    if ray.power < floor or ray.depth > max_depth or len(res.segments) >= max_segments:
        res.dropped += ray.power
        if ray.power >= floor:
            res.truncated = True
        return
    best, elem = None, None
    wave = res.waiting is not None and ray.bundle and ray.source in res.coherent
    for e in elements:
        h = e.intersect(e.to_local(ray.pos), e.dir_local(ray.dir))
        if h and (best is None or h.t < best.t) and (wave or h.kind not in ("OPEN", "BESIDE")):
            best, elem = h, e
    if best is None:
        res.segments.append(Segment(ray.pos, add(ray.pos, ray.dir, max_length), ray.wl, ray.power,
                                    (ray.source, ray.wl, ray.trail) if ray.bundle else None, ray.sample, ray.normal))
        res.escaped += ray.power
        return

    p = add(ray.pos, ray.dir, best.t)
    length, opl = ray.length + best.t, ray.opl + best.t * ray.n
    normal = elem.dir_world(best.normal)
    exiting = dot(ray.dir, normal) > 0.0
    facing = (-normal[0], -normal[1], -normal[2]) if exiting else normal
    cos_i = min(1.0, -dot(ray.dir, facing))
    # Every face of a flat-faced solid counts separately; on curved surfaces front and back do
    side = tuple(round(c, 3) for c in best.normal) if isinstance(elem, Convex) else best.normal[0] > 0
    trail = hash((ray.trail, elem.name, side, best.kind)) if ray.bundle else 0
    res.segments.append(Segment(ray.pos, p, ray.wl, ray.power, (ray.source, ray.wl, trail) if ray.bundle else None,
                                ray.sample, ray.normal, normal, elem.name if isinstance(elem, Screen) else ""))

    if wave and isinstance(elem, Iris):
        q = elem.to_local(p)
        res.waiting.setdefault((elem.name, ray.source, ray.wl, ray.trail), []).append((
            elem, replace(ray, pos=p, length=length, opl=opl, depth=ray.depth + 1, normal=normal),
            ScreenHit(q[1], q[2], ray.power, ray.wl, ray.source, ray.sample, length, opl, (ray.source, ray.wl, ray.trail),
                      elem.dir_local(ray.dir), tuple(map(elem.dir_local, ray.pol)),
                      ray.frame and tuple(map(elem.dir_local, ray.frame)), ray.shift, ray.opening), best.kind))
        return
    s = across(ray.dir, facing)
    p0 = cross(s, ray.dir)

    def spawn(direction, n, a_s=1.0, a_p=1.0, tag="", share=1.0, state=None, axes=None, shift=0.0):
        """Continues the ray and returns its power. a_s, a_p: amplitudes perpendicular and parallel to the plane of incidence."""
        w, pol = state or project(ray.pol, s, p0, s, cross(s, direction), a_s, a_p)
        if axes is None and ray.frame and dot(direction, facing) > 0.0:
            axes = tuple(add(v, facing, -2.0 * dot(v, facing)) for v in ray.frame)
        elif axes is None and ray.frame:
            p1 = cross(s, direction)
            axes = tuple(tuple(dot(v, s) * s[i] + dot(v, p0) * p1[i] for i in range(3)) for v in ray.frame)
        w *= share * ray.power
        stack.append(Ray(p, direction, ray.wl, w, ray.source, ray.sample, n, length, opl, ray.depth + 1,
                         ray.branch + tag, normal, hash((trail, tag)) if ray.bundle else 0, ray.bundle, pol, axes, ray.shift + shift, ray.opening))
        return w

    if best.kind == "ABSORB":
        action = "absorbed"
        res.absorbed += ray.power
        if isinstance(elem, Screen) and not (isinstance(elem, Detector) and best.normal[0] >= 0.0):
            q = elem.to_local(p)
            seen = not isinstance(elem, Detector) or elem.senses(q[1], q[2])
            action = "hit the screen" if seen else "missed the sensor"
            (res.hits if seen else res.around)[elem.name].append(ScreenHit(
                q[1], q[2], ray.power, ray.wl, ray.source, ray.sample, length, opl,
                (ray.source, ray.wl, trail) if ray.bundle else None, elem.dir_local(ray.dir),
                tuple(map(elem.dir_local, ray.pol)), ray.frame and tuple(map(elem.dir_local, ray.frame)), ray.shift, ray.opening))
    elif best.kind == "MIRROR":
        action = "reflected"
        R = elem.measured(ray.wl, "R")
        R = math.sqrt(best.R if R is None else R)
        res.absorbed += ray.power - spawn(reflect(ray.dir, facing), ray.n, -R, R)
    elif best.kind == "GRATING":
        action = "diffracted"
        lost, d, q = ray.power, elem.dir_local(ray.dir), elem.to_local(p)
        for order, share in elem.orders(ray.wl):
            out = elem.diffract(d, order, ray.wl)
            if out is None:
                res.no_order.add(elem.name)
                continue
            out = elem.dir_world(out)
            # First reflect as in a mirror (reflection grating), then turn to the diffracted direction
            flip = (lambda v: add(v, facing, -2.0 * dot(v, facing))) if elem.reflects else (lambda v: v)
            move = turn(flip(ray.dir), out)
            lost -= spawn(out, ray.n, tag="[%+d]" % order, state=(share, tuple(move(flip(e)) for e in ray.pol)),
                          axes=ray.frame and tuple(move(flip(v)) for v in ray.frame),
                          shift=order * ray.wl * 1e-6 * elem.lines * q[1])
        res.absorbed += lost
    elif best.kind == "POLAR":
        action = "passed polarizer" if elem.retard is None else "passed wave plate"
        res.absorbed += ray.power - spawn(ray.dir, ray.n, state=elem.apply(ray.pol, ray.dir, ray.wl))
    else:
        if best.kind == "SPLIT" and not best.interface:
            n2, out = ray.n, ray.dir
        elif best.media:
            into = best.media[1] if exiting else best.media[0]
            n2 = _index(into, ray.wl, res) if into else 1.0
            out = None if n2 is None else refract(ray.dir, facing, ray.n, n2)
        else:
            n2 = 1.0 if exiting else _index(elem.glass, ray.wl, res)
            out = None if n2 is None else refract(ray.dir, facing, ray.n, n2)
        if n2 is None:
            res.absorbed += ray.power
            return
        if out is None:
            action = "total internal reflection"
            spawn(reflect(ray.dir, facing), ray.n, *amplitudes(cos_i, ray.n, n2))
        elif best.kind == "SPLIT":
            action = "split"
            if isinstance(best.R, tuple):
                Rs, Rp = best.R
            else:
                R, Tr = elem.measured(ray.wl, "R"), elem.measured(ray.wl, "T")
                Rs = Rp = R if R is not None else best.R if Tr is None else 1.0 - Tr
            # Lossless symmetric splitter: the reflected field lags the transmitted one by a quarter wave (energy conservation)
            spawn(reflect(ray.dir, facing), ray.n, 1j * math.sqrt(Rs), -1j * math.sqrt(Rp), "R")
            spawn(out, n2, math.sqrt(1.0 - Rs), math.sqrt(1.0 - Rp), "T")
        else:
            if best.media:
                action = ("crossed cemented surface" if all(best.media)
                          else "entered glass" if into else "left glass")
            else:
                action = "left glass" if exiting else "entered glass"
            Tr = elem.measured(ray.wl, "T")
            R = elem.measured(ray.wl, "R") if action != "crossed cemented surface" else None
            rs = rp = 0.0
            if Tr is not None:                  # measured total transmittance; the loss is subtracted at the exit
                if action == "left glass":
                    res.absorbed += ray.power * (1.0 - Tr)
                else:
                    Tr = 1.0
            elif R is not None:
                rs, rp = -math.sqrt(R), math.sqrt(R)
            elif not best.coated:
                rs, rp = amplitudes(cos_i, ray.n, n2)
            if rs or rp:
                if ghosts:
                    spawn(reflect(ray.dir, facing), ray.n, rs, rp, "r")
                else:
                    res.dropped += ray.power * project(ray.pol, s, p0, s, p0, rs, rp)[0]
            spawn(out, n2, math.sqrt(1.0 - rs * rs), math.sqrt(1.0 - rp * rp), share=1.0 if Tr is None else Tr)
    if ray.sample == 0:
        res.events.append(Event(ray.source, ray.branch, ray.wl, elem.name, action, p,
                                math.degrees(math.acos(cos_i)), length, opl, ray.power))


def rolled(rot, degrees):
    """Turns the rotation matrix further around the local X axis (axis angle of a cylindrical lens)."""
    if not degrees:
        return rot
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    if degrees % 90 == 0:
        c, s = float(round(c)), float(round(s))
    return tuple((r[0], c * r[1] + s * r[2], c * r[2] - s * r[1]) for r in rot)


def best_focus(surfaces, diameter, beam, waves, rays=100, length=0.0):
    """Distance from the last surface that minimizes the RMS spot of a parallel beam ("best focus" in Zemax).

    waves: [(wavelength, weight)]. None if no ray passes.
    """
    half = sum(s[1] for s in surfaces[:-1]) / 2.0
    lens = Stack("", surfaces, diameter, length=length)
    start = -half - diameter
    # One direction is enough with rotational symmetry; a cylinder also needs directions in a quarter of the aperture.
    arms = [0.0]
    if any(form_of(s) and form_of(s)[0] == "CYL" for s in surfaces):
        arms, rays = [math.radians(7.5 + 15 * i) for i in range(6)], min(rays, 60)
    num = den = 0.0
    for wl, weight in waves:
        for k in range(rays):
            r = beam / 2.0 * math.sqrt((k + 0.5) / rays)      # rings of equal area
            for a in arms:
                src = Source("", (start, r * math.cos(a), r * math.sin(a)), lens.rot, (wl,))
                res = trace([lens], [src])
                if not res.escaped:
                    continue
                seg = res.segments[-1]
                for i in (1, 2):
                    m = (seg.p1[i] - seg.p0[i]) / (seg.p1[0] - seg.p0[0])
                    num += weight * m * (seg.p0[i] + m * (half - seg.p0[0]))
                    den += weight * m * m
    return -num / den if den > 1e-15 else None


def spot(hits):
    """Summary of the hits on a screen (power-weighted center and RMS radius)."""
    total = sum(h.power for h in hits)
    if total <= 0.0:
        return None
    y = sum(h.y * h.power for h in hits) / total
    z = sum(h.z * h.power for h in hits) / total
    rms = math.sqrt(sum(((h.y - y) ** 2 + (h.z - z) ** 2) * h.power for h in hits) / total)
    first = min(hits, key=lambda h: h.sample)
    wide = [4.0 * math.sqrt(sum((getattr(h, k) - c) ** 2 * h.power for h in hits) / total) for k, c in (("y", y), ("z", z))]
    return {"count": len(hits), "power": total, "y": y, "z": z, "rms": rms, "wide": wide,
            "length": first.length, "opl": first.opl}


def focus_shift(hits):
    """How far the screen must slide along the beam for the smallest spot: (shift in mm, local unit direction); None if the beam neither widens nor narrows.

    The rays travel straight to the screen; the variance of the spot is quadratic in the shift, so its minimum has a closed form.
    """
    groups = {}
    for h in hits:
        if h.dir[0] > 1e-3 and h.power > 0.0:
            groups.setdefault((h.source, h.key and h.key[2]), []).append(h)
    if not groups:
        return None
    rays = max(groups.values(), key=lambda g: sum(h.power for h in g))     # the strongest one if there are several beams
    total = sum(h.power for h in rays)
    way = norm(tuple(sum(h.dir[i] * h.power for h in rays) for i in range(3)))
    num = den = 0.0
    for k, at in ((1, "y"), (2, "z")):
        slope = [h.dir[k] / h.dir[0] * way[0] for h in rays]
        p0 = sum(getattr(h, at) * h.power for h in rays) / total
        m0 = sum(m * h.power for m, h in zip(slope, rays)) / total
        num += sum((getattr(h, at) - p0) * (m - m0) * h.power for m, h in zip(slope, rays)) / total
        den += sum((m - m0) ** 2 * h.power for m, h in zip(slope, rays)) / total
    return None if den < 1e-16 else (-num / den, way)


def wavelength_rgb(wl):
    """Approximate color (linear RGB); UV is shown dark violet, IR dark red."""
    w = min(max(wl, 400.0), 700.0)
    if w < 440:
        c = ((440 - w) / 40 * 0.6, 0.0, 1.0)
    elif w < 490:
        c = (0.0, (w - 440) / 50, 1.0)
    elif w < 510:
        c = (0.0, 1.0, (510 - w) / 20)
    elif w < 580:
        c = ((w - 510) / 70, 1.0, 0.0)
    elif w < 645:
        c = (1.0, (645 - w) / 65, 0.0)
    else:
        c = (1.0, 0.0, 0.0)
    k = 1.0 if 400 <= wl <= 700 else 0.4
    return tuple(k * x ** 2.2 for x in c)
