"""Passes the scene to the engine, traces it and draws the rays. Follows changes live."""
import json
import math
import time

import bpy
import numpy as np
import bpy.utils.previews
from bpy.app.handlers import persistent

from . import meshes, optics, sources, tolerance, waves

result = None            # last optics.Result
result_scene = ""        # scene the result belongs to
_signature = None
_busy = False
_icons = None


def unit(scene):
    """How many Blender units is 1 mm?"""
    return 0.001 / (scene.unit_settings.scale_length or 1.0)


def components(scene):
    layer = scene.view_layers[0]
    for obj in scene.objects:
        if obj.type != "MESH" or obj.optical.kind == "NONE" or obj.hide_viewport:
            continue
        if obj.name in layer.objects and not obj.hide_get(view_layer=layer):
            yield obj


def frame(obj, mm):
    """Position of the object in mm and an orthogonal rotation matrix in double precision (scale is ignored)."""
    loc, q, _ = obj.matrix_world.decompose()
    w, x, y, z = q
    s = 2.0 / (w * w + x * x + y * y + z * z)
    rot = ((1 - s * (y * y + z * z), s * (x * y - z * w), s * (x * z + y * w)),
           (s * (x * y + z * w), 1 - s * (x * x + z * z), s * (y * z - x * w)),
           (s * (x * z - y * w), s * (y * z + x * w), 1 - s * (x * x + y * y)))
    return tuple(c / mm for c in loc), rot


def adopt(owners):
    """Moves the data of files saved before 0.12.0, where the properties had another name. True if there was any."""
    found = False
    for owner in owners:
        raw = owner.bl_system_properties_get() if hasattr(owner, "bl_system_properties_get") else owner
        if raw and "optik" in raw and not owner.library:
            if "optical" in raw:            # empty data that drawing the panel has created
                del raw["optical"]
            raw["optical"] = raw["optik"]
            del raw["optik"]
            found = True
    return found


def upgrade(scene):
    """Converts the kinds of parts saved by 0.7.0 and earlier to the new numbers.

    The old numbers 7, 8 and 9 meant different kinds in different versions; the material of the part's own mesh tells the real one.
    """
    for obj in scene.objects:
        if obj.type != "MESH" or not obj.optical.kind.startswith("OLD"):
            continue
        used = {m.name.split(".")[0] for m in obj.data.materials if m}
        obj.optical.kind = ("TABLE" if "OM Table" in used else "SCREEN" if "OM Screen" in used
                          else "POLAR" if used & {"OM Polarizer", "OM Wave plate"}
                          else {"OLD7": "POLAR", "OLD8": "SCREEN", "OLD9": "TABLE"}[obj.optical.kind])


def curve_of(p):
    """Stored measured curve: ("R" | "T", points) or None. It is checked because it comes from a file."""
    if not p.curve:
        return None
    try:
        kind, points = json.loads(p.curve)
        points = [(float(w), float(v)) for w, v in points]
        return (kind, points) if kind in ("R", "T") and len(points) > 1 else None
    except (ValueError, TypeError):
        return None


def make_element(obj, mm):
    elem = _element(obj, mm)
    elem.curve = curve_of(obj.optical)
    return elem


