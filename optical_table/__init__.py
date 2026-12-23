"""Optical Table: shows live the path that light takes through optical components."""
import csv
import json
import math
import os
import pathlib

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy_extras.io_utils import ExportHelper
from mathutils import Euler, Vector

from . import catalog_ui, glasses, i18n, meshes, optics, plan, runtime, sources, tolerance
from .i18n import N, T, tr, visual

GRID = 25.0

# The number is what a .blend file stores: never change or reuse one. 7-9 meant different kinds before 0.8.0
# (7 was a screen up to 0.5.0 and a polarizer in 0.6-0.7); runtime.upgrade finds out which and converts them.
KINDS = [
    ("NONE", "None", "", 0),
    ("SOURCE", "Light source", "Laser or lamp", 1),
    ("MIRROR", "Mirror", "Flat, concave, convex or parabolic mirror", 2),
    ("LENS", "Lens", "Lens with real thickness", 3),
    ("SPLITTER", "Beam splitter", "Cube or plate beam splitter", 4),
    ("PRISM", "Prism", "Equilateral or right-angle prism", 5),
    ("IRIS", "Iris", "Adjustable aperture", 6),
    ("OLD7", "", "", 7),
    ("OLD8", "", "", 8),
    ("OLD9", "", "", 9),
    ("POLAR", "Polarization optic", "Polarizer or wave plate", 10),
    ("SCREEN", "Screen", "Screen, camera or power meter that measures the light", 11),
    ("TABLE", "Optical table", "Table with holes every 25 mm", 12),
    ("GRATING", "Diffraction grating", "Separates light into colors with fine parallel lines", 13),
]
KIND_NAMES = {k[0]: k[1] for k in KINDS}
GLASS_ITEMS = [("N-BK7", "N-BK7", "n = 1.517"), ("FUSED_SILICA", "Fused silica", "n = 1.458"),
               ("N-SF11", "N-SF11", "n = 1.785"),
               ("N-BAF10", "N-BAF10", "n = 1.670"), ("CAF2", "CaF₂", "n = 1.434")]
GLASS_ITEMS += [(g, g, "n = %.3f" % optics.index(g, 587.6))
                for g in glasses.LISTED if g not in {i[0] for i in GLASS_ITEMS}]


def _changed(self, context):
    runtime.rebuild(self.id_data, context.scene)
    runtime.mark()


def _refresh(self, context):
    runtime.mark()


def _f(name, default, lo, hi, desc="", precision=2):
    return FloatProperty(name=name, default=default, min=lo, max=hi, description=desc,
                         precision=precision, update=_changed)


def _glass_changed(self, context):
    name = glasses.find(self.glass) or ""
    self.data = json.dumps(glasses.GLASSES[name]) if name in glasses.GLASSES else ""
    _changed(self, context)


def _glass_search(self, context, text):
    return sorted((g for g in glasses.GLASSES if text.upper() in g), key=lambda g: (not g.startswith(text.upper()), g))


class OpticalSurface(bpy.types.PropertyGroup):
    """A surface and the medium behind it. The glass data is stored in the file, so another computer gets the same result."""
    radius: _f("R (mm)", 0, -1e7, 1e7, "Positive if the center is on the side the light travels to, 0: flat", 3)
    thickness: _f("Thickness (mm)", 0, 0, 5000, "Distance to the next surface", 3)
    glass: StringProperty(name="Glass", update=_glass_changed, search=_glass_search,
                          description="Glass up to the next surface")
    data: StringProperty(options={"HIDDEN"})
    form: EnumProperty(name="Surface", default="SPHERE", update=_changed, items=[
        ("SPHERE", "Spherical / flat", ""), ("ASPH", "Aspheric", "Conic constant and even-order terms"),
        ("CYL", "Cylindrical", "Curved in one plane only; conic constant and terms are also allowed")])
    conic: _f("Conic constant (k)", 0, -1e5, 1e5, "0: sphere, -1: parabola, below -1: hyperbola", 5)
    coefs: StringProperty(name="Terms", update=_changed,
                          description="Coefficients of r², r⁴, r⁶, ... in order (mm), separated by spaces. Example: 0 2.4e-5 -1.1e-8")

    def shape(self):
        """The format of optics.py; ValueError if the terms cannot be read."""
        if self.form == "SPHERE":
            return None
        coefs = tuple(float(c) for c in self.coefs.replace(",", ".").replace(";", " ").split())
        if len(coefs) > 10 or not all(map(math.isfinite, coefs)):
            raise ValueError("terimler")
        return self.form, self.conic, coefs

    def model(self):
        try:
            return glasses.valid_model(json.loads(self.data)) if self.data else None
        except ValueError:
            return None


