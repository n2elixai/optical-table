"""Visible 3D models of the components. Dimensions in mm; converted to Blender units at the very end.

These meshes are only for display: the ray calculation uses the exact surfaces in optics.py.
"""
import math

import bpy
import numpy as np

from . import optics, plan, sources

MATERIALS = {
    # name: (color + alpha, metallic, roughness)
    "Glass": ((0.55, 0.8, 1.0, 0.28), 0.0, 0.05),
    "Glass 2": ((0.75, 0.7, 1.0, 0.34), 0.0, 0.05),
    "Mirror": ((0.92, 0.94, 0.97, 1.0), 1.0, 0.04),
    "Mount": ((0.05, 0.05, 0.06, 1.0), 0.6, 0.45),
    "Steel": ((0.55, 0.56, 0.58, 1.0), 1.0, 0.3),
    "Table": ((0.10, 0.105, 0.115, 1.0), 0.3, 0.6),
    "Hole": ((0.01, 0.01, 0.01, 1.0), 0.0, 0.9),
    "Screen": ((0.85, 0.85, 0.82, 1.0), 0.0, 0.9),
    "Coating": ((1.0, 0.75, 0.35, 0.35), 0.2, 0.1),
    "Polarizer": ((0.22, 0.24, 0.27, 0.6), 0.0, 0.2),
    "Wave plate": ((0.6, 0.95, 0.8, 0.3), 0.0, 0.05),
    "Sensor": ((0.03, 0.035, 0.05, 1.0), 0.3, 0.15),
    "Grating": ((0.75, 0.7, 0.85, 1.0), 0.9, 0.15),
    "Grating glass": ((0.7, 0.75, 1.0, 0.4), 0.2, 0.05),
    "Mark": ((1.0, 0.65, 0.05, 1.0), 0.0, 0.5),
    "Laser": ((0.45, 0.04, 0.04, 1.0), 0.2, 0.4),
}


def _nodes(mat):
    if mat.node_tree is None:
        mat.use_nodes = True
    return mat.node_tree


def material(name):
    full = "OM " + name
    mat = bpy.data.materials.get(full)
    if mat:
        return mat
    color, metallic, rough = MATERIALS[name]
    mat = bpy.data.materials.new(full)
    mat.diffuse_color = color
    mat.metallic, mat.roughness = metallic, rough
    bsdf = next(n for n in _nodes(mat).nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color[:3], 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Alpha"].default_value = color[3]
    if color[3] < 1.0:
        mat.surface_render_method = "BLENDED"
    return mat


def beam_material(wl, spot=False):
    """Glowing beam body. Every point of the tube is as bright as the light that crosses the beam along that line of sight
    and fades toward the edge like a Gaussian. Different colors add up."""
    full = ("OM Spot %.1f nm" if spot else "OM Beam %.1f nm") % wl
    mat = bpy.data.materials.get(full)
    if mat:
        return mat
    rgb = optics.wavelength_rgb(wl)
    mat = bpy.data.materials.new(full)
    mat.diffuse_color = (*rgb, 0.5)
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = not spot
    tree = _nodes(mat)
    tree.nodes.clear()
    new, link = tree.nodes.new, tree.links.new

    def attribute(name):
        n = new("ShaderNodeAttribute")
        n.attribute_name = name
        return n.outputs

    def math_node(op, a, b=None):
        n = new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            elif v is not None:
                link(v, n.inputs[i])
        return n.outputs[0]

    def vector(op, a, b=None):
        n = new("ShaderNodeVectorMath")
        n.operation = op
        link(a, n.inputs[0])
        if b is not None:
            link(b, n.inputs[1])
        return n.outputs["Value" if op == "DOT_PRODUCT" else "Vector"]

    level = attribute("strength")["Fac"]
    if not spot:
        # Remove the slope of the surface from the view direction: in a widening or narrowing beam, too, only the direction in the cross-section remains
        view = new("ShaderNodeNewGeometry").outputs["Incoming"]
        slide = new("ShaderNodeVectorMath")
        slide.operation = "SCALE"
        link(attribute("guide")["Vector"], slide.inputs[0])
        link(vector("DOT_PRODUCT", view, attribute("axis")["Vector"]), slide.inputs["Scale"])
        view = vector("SUBTRACT", view, slide.outputs[0])
        a, b = (vector("DOT_PRODUCT", view, attribute(k)["Vector"]) for k in ("axis_y", "axis_z"))
        size = math_node("SQRT", math_node("ADD", math_node("MULTIPLY", a, a), math_node("MULTIPLY", b, b)))
        side = new("ShaderNodeSeparateXYZ")
        link(attribute("circle")["Vector"], side.inputs[0])
        c = math_node("DIVIDE", math_node("ADD", math_node("MULTIPLY", a, side.outputs[0]),
                                          math_node("MULTIPLY", b, side.outputs[1])), size)
        level = math_node("MULTIPLY", level, math_node(
            "EXPONENT", math_node("MULTIPLY", math_node("SUBTRACT", 1.0, math_node("MULTIPLY", c, c)),
                                  -2.0 * sources.EDGE ** 2)))
    emit, clear = new("ShaderNodeEmission"), new("ShaderNodeBsdfTransparent")
    emit.inputs["Color"].default_value = (*rgb, 1.0)
    link(level, emit.inputs["Strength"])
    both, out = new("ShaderNodeAddShader"), new("ShaderNodeOutputMaterial")
    link(emit.outputs[0], both.inputs[0])
    link(clear.outputs[0], both.inputs[1])
    link(both.outputs[0], out.inputs["Surface"])
    return mat


def pixels(rgb):
    """Converts linear colors to display values (RGBA, float32)."""
    out = np.ones((*rgb.shape[:2], 4), dtype=np.float32)
    out[..., :3] = np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * np.maximum(rgb, 1e-9) ** (1 / 2.4) - 0.055)
    return out


