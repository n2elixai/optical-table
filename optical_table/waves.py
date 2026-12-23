"""Interference on a screen. Does not depend on Blender (uses numpy).

The wave of a beam on the screen is found from the set of rays that follow the same path (optics.ScreenHit.key):
  width      : covariance of the ray positions
  wavefront  : slope of the direction over position (eikonal equation: phase gradient = k · tangential part of the ray)
  Gouy phase : linear map from the start samples of the rays to the screen (complex ABCD)
  phase      : optical path of the central ray
Fields are added with their polarizations. Different sources and different wavelengths do not interfere.
A beam cut at the edge of a lens or mirror counts as Gaussian; diffraction is calculated only at openings (optics.Iris).

Diffraction: the open part of the wave at the opening is stored on a grid (Opening), and new rays start there. Their
arrival at the screen gives the ray matrix (ABCD) between opening and screen; the field on the screen is the Collins
(Huygens-Fresnel) integral (Wave). Lenses, mirrors and several openings in a row are therefore included automatically.

Camera (camera): an uncut laser beam without aberrations is put on the pixels with its true Gaussian shape, the others by
smoothing the ray points (with their mean and width preserved).
"""
import math
from dataclasses import dataclass

import numpy as np

from . import optics, sources

SIZE = 192              # edge of the picture (pixels)
MIN_RAYS = 12


@dataclass
class Beam:
    source: str
    wl: float
    slice: float            # slice of the spectrum that this wavelength represents (nm)
    coherence: float
    power: float
    center: np.ndarray      # position of the central ray on the screen (y, z)
    mean: np.ndarray        # center of the intensity
    cov: np.ndarray
    slope: np.ndarray       # tangential part of the direction of the central ray
    curve: np.ndarray       # derivative of the direction by position (1/mm)
    opl: float
    gouy: float
    pol: np.ndarray
    shift: float = 0.0      # phase added by a diffraction grating (mm); does not affect coherence
    smooth: bool = True     # the Gaussian shape is intact
    key: tuple = None

    def intensity(self, y, z):
        """mW/mm²"""
        inv, det = np.linalg.inv(self.cov), np.linalg.det(self.cov)
        a, b = y - self.mean[0], z - self.mean[1]
        q = inv[0, 0] * a * a + 2 * inv[0, 1] * a * b + inv[1, 1] * b * b
        return self.power / (2 * math.pi * math.sqrt(det)) * np.exp(-0.5 * q)

    def path(self, y, z):
        """Optical path of the wavefront (mm), without the Gouy phase."""
        a, b, k = y - self.center[0], z - self.center[1], self.curve
        return self.opl + self.shift + self.slope[0] * a + self.slope[1] * b + 0.5 * (k[0, 0] * a * a + 2 * k[0, 1] * a * b + k[1, 1] * b * b)

    def gradient(self, y, z):
        a, b, k = y - self.center[0], z - self.center[1], self.curve
        return self.slope[0] + k[0, 0] * a + k[0, 1] * b, self.slope[1] + k[0, 1] * a + k[1, 1] * b

    def flat(self, y, z):
        """Complex amplitude without the part of the wavefront given by path() (√mW/mm)."""
        return np.sqrt(self.intensity(y, z)) * np.exp(1j * self.gouy)

    def box(self, reach):
        """Rectangle covered by the light: (smallest y z, largest y z)."""
        d = reach * np.sqrt(np.diag(self.cov))
        return self.mean - d, self.mean + d


GRID = 256              # samples of the wave at the opening (per edge)


def _chain(a, b, c):
    """a @ b @ c. On Apple processors, old numpy (Blender 4.2) warns of an overflow although the result is right."""
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        return a @ b @ c