class OpticalObject(bpy.types.PropertyGroup):
    kind: EnumProperty(name="Type", items=KINDS, default="NONE")
    post: FloatProperty(default=0.0, options={"HIDDEN"})

    diameter: _f("Diameter (mm)", 25.4, 1, 500)
    thickness: _f("Thickness (mm)", 5, 0.2, 200, "Center thickness for lenses")
    side: _f("Side (mm)", 25.4, 1, 300)
    width: _f("Width (mm)", 60, 1, 1000)
    height: _f("Height (mm)", 60, 1, 1000)
    glass: EnumProperty(name="Glass", items=GLASS_ITEMS, default="N-BK7", update=_changed)
    coated: BoolProperty(name="Anti-reflection coating", default=True, update=_changed,
                         description="When off, surface losses are calculated with the Fresnel equations")

    wavelength: _f("Wavelength (nm)", 632.8, 250, 2300, precision=1)
    white: BoolProperty(name="White light", default=False, update=_changed,
                        description="Sends 7 wavelengths between 440 and 660 nm")
    power: _f("Power (mW)", 1, 0.0001, 1e6, precision=3)
    beam_diameter: _f("Beam diameter (mm)", 0, 0, 36, "Beam width when there are several rays")
    model: EnumProperty(name="Light model", default="IDEAL", update=_changed, items=[
        ("GAUSS", "Laser beam", "Real laser beam: has a width, spreads with distance and focuses to a finite spot"),
        ("DIODE", "Laser diode", "Bare laser diode: spreads quickly, with a different angle on each axis"),
        ("LED", "LED / lamp", "Glowing surface that sends light into a wide cone"),
        ("IDEAL", "Ideal rays", "Thin lines without width or spread, for following a path")])
    beam_w: _f("Beam diameter (1/e², mm)", 0.48, 0.001, 24, "Width at the laser exit where the intensity falls to 13.5%, from the datasheet", 3)
    beam_w2: _f("Second axis diameter (mm)", 0, 0, 24, "Vertical width of an elliptical beam; 0: round beam", 3)
    divergence: _f("Divergence, full angle (mrad)", 0, 0, 500, "1/e² full angle from the datasheet; 0: calculated from the beam diameter and M²", 3)
    divergence2: _f("Second axis divergence (mrad)", 0, 0, 500, "Vertical full angle; 0: same rule as the first axis", 3)
    m2: _f("Beam quality (M²)", 1, 1, 200, "1: perfect laser beam. Used when no divergence is entered")
    fwhm_y: _f("Horizontal angle (FWHM, °)", 8, 0.1, 80, "Full angle at half intensity from the datasheet", 1)
    fwhm_z: _f("Vertical angle (FWHM, °)", 30, 0.1, 80, "Full angle at half intensity from the datasheet", 1)
    emitter: _f("Emitting diameter (mm)", 1, 0, 36, "Size of the glowing surface", 3)
    view_angle: _f("Viewing angle (full, °)", 60, 0.1, 160, "Full angle where the intensity falls to half. 120: bare LED", 1)
    linewidth: _f("Spectral width (FWHM, nm)", 0, 0, 300, "0: single wavelength. LEDs have about 20 to 40 nm", 1)
    spectrum: StringProperty(options={"HIDDEN"}, update=_refresh)
    curve: StringProperty(options={"HIDDEN"}, update=_refresh)
    curve_name: StringProperty(options={"HIDDEN"})
    polarization: EnumProperty(name="Polarization", default="NONE", update=_changed, items=[
        ("NONE", "Unpolarized", "All polarization directions in equal amounts"),
        ("LINEAR", "Linear", "The electric field stays in one direction"),
        ("RIGHT", "Right circular", "Turns clockwise when you look toward the source"),
        ("LEFT", "Left circular", "Turns counterclockwise when you look toward the source")])
    pol_angle: _f("Polarization angle (°)", 90, -360, 360, "0: horizontal, 90: vertical", 2)
    coherence: _f("Coherence length (mm)", 0, 0, 1e9, "Path difference at which the fringe contrast falls to 37%; 0: unlimited", 3)
    half_angle: _f("Half divergence angle (°)", 0, 0, 80, precision=3)
    pattern: EnumProperty(name="Rays", default="SINGLE", update=_changed, items=[
        ("SINGLE", "Single", "Center ray only"),
        ("LINE", "Fan", "Rays in the horizontal plane"),
        ("DISC", "Beam", "Beam with a circular cross-section")])
    ray_count: IntProperty(name="Number of rays", default=7, min=3, max=401, update=_changed)

    mirror_radius: _f("Radius of curvature (mm)", 0, -1e5, 1e5, "0: flat, positive: concave (f = R/2), negative: convex")
    mirror_form: EnumProperty(name="Shape", default="SPHERE", update=_changed, items=[
        ("SPHERE", "Flat / spherical", ""),
        ("PARABOLA", "Parabolic", "Off-axis parabolic mirror: focuses a parallel beam to a point without color error")])
    rfl: _f("Reflected focal length (mm)", 101.6, 1, 1e5, "Distance from the center of the mirror to the focus, from the datasheet (RFL)")
    off_axis: _f("Off-axis angle (°)", 90, 0, 120, "Angle between the parallel beam and the focused beam, from the datasheet", 1)
    grating: EnumProperty(name="Type", default="REFLECT", update=_changed, items=[
        ("REFLECT", "Reflective", "Sends the colors back to the side the light comes from"),
        ("TRANSMIT", "Transmissive", "The light passes through; the thickness of the glass is not included")])
    lines: _f("Lines per mm", 600, 1, 10000, "Groove density from the datasheet", 1)
    order: IntProperty(name="Order", default=1, min=-20, max=20, update=_changed,
                       description="Diffraction order to follow. Positive orders turn toward the local +Y side, negative ones to the other side")
    efficiency: _f("Efficiency (%)", 70, 0, 100, "Part of the light sent into this order, from the datasheet", 1)
    zero: _f("Zero order (%)", 0, 0, 100, "Part of the light that is reflected or passes without being separated", 1)
    reflectivity: _f("Reflectivity (%)", 100, 0, 100)
    piezo: FloatProperty(name="Fine shift (µm)", default=0, soft_min=-100, soft_max=100, min=-1e4, max=1e4, step=1, precision=4,
                         update=_refresh, description="Moves the mirror along its axis like a piezo stage; for shifting fringes")
    plate: EnumProperty(name="Type", default="LINEAR", update=_changed, items=[
        ("LINEAR", "Linear polarizer", "Passes only the light along its axis"),
        ("HALF", "Half-wave plate (λ/2)", "Turns linear polarization by twice the axis angle"),
        ("QUARTER", "Quarter-wave plate (λ/4)", "Turns linear polarization into circular when the axis is at 45°"),
        ("CUSTOM", "Other retardance", "Enter the retardance from the datasheet")])
    axis: _f("Optical axis angle (°)", 0, -360, 360, "Transmission axis of a polarizer or fast axis of a wave plate. 0: horizontal, 90: vertical", 2)
    retard: _f("Retardance (waves)", 0.25, 0, 100, "Delay of the slow axis at the design wavelength", 4)
    detector: EnumProperty(name="Type", default="SCREEN", update=_changed, items=[
        ("SCREEN", "Screen", "Shows where the light lands"),
        ("CAMERA", "Camera", "Shows the picture on the pixels of a sensor, with profiles"),
        ("METER", "Power meter", "Measures the power that enters a round sensor")])
    pixels_x: IntProperty(name="Horizontal pixels", default=1440, min=1, max=20000, update=_changed)
    pixels_y: IntProperty(name="Vertical pixels", default=1080, min=1, max=20000, update=_changed)
    pixel: _f("Pixel size (µm)", 3.45, 0.1, 1000)
    whole: BoolProperty(name="Show the whole sensor", default=False, update=_changed,
                        description="When off, the picture shows only the lit part of the sensor")
    tol_mode: EnumProperty(name="Placement error", default="COMMON", items=[
        ("COMMON", "Common", "Uses the common values; a screen used for measuring counts as exactly placed"),
        ("OWN", "Own", "This component has its own values"),
        ("NONE", "None", "This component is placed exactly")])
    tol_shift: FloatProperty(name="Shift (± mm)", default=0.1, min=0, max=100, precision=3,
                             description="Largest placement error in each direction")
    tol_angle: FloatProperty(name="Angle (± °)", default=0.1, min=0, max=45, precision=3,
                             description="Largest angle error about each axis")
    magnify: _f("Enlarge fringes (×)", 1, 1, 1000, "Draws the interference pattern larger than it is on the screen; the numbers do not change", 1)

    shape: EnumProperty(name="Shape", default="BICONVEX", update=_changed, items=[
        ("BICONVEX", "Biconvex", "Converging"), ("PLANOCONVEX", "Plano-convex", "Converging"),
        ("BICONCAVE", "Biconcave", "Diverging"), ("PLANOCONCAVE", "Plano-concave", "Diverging"),
        ("CUSTOM", "Enter radii", "Enter R1 and R2 from the catalog"),
        ("STACK", "Multi-surface", "Cemented (achromatic) or imported lens")])
    surfaces: CollectionProperty(type=OpticalSurface)
    length: _f("Length (mm)", 0, 0, 1000, "0: round lens. Positive: rectangular; this is the size along the cylinder axis")
    roll: _f("Axis angle (°)", 0, -360, 360, "Rotate a cylindrical lens about the light axis. 0: focuses in the horizontal plane, 90: in the vertical plane", 1)
    catalog_efl: FloatProperty(name="Catalog EFL (mm)", precision=2, description="Effective focal length from the datasheet; 0: none")
    catalog_bfl: FloatProperty(name="Catalog BFL (mm)", precision=2, description="Back focal length from the datasheet; 0: none")
    source: StringProperty(name="Source")
    focal: _f("Focal length (mm)", 100, 1, 1e5, "Enter the magnitude; the sign is negative automatically for concave lenses")
    design_wl: _f("Design wavelength (nm)", 587.6, 250, 2300, "Wavelength at which the focal length is defined", 1)
    r1: _f("R1 (mm)", 50, -1e6, 1e6, "Entrance surface; positive if the center is on the side the light travels to, 0: flat")
    r2: _f("R2 (mm)", -50, -1e6, 1e6, "Exit surface; positive if the center is on the side the light travels to, 0: flat")

    splitter: EnumProperty(name="Type", default="CUBE", update=_changed, items=[
        ("CUBE", "Cube", ""), ("PLATE", "Plate", "Coated front face; the transmitted beam is shifted"),
        ("POL", "Polarizing", "Cube that reflects vertical and passes horizontal polarization")])
    split: _f("Reflected (%)", 50, 0, 100)
    prism: EnumProperty(name="Type", default="EQUILATERAL", update=_changed, items=[
        ("EQUILATERAL", "Equilateral (60°)", ""), ("RIGHT", "Right-angle (45-90-45°)", "")])
    aperture: _f("Aperture (mm)", 5, 0, 500, precision=3)
    opening: EnumProperty(name="Opening", default="ROUND", update=_changed, items=[
        ("ROUND", "Round", "Iris or pinhole"),
        ("SLIT", "Slits", "One or more vertical slits; turn the component about X to tilt them"),
        ("DISC", "Obstacle", "Round spot on a glass plate that blocks the light")])
    slit_w: _f("Slit width (mm)", 0.05, 0.001, 100, precision=3)
    slit_h: _f("Slit height (mm)", 5, 0.001, 200, precision=3)
    slit_count: IntProperty(name="Number of slits", default=2, min=1, max=50, update=_changed)
    slit_pitch: _f("Slit distance (mm)", 0.2, 0.001, 100, "Distance between the centers of neighboring slits", 3)
    faint: BoolProperty(name="Brighten faint light", default=False, update=_refresh,
                        description="Makes weak rings and fringes visible in the picture; the numbers do not change")
    table_x: _f("Length (mm)", 900, 100, 3000)
    table_y: _f("Width (mm)", 600, 100, 3000)

    ref_set: BoolProperty(default=False)
    ref_y: FloatProperty()
    ref_z: FloatProperty()
    ref_opl: StringProperty()     # text, for double precision

    def retardance(self):
        return {"LINEAR": None, "HALF": 0.5, "QUARTER": 0.25}.get(self.plate, self.retard)

    def stack(self):
        """([(R, thickness, glass model)], errors)"""
        rows, bad = [], []
        for i, s in enumerate(self.surfaces, 1):
            try:
                form = s.shape()
            except ValueError:
                form = None
                bad.append(tr("Surface %d: terms could not be read", i))
            rows.append((s.radius or math.inf, s.thickness, s.model(), form))
        if len(rows) < 2:
            return rows, [tr("At least two surfaces are required")]
        errors = bad + optics.check_stack(rows, self.diameter, self.length)
        errors += [tr("Surface %d: unknown glass", i + 1) for i, r in enumerate(rows[:-1])
                   if r[2] is None and self.surfaces[i].glass]
        rows[-1] = (rows[-1][0], 0.0, None, rows[-1][3])
        return rows, errors

    def set_surfaces(self, rows):
        self.surfaces.clear()
        for row in rows:
            s = self.surfaces.add()
            s.radius, s.thickness, s.glass = row["radius"], row["thickness"], row["glass"]
            s.data = json.dumps(row["model"]) if row.get("model") else s.data
            s.form, s.conic = row.get("form", "SPHERE"), row.get("conic", 0.0)
            s.coefs = " ".join(map(repr, row.get("coefs", ())))

    def lens_design(self):
        return optics.design_lens(self.shape, self.focal, self.diameter, self.thickness, self.glass,
                                  self.design_wl, self.r1 or math.inf, self.r2 or math.inf)


class OpticalScene(bpy.types.PropertyGroup):
    beam_height: FloatProperty(name="Beam height (mm)", default=75, min=10, max=500,
                               description="Height of new components above the table")
    max_length: FloatProperty(name="Free ray length (mm)", default=1000, min=10, max=1e5, update=_refresh)
    ray_radius: FloatProperty(name="Line thickness (mm)", default=0.4, min=0.01, max=10, update=_refresh)
    show: EnumProperty(name="Draw light as", default="BEAM", update=_refresh, items=[
        ("BEAM", "Beam", "Glowing body with the real width of the beam"),
        ("RAYS", "Rays", "Every traced ray as a thin line"), ("BOTH", "Both", "")])
    ghosts: BoolProperty(name="Trace ghost reflections", default=False, update=_refresh,
                         description="Also show the weak rays reflected by uncoated glass surfaces")
    ray_object: PointerProperty(type=bpy.types.Object)
    tol_screen: PointerProperty(name="Screen", type=bpy.types.Object, description="Where the result is measured",
                                poll=lambda self, obj: obj.optical.kind == "SCREEN" and obj.name in self.id_data.objects)
    tol_shift: FloatProperty(name="Shift (± mm)", default=0.1, min=0, max=100, precision=3,
                             description="Largest placement error in each direction")
    tol_angle: FloatProperty(name="Angle (± °)", default=0.1, min=0, max=45, precision=3,
                             description="Largest angle error about each axis")
    tol_trials: IntProperty(name="Random setups", default=200, min=20, max=10000,
                            description="How many setups with random errors in all components are calculated")
    tol_goal: EnumProperty(name="Criterion", default="SHIFT", items=[
        ("SHIFT", "Spot position", ""), ("SIZE", "Spot size", ""), ("POWER", "Power", ""), ("CONTRAST", "Fringe contrast", "")])
    tol_max_shift: FloatProperty(name="Allowed shift (mm)", default=0.5, min=0, precision=3)
    tol_max_size: FloatProperty(name="Allowed growth (%)", default=20, min=0, precision=1)
    tol_max_power: FloatProperty(name="Allowed power loss (%)", default=10, min=0, max=100, precision=1)
    tol_max_contrast: FloatProperty(name="Allowed contrast loss (points)", default=10, min=0, max=100, precision=1)