def _element(obj, mm):
    p = obj.optical
    pos, rot = frame(obj, mm)
    kw = {"pos": pos, "rot": rot}
    name = obj.name
    if p.kind == "SOURCE":
        return optics.Convex(name, optics.box_planes(-120, 0, 20, 20), **kw)
    if p.kind == "MIRROR":
        if p.piezo:                     # Blender positions are single precision; the fine shift is added here in double precision
            kw["pos"] = optics.add(pos, (rot[0][0], rot[1][0], rot[2][0]), p.piezo * 1e-3)
        if p.mirror_form == "PARABOLA":
            return optics.Parabola(name, p.diameter, p.thickness, p.rfl, math.radians(p.off_axis), p.reflectivity / 100, **kw)
        return optics.Mirror(name, p.diameter, p.thickness, p.mirror_radius, p.reflectivity / 100, **kw)
    if p.kind == "LENS" and p.shape == "STACK":
        rows, errors = p.stack()
        if errors:                      # cut the ray instead of showing a wrong path with missing data
            t = max(sum(r[1] for r in rows[:-1]), 1.0) / 2
            r = p.diameter / 2
            return optics.Convex(name, optics.box_planes(-t, t, r, r), **kw)
        kw["rot"] = optics.rolled(rot, p.roll)
        return optics.Stack(name, rows, p.diameter, p.coated, p.length, **kw)
    if p.kind == "LENS":
        R1, R2, ct, _ = p.lens_design()
        return optics.Lens(name, R1, R2, ct, p.diameter, p.glass, p.coated, **kw)
    if p.kind == "SPLITTER":
        R = p.split / 100
        if p.splitter == "PLATE":
            return optics.PlateSplitter(name, p.thickness, p.diameter, p.glass, R, p.coated, **kw)
        if p.splitter == "POL":
            R = (1.0, 0.0)
        return optics.cube_splitter(name, p.side, p.glass, R, p.coated, **kw)
    if p.kind == "PRISM":
        return optics.prism(name, p.prism, p.side, p.height, p.glass, p.coated, **kw)
    if p.kind == "IRIS":
        return optics.Iris(name, p.aperture, p.diameter + 8, p.opening, p.slit_w, p.slit_h, p.slit_count, p.slit_pitch, **kw)
    if p.kind == "POLAR":
        return optics.Polar(name, p.diameter, math.radians(p.axis), p.retardance(), p.design_wl, **kw)
    if p.kind == "GRATING":
        return optics.Grating(name, p.width, p.height, p.thickness, p.lines, p.order, p.efficiency / 100, p.zero / 100,
                              p.grating == "REFLECT", **kw)
    if p.kind == "SCREEN" and p.detector == "CAMERA":
        return optics.Detector(name, p.pixels_x * p.pixel * 1e-3, p.pixels_y * p.pixel * 1e-3, **kw)
    if p.kind == "SCREEN" and p.detector == "METER":
        return optics.Detector(name, p.diameter, p.diameter, True, 15.0, **kw)
    if p.kind == "SCREEN":
        return optics.Screen(name, p.width, p.height, **kw)
    x, y = p.table_x / 2, p.table_y / 2
    return optics.Convex(name, [((-1.0, 0, 0), x), ((1.0, 0, 0), x), ((0, -1.0, 0), y),
                                ((0, 1.0, 0), y), ((0, 0, -1.0), 40.0), ((0, 0, 1.0), 0.0)], **kw)


def make_source(obj, mm):
    p = obj.optical
    pos, rot = frame(obj, mm)
    size, spread = (p.beam_w, p.beam_w2), (p.divergence * 1e-3, p.divergence2 * 1e-3)
    if p.model == "DIODE":
        spread = math.radians(p.fwhm_y), math.radians(p.fwhm_z)
    elif p.model == "LED":
        size, spread = (p.emitter, 0.0), (math.radians(p.view_angle) / 2, 0.0)
    return optics.Source(obj.name, pos, rot, wavelengths(p), p.power, p.beam_diameter, math.radians(p.half_angle),
                         p.ray_count, p.pattern, p.model, size, spread, p.m2,
                         p.polarization, math.radians(p.pol_angle), p.coherence)


def wavelengths(p):
    """Traced wavelengths of the source (nm)."""
    if p.spectrum:
        try:
            found = sources.spectrum([(float(w), float(v)) for w, v in json.loads(p.spectrum)])
            if found:
                return found
        except (ValueError, TypeError):
            pass
    if p.white:
        return optics.WHITE
    if p.linewidth and p.model != "IDEAL":
        return sources.band(p.wavelength, p.linewidth)
    return (round(p.wavelength, 2),)


_PROPS = ("kind", "diameter", "thickness", "side", "width", "height", "glass", "coated",
          "wavelength", "white", "power", "beam_diameter", "half_angle", "pattern", "ray_count",
          "mirror_radius", "reflectivity", "shape", "focal", "design_wl", "r1", "r2",
          "splitter", "split", "prism", "aperture", "length", "roll", "table_x", "table_y", "model", "beam_w", "beam_w2", "divergence", "divergence2",
          "m2", "fwhm_y", "fwhm_z", "emitter", "view_angle", "linewidth", "spectrum", "curve",
          "polarization", "pol_angle", "coherence", "piezo", "axis", "plate", "retard", "magnify",
          "mirror_form", "rfl", "off_axis", "grating", "lines", "order", "efficiency", "zero",
          "opening", "slit_w", "slit_h", "slit_count", "slit_pitch", "faint", "detector", "pixels_x", "pixels_y", "pixel", "whole")