def fringe_material(name, rgb):
    """Material that shows the interference pattern; the picture is stored inside the file."""
    full, n = "OM Fringes " + name, rgb.shape[0]
    img = bpy.data.images.get(full)
    if img is None or tuple(img.size) != (n, n):
        if img:
            bpy.data.images.remove(img)
        img = bpy.data.images.new(full, n, n)
    img.pixels.foreach_set(pixels(rgb).ravel())
    img.update()
    img.pack()                  # otherwise Blender asks about an "unsaved image" when it closes
    mat = bpy.data.materials.get(full)
    if mat is None:
        mat = bpy.data.materials.new(full)
        tree = _nodes(mat)
        tree.nodes.clear()
        new = tree.nodes.new
        attr, tex, emit, out = (new("ShaderNode" + k) for k in ("Attribute", "TexImage", "Emission", "OutputMaterial"))
        attr.attribute_name = "pattern"
        tex.name, tex.extension = "Fringes", "CLIP"
        tree.links.new(attr.outputs["Vector"], tex.inputs["Vector"])
        tree.links.new(tex.outputs["Color"], emit.inputs["Color"])
        tree.links.new(emit.outputs[0], out.inputs["Surface"])
    mat.node_tree.nodes["Fringes"].image = img
    return mat


def save_picture(path, p):
    """Picture of the camera: 16-bit gray PNG, brightest pixel 65535; seen from the front as in the panel."""
    n = p.image.shape[0]
    img = bpy.data.images.new("OM Save", n, n, float_buffer=True, is_data=True)
    try:
        out = np.ones((n, n, 4), dtype=np.float32)
        out[..., :3] = (p.image[:, ::-1] / p.image.max())[..., None]
        img.pixels.foreach_set(out.ravel())
        scene = bpy.data.scenes.new("OM Save")
        try:
            s = scene.render.image_settings
            s.file_format, s.color_mode, s.color_depth = "PNG", "BW", "16"
            scene.view_settings.view_transform = "Raw"
            img.save_render(path, scene=scene)
        finally:
            bpy.data.scenes.remove(scene)
    finally:
        bpy.data.images.remove(img)