# --- adding components -----------------------------------------------------------

DEFAULTS = {
    "MIRROR": {"thickness": 6.0},
    "SPLITTER": {"thickness": 3.0},
    "PRISM": {"side": 30.0, "height": 30.0},
    "IRIS": {"diameter": 30.0},
    "POLAR": {"design_wl": 632.8},
    "GRATING": {"width": 25.0, "height": 25.0, "thickness": 6.0},
}


ACHROMAT = [{"radius": 62.8, "thickness": 4.0, "glass": "N-BK7"},
            {"radius": -45.7, "thickness": 2.5, "glass": "SF5"},
            {"radius": -128.2, "thickness": 0.0, "glass": ""}]


CYLINDER = [{"radius": 51.68, "thickness": 5.0, "glass": "N-BK7", "form": "CYL"},
            {"radius": 0.0, "thickness": 0.0, "glass": ""}]
# Flat entrance + hyperbolic exit (k = -n²): the textbook lens without spherical aberration at 632.8 nm, f = 40 mm
_N = optics.index("N-BK7", 632.8)
ASPHERE = [{"radius": 0.0, "thickness": 8.0, "glass": "N-BK7"},
           {"radius": -40.0 * (_N - 1.0), "thickness": 0.0, "glass": "", "form": "ASPH", "conic": -_N * _N}]


def add_component(scene, kind, name=None, x=0.0, y=0.0, z=None, angle=0.0, surfaces=None, **props):
    """Adds a component in table coordinates (mm, degrees)."""
    mm = runtime.unit(scene)
    name = name or N(KIND_NAMES[kind])
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    if z is None:
        z = 0.0 if kind == "TABLE" else scene.optical.beam_height
    obj.location = (x * mm, y * mm, z * mm)
    obj.rotation_euler = (0.0, 0.0, math.radians(angle))
    # Blender 4.2 evaluates a new scene late: write the world matrix now, then restore the exact values it rounds
    obj.matrix_world = obj.matrix_basis
    obj.location, obj.rotation_euler = (x * mm, y * mm, z * mm), (0.0, 0.0, math.radians(angle))
    obj.lock_scale = (True, True, True)
    p = obj.optical
    if surfaces:
        p.set_surfaces(surfaces)
    for k, v in {**DEFAULTS.get(kind, {}), **props}.items():
        setattr(p, k, v)
    p.post = 0.0 if kind == "TABLE" else z
    p.kind = kind
    scene.collection.objects.link(obj)
    runtime.rebuild(obj, scene)
    return obj


# Common red HeNe laser: 632.8 nm, 1/e² diameter 0.48 mm, full divergence 1.7 mrad
HENE = {"model": "GAUSS", "wavelength": 632.8, "beam_w": 0.48, "divergence": 1.7, "ray_count": 201}


class OPTICAL_OT_add(bpy.types.Operator):
    bl_idname = "optical.add"
    bl_label = "Add optical component"
    bl_description = "Add the component at the table hole nearest to the 3D cursor"
    bl_options = {"REGISTER", "UNDO"}

    preset: StringProperty(options={"HIDDEN"})

    PRESETS = {
        "LASER": ("SOURCE", "Laser", HENE),
        "DIODE": ("SOURCE", "Laser diode", {"model": "DIODE", "wavelength": 650.0, "ray_count": 201}),
        "LAMP": ("SOURCE", "White light", {"model": "LED", "white": True, "ray_count": 287}),
        "POINT": ("SOURCE", "Point source", {"model": "LED", "emitter": 0.01, "view_angle": 10.0, "ray_count": 201}),
        "MIRROR": ("MIRROR", "Mirror", {}),
        "OAP": ("MIRROR", "Parabolic mirror", {"mirror_form": "PARABOLA", "thickness": 10.0}),
        "GRATING": ("GRATING", "Diffraction grating", {}),
        "CONVEX": ("LENS", "Convex lens", {"shape": "BICONVEX"}),
        "CONCAVE": ("LENS", "Concave lens", {"shape": "BICONCAVE", "thickness": 3.0}),
        "ACHROMAT": ("LENS", "Achromatic lens", {"shape": "STACK", "surfaces": ACHROMAT, "thickness": 6.5}),
        "ASPHERE": ("LENS", "Aspheric lens", {"shape": "STACK", "surfaces": ASPHERE, "design_wl": 632.8}),
        "CYLINDER": ("LENS", "Cylindrical lens", {"shape": "STACK", "surfaces": CYLINDER}),
        "SPLITTER": ("SPLITTER", "Beam splitter", {}),
        "PBS": ("SPLITTER", "Polarizing cube", {"splitter": "POL"}),
        "POLARIZER": ("POLAR", "Polarizer", {}),
        "HALF": ("POLAR", "Half-wave plate", {"plate": "HALF"}),
        "QUARTER": ("POLAR", "Quarter-wave plate", {"plate": "QUARTER", "axis": 45.0}),
        "PRISM": ("PRISM", "Prism", {}),
        "IRIS": ("IRIS", "Iris", {}),
        "PINHOLE": ("IRIS", "Pinhole", {"aperture": 0.1}),
        "SLIT": ("IRIS", "Double slit", {"opening": "SLIT"}),
        "SCREEN": ("SCREEN", "Screen", {}),
        "CAMERA": ("SCREEN", "Beam camera", {"detector": "CAMERA"}),
        "METER": ("SCREEN", "Power meter", {"detector": "METER", "diameter": 9.5}),
        "TABLE": ("TABLE", "Optical table", {}),
    }

    def execute(self, context):
        if self.preset not in self.PRESETS:
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        kind, name, props = self.PRESETS[self.preset]
        scene = context.scene
        mm = runtime.unit(scene)
        c = scene.cursor.location
        x, y = (round(v / mm / GRID) * GRID for v in c[:2])
        obj = add_component(scene, kind, N(name), *((0, 0) if kind == "TABLE" else (x, y)), **props)
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        runtime.mark()
        return {"FINISHED"}


def example_mirror_lens(scene):
    add_component(scene, "SOURCE", N("Laser"), -300, -100, model="GAUSS", beam_w=10, ray_count=201)
    add_component(scene, "MIRROR", N("Mirror"), 0, -100, angle=-45)
    add_component(scene, "LENS", N("Lens"), 0, 0, angle=90, shape="PLANOCONVEX", focal=100)
    add_component(scene, "SCREEN", N("Screen"), 0, 100, angle=90)


def example_michelson(scene):
    add_component(scene, "SOURCE", N("Laser"), -200, 0, **HENE)
    add_component(scene, "SPLITTER", N("Beam splitter"), 0, 0)
    add_component(scene, "MIRROR", N("Mirror 1"), 150, 0)
    add_component(scene, "MIRROR", N("Mirror 2"), 0, 150, angle=90.05)      # slight tilt: straight fringes
    add_component(scene, "SCREEN", N("Screen"), 0, -150, angle=-90, magnify=15)


def example_mach_zehnder(scene):
    add_component(scene, "SOURCE", N("Laser"), -250, -50, **HENE)
    add_component(scene, "SPLITTER", N("Beam splitter 1"), -100, -50)
    add_component(scene, "MIRROR", N("Mirror 1"), 100, -50, angle=-45)
    add_component(scene, "MIRROR", N("Mirror 2"), -100, 100, angle=135)
    add_component(scene, "SPLITTER", N("Beam splitter 2"), 100, 100, angle=0.1)
    add_component(scene, "SCREEN", N("Screen 1"), 250, 100, magnify=15)
    add_component(scene, "SCREEN", N("Screen 2"), 100, 225, angle=90, magnify=15)


def example_polarization(scene):
    add_component(scene, "SOURCE", N("Laser"), -250, 0, **HENE, polarization="LINEAR", pol_angle=0)
    add_component(scene, "POLAR", N("Half-wave plate"), -100, 0, plate="HALF", axis=22.5)
    add_component(scene, "SPLITTER", N("Polarizing cube"), 0, 0, splitter="POL")
    add_component(scene, "SCREEN", N("Screen 1"), 150, 0)
    add_component(scene, "SCREEN", N("Screen 2"), 0, 150, angle=90)


def example_prism(scene):
    add_component(scene, "SOURCE", N("White light"), -200, 0, white=True, model="GAUSS", beam_w=3, ray_count=287)
    add_component(scene, "PRISM", N("Prism"), 0, -10, angle=-33, side=40, glass="N-SF11")
    add_component(scene, "SCREEN", N("Screen"), 100, -200, angle=-66, width=80)


def _collimator(wl, focal=20.0):
    """Flat + hyperbolic lens that collimates light from a point without spherical aberration; its flat side is away from the source."""
    n = optics.index("N-BK7", wl)
    return {"angle": 180, "shape": "STACK", "design_wl": wl, "diameter": 25.0, "surfaces": [
        {"radius": 0.0, "thickness": 8.0, "glass": "N-BK7"},
        {"radius": -focal * (n - 1.0), "thickness": 0.0, "glass": "", "form": "ASPH", "conic": -n * n}]}


def example_diode(scene):
    light = {"model": "DIODE", "wavelength": 650.0, "fwhm_y": 8.0, "fwhm_z": 30.0, "ray_count": 201}
    add_component(scene, "SOURCE", N("Laser diode") + " 1", -150, 100, **light)
    add_component(scene, "SCREEN", N("Screen 1"), -50, 100, width=100, height=140)
    add_component(scene, "SOURCE", N("Laser diode") + " 2", -150, -100, **light)
    add_component(scene, "LENS", N("Aspheric lens"), -126, -100, **_collimator(650.0))
    add_component(scene, "SCREEN", N("Screen 2"), 200, -100, width=100, height=140)


def example_led(scene):
    light = {"model": "LED", "wavelength": 525.0, "emitter": 1.0, "view_angle": 120.0, "ray_count": 401}
    scene.optical.max_length = 250            # keep stray rays from filling the scene
    add_component(scene, "SOURCE", "LED 1", -150, 0, angle=180, **light)
    add_component(scene, "SCREEN", N("Screen 1"), -250, 0, angle=180, width=100, height=140)
    add_component(scene, "SOURCE", "LED 2", 80, 0, **light)
    add_component(scene, "LENS", N("Aspheric lens"), 104, 0, **_collimator(525.0))
    add_component(scene, "SCREEN", N("Screen 2"), 380, 0, width=100, height=140)


