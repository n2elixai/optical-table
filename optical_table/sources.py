"""Realistic light sources and measured curves. Does not depend on Blender.

Gaussian beam by rays: position and angle are drawn from the same ellipse (Wigner distribution). The second moments of
such a set of rays give the 1/e² diameter of the real Gaussian beam after every lens; the focus is not a point
but the waist that diffraction allows. Interference and aperture diffraction are in waves.py.
"""
import io
import math
import re
import zipfile
from statistics import NormalDist
from xml.etree import ElementTree

from .i18n import tr

FWHM = math.sqrt(2.0 * math.log(2.0))       # full angle at half intensity = FWHM * 1/e² half angle
_inv = NormalDist().inv_cdf


def sequence(n, dims):
    """Evenly spread points in [0,1) (Roberts R sequence); the same in every run."""
    g = 1.5
    for _ in range(60):
        g = (1.0 + g) ** (1.0 / (dims + 1))
    step = [g ** -(k + 1) for k in range(dims)]
    return [[(0.5 + s * (i + 1)) % 1.0 for s in step] for i in range(n)]


_normal_cache = {}


def normal4(n):
    """n Gaussian samples in 4 dimensions; the first one is the center. The mean is exactly 0, the covariance exactly the identity."""
    if n in _normal_cache:
        return _normal_cache[n]
    half = [[_inv(min(max(u, 1e-6), 1 - 1e-6)) for u in p] for p in sequence((n - 1) // 2, 4)]
    pts = [[0.0] * 4] + [[s * v for v in p] for p in half for s in (1, -1)]
    # Gram-Schmidt: make the columns orthogonal with unit variance
    cols = [list(c) for c in zip(*pts)]
    for i, c in enumerate(cols):
        for q in cols[:i]:
            k = sum(a * b for a, b in zip(c, q)) / len(pts)
            c[:] = [a - k * b for a, b in zip(c, q)]
        s = math.sqrt(sum(a * a for a in c) / len(pts))
        c[:] = [a / s for a in c]
    if len(_normal_cache) > 8:
        _normal_cache.clear()
    _normal_cache[n] = out = [tuple(p) for p in zip(*cols)]
    return out


def gauss_rays(n, wl, dy, dz, div_y=0.0, div_z=0.0, m2=1.0):
    """Beam with its waist at the exit. dy, dz: 1/e² diameter (mm); div: full 1/e² angle (rad), calculated from M² if 0."""
    def axis(d, div):
        return d / 4.0, (div / 2.0 if div > 0 else m2 * wl * 1e-6 / (math.pi * d / 2.0)) / 2.0
    (sy, ty), (sz, tz) = axis(dy, div_y), axis(dz or dy, div_z or (0.0 if dz else div_y))
    return [((sy * a, sz * b), (ty * c, tz * d)) for a, b, c, d in normal4(n)]


def diode_rays(n, wl, fwhm_y, fwhm_z):
    """Bare laser diode: full angles at half intensity (rad); the size at the exit is at the diffraction limit."""
    out = []
    ty, tz = (max(f, 1e-4) / FWHM / 2.0 for f in (fwhm_y, fwhm_z))      # half of the 1/e² half angle (sigma)
    sy, sz = (wl * 1e-6 / (math.pi * 2.0 * t) / 2.0 for t in (ty, tz))
    lim = math.radians(80)
    for a, b, c, d in normal4(n):
        out.append(((sy * a, sz * b), tuple(math.tan(min(max(v, -lim), lim)) for v in (ty * c, tz * d))))
    return out


def led_rays(n, size, half):
    """Glowing surface of diameter size; the intensity is cos^m and drops to one half at the angle half (60° = Lambert)."""
    m = math.log(0.5) / math.log(math.cos(min(max(half, 0.01), math.radians(80))))
    out = [((0.0, 0.0), (0.0, 0.0))]
    for u, v, p, q in sequence(n - 1, 4):
        r, a = size / 2.0 * math.sqrt(p), 2 * math.pi * q
        c = max((1.0 - u) ** (1.0 / (m + 1.0)), 0.02)
        t, b = math.sqrt(1.0 - c * c) / c, 2 * math.pi * v
        out.append(((r * math.cos(a), r * math.sin(a)), (t * math.cos(b), t * math.sin(b))))
    return out


# --- spectrum and measured curves -----------------------------------------------------------------------------

def band(center, fwhm, n=7):
    """Splits a Gaussian spectrum into n wavelengths of equal power."""
    if fwhm <= 0:
        return (center,)
    s = fwhm / 2.3548
    return tuple(round(center + s * _inv((k + 0.5) / n), 2) for k in range(n))


def spectrum(points, n=9):
    """Splits a measured spectrum into n wavelengths of equal power."""
    pts = [(w, max(v, 0.0)) for w, v in points]
    acc = [0.0]
    for (a, p), (b, q) in zip(pts, pts[1:]):
        acc.append(acc[-1] + (b - a) * (p + q) / 2.0)
    if acc[-1] <= 0.0:
        return ()
    out, i = [], 0
    for k in range(n):
        want = acc[-1] * (k + 0.5) / n
        while acc[i + 1] < want:
            i += 1
        f = (want - acc[i]) / (acc[i + 1] - acc[i])
        out.append(round(pts[i][0] + f * (pts[i + 1][0] - pts[i][0]), 2))
    return tuple(dict.fromkeys(out))


def value(points, wl):
    """Linear interpolation of the curve; outside the measured range the value at the end is used."""
    if wl <= points[0][0]:
        return points[0][1]
    lo, hi = 0, len(points) - 1
    if wl >= points[hi][0]:
        return points[hi][1]
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if points[mid][0] <= wl else (lo, mid)
    (a, p), (b, q) = points[lo], points[hi]
    return p + (q - p) * (wl - a) / (b - a)


class CurveError(ValueError):
    pass


def _xlsx(raw):
    """Rows of the first sheet with data. Formulas and macros are not run; only stored values are read."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def xml(name):
            info = z.getinfo(name)
            if info.file_size > 40_000_000:
                raise CurveError(tr("File is too large"))
            data = z.read(info)
            if b"<!DOCTYPE" in data[:2000] or b"<!ENTITY" in data:
                raise CurveError(tr("No table of wavelength and value found in the file"))
            return ElementTree.fromstring(data)
        texts = []
        if "xl/sharedStrings.xml" in z.namelist():
            texts = ["".join(t.text or "" for t in si.iter(ns + "t")) for si in xml("xl/sharedStrings.xml").iter(ns + "si")]
        for name in sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            rows = []
            for r in xml(name).iter(ns + "row"):
                row = {}
                for c in r.iter(ns + "c"):
                    v = c.find(ns + "v")
                    col = re.match(r"[A-Z]+", c.get("r", "A"))[0]
                    k = 0
                    for ch in col:
                        k = k * 26 + ord(ch) - 64
                    if c.get("t") == "inlineStr":
                        row[k] = "".join(t.text or "" for t in c.iter(ns + "t"))
                    elif v is not None and v.text:
                        row[k] = texts[int(v.text)] if c.get("t") == "s" else v.text
                if row:
                    rows.append([row.get(k, "") for k in range(1, min(max(row), 200) + 1)])
            if sum(any(_number(c) is not None for c in r) for r in rows) >= 2:
                return rows
    return []


def _number(s):
    try:
        v = float(s.strip().rstrip("%").strip())
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def _text_rows(text):
    lines = [s for s in text.splitlines() if s.strip()]
    body = [s for s in lines if re.match(r"\s*\"?[\d.,+-]+", s)]
    sep = next((c for c in "\t;" if sum(c in s for s in body) > len(body) / 2), None)
    if sep is None and body and all(re.fullmatch(r"\s*\d+,\d+\s+[-+\d,.eE]+\s*", s) for s in body):
        sep = " "                                            # 400,5  0,98: comma as the decimal separator
    if sep is None:
        sep = "," if sum("," in s for s in body) > len(body) / 2 else " "
    out = []
    for s in lines:
        cells = s.split() if sep == " " else s.split(sep)
        cells = [c.strip().strip('"') for c in cells]
        out.append([c.replace(",", ".") if sep != "," and re.fullmatch(r"[-+]?\d+,\d+(?:[eE][-+]?\d+)?%?", c) else c for c in cells])
    return out


def read_table(raw):
    """CSV/TXT/XLSX -> [(title, [(nm, value)], is it percent)]; every column of values is a separate curve."""
    from .glasses import decode
    try:
        rows = _xlsx(raw) if raw[:2] == b"PK" else _text_rows(decode(raw))
    except (zipfile.BadZipFile, KeyError, IndexError, ElementTree.ParseError, TypeError):
        rows = []
    nums = [[_number(c) for c in r] for r in rows]
    width = max(map(len, nums), default=0)
    count = [sum(len(r) > k and r[k] is not None for r in nums) for k in range(width)]
    good = [k for k in range(width) if count[k] >= max(2, max(count) / 2)] if width else []
    first = next((i for i, r in enumerate(nums) if good and sum(len(r) > k and r[k] is not None for k in good) >= 2), None)
    if len(good) < 2 or first is None:
        raise CurveError(tr("No table of wavelength and value found in the file"))
    head = rows[first - 1] if first else []
    out, x = [], good[0]
    for k in good[1:]:
        name = head[k] if k < len(head) else ""
        if re.search(r"wavelength|\(nm\)|\bnm\b|µm|\bum\b", name, re.I) and not re.search("%|refl|trans", name, re.I):
            x = k                                            # there can be several tables side by side
            continue
        pts = sorted({r[x]: r[k] for r in nums if len(r) > max(x, k) and r[x] is not None and r[k] is not None}.items())
        if len(pts) < 2:
            continue
        if pts[-1][0] < 30:                                  # micrometers
            pts = [(w * 1000.0, v) for w, v in pts]
        if not 100 < pts[0][0] < pts[-1][0] < 30000:
            continue
        top = max(v for _, v in pts)
        out.append((name or "%d" % (k + 1), pts, "%" in name or top > 1.5))
    if not out:
        raise CurveError(tr("No table of wavelength and value found in the file"))
    return out[:30]


def thin(points, limit=400):
    """Thins out the points for storage in the file."""
    step = max(1, math.ceil(len(points) / limit))
    out = points[::step]
    return out if out[-1] == points[-1] else out + [points[-1]]


# --- visible body of the beam ---------------------------------------------------------------------------------

def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _unit(a):
    k = math.sqrt(_dot(a, a))
    return (a[0] / k, a[1] / k, a[2] / k)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _root(a, b, c):
    """Symmetric square root of the positive matrix [[a, b], [b, c]]."""
    s = math.sqrt(max(a * c - b * b, 0.0))
    t = math.sqrt(max(a + c + 2 * s, 1e-30))
    return (a + s) / t, b / t, (c + s) / t


EDGE = 1.5          # the body ends at this multiple of the 1/e² radius (1% brightness there)


def body(segments, floor=0.0, sides=24, steps=14, spread=0.3):
    """Beam body from rays that follow the same path: (rings, axis, equivalent radius of the cross-sections) or None.

    floor: smallest body radius that is drawn (so a thin beam does not vanish on the display). The cross-section is the 1/e² ellipse from the covariance of the rays (with astigmatism).
    """
    total = sum(s.power for s in segments)
    if len(segments) < 12 or total <= 0:
        return None
    n = len(segments)
    mean = lambda vs: tuple(sum(v[i] for v in vs) / n for i in range(3))  # noqa: E731
    dirs = [_unit(tuple(b - a for a, b in zip(s.p0, s.p1))) for s in segments]
    axis = _unit(mean(dirs))
    c0, c1 = mean([s.p0 for s in segments]), mean([s.p1 for s in segments])
    u = _unit(_cross(axis, (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (1.0, 0.0, 0.0)))
    v = _cross(axis, u)
    rows = []
    for s, d in zip(segments, dirs):
        k = _dot(d, axis)
        if k < 0.2:
            return None
        q = tuple(a - b for a, b in zip(s.p0, c0))
        z, mu, mv = _dot(q, axis), _dot(d, u) / k, _dot(d, v) / k
        rows.append((_dot(q, u) - z * mu, _dot(q, v) - z * mv, mu, mv))
    avg = [sum(r[i] for r in rows) / n for i in range(4)]
    cov = [[sum((r[i] - avg[i]) * (r[j] - avg[j]) for r in rows) / n for j in range(4)] for i in range(4)]
    if math.sqrt(max(cov[2][2], cov[3][3])) > spread:
        return None

    low2 = (floor / (2.0 * EDGE)) ** 2

    def section(z):
        a = cov[0][0] + 2 * z * cov[0][2] + z * z * cov[2][2]
        b = cov[0][1] + z * (cov[0][3] + cov[1][2]) + z * z * cov[2][3]
        c = cov[1][1] + 2 * z * cov[1][3] + z * z * cov[3][3]
        return (avg[0] + z * avg[2], avg[1] + z * avg[3]), _root(max(a, 1e-14) + low2, b, max(c, 1e-14) + low2)

    def edge(z, cos, sin):
        (a, b), (p, q, r) = section(z)
        k = 2.0 * EDGE
        a, b = a + k * (p * cos + q * sin), b + k * (q * cos + r * sin)
        return tuple(c0[i] + z * axis[i] + a * u[i] + b * v[i] for i in range(3))

    z1 = _dot(tuple(b - a for a, b in zip(c0, c1)), axis)
    if z1 <= 1e-6:
        return None
    for z in (0.0, z1):
        # A set that is empty in the middle (rays past the edge of a part) is not a beam; for a Gaussian this ratio is 22%
        (a, b), (p, q, r) = section(z)
        det, inside = p * r - q * q, 0
        for y0, x0, my, mx in rows:
            dy, dx = y0 + z * my - a, x0 + z * mx - b
            inside += ((r * dy - q * dx) ** 2 + (p * dx - q * dy) ** 2) < 0.5 * det * det
        if inside < 0.09 * n:
            return None
    # Cross-sections: evenly spaced, and denser around the waist
    marks = {k / steps for k in range(steps + 1)} | {0.01, 0.03}
    for i in (0, 1):
        if cov[i + 2][i + 2] > 1e-16:
            zw = -cov[i][i + 2] / cov[i + 2][i + 2]
            low = max(cov[i][i] - cov[i][i + 2] ** 2 / cov[i + 2][i + 2], 0.0)
            zr = math.sqrt(low / cov[i + 2][i + 2])
            for k in (-6, -3, -1.5, -0.7, 0, 0.7, 1.5, 3, 6):
                f = (zw + k * zr) / z1
                if 0.0 < f < 1.0:
                    marks.add(f)
    marks = sorted(marks)

    def cut(plane, point, z, cos, sin):
        """Extends a point of the ring to the tilted surface (mirror, prism)."""
        slope = _dot(plane, axis)
        if abs(slope) < 0.15:
            return z
        for _ in range(3):
            p = edge(z, cos, sin)
            z -= _dot(tuple(a - b for a, b in zip(p, point)), plane) / slope
        return z

    n0, n1 = segments[0].n0 or axis, segments[0].n1 or axis
    rim = []
    for k in range(sides):
        t = 2 * math.pi * k / sides
        cos, sin = math.cos(t), math.sin(t)
        a, b = cut(n0, c0, 0.0, cos, sin), cut(n1, c1, z1, cos, sin)
        rim.append((cos, sin, a, max(b, a)))
    rings = [[edge(a + f * (b - a), cos, sin) for cos, sin, a, b in rim] for f in marks]
    # frames: two vectors that turn the ellipse into the unit circle; the brightness is found by taking the view direction in that space
    width, frames = [], []
    for f in marks:
        p, q, r = section(f * z1)[1]
        width.append(2.0 * math.sqrt(max(p * r - q * q, 1e-14)))
        k = max(p, r)
        frames.append((tuple((r * a - q * b) / k for a, b in zip(u, v)), tuple((p * b - q * a) / k for a, b in zip(u, v))))
    (ca, cb), _ = section(z1)
    center = tuple(c0[i] + z1 * axis[i] + ca * u[i] + cb * v[i] for i in range(3))
    return {"rings": rings, "axis": axis, "width": width, "frames": frames, "power": total, "wl": segments[0].wl, "end": center}