def save_table(path, p):
    """Intensity table (mW/mm²): the first row is the horizontal, the first column the vertical position (mm)."""
    n = p.image.shape[0]
    at = [[c + (i + 0.5) * p.cell - p.half for i in range(n)] for c in p.center]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        fh.write(";".join(["vertical_mm / horizontal_mm", *("%.6f" % y for y in at[0])]) + "\n")
        for z, row in zip(at[1], p.image):
            fh.write(";".join(["%.6f" % z, *("%.6g" % v for v in row)]) + "\n")


def ray_material(wl):
    full = "OM Ray %.1f nm" % wl if wl else "OM Ray white"
    mat = bpy.data.materials.get(full)
    if mat:
        return mat
    rgb = optics.wavelength_rgb(wl) if wl else (1.0, 1.0, 1.0)
    mat = bpy.data.materials.new(full)
    mat.diffuse_color = (*rgb, 1.0)
    tree = _nodes(mat)
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    emit = tree.nodes.new("ShaderNodeEmission")
    attr = tree.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "brightness"
    emit.inputs["Color"].default_value = (*rgb, 1.0)
    tree.links.new(attr.outputs["Fac"], emit.inputs["Strength"])
    tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


class Builder:
    def __init__(self):
        self.verts, self.faces, self.mats, self.slots = [], [], [], []

    def add(self, verts, faces, mat):
        if mat not in self.slots:
            self.slots.append(mat)
        k, m = len(self.verts), self.slots.index(mat)
        self.verts += verts
        self.faces += [tuple(i + k for i in f) for f in faces]
        self.mats += [m] * len(faces)

    def box(self, x0, x1, y0, y1, z0, z1, mat):
        v = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        self.add(v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
                     (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], mat)

    def revolve(self, profile, mat, closed=False, seg=48):
        """Revolves the (x, r) profile around the X axis."""
        v = [(x, r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg))
             for x, r in profile for k in range(seg)]
        f = []
        rows = len(profile)
        for i in range(rows if closed else rows - 1):
            j = (i + 1) % rows
            for k in range(seg):
                q = (k + 1) % seg
                f.append((i * seg + k, j * seg + k, j * seg + q, i * seg + q))
        self.add(v, f, mat)

    def solid(self, front, back, edge, turn, mat, steps=14):
        """Glass body between two surfaces. front/back: (y, z) -> x; edge: outline; turn: angle around X."""
        c, s = math.cos(turn), math.sin(turn)
        seg, v, f = len(edge), [], []
        for fn, order in ((front, range(steps + 1)), (back, range(steps, -1, -1))):
            for i in order:
                for y, z in edge:
                    y, z = y * i / steps, z * i / steps
                    v.append((fn(y, z), c * y - s * z, s * y + c * z))
        for i in range(2 * steps + 1):
            f += [(i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg)
                  for k in range(seg)]
        self.add(v, f, mat)

    def frame(self, x0, x1, edge, turn, mat):
        """Frame of a rectangular lens."""
        c, s = math.cos(turn), math.sin(turn)
        hy, hz = max(y for y, _ in edge), max(z for _, z in edge)
        seg, v = len(edge), []
        for x, g in ((x0, 0.1), (x0, 4.0), (x1, 4.0), (x1, 0.1)):
            for y, z in edge:
                y, z = y * (hy + g) / hy, z * (hz + g) / hz
                v.append((x, c * y - s * z, s * y + c * z))
        self.add(v, [(i * seg + k, (i + 1) % 4 * seg + k, (i + 1) % 4 * seg + (k + 1) % seg, i * seg + (k + 1) % seg)
                     for i in range(4) for k in range(seg)], mat)

    def sheet(self, fn, edge, mat, steps=14):
        """Single surface: (y, z) -> x."""
        seg = len(edge)
        v = [(fn(y * i / steps, z * i / steps), y * i / steps, z * i / steps) for i in range(steps + 1) for y, z in edge]
        self.add(v, [(i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg)
                     for i in range(steps) for k in range(seg)], mat)

    def ring(self, x0, x1, r0, r1, mat):
        self.revolve([(x0, r0), (x0, r1), (x1, r1), (x1, r0)], mat, closed=True)

    def post(self, top, floor, x=0.0):
        """Post and base: from local z=top to z=-floor."""
        if floor + top < 2.0:
            return
        seg = 20
        c = [(math.cos(2 * math.pi * k / seg), math.sin(2 * math.pi * k / seg)) for k in range(seg)]
        zs = (-floor, top)
        v = [(x + 6 * a, 6 * b, z) for z in zs for a, b in c]
        self.add(v, [(k, (k + 1) % seg, seg + (k + 1) % seg, seg + k) for k in range(seg)], "Steel")
        self.box(x - 12, x + 12, -12, 12, -floor, -floor + 6, "Mount")

    def write(self, mesh, unit):
        mesh.clear_geometry()
        mesh.from_pydata([(a * unit, b * unit, c * unit) for a, b, c in self.verts], [], self.faces)
        mesh.materials.clear()
        for s in self.slots:
            mesh.materials.append(material(s))
        mesh.polygons.foreach_set("material_index", self.mats)
        mesh.update()


