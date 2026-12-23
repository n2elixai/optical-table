"""Printable layout plan and parts list: a single self-contained HTML file. Does not depend on Blender.

Coordinates are in the plane of the table (mm): origin at its center, x along the long edge, y along the other edge.
"""
import html
import math
from dataclasses import dataclass, field

from . import i18n, optics
from .i18n import tr

GRID = 25.0


def holes(table_x, table_y):
    """Holes on each side of the table center: (nx, ny); 2n+1 columns and rows in total."""
    return int((table_x / 2 - GRID) // GRID), int((table_y / 2 - GRID) // GRID)


@dataclass
class Item:
    name: str
    label: str                  # kind of the part (translated)
    spec: str                   # its dimensions
    source: str                 # data source / part number
    x: float
    y: float
    height: float               # height above the table surface
    angle: float                # direction of the local X axis on the table (degrees)
    tilt: float = 0.0           # deviation from vertical (degrees)
    outline: list = field(default_factory=list)     # top view


@dataclass
class Beam:
    p0: tuple
    p1: tuple
    color: str


def nearest_hole(x, y, table):
    """(column, row, dx, dy): the bottom left hole is (1, 1). None outside the holes of the table."""
    nx, ny = holes(*table)
    i, j = round(x / GRID), round(y / GRID)
    if abs(i) > nx or abs(j) > ny:
        return None
    return i + nx + 1, j + ny + 1, x - i * GRID, y - j * GRID


def hull(points):
    """Convex hull, counterclockwise."""
    pts = sorted({(round(x, 4), round(y, 4)) for x, y in points})
    if len(pts) < 3:
        return pts

    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(pts[::-1])


def css_color(waves):
    """Color that is visible on white paper; a wide spectrum is gray."""
    if max(waves) - min(waves) > 150:
        return "#777777"
    rgb = optics.wavelength_rgb(sorted(waves)[len(waves) // 2])
    return "#" + "".join("%02x" % round(255 * min(max(c, 0.0), 1.0) ** (1 / 2.2) * 0.85) for c in rgb)


def beams(segments, to_table):
    """Central rays; overlapping colors become one line."""
    merged = {}
    for s in segments:
        if s.sample == 0:
            merged.setdefault(tuple(round(c, 2) for c in s.p0 + s.p1), []).append(s)
    return [Beam(to_table(g[0].p0)[:2], to_table(g[0].p1)[:2], css_color([s.wl for s in g])) for g in merged.values()]


def grouped(items):
    """Shopping list: [(count, kind, dimensions, source, [numbers])]"""
    out = {}
    for n, it in enumerate(items, 1):
        out.setdefault((it.label, it.spec, it.source), []).append(n)
    return [(len(v), *k, v) for k, v in out.items()]


def _gap(p, a, b):
    """Distance of the point p from the line segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0), 0.0), 1.0)
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def _badges(items, light, size, box):
    """Position of the numbers: the direction farthest from the light, the other parts and the other numbers."""
    placed = []
    for it in items:
        cx = sum(p[0] for p in it.outline) / len(it.outline)
        cy = sum(p[1] for p in it.outline) / len(it.outline)
        best = None
        for k in range(24):
            c, s = math.cos(math.pi * k / 12), math.sin(math.pi * k / 12)
            reach = max((p[0] - cx) * c + (p[1] - cy) * s for p in it.outline) + 1.6 * size
            p = (cx + reach * c, cy + reach * s)
            room = [_gap(p, b.p0, b.p1) for b in light] + [math.dist(p, q) / 2 for q in placed]
            room += [_gap(p, a, b) for o in items for a, b in zip(o.outline, o.outline[1:] + o.outline[:1])]
            if not (box[0] + size < p[0] < box[2] - size and box[1] + size < p[1] < box[3] - size):
                room.append(-1.0)
            score = min(min(room), 2.0 * size)
            if best is None or score > best[0] + 1e-6:
                best = (score, p)
        placed.append(best[1])
    return placed


def drawing(items, light, table):
    """Top view (SVG)."""
    xs = [p[0] for it in items for p in it.outline]
    ys = [p[1] for it in items for p in it.outline]
    box = [math.floor(min(xs) / GRID - 1) * GRID - GRID / 2, math.floor(min(ys) / GRID - 1) * GRID - GRID / 2,
           math.ceil(max(xs) / GRID + 1) * GRID + GRID / 2, math.ceil(max(ys) / GRID + 1) * GRID + GRID / 2]
    if table:                           # do not go beyond the table, but show parts that do
        w, h = table[0] / 2, table[1] / 2
        box = [max(box[0], min(-w, min(xs))), max(box[1], min(-h, min(ys))), min(box[2], max(w, max(xs))), min(box[3], max(h, max(ys)))]
    wide, high = box[2] - box[0], box[3] - box[1]
    size = max(wide, high) / 90         # text and line size: relative to the size of the drawing
    edge = 4.5 * size
    out = ['<svg xmlns="http://www.w3.org/2000/svg" direction="ltr" viewBox="%.2f %.2f %.2f %.2f" role="img">'
           % (box[0] - edge, -box[3] - edge / 2, wide + 1.5 * edge, high + 2.2 * edge),
           '<clipPath id="area"><rect x="%.2f" y="%.2f" width="%.2f" height="%.2f"/></clipPath>' % (box[0], -box[3], wide, high),
           '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#fafafa" stroke="#999" stroke-width="%.2f"/>'
           % (box[0], -box[3], wide, high, size / 8)]

    def text(x, y, s, anchor="middle", fill="#444", k=1.0, extra=""):
        out.append('<text x="%.2f" y="%.2f" font-size="%.2f" text-anchor="%s" fill="%s"%s>%s</text>'
                   % (x, -y, 1.5 * k * size, anchor, fill, extra, html.escape(s)))
    if table:
        nx, ny = holes(*table)
        cols = [i for i in range(-nx, nx + 1) if box[0] < i * GRID < box[2]]
        rows = [j for j in range(-ny, ny + 1) if box[1] < j * GRID < box[3]]
        out.append('<g fill="#c4c4c4">' + "".join('<circle cx="%g" cy="%g" r="%.2f"/>' % (i * GRID, -j * GRID, min(3.2, size / 2.5) if size < 4 else 3.2)
                                                  for i in cols for j in rows) + "</g>")
        step = 1 if GRID > 3 * size else 5
        for i in cols:
            if step == 1 or (i + nx + 1) % step == 0:
                text(i * GRID, box[1] - 2 * size, str(i + nx + 1))
        for j in rows:
            if step == 1 or (j + ny + 1) % step == 0:
                text(box[0] - size, j * GRID - size / 2, str(j + ny + 1), "end")
    out.append('<g clip-path="url(#area)" stroke-width="%.2f" stroke-linecap="round">' % (size / 3.5)
               + "".join('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s"/>' % (b.p0[0], -b.p0[1], b.p1[0], -b.p1[1], b.color)
                         for b in light) + "</g>")
    out.append('<g fill="#5b7fa6" fill-opacity=".35" stroke="#1f3b57" stroke-width="%.2f" stroke-linejoin="round">' % (size / 6)
               + "".join('<polygon points="%s"/>' % " ".join("%.2f,%.2f" % (x, -y) for x, y in it.outline) for it in items) + "</g>")
    for n, (it, (x, y)) in enumerate(zip(items, _badges(items, light, size, box)), 1):
        out.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="#fff" stroke="#1f3b57" stroke-width="%.2f"/>' % (x, -y, 1.25 * size, size / 6))
        text(x, y - 0.5 * size, str(n), fill="#1f3b57", extra=' font-weight="bold"')
    bar = 100.0 if wide > 150 else 25.0
    y0 = box[1] - 4 * size
    out.append('<path d="M%.2f %.2fh%g" stroke="#444" stroke-width="%.2f"/>' % (box[2] - bar, -y0, bar, size / 3))
    text(box[2] - bar - size, y0 - 0.5 * size, "%g mm" % bar, "end")
    return "\n".join(out + ["</svg>"])


def signed(v):
    return "%+.1f" % v if abs(v) >= 0.05 else "0"


def place(it, table):
    """(delik ya da konum, delikten sapma)"""
    spot = nearest_hole(it.x, it.y, table) if table else None
    if spot is None:
        return "—", "%.1f ; %.1f" % (it.x, it.y)
    off = "%s ; %s" % (signed(spot[2]), signed(spot[3]))
    return "%d ; %d" % spot[:2], "0" if off == "0 ; 0" else off


def _table(head, rows, numeric=()):
    e = html.escape
    out = ["<table><thead><tr>" + "".join("<th>%s</th>" % e(h) for h in head) + "</tr></thead><tbody>"]
    for r in rows:
        out.append("<tr>" + "".join('<td%s>%s</td>' % (' class="n" dir="ltr"' if i in numeric else "", e(str(c))) for i, c in enumerate(r)) + "</tr>")
    return "".join(out + ["</tbody></table>"])


STYLE = """
@page { size: A4; margin: 12mm }
body { font: 14px/1.45 system-ui, "Noto Sans", sans-serif; color: #1c1c1c; background: #fff; max-width: 1100px; margin: 24px auto; padding: 0 16px }
h1 { font-size: 24px; margin: 0 0 4px } h2 { font-size: 17px; margin: 26px 0 8px; break-after: avoid }
p { margin: 4px 0; color: #444 }
svg { width: 100%; height: auto; max-height: 245mm; margin-top: 10px }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums }
th, td { border-bottom: 1px solid #d5d5d5; padding: 5px 8px; text-align: start; vertical-align: top }
th { border-bottom: 2px solid #888; font-weight: 600 } tr { break-inside: avoid }
[dir=rtl] td.n { text-align: right }
@media print { body { margin: 0; padding: 0; font-size: 11px; max-width: none } }
"""


def page(title, items, light, table, path):
    """The whole document. path: [(source, part, event, distance from the source in mm)]"""
    e = html.escape
    out = ['<!DOCTYPE html>\n<html lang="%s" dir="%s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
           % (i18n.current, "rtl" if i18n.current == "ar" else "ltr"),
           "<title>%s</title><style>%s</style></head><body>" % (e(title), STYLE), "<h1>%s</h1>" % e(title)]
    if table:
        nx, ny = holes(*table)
        out.append("<p>%s</p>" % e(tr("Table %g × %g mm, %d × %d holes every 25 mm", *table, 2 * nx + 1, 2 * ny + 1)))
    if items:
        out.append(drawing(items, light, table))
        out.append("<h2>%s</h2>" % e(tr("Placement")))
        out.append("<p>%s</p>" % e(tr("Holes are counted from the lower left corner of the table: column ; row. The shift from the hole is given to the right ; up.")))
        out.append("<p>%s</p>" % e(tr("Positions belong to the optic itself, not to its post: the front face of mirrors, gratings, plates and screens, the opening of sources, the center of other components.")))
        rows = []
        for n, it in enumerate(items, 1):
            turn = "%.2f°" % it.angle + ("  (" + tr("tilted %.2f°", it.tilt) + ")" if it.tilt >= 0.01 else "")
            rows.append((n, it.name, *place(it, table), turn, "%.1f" % it.height))
        out.append(_table((tr("No."), tr("Component"), tr("Hole"), tr("Shift from hole (mm)") if table else tr("Position (mm)"), tr("Angle"),
                           tr("Height above table (mm)")), rows, (0, 2, 3, 4, 5)))
        out.append("<p>%s</p>" % e(tr("Angle: direction in which the light axis of the component points, counterclockwise from the right.")))
        out.append("<h2>%s</h2>" % e(tr("Parts list")))
        rows = [(q, label, spec, ", ".join(map(str, ns)), src) for q, label, spec, src, ns in grouped(items)]
        head = (tr("Quantity"), tr("Component"), tr("Specification"), tr("No."), tr("Data source"))
        k = 5 if any(r[4] for r in rows) else 4
        out.append(_table(head[:k], [r[:k] for r in rows], (0, 2, 3)))
    if path:
        out.append("<h2>%s</h2>" % e(tr("Path of the center ray")))
        out.append(_table((tr("Light source"), tr("Component"), tr("Event"), tr("Distance from source (mm)")),
                          [(s, c, a, "%.2f" % d) for s, c, a, d in path], (3,)))
    return "\n".join(out + ["</body></html>\n"])
