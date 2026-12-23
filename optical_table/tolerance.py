"""Tolerance analysis: how much does the result on the screen change if parts are slightly shifted or turned?

The rays are really traced again in every trial; there is no linear approximation. Length mm, angle rad.
"""
import copy
import math
import random
from dataclasses import dataclass, field

from . import optics, waves

AXES = ("along", "side", "up", "turn", "tilt", "roll")      # shift along local X, Y, Z; rotation around Z, Y, X


@dataclass
class Part:
    """A part on the table. rot: axes of the object itself (without the axis angle of a cylindrical lens)."""
    name: str
    elem: object
    rot: tuple
    source: object = None
    shift: float = 0.0
    angle: float = 0.0


@dataclass
class State:
    """What is measured on the screen."""
    y: float = 0.0
    z: float = 0.0
    size: float = 0.0           # RMS radius (mm)
    power: float = 0.0          # mW
    contrast: float = None      # None without fringes
    lit: bool = False


@dataclass
class Change:
    """Change relative to the error-free state. shift and size are infinite if no light reaches the screen."""
    shift: float = 0.0          # shift of the spot (mm)
    size: float = 0.0           # relative growth of the spot radius
    power: float = 0.0          # relative loss of power
    contrast: float = 0.0       # loss of contrast (0..1)


@dataclass
class Report:
    screen: str
    nominal: State
    rows: list = field(default_factory=list)       # [(part name, axis, tolerance, Change)]
    trials: list = field(default_factory=list)     # [Change]

    def worst(self, goal):
        """Sensitivity rows, starting with the one that harms the chosen quantity most."""
        return sorted(self.rows, key=lambda r: -getattr(r[3], goal))

    def level(self, goal, share):
        """The share of the trials that stays below this value."""
        values = sorted(getattr(c, goal) for c in self.trials)
        return values[min(max(math.ceil(share * len(values)) - 1, 0), len(values) - 1)]

    def passed(self, goal, limit):
        return sum(getattr(c, goal) <= limit for c in self.trials) / len(self.trials)

    def dark(self):
        return sum(math.isinf(c.shift) for c in self.trials)


def _turned(errors):
    """Local rotation matrix: first around X, then Y, then Z."""
    (cz, sz), (cy, sy), (cx, sx) = ((math.cos(a), math.sin(a)) for a in errors)
    return ((cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
            (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
            (-sy, cy * sx, cy * cx))


def _times(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def moved(part, errors):
    """(element, source | None): copy of the part shifted and turned by the six errors in the order of AXES."""
    if not any(errors):
        return part.elem, part.source
    r = part.rot
    move = tuple(sum(r[i][k] * errors[k] for k in range(3)) for i in range(3))
    turn = _times(_times(r, _turned(errors[3:])), tuple(zip(*r)))
    out = []
    for thing in (part.elem, part.source):
        thing = copy.copy(thing)
        if thing is not None:
            thing.pos = optics.add(thing.pos, move)         # the part turns around its own origin
            thing.rot = _times(turn, thing.rot)
        out.append(thing)
    return tuple(out)


def measure(elements, sources, screen, **kw):
    """State on the screen: traces the rays and takes interference and the sensor limits into account."""
    res = optics.trace(elements, sources, diffract=waves.diffract, **kw)
    hits, around = res.hits[screen], res.around[screen]
    s = optics.spot(hits + around)          # also measures the position of a beam that partly misses
    if not s:
        return State()
    by_name = {x.name: x for x in sources}
    fringes = waves.pattern(hits + around, by_name, 32)
    elem = next(e for e in elements if e.name == screen)
    if isinstance(elem, optics.Detector):
        power = waves.detect(hits, around, by_name, elem.sensor, elem.round)[0]
    else:
        power = fringes.power if fringes else s["power"]
    return State(s["y"], s["z"], s["rms"], float(power), float(fringes.contrast) if fringes and fringes.fringes else None, True)


def change(a, b):
    """a: error-free state, b: state with errors."""
    if not b.lit:
        return Change(math.inf, math.inf, 1.0, a.contrast or 0.0)
    return Change(math.hypot(b.y - a.y, b.z - a.z), b.size / a.size - 1.0 if a.size > 1e-9 else 0.0,
                  1.0 - b.power / a.power if a.power > 0.0 else 0.0,
                  a.contrast - (b.contrast or 0.0) if a.contrast is not None else 0.0)


def analyse(parts, screen, trials=200, seed=1, **kw):
    """Generator: yields (done, total) at every step and returns a Report at the end (StopIteration.value).

    First every axis of every part is moved to its limit in both directions, one at a time; then all parts get random errors
    at once, uniformly distributed between -tolerance and +tolerance.
    """
    def run(errors):
        placed = [moved(p, errors.get(p.name, (0.0,) * 6)) for p in parts]
        return measure([e for e, _ in placed], [s for _, s in placed if s], screen, **kw)

    limits = {p.name: (p.shift,) * 3 + (p.angle,) * 3 for p in parts if p.shift or p.angle}
    single = [(name, k, tol) for name, row in limits.items() for k, tol in enumerate(row) if tol]
    total, done = 2 * len(single) + (trials if limits else 0) + 1, 1
    report = Report(screen, run({}))
    yield done, total
    if not report.nominal.lit:
        return report
    for name, k, tol in single:
        both = []
        for sign in (-1, 1):
            both.append(change(report.nominal, run({name: tuple(sign * tol if i == k else 0.0 for i in range(6))})))
            done += 1
            yield done, total
        report.rows.append((name, AXES[k], tol, Change(*(max(getattr(c, g) for c in both)
                                                         for g in ("shift", "size", "power", "contrast")))))
    dice = random.Random(seed)
    for _ in range(trials if limits else 0):
        report.trials.append(change(report.nominal, run(
            {name: tuple(dice.uniform(-t, t) for t in row) for name, row in limits.items()})))
        done += 1
        yield done, total
    return report