def _cap_profile(xv, R, sd, steps=14):
    return [(xv + optics.sag(R, sd * i / steps), sd * i / steps) for i in range(steps + 1)]


def table(b, p):
    """Table with real holes every 25 mm; top face at z=0."""
    g, r, seg = 25.0, 3.2, 16
    w, h = p.table_x / 2, p.table_y / 2
    nx, ny = plan.holes(p.table_x, p.table_y)
    ex, ey = (nx + 0.5) * g, (ny + 0.5) * g
    t = 40.0
    dirs = [(math.cos(2 * math.pi * k / seg), math.sin(2 * math.pi * k / seg)) for k in range(seg)]
    top, wall = [], []
    for i in range(-nx, nx + 1):
        for j in range(-ny, ny + 1):
            x, y = i * g, j * g
            k0 = len(top)
            top += [(x + c * g / 2 / max(abs(c), abs(s)), y + s * g / 2 / max(abs(c), abs(s)), 0.0)
                    for c, s in dirs]
            top += [(x + r * c, y + r * s, 0.0) for c, s in dirs]
            wall += [(k0 + k, k0 + (k + 1) % seg, k0 + seg + (k + 1) % seg, k0 + seg + k)
                     for k in range(seg)]
    b.add(top, wall, "Table")
    for x0, x1, y0, y1 in ((-w, w, ey, h), (-w, w, -h, -ey), (-w, -ex, -ey, ey), (ex, w, -ey, ey)):
        b.add([(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)], [(0, 1, 2, 3)], "Table")
    # Inside of the holes: one dark floor below the top face
    b.add([(-ex, -ey, -4), (ex, -ey, -4), (ex, ey, -4), (-ex, ey, -4)], [(0, 1, 2, 3)], "Hole")
    v = [(-w, -h), (w, -h), (w, h), (-w, h)]
    b.add([(x, y, z) for z in (0.0, -t) for x, y in v],
          [(0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0), (7, 6, 5, 4)], "Table")