class Opening:
    """Wave behind an opening. Coordinates are in the plane of the opening; start: (y, z, slope y, slope z) of the rays that leave it."""

    def __init__(self, beam, iris, excess):
        self.beam, self.iris, self.excess = beam, iris, excess
        self.lo, self.hi = beam.box(4.0)
        box = iris.box()
        if box:
            self.lo, self.hi = np.maximum(self.lo, -np.array(box)), np.minimum(self.hi, box)
        self.grids, self.center = {}, np.zeros(2)
        self.power = 0.0
        if min(self.hi - self.lo) <= 0.0:
            return
        y, z, u = self.grid(0.0)
        light = np.abs(u) ** 2
        self.power = float(light.sum()) * (y[1] - y[0]) * (z[1] - z[0])
        if self.power > 0.0:
            self.center = np.array((light.sum(axis=0) @ y, light.sum(axis=1) @ z)) / light.sum()
            self.grids[0.0] = y - self.center[0], z - self.center[1], u         # the grid is relative to this center now
        self.slope = np.array(beam.gradient(*self.center))
        self.wide = np.sqrt(np.diag(beam.cov))
        self.feature = np.array(iris.feature())
        self.ray_power, self.start, self.frame = 0.0, None, None

    def grid(self, angle):
        """(p, q, field[q][p]): grid turned by angle from the axes of the opening, relative to the center."""
        key = round(angle, 6)
        if key not in self.grids:
            c, s = math.cos(angle), math.sin(angle)
            corners = np.array([(y, z) for y in (self.lo[0], self.hi[0]) for z in (self.lo[1], self.hi[1])]) - self.center
            corners = corners @ np.array(((c, -s), (s, c)))
            a, b = corners.min(axis=0), corners.max(axis=0)
            step = (b - a) / GRID
            p, q = (a[i] + (np.arange(GRID) + 0.5) * step[i] for i in (0, 1))
            sub = 4                                     # cells at the edge pass as much as they are open
            fp, fq = (a[i] + (np.arange(GRID * sub) + 0.5) * step[i] / sub for i in (0, 1))
            fp, fq = np.meshgrid(fp, fq)
            shape = self.iris.is_open(self.center[0] + c * fp - s * fq, self.center[1] + s * fp + c * fq)
            shape = shape.reshape(GRID, sub, GRID, sub).mean(axis=(1, 3))
            pp, qq = np.meshgrid(p, q)
            u = self.beam.flat(self.center[0] + c * pp - s * qq, self.center[1] + s * pp + c * qq)
            self.grids[key] = p, q, u * shape
        return self.grids[key]

    def launch(self, n):
        """n rays behind the opening: positions follow the intensity, angles the main spot of the diffraction; ray 0 is the center."""
        y, z, u = self.grid(0.0)
        rays = np.array(sources.sequence(n, 4))
        at = _draw(np.abs(u) ** 2, y, z, rays[:, 0], rays[:, 1])
        k = 2 * math.pi / (self.beam.wl * 1e-6)
        gauss = 2.0 / (k * self.wide)                   # 1/e² half angle of the Gaussian beam
        limit = np.minimum(np.maximum(1.22 * 2 * math.pi / k / np.minimum(self.feature, self.hi - self.lo), 2 * gauss), 0.7)
        ty, tz = (v * (np.arange(96) * 2 + 1 - 96) / 96 for v in limit)
        far = np.abs(_chain(np.exp(-1j * k * np.outer(tz, z)), u, np.exp(-1j * k * np.outer(y, ty)))) ** 2
        angle = _draw(far, ty, tz, rays[:, 2], rays[:, 3])
        at[1:] -= at[1:].mean(axis=0)                   # keeps the sampling from shifting the center of the spot
        angle[1:] += np.array((far.sum(axis=0) @ ty, far.sum(axis=1) @ tz)) / far.sum() - angle[1:].mean(axis=0)
        if self.excess.any():
            w, v = np.linalg.eigh(self.excess)
            angle += np.array(sources.normal4(n))[:, :2] * np.sqrt(np.maximum(w, 0.0)) @ v.T
        at[0] = angle[0] = 0.0
        slope = at @ self.beam.curve + angle
        size = np.linalg.norm(slope + self.slope, axis=1)
        slope = (slope + self.slope) * np.minimum(1.0, 0.98 / np.maximum(size, 1e-12))[:, None] - self.slope
        self.start = np.hstack((at, slope))
        self.ray_power = self.power / n
        return at + self.center, slope + self.slope


def _draw(weight, x, y, u, v):
    """(x, y) points drawn from the map [y][x] by weight; u, v: uniform sequences in [0, 1)."""
    rows = np.cumsum(weight.sum(axis=1))
    r = np.minimum(np.searchsorted(rows, v * rows[-1], side="right"), len(y) - 1)
    f = (v * rows[-1] - (rows[r] - weight.sum(axis=1)[r])) / np.maximum(weight.sum(axis=1)[r], 1e-300) - 0.5
    line = np.cumsum(weight[r], axis=1)
    c = np.minimum((line <= (u * line[:, -1])[:, None]).sum(axis=1), len(x) - 1)
    i = np.arange(len(r))
    g = (u * line[:, -1] - (line[i, c] - weight[r, c])) / np.maximum(weight[r, c], 1e-300) - 0.5
    return np.column_stack((x[c] + g * (x[1] - x[0]), y[r] + f * (y[1] - y[0])))


def diffract(iris, rays, hits, src):
    """Rays behind the opening; None if the beam is not cut or its wave is unknown (the rays continue geometrically)."""
    found = beams(hits, {src.name: src}, both_sides=True)
    if not found:
        return None
    beam = found[0]
    lo, hi = beam.box(5.0)
    y, z = np.meshgrid(*(np.linspace(a, b, 65) for a, b in zip(lo, hi)))
    light = beam.intensity(y, z)
    shut = ~iris.is_open(y, z) & (y ** 2 + z ** 2 <= iris.r1 ** 2)
    if light[shut].sum() < 1e-5 * light.sum() and not _near(iris, beam):
        return None
    limit = (beam.wl * 1e-6 / (4 * math.pi)) ** 2 * np.linalg.inv(beam.cov)
    if isinstance(beam, Wave):
        excess = beam.d @ beam.opening.excess @ beam.d.T
    else:
        s = np.array([h.dir[1:] for h in hits])
        excess = np.cov(s.T, bias=True) - beam.curve @ beam.cov @ beam.curve - limit
        w, v = np.linalg.eigh((excess + excess.T) / 2)
        excess = (v * np.where(w > 0.05 * np.linalg.eigvalsh(limit), w, 0.0)) @ v.T
    opening = Opening(beam, iris, excess)
    if opening.power <= 1e-12 * beam.power:
        return []
    chief = next(r for r in rays if r.sample == 0)
    hit = next(h for h in hits if h.sample == 0)
    side = 1.0 if hit.dir[0] > 0.0 else -1.0
    at, slope = opening.launch(src.bundle())
    old, out = chief.dir, []
    trail = hash((chief.trail, iris.name, "OPEN"))
    for i, ((y, z), (sy, sz)) in enumerate(zip(at, slope)):
        d = iris.dir_world((side * math.sqrt(max(1.0 - sy * sy - sz * sz, 0.0)), float(sy), float(sz)))
        move = optics.turn(old, d)
        frame = chief.frame and i == 0 and tuple(map(move, chief.frame)) or None
        if i == 0:
            opening.frame = frame and np.array([iris.dir_local(v)[1:] for v in frame])
        out.append(optics.replace(
            chief, pos=iris.to_world((0.0, float(y), float(z))), dir=d, power=opening.ray_power, sample=i,
            opl=float(beam.path(y, z)) - beam.shift, trail=trail, pol=tuple(map(move, chief.pol)), frame=frame, opening=opening))
    return out