def example_spectrometer(scene):
    """White beam -> grating -> parabolic mirror -> camera. The middle color (550 nm) travels along the mirror axis and hits the center of the camera."""
    lines, alpha, focal = 300.0, 30.0, 101.6
    beta = math.degrees(math.asin(math.sin(math.radians(alpha)) - 550e-6 * lines))
    away = 180.0 - alpha - beta                 # direction of 550 nm on the table
    c, s = math.cos(math.radians(away)), math.sin(math.radians(away))
    add_component(scene, "SOURCE", N("White light"), -250, 0, white=True, model="GAUSS", beam_w=4, ray_count=287)
    add_component(scene, "GRATING", N("Diffraction grating"), 0, 0, angle=-alpha, lines=lines, order=-1, efficiency=80, zero=10)
    x, y = 250 * c, 250 * s
    add_component(scene, "MIRROR", N("Parabolic mirror"), x, y, angle=away, mirror_form="PARABOLA", rfl=focal, off_axis=90,
                  diameter=50.8, thickness=10)
    add_component(scene, "SCREEN", N("Beam camera"), x - focal * s, y + focal * c, angle=away + 90, detector="CAMERA",
                  pixels_x=1936, pixels_y=1216, pixel=5.86)
    a = math.radians(180 - 2 * alpha)
    add_component(scene, "SCREEN", N("Power meter"), 200 * math.cos(a), 200 * math.sin(a), angle=math.degrees(a),
                  detector="METER", diameter=9.5)


def example_diffraction(scene):
    """The same laser twice: Young fringes behind a double slit, Airy rings behind a pinhole."""
    for y, name, props, screen in ((100, "Double slit", {"opening": "SLIT", "slit_w": 0.04, "slit_pitch": 0.16}, "Screen 1"),
                                   (-100, "Pinhole", {"aperture": 0.1}, "Screen 2")):
        add_component(scene, "SOURCE", N("Laser") + (" 1" if y > 0 else " 2"), -200, y, **HENE)
        add_component(scene, "IRIS", N(name), -100, y, **props)
        add_component(scene, "SCREEN", N(screen), 300, y, faint=True, magnify=2)


EXAMPLES = {"EMPTY": None, "DIFFRACTION": example_diffraction, "LENS": example_mirror_lens,
            "MICHELSON": example_michelson, "MACHZEHNDER": example_mach_zehnder,
            "POLARIZATION": example_polarization, "PRISM": example_prism, "SPECTROMETER": example_spectrometer, "DIODE": example_diode, "LED": example_led}