def build(obj, unit):
    p = obj.optical
    b = Builder()
    kind, sd, floor = p.kind, p.diameter / 2, p.post
    if kind == "TABLE":
        table(b, p)
    elif kind == "SOURCE":
        size = {"GAUSS": 1.5 * max(p.beam_w, p.beam_w2), "DIODE": 2.0, "LED": p.emitter}.get(p.model, p.beam_diameter)
        hole = min(max(size / 2 + 1, 3), 18.5)
        if p.model == "LED":            # lamp body with cooling fins
            b.revolve([(-120, 0), (-120, 17)] + [(x + d, r) for x in range(-112, -44, 8)
                                                 for d, r in ((0, 17), (0, 20), (4, 20), (4, 17))]
                      + [(-40, 17), (-40, 20), (-1, 20)], "Mount")
            b.revolve([(-0.5, 0), (-0.5, max(p.emitter / 2, 0.5))], "Screen")
        else:
            b.box(-120, -1, -20, 20, -20, 20, "Laser" if not p.white else "Mount")
        b.ring(-1, 0, hole, 19 if p.model != "LED" else 20, "Steel")
        b.post(-20, floor, x=-60)
    elif kind == "MIRROR" and p.mirror_form == "PARABOLA":
        m, edge = optics.Parabola("", p.diameter, p.thickness, p.rfl, math.radians(p.off_axis)), optics.outline(p.diameter)
        n = len(edge)
        b.sheet(m.surface, edge, "Mirror")
        b.add([(m.surface(y, z), y, z) for y, z in edge] + [(m.back, y, z) for y, z in edge],
              [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)] + [tuple(range(n, 2 * n))], "Mount")
        b.ring(m.back, m.back + 6, 0.1, sd + 4, "Mount")
        b.post(-sd - 3, floor, x=m.back + 3)
    elif kind == "MIRROR":
        m = optics.Mirror("", p.diameter, p.thickness, p.mirror_radius)
        b.revolve(_cap_profile(0.0, m.Rs, sd), "Mirror")
        b.revolve([(m.front_rim, sd), (m.back, sd), (m.back, 0.0)], "Mount")
        b.ring(m.front_rim, m.back, sd + 0.1, sd + 4, "Mount")
        b.post(-sd - 3, floor, x=(m.front_rim + m.back) / 2)
    elif kind == "LENS" and p.shape == "STACK":
        rows, errors = p.stack()
        total = sum(r[1] for r in rows[:-1])
        if errors:                      # invalid dimensions: red disk
            t = max(total, 1.0) / 2
            b.revolve([(-t, 0), (-t, sd), (t, sd), (t, 0)], "Laser")
            mid = 0.0
        else:
            x, line, turn = -total / 2, optics.outline(p.diameter, p.length), math.radians(p.roll)
            cap = lambda x, row: lambda y, z: x + optics.sag_at(row[0], row[3], y, z)  # noqa: E731
            rim = []
            for i, row in enumerate(rows):
                fn = cap(x, row)
                rim += [fn(y, z) for y, z in line]
                if row[2]:
                    b.solid(fn, cap(x + row[1], rows[i + 1]), line, turn, "Glass 2" if i % 2 else "Glass")
                x += row[1]
            mid = (min(rim) + max(rim)) / 2
        low = sd
        if p.length and not errors:
            b.frame(mid - 3, mid + 3, line, turn, "Mount")
            low = max(y * math.sin(turn) + z * math.cos(turn) for y, z in line)
        else:
            b.ring(mid - 3, mid + 3, sd + 0.1, sd + 4, "Mount")
        b.post(-low - 3, floor, x=mid)
    elif kind == "LENS":
        R1, R2, ct, _ = p.lens_design()
        lens = optics.Lens("", R1, R2, ct, p.diameter, p.glass)
        front = _cap_profile(lens.x1, R1, sd)
        back = _cap_profile(lens.x2, R2, sd)
        b.revolve(front + back[::-1], "Glass")
        mid = sum(lens.rim) / 2
        b.ring(mid - 3, mid + 3, sd + 0.1, sd + 4, "Mount")
        b.post(-sd - 3, floor, x=mid)
    elif kind == "SPLITTER" and p.splitter == "PLATE":
        b.revolve([(0, 0), (0, sd)], "Coating")
        b.revolve([(0, sd), (p.thickness, sd), (p.thickness, 0)], "Glass")
        b.ring(0, p.thickness, sd + 0.1, sd + 4, "Mount")
        b.post(-sd - 3, floor, x=p.thickness / 2)
    elif kind == "SPLITTER":
        s = p.side / 2
        b.box(-s, s, -s, s, -s, s, "Glass")
        b.add([(-s, -s, -s), (s, s, -s), (s, s, s), (-s, -s, s)], [(0, 1, 2, 3)], "Coating")
        b.box(-s - 2, s + 2, -s - 2, s + 2, -s - 5, -s - 0.1, "Mount")
        b.post(-s - 5, floor)
    elif kind == "PRISM":
        poly = optics.prism_polygon(p.prism, p.side)
        n, z = len(poly), p.height / 2
        b.add([(x, y, h) for h in (-z, z) for x, y in poly],
              [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
              + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], "Glass")
        s = p.side * 0.6
        b.box(-s, s, -s, s, -z - 5, -z - 0.1, "Mount")
        b.post(-z - 5, floor)
    elif kind == "IRIS":
        if p.opening == "ROUND":
            b.ring(-0.5, 0.5, min(p.aperture / 2, sd - 0.1), sd, "Steel")
        elif p.opening == "DISC":       # round obstacle on glass
            b.revolve([(0.1, 0), (0.1, sd), (1.1, sd), (1.1, 0)], "Glass")
            b.revolve([(-0.1, 0), (-0.1, p.aperture / 2), (0.1, p.aperture / 2), (0.1, 0)], "Steel")
        else:
            b.revolve([(-0.5, 0), (-0.5, sd), (0.5, sd), (0.5, 0)], "Steel")
            w, h = p.slit_w / 2, min(p.slit_h / 2, sd)
            for k in range(p.slit_count):
                y = (k - (p.slit_count - 1) / 2) * p.slit_pitch
                for x in (-0.52, 0.52):
                    b.add([(x, y - w, -h), (x, y + w, -h), (x, y + w, h), (x, y - w, h)], [(0, 1, 2, 3)], "Hole")
        b.ring(-3, 3, sd, sd + 4, "Mount")
        b.post(-sd - 3, floor)
    elif kind == "POLAR":
        b.revolve([(-0.5, 0), (-0.5, sd), (0.5, sd), (0.5, 0)], "Polarizer" if p.plate == "LINEAR" else "Wave plate")
        b.ring(-3, 3, sd, sd + 4, "Mount")
        c, s = math.cos(math.radians(p.axis)), math.sin(math.radians(p.axis))
        for e in (1, -1):               # the mark on the ring shows the axis
            v = [(x, e * (r * c - w * s), e * (r * s + w * c)) for x in (-3.4, 3.4) for r in (sd, sd + 4.4) for w in (-0.8, 0.8)]
            b.add(v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], "Mark")
        b.post(-sd - 3, floor)
    elif kind == "GRATING":
        w, h, t = p.width / 2, p.height / 2, p.thickness if p.grating == "REFLECT" else 1.0
        x0 = 0.0 if p.grating == "REFLECT" else -t / 2
        b.box(x0, x0 + t, -w, w, -h, h, "Mount" if p.grating == "REFLECT" else "Grating glass")
        k = 24                          # stripes that show the direction of the lines; the real lines are too fine to see
        for i in range(k):
            y = -w + 2 * w * i / k
            b.add([(x0 - 0.05, y, -h), (x0 - 0.05, y + 1.3 * w / k, -h), (x0 - 0.05, y + 1.3 * w / k, h), (x0 - 0.05, y, h)],
                  [(0, 1, 2, 3)], "Grating")
        b.box(x0 - 0.02 if p.grating == "REFLECT" else -3, x0 + max(t, 6), -w - 3, w + 3, -h - 4, -h - 0.1, "Mount")
        b.post(-h - 4, floor, x=x0 + max(t, 6) / 2)
    elif kind == "SCREEN" and p.detector == "CAMERA":
        w, h = p.pixels_x * p.pixel * 5e-4, p.pixels_y * p.pixel * 5e-4
        s = max(w, h) + 8
        b.box(0, 40, -s, s, -s, s, "Laser")
        b.box(-0.05, 0, -w, w, -h, h, "Sensor")
        b.post(-s, floor, x=20)
    elif kind == "SCREEN" and p.detector == "METER":
        s = sd + 8
        b.box(0, 15, -s, s, -s, s, "Mount")
        b.revolve([(-0.05, 0), (-0.05, sd)], "Sensor")
        b.ring(-0.6, 0, sd, sd + 1.2, "Steel")
        b.post(-s, floor, x=7.5)
    elif kind == "SCREEN":
        w, h = p.width / 2, p.height / 2
        b.box(0, 2, -w, w, -h, h, "Screen")
        b.post(-h, floor, x=1)
    if obj.data.users > 1:          # Alt+D or copy: dimensions belong to the object
        obj.data = bpy.data.meshes.new(obj.name)
    b.write(obj.data, unit)