def signature(scene):
    s = scene.optical
    rows = [(s.show, s.ghosts, s.max_length, s.ray_radius, scene.name, unit(scene))]
    for obj in components(scene):
        p = obj.optical
        rows.append((obj.name, tuple(c for row in obj.matrix_world for c in row),
                     tuple(getattr(p, k) for k in _PROPS),
                     tuple((q.radius, q.thickness, q.data, q.form, q.conic, q.coefs) for q in p.surfaces) if p.shape == "STACK" else ()))
    return rows


def rebuild(obj, scene=None):
    if obj and obj.type == "MESH" and obj.optical.kind != "NONE":
        meshes.build(obj, unit(scene or bpy.context.scene))


def _fit_posts(scene, objs, mm):
    tables = [frame(o, mm)[0][2] for o in objs if o.optical.kind == "TABLE"]
    floor = tables[0] if tables else 0.0
    for obj in objs:
        if obj.optical.kind == "TABLE":
            continue
        want = max(0.0, frame(obj, mm)[0][2] - floor)
        if abs(obj.optical.post - want) > 0.05:
            obj.optical.post = want
            rebuild(obj, scene)


def _ray_object(scene):
    obj = scene.optical.ray_object
    if obj is None or obj.name not in scene.objects:
        obj = bpy.data.objects.new("Optical rays", bpy.data.meshes.new("Optical rays"))
        obj.hide_select = True
        obj.visible_shadow = False
        scene.collection.objects.link(obj)
        scene.optical.ray_object = obj
    return obj


def _previews(patterns):
    """Magnified pictures of the patterns for the panel."""
    if _icons is None:
        return
    for name, p in patterns.items():
        icon = _icons.get(name) or _icons.new(name)
        rgb = p.rgb[:, ::-1] if p.image is None else waves.profiler(p)                  # view of the screen from the front
        icon.image_size = rgb.shape[:2]
        icon.image_pixels_float.foreach_set(meshes.pixels(rgb).ravel())


def icon(name):
    return _icons[name].icon_id if _icons is not None and name in _icons else 0


def flush(scene):
    """Sahneyi hemen yeniden hesaplar."""
    global result, result_scene, _signature, _busy
    if _busy:
        return
    _busy = True
    try:
        mm = unit(scene)
        upgrade(scene)
        objs = list(components(scene))
        if not objs and scene.optical.ray_object is None:
            result, _signature = None, signature(scene)
            return
        _fit_posts(scene, objs, mm)
        s = scene.optical
        elements = [make_element(o, mm) for o in objs]
        lights = {o.name: make_source(o, mm) for o in objs if o.optical.kind == "SOURCE"}
        result = optics.trace(elements, list(lights.values()), max_length=s.max_length, ghosts=s.ghosts, diffract=waves.diffract)
        sensors = {e.name: e for e in elements if isinstance(e, optics.Detector)}
        settings = {o.name: o.optical for o in objs if o.name in sensors}
        for name, hits in result.hits.items():
            if name in sensors:
                p, e = settings[name], sensors[name]
                result.readings[name], found = waves.detect(
                    hits, result.around[name], lights, e.sensor, e.round,
                    p.pixel * 1e-3 if p.detector == "CAMERA" else None, p.whole)
            else:
                found = waves.pattern(hits, lights)
            if found:
                if scene.objects[name].optical.faint:             # makes faint rings visible; the numbers do not change
                    found.rgb = found.rgb / np.sqrt(np.maximum(found.rgb.max(axis=2, keepdims=True), 1e-9))
                result.patterns[name] = found
        _previews(result.patterns)
        magnify = {o.name: o.optical.magnify for o in objs if o.optical.kind == "SCREEN"}
        result_scene = scene.name
        meshes.draw_rays(_ray_object(scene).data, result.segments, s.ray_radius, mm, s.show,
                         {e.name: e for e in elements if isinstance(e, optics.Screen)},
                         {k: (v, magnify[k]) for k, v in result.patterns.items()})
        _signature = signature(scene)
    finally:
        _busy = False
    redraw()