class OPTICAL_OT_setup(bpy.types.Operator):
    bl_idname = "optical.setup"
    bl_label = "New optical table"
    bl_description = "Create an optical table in a separate scene set to millimeters; the current scene is not touched"
    bl_options = {"REGISTER", "UNDO"}

    example: EnumProperty(name="Setup", options={"SKIP_SAVE"}, items=[
        ("EMPTY", "Empty table", ""), ("LENS", "Mirror + lens", "Turns and focuses a beam"),
        ("MICHELSON", "Michelson interferometer", "Splits a beam, recombines it and shows the fringes"),
        ("MACHZEHNDER", "Mach-Zehnder interferometer", "Two outputs with opposite fringes"),
        ("POLARIZATION", "Wave plate + polarizing cube", "Turning the plate moves the power from one screen to the other"),
        ("PRISM", "Prism + white light", "Separates light into colors"),
        ("SPECTROMETER", "Spectrometer", "Grating, parabolic mirror, camera and power meter"),
        ("DIFFRACTION", "Double slit + pinhole", "Fringes and rings formed by diffraction"),
        ("DIODE", "Laser diode + lens", "A bare diode next to one collimated by a lens"),
        ("LED", "LED + lens", "A bare LED next to one collimated by a lens")])

    def execute(self, context):
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        scene = bpy.data.scenes.new(N("Optical Table"))
        scene.unit_settings.system = "METRIC"
        scene.unit_settings.length_unit = "MILLIMETERS"
        scene.view_settings.view_transform = "Standard"     # keep the ray colors from fading
        world = bpy.data.worlds.get("OM World") or bpy.data.worlds.new("OM World")
        world.color = (0.05, 0.05, 0.06)
        scene.world = world
        add_component(scene, "TABLE", N("Optical table"))
        if EXAMPLES[self.example]:
            EXAMPLES[self.example](scene)

        light = bpy.data.lights.new(N("Ceiling light"), "AREA")
        light.energy, light.size = 12.0, 1.2
        lamp = bpy.data.objects.new(N("Ceiling light"), light)
        lamp.location = (0, 0, 1.2)
        scene.collection.objects.link(lamp)
        cam_data = bpy.data.cameras.new(N("Camera"))
        cam_data.clip_start = 0.01
        cam_data.display_size = 0.08
        cam = bpy.data.objects.new(N("Camera"), cam_data)
        cam.location = (0.0, -0.85, 0.75)
        cam.rotation_euler = (Vector((0, 0, 0.03)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(cam)
        scene.camera = cam

        if context.window:
            context.window.scene = scene
            for area in context.window.screen.areas:
                if area.type != "VIEW_3D":
                    continue
                space = area.spaces.active
                space.clip_start, space.clip_end = 0.005, 100.0
                space.overlay.show_floor = False
                space.shading.color_type = "MATERIAL"
                space.shading.type = "MATERIAL"
                space.shading.use_scene_lights = True
                space.shading.use_scene_world = True
                r3d = space.region_3d
                r3d.view_perspective = "PERSP"
                r3d.view_location = (0, 0, 0.05)
                r3d.view_distance = 1.0
                r3d.view_rotation = Euler((math.radians(45), 0, 0)).to_quaternion()
        scene.view_layers[0].update()
        runtime.flush(scene)
        return {"FINISHED"}


# --- tools --------------------------------------------------------------------------

def _selected(context):
    return [o for o in context.selected_objects if o.optical.kind not in {"NONE", "TABLE"}]


class OPTICAL_OT_snap(bpy.types.Operator):
    bl_idname = "optical.snap"
    bl_label = "Snap to holes"
    bl_description = "Move the selected components above the nearest table hole (height is kept)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(_selected(context))

    def execute(self, context):
        step = GRID * runtime.unit(context.scene)
        tables = [o for o in runtime.components(context.scene) if o.optical.kind == "TABLE"]
        base = tables[0].matrix_world.normalized() if tables else None
        for obj in _selected(context):
            mat = obj.matrix_world.copy()
            p = base.inverted() @ mat.translation if base else mat.translation.copy()
            p.x, p.y = round(p.x / step) * step, round(p.y / step) * step
            mat.translation = base @ p if base else p
            obj.matrix_world = mat
        runtime.mark()
        return {"FINISHED"}


class OPTICAL_OT_refresh(bpy.types.Operator):
    bl_idname = "optical.refresh"
    bl_label = "Recalculate"
    bl_description = "Recalculate all ray paths"

    def execute(self, context):
        context.view_layer.update()
        runtime.flush(context.scene)
        return {"FINISHED"}


class OPTICAL_OT_reference(bpy.types.Operator):
    bl_idname = "optical.reference"
    bl_label = "Set reference"
    bl_description = "Store the current spot on the screen; later changes show the shift"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = context.object
        s = screen_spot(context.scene, obj) if obj else None
        if not s:
            self.report({"WARNING"}, T("No light reaches this screen"))
            return {"CANCELLED"}
        p = obj.optical
        p.ref_set, p.ref_y, p.ref_z, p.ref_opl = True, s["y"], s["z"], repr(s["opl"])
        return {"FINISHED"}


class OPTICAL_OT_focus(bpy.types.Operator):
    bl_idname = "optical.focus"
    bl_label = "Move to best focus"
    bl_description = "Move the screen along the beam to where the spot is smallest"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.optical.kind == "SCREEN"

    def execute(self, context):
        scene, obj = context.scene, context.object
        context.view_layer.update()
        runtime.flush(scene)
        before = screen_spot(scene, obj)
        if not before:
            self.report({"WARNING"}, T("No light reaches this screen"))
            return {"CANCELLED"}
        res, mm, old = runtime.result, runtime.unit(scene), obj.matrix_world.copy()
        found = optics.focus_shift(res.hits[obj.name])
        # Backwards, never beyond the last surface the light left
        room = min(math.dist(s.p0, s.p1) for s in res.segments if s.target == obj.name) - 0.5
        if found and -room < found[0] < scene.optical.max_length:
            elem = runtime.make_element(obj, mm)
            new = old.copy()
            new.translation = old.translation + Vector(elem.dir_world(found[1])) * found[0] * mm
            obj.matrix_world = new
            context.view_layer.update()
            runtime.flush(scene)
            after = screen_spot(scene, obj)
            # Returns to its old place if another part got in the way or the spot did not shrink
            if after and after["power"] > 0.99 * before["power"] and after["rms"] <= before["rms"] * 1.0001:
                self.report({"INFO"}, T("Screen moved %+.3f mm, spot radius %.4g mm", found[0], after["rms"]))
                return {"FINISHED"}
            obj.matrix_world = old
            context.view_layer.update()
            runtime.flush(scene)
        self.report({"WARNING"}, T("The beam does not come to a focus here"))
        return {"CANCELLED"}


class OPTICAL_OT_picture(bpy.types.Operator, ExportHelper):
    bl_idname = "optical.picture"
    bl_label = "Save camera picture"
    bl_description = "Save the picture of the camera as a 16-bit gray PNG or its values in mW/mm² as CSV"
    filename_ext = ".png"
    check_extension = None
    filter_glob: StringProperty(default="*.png;*.csv", options={"HIDDEN"})
    screen: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        self.filepath = bpy.path.clean_name(self.screen) + ".png"
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        res = current(context.scene)
        pat = res.patterns.get(self.screen) if res else None
        if pat is None or pat.image is None:
            self.report({"WARNING"}, T("No light arrives"))
            return {"CANCELLED"}
        path = bpy.path.abspath(self.filepath)
        try:
            if path.lower().endswith(".csv"):
                meshes.save_table(path, pat)
            else:
                path += "" if path.lower().endswith(".png") else ".png"
                meshes.save_picture(path, pat)
        except (OSError, RuntimeError) as err:
            self.report({"ERROR"}, T("Could not save: %s", err))
            return {"CANCELLED"}
        return {"FINISHED"}


class OPTICAL_OT_export(bpy.types.Operator, ExportHelper):
    bl_idname = "optical.export"
    bl_label = "Save results as CSV"
    bl_description = "Save the surface-by-surface path of the center rays and the screen hits"
    filename_ext = ".csv"
    filter_glob: StringProperty(default="*.csv", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return current(context.scene) is not None

    def execute(self, context):
        res = current(context.scene)
        try:
            with open(self.filepath, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(["source", "branch", "wavelength_nm", "component", "event", "x_mm", "y_mm", "z_mm",
                            "incidence_deg", "path_mm", "optical_path_mm", "power_mW"])
                for e in res.events:
                    w.writerow([e.source, e.branch, e.wl, e.element, e.action,
                                *("%.6f" % c for c in e.point), "%.6f" % e.angle,
                                "%.6f" % e.length, "%.6f" % e.opl, "%.6g" % e.power])
                w.writerow([])
                w.writerow(["screen", "source", "ray", "wavelength_nm", "horizontal_mm", "vertical_mm",
                            "path_mm", "optical_path_mm", "power_mW"])
                for name, hits in res.hits.items():
                    for h in hits:
                        w.writerow([name, h.source, h.sample, h.wl, "%.6f" % h.y, "%.6f" % h.z,
                                    "%.6f" % h.length, "%.6f" % h.opl, "%.6g" % h.power])
        except OSError as err:
            self.report({"ERROR"}, T("Could not save: %s", err))
            return {"CANCELLED"}
        return {"FINISHED"}


def tolerance_screen(scene):
    """The screen to measure on: the selected one, else the active one, else the first screen that receives light."""
    s, res = scene.optical, current(scene)
    if s.tol_screen and s.tol_screen.name in scene.objects:
        return s.tol_screen
    active = scene.view_layers[0].objects.active
    if active and active.optical.kind == "SCREEN" and active.name in scene.objects:
        return active
    return next((scene.objects.get(n) for n, hits in (res.hits.items() if res else ()) if hits), None)


class OPTICAL_OT_tolerance(bpy.types.Operator):
    bl_idname = "optical.tolerance"
    bl_label = "Calculate tolerances"
    bl_description = ("Shift and turn every component slightly, first one by one, then all together at random, "
                      "and measure how much the result on the screen changes. The scene itself does not change")

    @classmethod
    def poll(cls, context):
        return current(context.scene) is not None and runtime.job is None

    def _start(self, context):
        scene = context.scene
        context.view_layer.update()
        runtime.flush(scene)
        screen = tolerance_screen(scene)
        if screen is None or not screen_spot(scene, screen):
            self.report({"WARNING"}, T("No light reaches this screen"))
            return False
        runtime.tolerance_start(scene, screen)
        return True

    def invoke(self, context, event):
        if not self._start(context):
            return {"CANCELLED"}
        if not bpy.app.timers.is_registered(runtime.tolerance_step):
            bpy.app.timers.register(runtime.tolerance_step, first_interval=0.0)
        return {"FINISHED"}

    def execute(self, context):
        if not self._start(context):
            return {"CANCELLED"}
        while runtime.tolerance_step(1.0) is not None:
            pass
        return {"FINISHED"}


class OPTICAL_OT_tolerance_stop(bpy.types.Operator):
    bl_idname = "optical.tolerance_stop"
    bl_label = "Stop"
    bl_description = "Stop the calculation"

    def execute(self, context):
        runtime.tolerance_stop()
        return {"FINISHED"}


class OPTICAL_OT_tolerance_csv(bpy.types.Operator, ExportHelper):
    bl_idname = "optical.tolerance_csv"
    bl_label = "Save tolerances as CSV"
    bl_description = "Save the effect of each component and every random setup"
    filename_ext = ".csv"
    filter_glob: StringProperty(default="*.csv", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.scene.name in runtime.reports

    def execute(self, context):
        rep = runtime.reports[context.scene.name][2]
        cells = lambda c: ["%.6g" % v for v in (c.shift, 100 * c.size, 100 * c.power, 100 * c.contrast)]  # noqa: E731
        head = ["spot_shift_mm", "spot_growth_percent", "power_loss_percent", "contrast_loss_points"]
        try:
            with open(self.filepath, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(["screen", rep.screen])
                w.writerow([])
                w.writerow(["component", "error", "amount", "unit", *head])
                for name, axis, tol, c in rep.rows:
                    turn = axis in tolerance.AXES[3:]
                    w.writerow([name, axis, "%.6g" % (math.degrees(tol) if turn else tol), "deg" if turn else "mm", *cells(c)])
                w.writerow([])
                w.writerow(["random_setup", *head])
                for i, c in enumerate(rep.trials, 1):
                    w.writerow([i, *cells(c)])
        except OSError as err:
            self.report({"ERROR"}, T("Could not save: %s", err))
            return {"CANCELLED"}
        return {"FINISHED"}


def component_label(p):
    """Name of the kind in the parts list."""
    k = p.kind
    if k == "SOURCE":
        return tr("White light") if p.white else tr({"GAUSS": "Laser", "DIODE": "Laser diode", "LED": "LED / lamp"}.get(p.model, "Light source"))
    if k == "MIRROR" and p.mirror_form == "PARABOLA":
        return tr("Parabolic mirror")
    if k == "SCREEN" and p.detector != "SCREEN":
        return tr("Camera") if p.detector == "CAMERA" else tr("Power meter")
    if k == "POLAR":
        return tr({"LINEAR": "Linear polarizer", "HALF": "Half-wave plate (λ/2)", "QUARTER": "Quarter-wave plate (λ/4)"}.get(
            p.plate, "Polarization optic"))
    if k == "SPLITTER" and p.splitter == "POL":
        return tr("Polarizing cube")
    if k == "IRIS" and p.opening != "ROUND":
        return tr("Slits") if p.opening == "SLIT" else tr("Obstacle")
    if k == "LENS" and p.shape == "STACK":
        forms = {s.form for s in p.surfaces}
        return tr("Cylindrical lens") if "CYL" in forms else tr("Aspheric lens") if "ASPH" in forms else tr("Lens")
    return tr(KIND_NAMES[k])


def component_spec(p):
    """Dimensions that are enough to find and buy the part; the symbols are the same in every language."""
    k, round_ = p.kind, "Ø %g mm" % round(p.diameter, 3)
    if k == "SOURCE":
        wl = runtime.wavelengths(p)
        out = ["%g–%g nm" % (min(wl), max(wl)) if len(wl) > 1 else "%g nm" % wl[0], "%g mW" % round(p.power, 6)]
        if p.model == "GAUSS":
            out.append("Ø %g mm (1/e²)" % round(p.beam_w, 4) if not p.beam_w2 else "%g × %g mm (1/e²)" % (round(p.beam_w, 4), round(p.beam_w2, 4)))
        elif p.model == "DIODE":
            out.append("%g° × %g° (FWHM)" % (round(p.fwhm_y, 3), round(p.fwhm_z, 3)))
        elif p.model == "LED":
            out += ["Ø %g mm" % round(p.emitter, 4), "%g°" % round(p.view_angle, 3)]
        return ", ".join(out)
    if k == "MIRROR":
        if p.mirror_form == "PARABOLA":
            return "%s, RFL = %g mm, %g°" % (round_, round(p.rfl, 3), round(p.off_axis, 3))
        return "%s, %s" % (round_, "R = %g mm" % round(p.mirror_radius, 3) if p.mirror_radius else "R = ∞")
    if k == "LENS":
        if p.shape == "STACK":
            rows, errors = p.stack()
            focal, glass = 0.0 if errors else optics.paraxial(rows, p.design_wl)[0], [s.glass for s in p.surfaces[:-1] if s.glass]
            if p.length:
                round_ = "%g × %g mm" % (round(p.diameter, 3), round(p.length, 3))
        else:
            r1, r2, ct, _ = p.lens_design()
            focal, glass = optics.paraxial([(r1, ct, p.glass), (r2, 0.0, None)], p.design_wl)[0], [p.glass]
        return ", ".join([round_] + (["f = %.1f mm" % focal] if focal and math.isfinite(focal) else []) + [" + ".join(glass)])
    if k == "SPLITTER":
        size = round_ if p.splitter == "PLATE" else "%g mm" % round(p.side, 3)
        return size if p.splitter == "POL" else "%s, R:T = %g:%g" % (size, round(p.split, 2), round(100 - p.split, 2))
    if k == "PRISM":
        return "%s, %g mm, %s" % ("60°" if p.prism == "EQUILATERAL" else "45-90-45°", round(p.side, 3), p.glass)
    if k == "IRIS" and p.opening == "SLIT":
        size = "%g × %g mm" % (round(p.slit_w, 4), round(p.slit_h, 4))
        return size if p.slit_count == 1 else "%d × (%s), d = %g mm" % (p.slit_count, size, round(p.slit_pitch, 4))
    if k == "IRIS":
        return "Ø %g mm" % round(p.aperture, 4)
    if k == "POLAR":
        return "%s, %s%g°" % (round_, "" if p.plate == "LINEAR" else "%g λ, %g nm, " % (round(p.retardance(), 4), round(p.design_wl, 1)), round(p.axis, 2))
    if k == "GRATING":
        return "%g × %g mm, %g / mm, m = %+d" % (round(p.width, 3), round(p.height, 3), round(p.lines, 2), p.order)
    if k == "SCREEN" and p.detector == "CAMERA":
        return "%d × %d, %g µm" % (p.pixels_x, p.pixels_y, round(p.pixel, 3))
    if k == "SCREEN" and p.detector == "METER":
        return round_
    return "%g × %g mm" % ((round(p.table_x, 1), round(p.table_y, 1)) if k == "TABLE" else (round(p.width, 3), round(p.height, 3)))


def layout_plan(scene):
    """(parts, light lines, table size | None, path of the central ray): the data of the layout plan."""
    mm, res = runtime.unit(scene), current(scene)
    objs = list(runtime.components(scene))
    board = next((o for o in objs if o.optical.kind == "TABLE"), None)
    origin, rot = runtime.frame(board, mm) if board else ((0.0, 0.0, 0.0), ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)))

    def to_table(p):
        d = [p[i] - origin[i] for i in range(3)]
        return tuple(sum(rot[i][k] * d[i] for i in range(3)) for k in range(3))
    events = res.events if res else []
    reached = {}
    for e in events:
        reached.setdefault(e.element, e.length)
    objs = sorted((o for o in objs if o.optical.kind != "TABLE"),
                  key=lambda o: (o.optical.kind != "SOURCE", reached.get(o.name, math.inf), o.name))      # numbers follow the light
    items = []
    for o in objs:
        pos, own = runtime.frame(o, mm)
        x, y, z = to_table(pos)
        axis, up = (tuple(sum(rot[i][k] * own[i][j] for i in range(3)) for k in range(3)) for j in (0, 2))
        flat = [to_table(tuple(pos[i] + sum(own[i][k] * v.co[k] / mm for k in range(3)) for i in range(3)))[:2]
                for v in o.data.vertices if v.co.z >= -1e-6 * mm]          # post and base are not drawn
        items.append(plan.Item(o.name, component_label(o.optical), component_spec(o.optical), o.optical.source, x, y, z,
                               round(math.degrees(math.atan2(axis[1], axis[0])), 2) + 0.0,
                               math.degrees(math.acos(min(max(up[2], -1.0), 1.0))), plan.hull(flat)))
    path = []
    for o in objs:
        if o.optical.kind == "SOURCE":
            wl = sorted({e.wl for e in events if e.source == o.name})
            path += [(o.name, "%s %s" % (e.branch, e.element) if e.branch else e.element, tr(e.action), e.length)
                     for e in events if e.source == o.name and e.wl == wl[len(wl) // 2]][:60]
    light = plan.beams(res.segments, to_table) if res else []
    return items, light, (board.optical.table_x, board.optical.table_y) if board else None, path


class OPTICAL_OT_plan(bpy.types.Operator, ExportHelper):
    bl_idname = "optical.plan"
    bl_label = "Save layout plan"
    bl_description = ("Save a printable page: the table from above with numbered components, the hole, angle and height "
                      "of each one, and the parts list. It opens in the web browser")
    filename_ext = ".html"
    filter_glob: StringProperty(default="*.html", options={"HIDDEN"})
    show: BoolProperty(name="Open after saving", default=True)

    @classmethod
    def poll(cls, context):
        return any(o.optical.kind not in ("NONE", "TABLE") for o in runtime.components(context.scene))

    def invoke(self, context, event):
        self.filepath = bpy.path.clean_name(context.scene.name) + ".html"
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        context.view_layer.update()
        runtime.flush(context.scene)
        path = pathlib.Path(bpy.path.abspath(self.filepath))
        try:
            path.write_text(plan.page(context.scene.name, *layout_plan(context.scene)), encoding="utf-8")
        except OSError as err:
            self.report({"ERROR"}, T("Could not save: %s", err))
            return {"CANCELLED"}
        if self.show and not bpy.app.background:
            bpy.ops.wm.url_open(url=path.resolve().as_uri())
        return {"FINISHED"}


class OPTICAL_OT_parts_csv(bpy.types.Operator, ExportHelper):
    bl_idname = "optical.parts_csv"
    bl_label = "Save parts list as CSV"
    bl_description = "Save the components with their sizes, places and angles"
    filename_ext = ".csv"
    filter_glob: StringProperty(default="*.csv", options={"HIDDEN"})
    poll = OPTICAL_OT_plan.poll

    def execute(self, context):
        context.view_layer.update()
        runtime.flush(context.scene)
        items, _light, board, _path = layout_plan(context.scene)
        try:
            with open(self.filepath, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(["no", "name", "component", "specification", "source", "hole_column", "hole_row", "shift_right_mm", "shift_up_mm",
                            "x_mm", "y_mm", "height_mm", "angle_deg", "tilt_deg"])
                for n, it in enumerate(items, 1):
                    hole = plan.nearest_hole(it.x, it.y, board) if board else None
                    w.writerow([n, it.name, it.label, it.spec, it.source,
                                *((hole[0], hole[1], "%.3f" % hole[2], "%.3f" % hole[3]) if hole else ("",) * 4),
                                *("%.3f" % v for v in (it.x, it.y, it.height, it.angle, it.tilt))])
        except OSError as err:
            self.report({"ERROR"}, T("Could not save: %s", err))
            return {"CANCELLED"}
        return {"FINISHED"}


def current(scene):
    return runtime.result if runtime.result and runtime.result_scene == scene.name else None


def screen_spot(scene, obj):
    res = current(scene)
    return optics.spot(res.hits.get(obj.name, [])) if res else None


# --- panel ---------------------------------------------------------------------------

class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Optics"


class OPTICAL_PT_add(_Panel, bpy.types.Panel):
    bl_label = "Optical Table"

    def draw(self, context):
        lay = self.layout
        lay.prop(context.window_manager, "optical_language", text="", icon="WORLD")
        lay.operator_menu_enum("optical.setup", "example", translate=False, text=T("New optical table"), icon="SCENE_DATA")
        lay.label(translate=False, text=T("Add component (at 3D cursor):"))
        grid = lay.grid_flow(columns=2, even_columns=True, align=True)
        for key, icon in (("LASER", "LIGHT_SPOT"), ("DIODE", "LIGHT_AREA"), ("LAMP", "LIGHT_SUN"), ("POINT", "LIGHT_POINT"),
                          ("MIRROR", "MOD_MIRROR"), ("OAP", "SPHERECURVE"), ("GRATING", "SNAP_GRID"), ("CONVEX", "MESH_CIRCLE"), ("CONCAVE", "MESH_CYLINDER"),
                          ("ACHROMAT", "MOD_THICKNESS"), ("ASPHERE", "META_ELLIPSOID"),
                          ("CYLINDER", "MOD_SIMPLEDEFORM"),
                          ("SPLITTER", "MESH_CUBE"), ("PBS", "SNAP_VOLUME"),
                          ("POLARIZER", "ALIGN_JUSTIFY"), ("HALF", "MOD_WAVE"), ("QUARTER", "FORCE_VORTEX"), ("PRISM", "MESH_CONE"),
                          ("IRIS", "MESH_TORUS"), ("PINHOLE", "MESH_CIRCLE"), ("SLIT", "PAUSE"), ("SCREEN", "MESH_PLANE"), ("CAMERA", "CAMERA_DATA"), ("METER", "DRIVER"), ("TABLE", "MESH_GRID")):
            text = {"CONVEX": T("Convex lens"), "CONCAVE": T("Concave lens"), "ACHROMAT": T("Achromat"),
                    "HALF": T("λ/2 plate"), "QUARTER": T("λ/4 plate")}.get(
                key) or T(OPTICAL_OT_add.PRESETS[key][1])
            grid.operator("optical.add", translate=False, text=text, icon=icon).preset = key
        lay.operator("optical.snap", icon="SNAP_GRID")


class OPTICAL_PT_component(_Panel, bpy.types.Panel):
    bl_order = 2
    bl_label = "Selected component"

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.optical.kind != "NONE"

    def draw(self, context):
        lay = self.layout
        obj = context.object
        p = obj.optical
        lay.prop(obj, "name", text="")
        col = lay.column()

        def props(*names):
            for n in names:
                col.prop(p, n)

        k = p.kind
        if k == "SOURCE":
            self.draw_source(col, props, p)
        elif k == "MIRROR":
            col.row().prop(p, "mirror_form", expand=True)
            flat = p.mirror_form == "SPHERE"
            props("diameter", "thickness", *(("mirror_radius",) if flat else ("rfl", "off_axis")), "reflectivity", "piezo")
            if not flat:
                col.label(translate=False, text=T("Parent focal length: %.2f mm", p.rfl * (1 + math.cos(math.radians(p.off_axis))) / 2))
            elif p.mirror_radius:
                col.label(translate=False, text=T("Focal length: %.2f mm", p.mirror_radius / 2))
                if abs(p.mirror_radius) < p.diameter / 2:
                    col.label(translate=False, text=T("Radius is smaller than half the diameter"), icon="ERROR")
        elif k == "LENS" and p.shape == "STACK":
            props("shape")
            self.draw_stack(col, context, p)
        elif k == "LENS":
            props("shape")
            if p.shape == "CUSTOM":
                props("r1", "r2")
            else:
                props("focal", "design_wl")
            props("diameter", "thickness", "glass", "coated")
            R1, R2, ct, warnings = p.lens_design()
            col.label(translate=False, text="R1 = %s   R2 = %s mm" % tuple(
                T("flat") if math.isinf(r) else "%.2f" % r for r in (R1, R2)))
            src = [o for o in runtime.components(context.scene) if o.optical.kind == "SOURCE"]
            for wl in sorted({p.design_wl} | {o.optical.wavelength for o in src if not o.optical.white}):
                f = optics.efl(R1, R2, ct, optics.index(p.glass, wl))
                col.label(translate=False, text="f(%.1f nm) = %s" % (wl, "∞" if math.isinf(f) else "%.3f mm" % f))
            for w in warnings:
                col.label(translate=False, text=visual(w), icon="ERROR")
        elif k == "SPLITTER":
            col.row().prop(p, "splitter", expand=True)
            props(*(("diameter", "thickness") if p.splitter == "PLATE" else ("side",)))
            props(*(("split",) if p.splitter != "POL" else ()), "glass", "coated")
        elif k == "PRISM":
            props("prism", "side", "height", "glass", "coated")
        elif k == "IRIS":
            col.row().prop(p, "opening", expand=True)
            if p.opening == "SLIT":
                props("slit_w", "slit_h", "slit_count", *(("slit_pitch",) if p.slit_count > 1 else ()))
                if p.slit_count > 1 and p.slit_pitch <= p.slit_w:
                    col.label(translate=False, text=T("The slits overlap"), icon="ERROR")
            else:
                col.prop(p, "aperture", translate=False, text=T("Obstacle diameter (mm)") if p.opening == "DISC" else T("Aperture (mm)"))
            props("diameter")
            lights = [o.optical.model for o in runtime.components(context.scene) if o.optical.kind == "SOURCE"]
            if lights and not {"GAUSS", "DIODE"} & set(lights):
                col.label(translate=False, text=T("Diffraction needs laser light"), icon="INFO")
        elif k == "POLAR":
            col.prop(p, "plate", text="")
            props("axis", *(("retard",) if p.plate == "CUSTOM" else ()), *(("design_wl",) if p.plate != "LINEAR" else ()), "diameter")
        elif k == "GRATING":
            col.row().prop(p, "grating", expand=True)
            props("lines", "order", "efficiency", "zero", "width", "height", *(("thickness",) if p.grating == "REFLECT" else ()))
            for wl in sorted({o.optical.wavelength for o in runtime.components(context.scene) if o.optical.kind == "SOURCE" and not o.optical.white}):
                half = abs(p.order) * wl * 1e-6 * p.lines / 2
                if p.order and half < 1:
                    col.label(translate=False, text=T("Littrow angle (%.1f nm): %.2f°", wl, math.degrees(math.asin(half))))
            res = current(context.scene)
            if res and obj.name in res.no_order:
                col.label(translate=False, text=T("This order does not form here"), icon="ERROR")
        elif k == "SCREEN":
            col.prop(p, "detector", text="")
            if p.detector == "CAMERA":
                props("pixels_x", "pixels_y", "pixel")
                col.label(translate=False, text=T("Sensor: %.2f × %.2f mm", p.pixels_x * p.pixel * 1e-3, p.pixels_y * p.pixel * 1e-3))
                props("whole")
            elif p.detector == "METER":
                col.prop(p, "diameter", translate=False, text=T("Sensor diameter (mm)"))
            else:
                props("width", "height")
            if p.detector != "METER":
                props("magnify", "faint")
            col.operator("optical.focus", icon="PIVOT_CURSOR")
        elif k == "TABLE":
            props("table_x", "table_y")
        if k in catalog_ui.CURVE_KINDS and k != "SOURCE" and not (k == "SPLITTER" and p.splitter == "POL"):
            catalog_ui.draw_curve(col, p)
        if any(abs(s - 1.0) > 1e-4 for s in obj.matrix_world.to_scale()):
            col.label(translate=False, text=T("Object scale is ignored; enter sizes here"), icon="ERROR")
        if k != "TABLE":
            col.separator()
            col.prop(obj, "location")
            col.prop(obj, "rotation_euler", translate=False, text=T("Angle"))


    @staticmethod
    def draw_source(col, props, p):
        col.prop(p, "model", text="")
        if not p.spectrum:
            props("white")
            if not p.white:
                props("wavelength", *(("linewidth",) if p.model != "IDEAL" else ()))
        catalog_ui.draw_curve(col, p)
        props("power", "polarization")
        if p.polarization == "LINEAR":
            props("pol_angle")
        if p.model in ("GAUSS", "DIODE"):
            props("coherence")
        if p.model == "IDEAL":
            col.row().prop(p, "pattern", expand=True)
            if p.pattern != "SINGLE":
                props("ray_count", "beam_diameter", "half_angle")
            return
        if p.model == "GAUSS":
            props("beam_w", "beam_w2", "divergence")
            if p.beam_w2:
                props("divergence2")
            if not p.divergence or (p.beam_w2 and not p.divergence2):
                props("m2")
            wl = runtime.wavelengths(p)
            wl, w = wl[len(wl) // 2] * 1e-6, p.beam_w / 2
            full = p.divergence * 1e-3 or 2 * p.m2 * wl / (math.pi * w)
            col.label(translate=False, text=T("Divergence: %.3f mrad", full * 1e3))
            col.label(translate=False, text=T("Beam quality: M² = %.2f", full / 2 * math.pi * w / wl))
            col.label(translate=False, text=T("Width doubles after %.0f mm", math.sqrt(3) * 2 * w / full))
            if full / 2 * math.pi * w / wl < 0.97:
                col.label(translate=False, text=T("Narrower than physics allows (M² < 1)"), icon="ERROR")
        elif p.model == "DIODE":
            props("fwhm_y", "fwhm_z")
        else:
            props("emitter", "view_angle")
        props("ray_count")

    @staticmethod
    def draw_stack(col, context, p):
        for i, s in enumerate(p.surfaces):
            box = col.box().column(align=True)
            box.prop(s, "form", translate=False, text=T("Surface %d", i + 1))
            box.prop(s, "radius", translate=False, text=T("R%d (mm)", i + 1))
            if s.form != "SPHERE":
                box.prop(s, "conic")
                box.prop(s, "coefs")
            if i < len(p.surfaces) - 1:
                row = box.row(align=True)
                row.prop(s, "thickness", text="")
                row.prop(s, "glass", text="")
                m = s.model()
                if m and m[0] == "NDVD":
                    box.label(translate=False, text=T("Approximate glass data (nd, Vd)"), icon="INFO")
        row = col.row(align=True)
        row.operator("optical.surface", translate=False, text=T("Surface"), icon="ADD").remove = False
        row.operator("optical.surface", translate=False, text=T("Surface"), icon="REMOVE").remove = True
        col.prop(p, "diameter", translate=False, text=T("Height (mm)") if p.length else T("Diameter (mm)"))
        col.prop(p, "length")
        if p.length or any(s.form == "CYL" for s in p.surfaces):
            col.prop(p, "roll")
        for n in ("design_wl", "coated", "catalog_efl", "catalog_bfl"):
            col.prop(p, n)
        rows, errors = p.stack()
        for e in errors:
            col.label(translate=False, text=visual(e), icon="ERROR")
        if errors:
            col.label(translate=False, text=T("Blocks the light until fixed"))
        else:
            try:
                f, b = optics.paraxial(rows, p.design_wl)
                catalog_ui.compare(col, "EFL", f, p.catalog_efl)
                catalog_ui.compare(col, "BFL", b, p.catalog_bfl)
            except (ValueError, ZeroDivisionError):
                col.label(translate=False, text=T("Glass model is not valid at this wavelength"), icon="ERROR")
        if p.source:
            col.label(translate=False, text=T("Source: %s", p.source))


def polarization_text(hits):
    """Polarization if a single beam reaches the screen; several beams have no single state."""
    first = [h for h in hits if h.sample == 0]
    first = [h for h in first if h.wl == first[0].wl]
    if len(first) != 1 or len({(h.source, h.key) for h in hits if h.wl == first[0].wl}) != 1:
        return ""
    degree, angle, ellipse = optics.polarization_state(first[0].pol)
    if degree < 0.01:
        return T("Polarization: unpolarized")
    if degree < 0.99:
        return T("Polarization: %.0f%%, axis %.1f°", 100 * degree, angle)
    if abs(ellipse) > 0.98:
        return T("Polarization: left circular") if ellipse > 0 else T("Polarization: right circular")
    if abs(ellipse) < 0.02:
        return T("Polarization: linear, %.1f°", angle)
    return T("Polarization: elliptical, axis %.1f°, ratio %.2f", angle, abs(ellipse))


def two_lines(col, text):
    """Writes values separated by three spaces below each other, so a narrow panel does not cut them."""
    for part in text.split("   "):
        col.label(translate=False, text=visual(part))


class OPTICAL_PT_results(_Panel, bpy.types.Panel):
    bl_order = 3
    bl_label = "Results"

    def draw(self, context):
        lay = self.layout
        res = current(context.scene)
        obj = context.object
        if res is None:
            lay.label(translate=False, text=T("Nothing calculated yet"))
            lay.operator("optical.refresh", icon="FILE_REFRESH")
            return
        if res.truncated:
            lay.label(translate=False, text=T("Ray limit exceeded; the result is incomplete"), icon="ERROR")
        if res.no_index:
            lay.label(translate=False, text=T("Glass model is not valid at this wavelength"), icon="ERROR")
        for name in res.hits:
            scr = context.scene.objects.get(name)
            s = optics.spot(res.hits[name])
            box = lay.box()
            box.label(translate=False, text=name, icon={"CAMERA": "CAMERA_DATA", "METER": "DRIVER"}.get(
                scr.optical.detector if scr else "", "MESH_PLANE"))
            if not s:
                box.label(translate=False, text=T("No light arrives"))
                if res.around.get(name):
                    box.label(translate=False, text=T("Light misses the sensor"), icon="INFO")
                continue
            pat, power = res.patterns.get(name), res.readings.get(name)
            if pat:
                box.template_icon(runtime.icon(name), scale=10.0 if pat.image is not None else 8.0)
                col = box.column(align=True)
                col.label(translate=False, text=T("Picture: %.3g × %.3g mm", 2 * pat.half, 2 * pat.half))
            if pat and pat.image is not None:
                col.label(translate=False, text=T("Peak: %.4g mW/mm²", pat.peak))
            if pat and (pat.image is not None or pat.diffraction):
                two_lines(col, tr("Width at half height:   %.4g × %.4g mm", *pat.fwhm))
            if pat and pat.fringes:
                col.label(translate=False, text=T("Fringe contrast: %.0f%%", 100 * pat.contrast))
                if math.isfinite(pat.spacing):
                    col.label(translate=False, text=T("Fringe spacing: %.4g mm", pat.spacing))
                col.label(translate=False, text=T("Beam path difference: %.3f µm", pat.path * 1e3))
                if pat.fine:
                    col.label(translate=False, text=T("Fringes are too fine for the picture"), icon="INFO")
            col = box.column(align=True)
            if power is not None:
                col.label(translate=False, text=T("Measured: %.4g mW", power), icon="DRIVER")
                if power > 0:
                    col.label(translate=False, text="%.2f dBm" % (10 * math.log10(power)))
                lost = sum(h.power for h in res.around[name])
                if lost > 0.005 * (lost + s["power"]):
                    col.label(translate=False, text=T("Part of the light misses the sensor"), icon="INFO")
            two_lines(col, tr("Horizontal: %.4f mm   Vertical: %.4f mm", round(s["y"], 4) + 0.0, round(s["z"], 4) + 0.0))
            col.label(translate=False, text=T("Spot (RMS radius): %.4f mm", s["rms"]))
            if s["count"] >= 12:
                two_lines(col, tr("Beam width (D4σ):   %.4g × %.4g mm", *s["wide"]))
            if power is None:
                col.label(translate=False, text=T("Power: %.4g mW   (%d rays)", (pat.power if pat else s["power"]), s["count"]))
            state = polarization_text(res.hits[name])
            if state:
                col.label(translate=False, text=state)
            two_lines(col, tr("Path: %.3f mm   Optical path: %.3f mm", s["length"], s["opl"]))
            if scr and scr.optical.ref_set:
                p = scr.optical
                col.label(translate=False, text=T("Shift from reference: %+.4f ; %+.4f mm", s["y"] - p.ref_y, s["z"] - p.ref_z))
                col.label(translate=False, text=T("Optical path difference: %+.4f mm", s["opl"] - float(p.ref_opl)))
            if pat and pat.image is not None:
                box.operator("optical.picture", icon="IMAGE_DATA").screen = name
            if scr and scr == obj:
                box.operator("optical.reference", icon="BOOKMARKS")
        source = obj.name if obj and obj.optical.kind == "SOURCE" else None
        if source:
            events = [e for e in res.events if e.source == source]
            box = lay.box()
            box.label(translate=False, text=T("Path of the center ray"), icon="CURVE_PATH")
            col = box.column(align=True)
            for e in events[:24]:
                tag = "%s " % e.branch if e.branch else ""
                col.label(translate=False, text=T("%s%s: %s, %.2f°, %.2f mm", tag, e.element, tr(e.action), e.angle, e.length))
            if len(events) > 24:
                col.label(translate=False, text=T("… %d more events (all in the CSV)", len(events) - 24))
        else:
            lay.label(translate=False, text=T("Select a source to see its path"), icon="INFO")
        row = lay.row(align=True)
        row.operator("optical.refresh", icon="FILE_REFRESH")
        row.operator("optical.export", translate=False, text="CSV", icon="EXPORT")
        col = lay.column(align=True)
        col.operator("optical.plan", icon="FILE_IMAGE")
        col.operator("optical.parts_csv", icon="PRESET")


AXIS_NAMES = {"along": "along the light", "side": "sideways", "up": "up / down",
              "turn": "turn (Z)", "tilt": "tilt (Y)", "roll": "roll (X)"}
LEVEL_NAMES = {"shift": "Spot shift: %s", "size": "Spot growth: %s", "power": "Power loss: %s",
               "contrast": "Contrast loss (points): %s"}


class OPTICAL_PT_tolerance(_Panel, bpy.types.Panel):
    bl_order = 4
    bl_label = "Tolerances"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        lay, scene, obj = self.layout, context.scene, context.object
        s = scene.optical
        col = lay.column()
        screen = tolerance_screen(scene)
        col.prop(s, "tol_screen")
        if screen and not s.tol_screen:
            col.label(translate=False, text=T("Measured on: %s", screen.name))
        col.label(translate=False, text=T("Placement error of the components:"))
        for n in ("tol_shift", "tol_angle", "tol_trials"):
            col.prop(s, n)
        if obj and obj.optical.kind not in ("NONE", "TABLE"):
            box = lay.box()
            box.label(translate=False, text=obj.name, icon="OBJECT_DATA")
            box.row().prop(obj.optical, "tol_mode", expand=True)
            if obj.optical.tol_mode == "OWN":
                box.prop(obj.optical, "tol_shift")
                box.prop(obj.optical, "tol_angle")
        if runtime.job:
            row = lay.row()
            row.label(translate=False, text=T("Calculating: %d of %d", *runtime.progress), icon="SORTTIME")
            row.operator("optical.tolerance_stop", icon="CANCEL")
        else:
            lay.operator("optical.tolerance", icon="MOD_NOISE")
        if scene.name in runtime.reports:
            self.draw_report(lay, scene, *runtime.reports[scene.name])

    @staticmethod
    def draw_report(lay, scene, state, settings, rep):
        s, goal = scene.optical, scene.optical.tol_goal.lower()
        if state != runtime._signature or settings != runtime.tolerance_settings(scene):
            lay.label(translate=False, text=T("The setup has changed; calculate again"), icon="ERROR")
        lay.prop(s, "tol_goal")
        lay.prop(s, "tol_max_" + goal)
        box = lay.box()
        box.label(translate=False, text=rep.screen, icon="MESH_PLANE")
        if not rep.rows:
            box.label(translate=False, text=T("No component has a placement error"))
            return
        show = {"shift": lambda v: "%.3g mm" % v, "size": lambda v: "%.3g %%" % (100 * v), "power": lambda v: "%.3g %%" % (100 * v),
                "contrast": lambda v: "%.3g" % (100 * v)}
        dark = tr("no light")

        def value(g, v):
            return dark if math.isinf(v) else show[g](v if v > 1e-6 else 0.0)
        fringes = rep.nominal.contrast is not None
        if goal == "contrast" and not fringes:
            box.label(translate=False, text=T("There are no fringes on this screen"), icon="INFO")
            return
        limit = getattr(s, "tol_max_" + goal) / (1.0 if goal == "shift" else 100.0)
        box.label(translate=False, text=T("Within the limit: %.0f%% of setups", 100 * rep.passed(goal, limit)), icon="CHECKMARK")
        if rep.dark():
            box.label(translate=False, text=T("No light in %d of %d setups", rep.dark(), len(rep.trials)), icon="ERROR")
        col = box.column(align=True)
        col.label(translate=False, text=T("9 of 10 setups stay below:"))
        for g in ("shift", "size", "power", "contrast")[:4 if fringes else 3]:
            col.label(translate=False, text=T(LEVEL_NAMES[g], value(g, rep.level(g, 0.9))))
        col = box.column(align=True)
        col.label(translate=False, text=T("Largest effects, one at a time:"))
        rows = [r for r in rep.worst(goal) if getattr(r[3], goal) > 1e-6][:6]
        for name, axis, _tol, c in rows:
            col.label(translate=False, text=T("%s, %s: %s", name, tr(AXIS_NAMES[axis]), value(goal, getattr(c, goal))))
        if not rows:
            col.label(translate=False, text=T("None"))
        box.operator("optical.tolerance_csv", icon="EXPORT")


class OPTICAL_PT_settings(_Panel, bpy.types.Panel):
    bl_order = 5
    bl_label = "Settings"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        col = self.layout.column()
        for n in ("show", "beam_height", "max_length", "ray_radius", "ghosts"):
            col.prop(context.scene.optical, n)


class OPTICAL_AP_preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    def draw(self, context):
        self.layout.prop(context.window_manager, "optical_language", icon="WORLD")


CLASSES = (OPTICAL_AP_preferences, OpticalSurface, OpticalObject, OpticalScene, OPTICAL_OT_add, OPTICAL_OT_setup, OPTICAL_OT_snap, OPTICAL_OT_refresh,
           OPTICAL_OT_reference, OPTICAL_OT_focus, OPTICAL_OT_picture, OPTICAL_OT_export,
           OPTICAL_OT_plan, OPTICAL_OT_parts_csv, OPTICAL_OT_tolerance, OPTICAL_OT_tolerance_stop, OPTICAL_OT_tolerance_csv, OPTICAL_PT_add, *catalog_ui.CLASSES,
           OPTICAL_PT_component, OPTICAL_PT_results, OPTICAL_PT_tolerance, OPTICAL_PT_settings)


# --- language ------------------------------------------------------------------------

CONTEXT = "optical_table"      # keeps Blender's own dictionary from translating our texts a second time
_english = {}               # class -> its original texts


def _localize(cls):
    """Writes labels and tooltips of a class in the current language, before it is registered."""
    own = cls.__dict__
    if cls not in _english:
        _english[cls] = ({k: own[k] for k in ("bl_label", "bl_description") if k in own},
                         dict(own.get("__annotations__") or getattr(cls, "__annotations__", {})))
    texts, props = _english[cls]
    for k, v in texts.items():
        setattr(cls, k, visual(tr(v), wrap=60 if k == "bl_description" else 0))
    cls.bl_translation_context = CONTEXT
    out = {}
    for key, prop in props.items():
        kw = dict(prop.keywords)
        if kw.get("name"):
            kw["name"] = T(kw["name"])
        if kw.get("description"):
            kw["description"] = visual(tr(kw["description"]), wrap=60)
        if isinstance(kw.get("items"), (list, tuple)):
            kw["items"] = [(i[0], T(i[1]), visual(tr(i[2]), wrap=60), *i[3:]) for i in kw["items"]]
        kw["translation_context"] = CONTEXT
        out[key] = prop.function(**kw)
    if props:
        cls.__annotations__ = out


def _register_classes():
    for c in CLASSES:
        _localize(c)
        bpy.utils.register_class(c)
    bpy.types.Object.optical = PointerProperty(type=OpticalObject)
    bpy.types.Scene.optical = PointerProperty(type=OpticalScene)


def _unregister_classes():
    del bpy.types.Scene.optical
    del bpy.types.Object.optical
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


def _settings_file():
    return os.path.join(catalog_ui.user_dir(), "settings.json")


def set_language(code):
    """Applies a language now. Component data stays in the scenes while the classes are registered again."""
    _unregister_classes()
    i18n.use(code)
    _register_classes()
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            area.tag_redraw()


def _language_chosen(_self, value):
    code = i18n.CODES[value]
    if code == i18n.current:
        return
    try:
        i18n.save(_settings_file(), code)
    except OSError as err:
        print("Optical Table: language could not be saved:", err)
    # Classes cannot be replaced while the panel that shows the menu is still being used
    bpy.app.timers.register(lambda: set_language(code), first_interval=0.0)


def register():
    i18n.load(_settings_file())
    bpy.types.WindowManager.optical_language = EnumProperty(
        name="Language", description="Language of the Optical Table add-on", translation_context=CONTEXT,
        items=[(c, visual(n, c), "") for c, n in i18n.LANGUAGES],
        get=lambda _self: i18n.CODES.index(i18n.current), set=_language_chosen)
    _register_classes()
    catalog_ui.load_glasses()
    runtime.register()


def unregister():
    runtime.unregister()
    _unregister_classes()
    del bpy.types.WindowManager.optical_language