def _beams(segments, floor):
    """Turns rays that follow the same path into beam bodies: (bodies, rays to draw one by one)."""
    groups, rest, out = {}, [], []
    for s in segments:
        if s.key is None:
            rest.append(s)
        else:
            groups.setdefault(s.key, []).append(s)
    for group in groups.values():
        found = sources.body(group, floor)
        if found is None:
            rest += group
        else:
            found["screen"] = group[0].target
            out.append(found)
    return out, rest


def draw_rays(mesh, segments, radius, unit, show="BEAM", screens=None, patterns=None):
    """Draws the rays. Realistic sources become glowing beam bodies, the others thin colored tubes."""
    bodies = []
    if show != "RAYS":
        bodies, rest = _beams(segments, radius / 2)
        segments = segments if show == "BOTH" else rest
    verts, faces, mats, glow, slots = [], [], [], [], {}
    seg = 6
    circle = [(math.cos(2 * math.pi * k / seg) * radius, math.sin(2 * math.pi * k / seg) * radius)
              for k in range(seg)]
    # Overlapping colors become one line: a wide spectrum (white light before it splits) is white, a narrow one takes its middle color.
    merged = {}
    for s in segments:
        merged.setdefault(tuple(round(c, 4) for c in s.p0 + s.p1), []).append(s)
    segments = []
    for same in merged.values():
        waves, s = sorted({m.wl for m in same}), same[0]
        wl = 0.0 if waves[-1] - waves[0] > 150 else waves[len(waves) // 2]
        segments.append(s if len(same) == 1 else optics.Segment(s.p0, s.p1, wl, sum(m.power for m in same), s.key))
    peak = max((s.power for s in segments), default=1.0) or 1.0
    for s in segments:
        d = optics.add(s.p1, s.p0, -1.0)
        if optics.dot(d, d) < 1e-12:
            continue
        d = optics.norm(d)
        a = (0.0, 0.0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0)
        u = optics.norm((d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0]))
        v = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
        k0, thin = len(verts), 0.35 if s.key else 1.0
        for p in (s.p0, s.p1):
            verts += [tuple((p[i] + thin * (c * u[i] + q * v[i])) * unit for i in range(3)) for c, q in circle]
        faces += [(k0 + k, k0 + (k + 1) % seg, k0 + seg + (k + 1) % seg, k0 + seg + k) for k in range(seg)]
        faces += [tuple(range(k0 + seg - 1, k0 - 1, -1)), tuple(range(k0 + seg, k0 + 2 * seg))]
        mats += [slots.setdefault(s.wl, len(slots))] * (seg + 2)
        glow += [0.6 + 2.4 * math.sqrt(s.power / peak)] * (seg + 2)
    plain = len(faces)
    level, axis_y, axis_z, circle = [0.0] * len(verts), *([0.0] * (3 * len(verts)) for _ in range(3))
    axis, guide = [0.0] * (3 * len(verts)), [0.0] * (3 * len(verts))
    peak = max((b["power"] for b in bodies), default=1.0) or 1.0
    for b in bodies:
        rings, sides, k0 = b["rings"], len(b["rings"][0]), len(verts)
        bright = 2.0 * math.sqrt(b["power"] / peak)
        unit_circle = [c for k in range(sides) for c in (math.cos(2 * math.pi * k / sides), math.sin(2 * math.pi * k / sides), 0.0)]
        for i, (ring, w, (ey, ez)) in enumerate(zip(rings, b["width"], b["frames"])):
            before, after = rings[max(i - 1, 0)], rings[min(i + 1, len(rings) - 1)]
            for p, q in zip(before, after):
                d = optics.add(q, p, -1.0)
                k = optics.dot(d, b["axis"]) or 1.0
                guide += (d[0] / k, d[1] / k, d[2] / k)
            axis += b["axis"] * sides
            verts += [tuple(c * unit for c in p) for p in ring]
            level += [bright * min(max((1.0 / max(w, 1e-3)) ** 0.5, 0.25), 2.0)] * sides
            axis_y += ey * sides
            axis_z += ez * sides
            circle += unit_circle
        rows = len(rings)
        faces += [(k0 + i * sides + k, k0 + i * sides + (k + 1) % sides,
                   k0 + (i + 1) * sides + (k + 1) % sides, k0 + (i + 1) * sides + k)
                  for i in range(rows - 1) for k in range(sides)]
        mats += [slots.setdefault(("beam", b["wl"]), len(slots))] * ((rows - 1) * sides)
        if b["screen"] and b["screen"] not in (patterns or {}):                 # spot on the screen: bright in the middle, fading toward the edge
            k0, strength = len(verts), 1.5 * level[-1]
            screen = (screens or {}).get(b["screen"])
            for f in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
                for p in rings[-1]:
                    p = tuple(b["end"][i] + f * (p[i] - b["end"][i]) - 0.1 * b["axis"][i] for i in range(3))
                    if screen:          # the spot is cut at the edge of the screen
                        x, y, z = screen.to_local(p)
                        p = screen.to_world((x, min(max(y, -screen.hw), screen.hw), min(max(z, -screen.hh), screen.hh)))
                    verts.append(tuple(c * unit for c in p))
                level += [strength * math.exp(-2.0 * (f * sources.EDGE) ** 2)] * sides
                for data in (axis_y, axis_z, circle, axis, guide):
                    data += [0.0] * (3 * sides)
            faces += [(k0 + i * sides + k, k0 + i * sides + (k + 1) % sides,
                       k0 + (i + 1) * sides + (k + 1) % sides, k0 + (i + 1) * sides + k)
                      for i in range(5) for k in range(sides)]
            mats += [slots.setdefault(("spot", b["wl"]), len(slots))] * (5 * sides)
    where = [0.0] * (3 * len(verts))
    for name, (p, zoom) in (patterns or {}).items():
        screen, half = screens[name], p.half * zoom
        edges = [(max(c - half, -h), min(c + half, h)) for c, h in zip(p.center, getattr(screen, "sensor", (screen.hw, screen.hh)))]
        if min(b - a for a, b in edges) <= 0.0:
            continue
        faces.append(tuple(range(len(verts), len(verts) + 4)))
        mats.append(slots.setdefault(("fringes", name), len(slots)))
        for i, j in ((0, 0), (0, 1), (1, 1), (1, 0)):
            y, z = edges[0][i], edges[1][j]
            verts.append(tuple(c * unit for c in screen.to_world((-0.15, y, z))))
            where += ((y - p.center[0]) / half / 2 + 0.5, (z - p.center[1]) / half / 2 + 0.5, 0.0)
        level += [0.0] * 4
        for data in (axis_y, axis_z, circle, axis, guide):
            data += [0.0] * 12
    mesh.clear_geometry()
    mesh.materials.clear()
    for wl in slots:
        if isinstance(wl, tuple) and wl[0] == "fringes":
            mesh.materials.append(fringe_material(wl[1], patterns[wl[1]][0].rgb))
            continue
        mesh.materials.append(beam_material(wl[1], wl[0] == "spot") if isinstance(wl, tuple) else ray_material(wl))
    mesh.from_pydata(verts, [], faces)
    glow += [0.0] * (len(faces) - plain)
    if faces:
        mesh.polygons.foreach_set("material_index", mats)
        attr = mesh.attributes.get("brightness") or mesh.attributes.new("brightness", "FLOAT", "FACE")
        attr.data.foreach_set("value", glow)
        for name, kind, field, data in (("strength", "FLOAT", "value", level), ("axis_y", "FLOAT_VECTOR", "vector", axis_y),
                                        ("axis_z", "FLOAT_VECTOR", "vector", axis_z), ("circle", "FLOAT_VECTOR", "vector", circle),
                                        ("axis", "FLOAT_VECTOR", "vector", axis), ("guide", "FLOAT_VECTOR", "vector", guide),
                                        ("pattern", "FLOAT_VECTOR", "vector", where)):
            attr = mesh.attributes.get(name) or mesh.attributes.new(name, kind, "POINT")
            attr.data.foreach_set(field, data)
        mesh.polygons.foreach_set("use_smooth", [i >= plain for i in range(len(faces))])
    mesh.update()