# --- tolerance analysis: in the background, in small steps -----------------------------------------------------

STEP = 0.08             # calculate at most this many seconds per step, so the interface does not freeze
reports = {}            # scene name -> (state of the scene at that moment, settings, tolerance.Report)
job = None              # (scene name, state of the scene, settings, generator)
progress = (0, 1)


def tolerance_parts(scene, screen):
    mm, s = unit(scene), scene.optical
    out = []
    for obj in components(scene):
        p = obj.optical
        shift, angle = {"OWN": (p.tol_shift, p.tol_angle), "NONE": (0.0, 0.0)}.get(p.tol_mode, (s.tol_shift, s.tol_angle))
        if p.kind == "TABLE" or (obj == screen and p.tol_mode == "COMMON"):
            shift = angle = 0.0
        out.append(tolerance.Part(obj.name, make_element(obj, mm), frame(obj, mm)[1],
                                  make_source(obj, mm) if p.kind == "SOURCE" else None, shift, math.radians(angle)))
    return out


def tolerance_settings(scene):
    s = scene.optical
    return (s.tol_shift, s.tol_angle, s.tol_trials, s.tol_screen and s.tol_screen.name,
            [(o.name, p.tol_mode, p.tol_shift, p.tol_angle) for o in components(scene) for p in (o.optical,)])


def tolerance_start(scene, screen):
    global job, progress
    s = scene.optical
    job = (scene.name, signature(scene), tolerance_settings(scene),
           tolerance.analyse(tolerance_parts(scene, screen), screen.name, s.tol_trials, max_length=s.max_length, ghosts=s.ghosts))
    progress = (0, 1)


def tolerance_step(budget=STEP):
    """Advances the calculation a little; returns None when finished, else the time until the next step."""
    global job, progress
    if job is None:
        return None
    end = time.monotonic() + budget
    try:
        while time.monotonic() < end:
            progress = next(job[3])
    except StopIteration as done:
        reports[job[0]] = (job[1], job[2], done.value)
        job = None
    except Exception:
        job = None
        raise
    finally:
        redraw()
    return None if job is None else 0.01


def tolerance_stop():
    global job
    job = None


def redraw():
    wm = bpy.context.window_manager
    for win in wm.windows if wm else ():
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def _tick():
    scene = bpy.context.scene
    if scene:
        flush(scene)
    return None


def mark():
    """Recalculate at the next idle moment (also works while dragging)."""
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.0)


@persistent
def on_depsgraph(scene, _depsgraph=None):
    if not _busy and signature(scene) != _signature:
        mark()


@persistent
def on_frame(scene, _depsgraph=None):
    if signature(scene) != _signature:
        flush(scene)


@persistent
def on_reset(*_):
    global _signature
    _signature = None
    for scene in bpy.data.scenes:
        upgrade(scene)
    mark()


@persistent
def on_load(*_):
    if adopt([*bpy.data.objects, *bpy.data.scenes]):        # their beam materials are built again
        for mat in [m for m in bpy.data.materials if m.name.startswith(("OM Beam", "OM Spot", "OM Ray", "OM Fringes"))]:
            bpy.data.materials.remove(mat)
    tolerance_stop()
    reports.clear()


_HANDLERS = (("depsgraph_update_post", on_depsgraph), ("frame_change_post", on_frame),
             ("load_post", on_load), ("load_post", on_reset), ("undo_post", on_reset), ("redo_post", on_reset))


def register():
    global _icons
    _icons = bpy.utils.previews.new()
    for name, fn in _HANDLERS:
        getattr(bpy.app.handlers, name).append(fn)


def unregister():
    global _icons
    if _icons is not None:
        bpy.utils.previews.remove(_icons)
        _icons = None
    for name, fn in _HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        if fn in lst:
            lst.remove(fn)
    tolerance_stop()
    reports.clear()
    for timer in (_tick, tolerance_step):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