def _near(iris, beam):
    """Is a small obstacle, which the coarse grid could miss, inside the beam?"""
    if iris.form != "DISC":
        return False
    size = iris.r0
    share = size ** 2 / 2 / math.sqrt(np.linalg.det(beam.cov)) * float(
        beam.intensity(0.0, 0.0) / max(beam.intensity(*beam.mean), 1e-300))
    return share > 1e-5


@dataclass
class Wave(Beam):
    """Wave that arrives at the screen from an opening. a, b, c, d: ray matrix from the plane of the opening to the screen."""
    opening: Opening = None
    a: np.ndarray = None
    b: np.ndarray = None
    c: np.ndarray = None
    d: np.ndarray = None
    gain: float = 1.0       # losses on the way

    def prepare(self, frame):
        """Splits the ray matrix into two perpendicular axes: a one-dimensional integral per axis is enough."""
        o, wl = self.opening, self.wl * 1e-6
        a, c = self.a + self.b @ o.beam.curve, self.c + self.d @ o.beam.curve
        step = max((o.hi - o.lo) / GRID)
        thin = np.linalg.norm(a) * step ** 2 / (0.3 * wl)           # closer than this the grid cannot resolve the wave
        main = self.b if np.linalg.norm(self.b) > thin else a
        turn = 0.0
        for m in (main, a):
            s, v = np.linalg.svd(m)[1:]
            if s[0] - s[1] > 0.01 * s[0]:
                turn = math.atan2(v[0, 1], v[0, 0])
                turn -= math.pi / 2 * round(turn / (math.pi / 2))
                break
        self.turn = 0.0 if abs(turn) < 2e-3 else turn
        cos, sin = math.cos(self.turn), math.sin(self.turn)
        v = np.array(((cos, -sin), (sin, cos)))
        x, _, y = np.linalg.svd(main @ v)
        r = x @ y
        self.r = r = np.where(abs(r) < 2e-3, 0.0, r)       # noise of the rays
        self.ka, self.kb, self.kc, self.kd = (np.diag(r.T @ m @ v).copy() for m in (a, self.b, c, self.d))
        p, q, _ = o.grid(self.turn)
        self.steps = np.array((p[1] - p[0], q[1] - q[0]))
        low = abs(self.ka) * self.steps ** 2 / (0.3 * wl)
        near = abs(self.kb) < low
        if near.any():
            self.kb = np.where(near, np.where(self.kb < 0, -low, low), self.kb)
            self.kd = np.where(near, (1.0 + self.kb * self.kc) / np.where(self.ka == 0, 1.0, self.ka), self.kd)
        # Every passage through a focus shifts the wave by a quarter period (Gouy); the sign is read from the axes carried with the ray
        b = r @ np.diag(self.kb) @ v.T
        if frame is not None and o.frame is not None:
            b = np.array(frame)[:, 1:] @ b @ o.frame.T
        self.gouy = -math.pi / 2 * (1 + int((np.linalg.eigvalsh((b + b.T) / 2) < 0).sum()))
        self.spread = self.b @ o.excess @ self.b.T
        self.cache = {}

    def _kernel(self, i, out, src):
        """One-dimensional propagation from points of the opening to points of the screen along axis i."""
        wl, a, b, d, h = self.wl * 1e-6, self.ka[i], self.kb[i], self.kd[i], self.steps[i]
        out = out[:, None]
        slope = (a * src - out) / b
        phase = math.pi / wl * (a / b * src ** 2 - 2 * out * src / b + d / b * out ** 2)
        return np.exp(1j * phase) * np.sinc(slope * h / wl) * h / math.sqrt(wl * abs(b))

    def _lines(self, p, q):
        """Field on a rectangular grid: p, q are coordinates of the screen axis turned by r."""
        x, y, u = self.opening.grid(self.turn)
        return math.sqrt(self.gain) * np.exp(1j * self.gouy) * _chain(self._kernel(1, q, y), u, self._kernel(0, p, x).T)

    def flat(self, y, z, bent=True):
        """bent=False: without removing the wavefront, if only the magnitude is needed (faster)."""
        y, z = np.asarray(y, float), np.asarray(z, float)
        if y.ndim < 2:
            return self.flat(y.reshape(1, -1), z.reshape(1, -1), bent).reshape(y.shape)
        dy, dz, k = y - self.center[0], z - self.center[1], 2 * math.pi / (self.wl * 1e-6)

        def bend(dy, dz):
            if not bent:
                return 1.0
            c = self.curve
            return np.exp(-0.5j * k * (c[0, 0] * dy * dy + 2 * c[0, 1] * dy * dz + c[1, 1] * dz * dz))
        r = self.r
        square = (y[0] == y).all() and (z[:, :1] == z).all()
        if square and r[0, 1] == r[1, 0] == 0.0:
            return self._lines(dy[0] * r[0, 0], dz[:, 0] * r[1, 1]) * bend(dy, dz)
        if square and r[0, 0] == r[1, 1] == 0.0:
            return self._lines(dz[:, 0] * r[1, 0], dy[0] * r[0, 1]).T * bend(dy, dz)
        p, q = r[0, 0] * dy + r[1, 0] * dz, r[0, 1] * dy + r[1, 1] * dz
        n = min(max(640, *y.shape), 1024) if y.size > 1 else 4
        gp, gq = (np.linspace(v.min() - 1e-9, v.max() + 1e-9, n) for v in (p, q))
        pp, qq = np.meshgrid(gp, gq)
        e = self._lines(gp, gq) * bend(r[0, 0] * pp + r[0, 1] * qq, r[1, 0] * pp + r[1, 1] * qq)
        if not bent:
            e = np.abs(e)
        i, j = (p - gp[0]) / (gp[1] - gp[0]), (q - gq[0]) / (gq[1] - gq[0])
        i0, j0 = np.clip(i.astype(int), 0, n - 2), np.clip(j.astype(int), 0, n - 2)
        i, j = i - i0, j - j0
        return (e[j0, i0] * (1 - i) * (1 - j) + e[j0, i0 + 1] * i * (1 - j) + e[j0 + 1, i0] * (1 - i) * j + e[j0 + 1, i0 + 1] * i * j)

    def intensity(self, y, z):
        y, z = np.asarray(y, float), np.asarray(z, float)
        if y.ndim < 2 or min(y.shape) < 2:
            return np.abs(self.flat(y, z, False)) ** 2
        key = (y.shape, float(y[0, 0]), float(z[0, 0]), float(y[-1, -1]))
        if key in self.cache:
            return self.cache[key]
        cell, p = float(y[0, 1] - y[0, 0]), self.steps * GRID
        fine = float(min(self.wl * 1e-6 * abs(self.kb) / p))        # finest fringe
        n = min(max(math.ceil(3 * cell / fine), 1), max(768 // max(y.shape), 1), 4 if np.count_nonzero(self.r) == 2 else 2)
        off = ((np.arange(n) + 0.5) / n - 0.5) * cell
        yy, zz = np.meshgrid((y[0][:, None] + off).ravel(), (z[:, 0][:, None] + off).ravel())
        out = (np.abs(self.flat(yy, zz, False)) ** 2).reshape(y.shape[0], n, y.shape[1], n).mean(axis=(1, 3))
        k = self.spread
        if np.trace(k) > (0.3 * cell) ** 2:             # M² > 1: sum of independent tilted beams
            size = tuple(2 * s for s in y.shape)
            fy, fz = 2 * math.pi * np.fft.rfftfreq(size[1], cell), 2 * math.pi * np.fft.fftfreq(size[0], cell)[:, None]
            blur = np.exp(-0.5 * (k[0, 0] * fy ** 2 + 2 * k[0, 1] * fy * fz + k[1, 1] * fz ** 2))
            out = np.maximum(np.fft.irfft2(np.fft.rfft2(out, s=size) * blur, s=size)[:y.shape[0], :y.shape[1]], 0.0)
        self.cache = {key: out}
        return out

    def box(self, reach):
        o, wl = self.opening, self.wl * 1e-6
        cos, sin = abs(math.cos(self.turn)), abs(math.sin(self.turn))
        gauss = 1 / (4 * math.pi * o.wide)
        cut = o.feature < 4 * o.wide
        far = np.where(cut, 1.4 / np.minimum(o.feature, 1e9), gauss)
        far = np.array((cos * far[0] + sin * far[1], sin * far[0] + cos * far[1]))
        p, q, _ = o.grid(self.turn)
        ends = [np.sort(k * np.array((v[0], v[-1]))) for k, v in zip(self.ka, (p, q))]
        add = reach * wl * abs(self.kb) * far
        if reach < 4.0 and o.iris.form == "SLIT":       # picture: the envelope in the middle and one on each side are enough
            add = 0.5 * add
        corners = np.array([(s, t) for s in (ends[0][0] - add[0], ends[0][1] + add[0])
                            for t in (ends[1][0] - add[1], ends[1][1] + add[1])]) @ self.r.T + self.center
        soft = reach * np.sqrt(np.diag(self.spread))
        return corners.min(axis=0) - soft, corners.max(axis=0) + soft


def _wave(beam, group, first):
    """Wave from the map of the rays between opening and screen."""
    o = first.opening
    x = o.start[[h.sample for h in group]]
    y = np.array([(h.y - first.y, h.z - first.z, h.dir[1] - first.dir[1], h.dir[2] - first.dir[2]) for h in group])
    scale = x.std(axis=0) + 1e-15
    m = (np.linalg.lstsq(x / scale, y, rcond=None)[0] / scale[:, None]).T
    # Rays that did not arrive but should have landed among the others were cut on the way (at the edge of a lens)
    at = o.start @ m[:2].T
    lo, hi = y[:, :2].min(axis=0), y[:, :2].max(axis=0)
    due = ((at >= lo) & (at <= hi)).all(axis=1).sum()
    gain = float(np.mean([h.power for h in group])) / o.ray_power * min(len(group) / max(due, 1), 1.0)
    wave = Wave(**beam.__dict__, opening=o, a=m[:2, :2], b=m[:2, 2:], c=m[2:, :2], d=m[2:, 2:], gain=gain)
    wave.prepare(first.frame)
    return wave


@dataclass
class Pattern:
    center: tuple           # center of the picture on the screen axes (mm)
    half: float             # half edge of the picture (mm)
    rgb: np.ndarray         # [z row][y column], linear color; brightest point 1
    power: float            # power on the screen including interference (mW)
    contrast: float         # (Imax - Imin) / (Imax + Imin), where the beams overlap most
    spacing: float          # fringe spacing at the same place (mm); inf without tilt
    path: float             # path difference of the two strongest beams (mm)
    fine: bool              # the fringes are finer than a pixel
    fringes: bool = True
    image: np.ndarray = None    # camera: mW/mm² per pixel (or group of pixels), [z row][y column]
    cell: float = 0.0           # edge of a cell of image (mm)
    peak: float = 0.0           # brightest point, at real pixel size for a small spot (mW/mm²)
    diffraction: bool = False   # the pattern contains aperture diffraction
    fwhm: tuple = (0.0, 0.0)    # full width at half maximum of the cross-sections through the brightest point (y, z)


def slices(waves):
    """Slice represented by each wavelength (nm); 0 for a single wavelength."""
    w = sorted(waves)
    if len(w) < 2:
        return {w[0]: 0.0}
    return {v: (w[min(i + 1, len(w) - 1)] - w[max(i - 1, 0)]) / (2 if 0 < i < len(w) - 1 else 1) for i, v in enumerate(w)}


def _gouy(rows, hits, first, src, wl):
    """N = (A + B·Q0)·σ in the axes carried with the central ray; phase -arg(det)/2, the branches of the eigenvalues are chosen together."""
    n = src.bundle()
    xi = np.array(sources.normal4(n))
    start = np.array([p for p, _ in (sources.gauss_rays(n, wl, *src.size, *src.spread, src.m2) if src.model == "GAUSS"
                                     else sources.diode_rays(n, wl, *src.spread))])
    sigma = start.std(axis=0)
    used = np.column_stack((np.ones(len(hits)), xi[[h.sample for h in hits]]))
    delta = np.column_stack((np.zeros(len(hits)), rows - np.array((first.y, first.z))))
    x = np.linalg.lstsq(used, delta @ np.array(first.frame).T, rcond=None)[0]
    m = (x[1:3] + 1j * x[3:5]).T / sigma
    a, b = np.angle(np.linalg.eigvals(m))
    b -= 2 * math.pi * round((b - a) / (2 * math.pi))
    rest = ((delta - used @ np.linalg.lstsq(used, delta, rcond=None)[0]) ** 2).sum()
    whole = len(hits) == n and rest < 0.02 * ((delta - delta.mean(axis=0)) ** 2).sum()
    return -(a + b) / 2, whole


def beams(hits, by_name, both_sides=False):
    """Beams that reach the screen from the front and whose wave is known."""
    groups = {}
    for h in hits:
        src = by_name.get(h.source)
        if h.key and (h.dir[0] > 0.0 or both_sides) and src and src.model in ("GAUSS", "DIODE"):
            groups.setdefault(h.key, []).append(h)
    out = []
    for group in groups.values():
        first = next((h for h in group if h.sample == 0), None)
        if first is None or len(group) < MIN_RAYS:
            continue
        src = by_name[first.source]
        rows = np.array([(h.y, h.z) for h in group])
        w = np.array([h.power for h in group])
        dirs = np.array([h.dir[1:] for h in group])
        mean = np.average(rows, axis=0, weights=w)
        d = (rows - mean) * w[:, None] / w.sum()
        cov = d.T @ (rows - mean) + np.eye(2) * 1e-12
        curve = np.linalg.solve(cov, d.T @ (dirs - np.average(dirs, axis=0, weights=w)))
        gouy, smooth = (0.0, True) if first.opening else _gouy(rows, group, first, src, first.wl)
        beam = Beam(first.source, first.wl, slices(src.wavelengths)[first.wl], src.coherence, float(w.sum()),
                        np.array((first.y, first.z)), mean, cov, np.array(first.dir[1:]), (curve + curve.T) / 2,
                    first.opl, gouy, np.array(first.pol), first.shift, smooth, first.key)
        out.append(_wave(beam, group, first) if first.opening else beam)
    return out


def _coherence(a, b, path):
    """Visibility versus path difference: the measured slice of the spectrum (Gaussian) and the width of the laser line."""
    g, path = 1.0, path - (b.shift - a.shift)
    if a.slice:
        g = np.exp(-(math.pi * path * 1e6 * a.slice / a.wl ** 2) ** 2 / (4 * math.log(2)))
    if a.coherence:
        g = g * np.exp(-np.abs(path) / a.coherence)
    return g


def _pairs(found):
    """Pairs of interfering beams: (a, b, polarization product, center of the overlap, overlapping power)."""
    out = []
    for i, a in enumerate(found):
        for b in found[i + 1:]:
            if a.source != b.source or a.wl != b.wl:
                continue
            both = np.linalg.inv(np.linalg.inv(a.cov) + np.linalg.inv(b.cov))
            where = both @ (np.linalg.solve(a.cov, a.mean) + np.linalg.solve(b.cov, b.mean))
            gap = a.mean - b.mean
            total = (a.cov + b.cov) / 2
            over = math.exp(-gap @ np.linalg.solve(total, gap) / 8) * (
                np.linalg.det(a.cov) * np.linalg.det(b.cov) / np.linalg.det(total) ** 2) ** 0.25
            if over > 0.02:
                c = np.sum(a.pol.conj() * b.pol) / len(a.pol)
                out.append((a, b, c, where, over * math.sqrt(a.power * b.power)))
    return out


def _mutual(a, b, c, where):
    """∫ 2·Re(Ea*·Eb) dA: overlap of two Gaussian waves in closed form."""
    k = 2 * math.pi / (a.wl * 1e-6)
    if isinstance(a, Wave) or isinstance(b, Wave):
        (la, ha), (lb, hb) = a.box(4.5), b.box(4.5)
        lo, hi = np.maximum(la, lb), np.minimum(ha, hb)
        if min(hi - lo) <= 0.0:
            return 0.0
        side = float(max(hi - lo)) / 2
        axis = (np.arange(384) + 0.5) / 192 - 1
        y, z = np.meshgrid(*((lo + hi)[:, None] / 2 + side * axis))
        return float(_term(a, b, c, y, z, side / 192).sum()) * (side / 192) ** 2
    ia, ib = np.linalg.inv(a.cov), np.linalg.inv(b.cov)
    y, z = where
    # exponent around where: -½ rᵀMr + gᵀr + constant
    m = (ia + ib) / 2 - 1j * k * (b.curve - a.curve)
    g = -(ia @ (where - a.mean) + ib @ (where - b.mean)) / 2 + 1j * k * (np.array(b.gradient(y, z)) - np.array(a.gradient(y, z)))
    path = b.path(y, z) - a.path(y, z)
    peak = math.sqrt(a.intensity(y, z) * b.intensity(y, z))
    det = m[0, 0] * m[1, 1] - m[0, 1] ** 2
    area = 2 * math.pi / (np.sqrt(m[0, 0]) * np.sqrt(det / m[0, 0])) * np.exp(0.5 * g @ np.linalg.solve(m, g))
    return 2 * float((c * np.exp(1j * (k * path + b.gouy - a.gouy)) * area).real) * peak * float(_coherence(a, b, path))


def pattern(hits, by_name, size=SIZE):
    """Interference and diffraction pattern on the screen; None if there is neither."""
    found = beams(hits, by_name)
    strong = max((b.power for b in found), default=0.0)
    found = sorted((b for b in found if b.power > 1e-4 * strong), key=lambda b: -b.power)[:60]
    pairs = _pairs(found)
    waves = [b for b in found if isinstance(b, Wave)]
    if not pairs and not waves:
        return None
    lo, hi = _extent({id(b): b for b in [b for p in pairs for b in p[:2]] + waves}.values())
    center, half = (lo + hi) / 2, float(max(hi - lo)) / 2
    axis = (np.arange(size) + 0.5) / size * 2 - 1
    y, z = np.meshgrid(center[0] + half * axis, center[1] + half * axis)
    pixel = 2 * half / size

    maps = {b.wl: 0.0 for b in found}
    for b in found:
        maps[b.wl] = maps[b.wl] + b.intensity(y, z)
    _interfere(maps, pairs, y, z, pixel)
    power = sum(b.power for b in found) + sum(_mutual(*p[:4]) for p in pairs)
    rgb = _colors(maps)
    contrast, spacing, path = _fringes(found, pairs) if pairs else (0.0, math.inf, 0.0)
    out = Pattern(tuple(map(float, center)), half, rgb, max(float(power), 0.0), contrast,
                  spacing if spacing < 20 * half else math.inf, path, spacing < 2 * pixel, bool(pairs), diffraction=bool(waves))
    if waves:
        total = np.maximum(sum(maps.values()), 0.0)
        r, c = np.unravel_index(int(np.argmax(total)), total.shape)
        out.fwhm = _half_width(total[r], pixel), _half_width(total[:, c], pixel)
    return out


def _interfere(maps, pairs, y, z, pixel):
    """Adds the interference terms to the intensity maps."""
    for a, b, c, _where, _ in pairs:
        maps[a.wl] = maps[a.wl] + _term(a, b, c, y, z, pixel)


def _term(a, b, c, y, z, pixel):
    """2·Re(Ea*·Eb), averaged over the pixel."""
    k = 2 * math.pi / (a.wl * 1e-6)
    path = b.path(y, z) - a.path(y, z)
    (ay, az), (by, bz) = a.gradient(y, z), b.gradient(y, z)
    # A pixel sees the average over its area: fringes finer than a pixel fade out instead of showing a false pattern
    blur = np.sinc((by - ay) * pixel * k / (2 * math.pi)) * np.sinc((bz - az) * pixel * k / (2 * math.pi))
    return 2 * (c * np.exp(1j * k * path) * a.flat(y, z).conj() * b.flat(y, z)).real * _coherence(a, b, path) * blur


def _colors(maps):
    """Linear color picture from the maps of the wavelengths; brightest point 1."""
    waves = sorted(maps)
    colors = np.array([optics.wavelength_rgb(w) for w in waves])
    if len(waves) >= 5 and waves[-1] - waves[0] > 150:       # white light: places without fringes should look white
        colors = colors / np.maximum(colors.sum(axis=0), 1e-9)
    rgb = np.clip(sum(m[..., None] * c for m, c in zip((maps[w] for w in waves), colors)), 0.0, None)
    return rgb / max(float(rgb.max()), 1e-30)


def _fringes(found, pairs):
    """(contrast, fringe spacing, path difference): where the strongest pair overlaps."""
    a, b, c, where, _ = max(pairs, key=lambda p: p[4] * abs(p[2]))
    here = [float(v.intensity(*where)) for v in found if (v.source, v.wl) == (a.source, a.wl)]
    path = float(b.path(*where) - a.path(*where))
    contrast = 2 * math.sqrt(a.intensity(*where) * b.intensity(*where)) * abs(c) * float(_coherence(a, b, path)) / sum(here)
    slope = math.hypot(*(np.array(b.gradient(*where)) - np.array(a.gradient(*where))))
    spacing = a.wl * 1e-6 / slope if slope > 1e-12 else math.inf
    return min(contrast, 1.0), spacing, abs(path)


# --- camera and power meter ---------------------------------------------------------------------------------

@dataclass
class Cloud:
    """Set of rays that cannot count as Gaussian: the points are smoothed with the variance of the set preserved."""
    wl: float
    power: float
    points: np.ndarray
    weights: np.ndarray
    mean: np.ndarray
    cov: np.ndarray

    box = Beam.box

    def deposit(self, center, half, size):
        """mW/mm² on a square grid; calculated at twice the width, so that light past the edge does not wrap around."""
        n, cell = 2 * size, 2 * half / size
        soft = len(self.points) ** (-1 / 3) if len(self.points) > 2 else 0.0
        at = self.mean + math.sqrt(1.0 - soft) * (self.points - self.mean)
        q = (at - (np.array(center) - 2 * half)) / cell - 0.5
        low = np.floor(q).astype(int)
        grid = np.zeros((n, n))
        for i in (0, 1):
            for j in (0, 1):
                c, r = low[:, 0] + i, low[:, 1] + j
                w = self.weights * np.abs(1 - i - (q[:, 0] - low[:, 0])) * np.abs(1 - j - (q[:, 1] - low[:, 1]))
                ok = (c >= 0) & (c < n) & (r >= 0) & (r < n)
                np.add.at(grid, (r[ok], c[ok]), w[ok])
        k = soft * self.cov + np.eye(2) * (0.6 * cell) ** 2
        fy, fz = 2 * math.pi * np.fft.rfftfreq(n, cell), 2 * math.pi * np.fft.fftfreq(n, cell)[:, None]
        blur = np.exp(-0.5 * (k[0, 0] * fy ** 2 + 2 * k[0, 1] * fy * fz + k[1, 1] * fz ** 2))
        out = np.fft.irfft2(np.fft.rfft2(grid) * blur, s=(n, n))
        h = size // 2
        return np.maximum(out[h:h + size, h:h + size], 0.0) / cell ** 2


def _clouds(hits, skip):
    groups = {}
    for h in hits:
        if h.dir[0] > 0.0 and h.key not in skip:
            groups.setdefault(h.key or (h.source, h.wl), []).append(h)
    out = []
    for g in groups.values():
        p, w = np.array([(h.y, h.z) for h in g]), np.array([h.power for h in g])
        mean = np.average(p, axis=0, weights=w)
        out.append(Cloud(g[0].wl, float(w.sum()), p, w, mean, ((p - mean) * w[:, None]).T @ (p - mean) / w.sum()))
    return out


def _half_width(line, cell):
    """Full width at half maximum around the highest point of the cross-section."""
    k = int(np.argmax(line))
    if line[k] <= 0.0:
        return 0.0
    half, ends = line[k] / 2, []
    for step in (-1, 1):
        i = k
        while 0 <= i + step < len(line) and line[i + step] > half:
            i += step
        j = i + step
        inside = 0 <= j < len(line)
        ends.append(abs(i - k) + ((line[i] - half) / (line[i] - line[j]) if inside else 0.5))
    return sum(ends) * cell


def detect(hits, around, by_name, sensor, round_=False, pixel=None, whole=False):
    """What a camera or power meter sees: (power mW, Pattern | None). sensor: half sizes; pixel (mm) for the camera only.

    The shape of the beam is found with the rays that miss the sensor as well.
    """
    if not hits and not around:
        return 0.0, None
    every = hits + around
    found = beams(every, by_name)
    pairs = _pairs(found)
    paired = {id(b) for p in pairs for b in p[:2]}
    known = [b for b in found if b.smooth or id(b) in paired]
    clouds = _clouds(every, {b.key for b in known})

    def intensity(center, half, size):
        axis = (np.arange(size) + 0.5) / size * 2 - 1
        y, z = np.meshgrid(center[0] + half * axis, center[1] + half * axis)
        cell, maps = 2 * half / size, {}
        for b in known:
            wide = b
            if not isinstance(b, Wave) and min(np.linalg.eigvalsh(b.cov)) < cell ** 2:      # spot smaller than a cell: keep its power
                wide = Beam(**{**b.__dict__, "cov": b.cov + np.eye(2) * (0.5 * cell) ** 2})
            maps[b.wl] = maps.get(b.wl, 0.0) + wide.intensity(y, z)
        for c in clouds:
            maps[c.wl] = maps.get(c.wl, 0.0) + c.deposit(center, half, size)
        _interfere(maps, pairs, y, z, cell)
        seen = y ** 2 + z ** 2 <= sensor[0] ** 2 if round_ else (abs(y) <= sensor[0]) & (abs(z) <= sensor[1])
        return {w: np.maximum(m, 0.0) * seen for w, m in maps.items()}, seen

    power = sum(h.power for h in hits)
    lo, hi = _extent(known + clouds, 4.5)
    if around or (known and (max(-lo[0], hi[0]) > sensor[0] or max(-lo[1], hi[1]) > sensor[1])):
        half = max(sensor)                      # sample only the lit part of the sensor densely
        lo, hi = np.maximum(lo, -half), np.minimum(hi, half)
        if min(hi - lo) <= 0.0:
            power = 0.0
        else:
            side = float(max(hi - lo)) / 2
            maps, _ = intensity((lo + hi) / 2, side, 2 * SIZE)
            power = float(sum(m.sum() for m in maps.values())) * (side / SIZE) ** 2
            if not pairs:                       # the wave does not show rays that were cut at the edge of parts
                power = min(power, sum(h.power for h in every))
    elif pairs:
        power = max(power + sum(_mutual(*p[:4]) for p in pairs), 0.0)
    if not pixel:
        return power, None

    count = [max(round(2 * s / pixel), 1) for s in sensor]
    if whole:
        n, start = max(count), [(c - max(count)) // 2 for c in count]
    else:                       # lit pixels
        lo, hi = _extent([b for b in known + clouds if b.power > 1e-3 * max(c.power for c in known + clouds)])
        a = [min(max(math.floor(v / pixel + c / 2), 0), c - 1) for v, c in zip(lo, count)]
        b = [min(max(math.ceil(v / pixel + c / 2), 1), c) for v, c in zip(hi, count)]
        n = min(max(max(q - p for p, q in zip(a, b)), 24), max(count))
        start = [(p + q - n) // 2 for p, q in zip(a, b)]
    group = math.ceil(n / SIZE)
    rows = math.ceil(n / group)
    cell, half, sub = group * pixel, rows * group * pixel / 2, max(SIZE // rows, 1)
    center = [(s - c / 2) * pixel + half for s, c in zip(start, count)]
    maps, seen = intensity(center, half, rows * sub)
    maps = {w: m.reshape(rows, sub, rows, sub).mean(axis=(1, 3)) for w, m in maps.items()}
    image = sum(maps.values())
    if image.sum() * cell ** 2 < 1e-6 * sum(b.power for b in known + clouds):
        return power, None
    near = np.arange(SIZE) * rows // SIZE
    rgb = _colors(maps)
    rgb[~seen[::sub, ::sub]] = 0.03                      # outside the sensor
    r, c = np.unravel_index(int(np.argmax(image)), image.shape)
    peak, wide = image.max(), [_half_width(image[r], cell), _half_width(image[:, c], cell)]
    if group > 1 and min(wide) < 8 * cell:               # small spot: measure from close up instead of on merged pixels
        step = math.ceil(24 * group / SIZE) * pixel
        at = [center[0] - half + (c + 0.5) * cell, center[1] - half + (r + 0.5) * cell]
        at = [(round(v / pixel + k / 2) - k / 2) * pixel for v, k in zip(at, count)]
        fine = sum(intensity(at, SIZE * step / 2, SIZE)[0].values())
        y, z = np.unravel_index(int(np.argmax(fine)), fine.shape)
        near_wide = _half_width(fine[y], step), _half_width(fine[:, z], step)
        peak, wide = fine.max(), [b if a < 8 * cell else a for a, b in zip(wide, near_wide)]
    contrast, spacing, path = _fringes(found, pairs) if pairs else (0.0, math.inf, 0.0)
    return power, Pattern(tuple(map(float, center)), half, rgb[near][:, near], power, contrast,
                          spacing if spacing < 20 * half else math.inf, path, spacing < 2 * cell, bool(pairs),
                          image, cell, float(peak), any(isinstance(b, Wave) for b in known), tuple(map(float, wide)))


def _extent(blobs, reach=3.2):
    boxes = [b.box(reach) for b in blobs]
    return np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)


def profiler(p, strip=48):
    """Panel picture: front view with the horizontal cross-section below and the vertical one beside it (through the brightest point)."""
    n, back = p.rgb.shape[0], 0.02
    out = np.full((n + strip, n + strip, 3), back)
    out[strip:, :n] = p.rgb[:, ::-1]
    r, c = np.unravel_index(int(np.argmax(p.image)), p.image.shape)
    near = np.arange(n) * p.image.shape[0] // n
    top = p.image.max()
    across, up = p.image[r][near][::-1] / top, p.image[:, c][near] / top
    level = (np.arange(strip) + 0.5) / (strip - 4)
    out[:strip, :n][level[:, None] <= across[None, :]] = 0.5
    out[strip:, n:][level[None, :] <= up[:, None]] = 0.5
    return out
