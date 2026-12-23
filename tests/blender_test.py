"""Tests the add-on inside Blender:
Blender --background --factory-startup --python tests/blender_test.py -- [picture folder]
"""
import csv
import json
import math
import os
import sys
import tempfile
import traceback

import bpy
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
out = os.path.abspath(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else None


def main():
    import optical_table as om
    from optical_table import optics, runtime
    os.environ["OPTICAL_TABLE_DIR"] = tempfile.mkdtemp()
    om.register()

    def spot(name):
        sc = bpy.context.scene
        sc.view_layers[0].update()
        runtime.flush(sc)
        return om.screen_spot(sc, sc.objects[name])

    def named(prefix):
        return next(o for o in bpy.context.scene.objects if o.name.startswith(prefix))

    def close(a, b, tol, what):
        assert abs(a - b) <= tol, "%s: %r != %r" % (what, a, b)
        print("  ok:", what, "%.5f" % a)

    def render(name):
        if not out:
            return
        sc = bpy.context.scene
        sc.render.resolution_x, sc.render.resolution_y = 1280, 800
        sc.render.filepath = os.path.join(out, name + ".png")
        if os.environ.get("CI"):                        # no graphics card on the server: Cycles renders on the processor
            sc.render.engine, sc.cycles.samples, sc.cycles.use_denoising = "CYCLES", 8, False
            sc.render.resolution_percentage = 50
        bpy.ops.render.render(write_still=True, scene=sc.name)
        assert os.path.getsize(sc.render.filepath) > 10000, name

    assert bpy.ops.optical.setup(example="LENS") == {"FINISHED"}
    s = spot(named("Screen").name)
    close(s["count"], 201, 0, "lens: the whole beam is on the screen")
    close(s["wide"][0], 0.07, 0.02, "lens: focal spot (with spherical aberration)")
    close(s["y"], 0, 1e-3, "lens: spot in the center")
    assert s["rms"] < 0.25, s
    close(s["length"], 500, 0.01, "lens: path length")
    render("lens")

    # If the mirror turns by 0.5°, the ray turns by 1°; in the focus of the lens this is a shift of f*tan(1°).
    lens = named("Lens").optical
    lens.design_wl = 632.8
    named("Laser").optical.model = "IDEAL"
    before = spot(named("Screen").name)
    named("Mirror").rotation_euler.z += math.radians(0.5)
    assert runtime.signature(bpy.context.scene) is not None
    after = spot(named("Screen").name)
    close(abs(after["y"] - before["y"]), 100 * math.tan(math.radians(1)), 0.08, "shift for a mirror tilt of 0.5°")

    # Change detection: moving and hiding must trigger an update
    sc = bpy.context.scene
    old = runtime._signature
    named("Lens").location.x += 0.01
    sc.view_layers[0].update()
    assert bpy.app.timers.is_registered(runtime._tick), "move was not detected"
    named("Mirror").hide_set(True)
    assert runtime.signature(sc) != old
    assert spot(named("Screen").name) is None
    named("Mirror").hide_set(False)

    # A copy gets its own dimensions; the post grows when the height changes
    lens_obj = named("Lens")
    dup = lens_obj.copy()
    sc.collection.objects.link(dup)
    dup.optical.diameter = 50
    assert dup.data != lens_obj.data
    dup.location.z += 0.05
    spot(named("Screen").name)
    close(dup.optical.post, 125, 0.01, "post height")

    # Zemax file: import, measure the focus, write to and read from the library, store in the file
    import types
    sys.modules["test_optics"] = types.ModuleType("test_optics")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import test_catalog
    from optical_table import catalog_ui, glasses
    tmp = os.environ["OPTICAL_TABLE_DIR"]
    path = os.path.join(tmp, "AC254-100-A-Zemax.zmx")
    with open(path, "wb") as fh:
        fh.write(test_catalog.zmx().encode("utf-16"))
    assert bpy.ops.optical.setup(example="EMPTY") == {"FINISHED"}
    sc = bpy.context.scene
    om.add_component(sc, "SOURCE", "Ray Z", -100, 0, wavelength=587.6)
    named("Ray Z").location.y = 0.0002
    assert bpy.ops.optical.import_zmx(filepath=path) == {"FINISHED"}
    ac = bpy.context.object
    assert ac.name.startswith("AC254-100-A") and len(ac.optical.surfaces) == 3, ac.name

    def bfl():
        sc.view_layers[0].update()
        runtime.flush(sc)
        s = runtime.result.segments[-1]
        d = optics.add(s.p1, s.p0, -1)
        return s.p0[0] - s.p0[1] * d[0] / d[1] - 3.25
    want = optics.paraxial(test_catalog.surfaces("AC254-100-A"), 587.6)[1]
    close(bfl(), want, 2e-3, "Zemax achromat: back focus")
    assert any(e.action == "crossed cemented surface" for e in runtime.result.events)
    items = catalog_ui._library_items(None, None)
    assert len(items) == 1, items
    bpy.data.objects.remove(ac)
    assert bpy.ops.optical.library_add(part=items[0][0]) == {"FINISHED"}
    ac = bpy.context.object
    close(bfl(), want, 2e-3, "achromat from the library")
    ac.optical.surfaces[1].glass = "YOKBOYLE"
    assert ac.optical.stack()[1]
    sc.view_layers[0].update()
    runtime.flush(sc)
    assert runtime.result.events[-1].action == "absorbed", "an unknown glass must stop the ray"
    ac.optical.surfaces[1].glass = "sf5"
    close(bfl(), want, 2e-3, "glass name corrected")
    assert bpy.ops.optical.surface(remove=False) == {"FINISHED"} and len(ac.optical.surfaces) == 4
    assert bpy.ops.optical.surface(remove=True) == {"FINISHED"} and len(ac.optical.surfaces) == 3
    for shape in ("BICONVEX", "PLANOCONCAVE"):
        ac.optical.shape = shape
        assert bpy.ops.optical.library_save() == {"FINISHED"}
    assert len(catalog_ui._library_items(None, None)) == 3
    assert bpy.ops.optical.library_delete(part=items[0][0]) == {"FINISHED"}
    assert len(catalog_ui._library_items(None, None)) == 2
    agf = os.path.join(tmp, "t.agf")
    with open(agf, "w") as fh:
        fh.write("NM H-TEST 2 1 1.5168 64.17\nCD " + " ".join(map(repr, glasses.GLASSES["N-BK7"][1:])))
    assert bpy.ops.optical.import_agf(filepath=agf) == {"FINISHED"}
    del glasses.GLASSES["H-TEST"]
    catalog_ui.load_glasses()
    assert "H-TEST" in glasses.GLASSES
    with open(path, "w") as fh:
        fh.write("broken")
    try:
        bpy.ops.optical.import_zmx(filepath=path)
        raise AssertionError("a damaged file was accepted")
    except RuntimeError as err:
        assert "Import failed" in str(err)

    # Aspheric and cylindrical lens
    assert bpy.ops.optical.setup(example="EMPTY") == {"FINISHED"}
    sc = bpy.context.scene
    om.add_component(sc, "SOURCE", "Ray A", -100, 0, pattern="DISC", ray_count=61, beam_diameter=20)
    scr = om.add_component(sc, "SCREEN", "Screen A", 44, 0)
    assert bpy.ops.optical.add(preset="ASPHERE") == {"FINISHED"}
    lens = bpy.context.object

    def on_screen():
        sc.view_layers[0].update()
        runtime.flush(sc)
        return runtime.result.hits[scr.name]
    s = optics.spot(on_screen())
    close(s["count"], 61, 0, "asphere: all rays on the screen")
    close(s["rms"], 0, 2e-5, "asphere: focus without spherical aberration")
    lens.optical.surfaces[1].form = "SPHERE"
    assert optics.spot(on_screen())["rms"] > 0.02, "the spot must grow when the lens becomes spherical"
    lens.optical.surfaces[1].form = "ASPH"
    lens.optical.surfaces[1].coefs = "0 1,5e-5"
    assert lens.optical.surfaces[1].shape()[2] == (0.0, 1.5e-5)
    lens.optical.surfaces[1].coefs = "0 abc"
    assert lens.optical.stack()[1] and not on_screen(), "a term that cannot be read must stop the ray"
    bpy.data.objects.remove(lens)

    assert bpy.ops.optical.add(preset="CYLINDER") == {"FINISHED"}
    lens = bpy.context.object
    scr.location.x = 0.0992
    for roll, length in ((0, 0), (90, 0), (0, 30), (90, 30)):
        lens.optical.roll, lens.optical.length = roll, length
        hits = on_screen()
        y, z = (max(abs(getattr(h, a)) for h in hits) for a in "yz")
        thin, wide = (y, z) if roll == 0 else (z, y)
        assert thin < 0.2 and wide > 9, (roll, length, y, z)
        # The visible mesh must match the calculated surface: the foremost points of the curved face form the axis line
        co = [v.co * 1000 for v in lens.data.vertices]
        front = [v for v in co if abs(v.x + 2.5) < 1e-3]
        assert max(abs(v.y if roll == 0 else v.z) for v in front) < 0.33, "mesh direction"      # √(2·R·0.001)
        assert max(abs(v.z if roll == 0 else v.y) for v in front) > 12, "mesh axis"
    print("  ok: cylindrical lens focuses to a line (0 and 90 degrees, round and rectangular)")
    lens.optical.surfaces[0].conic = -0.5
    before = set(catalog_ui.library.items(catalog_ui.parts_dir()))
    assert bpy.ops.optical.library_save() == {"FINISHED"}
    new, = set(catalog_ui.library.items(catalog_ui.parts_dir())) - before
    assert bpy.ops.optical.library_add(part=new) == {"FINISHED"}
    copy = bpy.context.object.optical
    assert copy.length == 30 and copy.stack() == lens.optical.stack(), "the library must keep the form"

    # All components and options must build without errors
    for preset in om.OPTICAL_OT_add.PRESETS:
        assert bpy.ops.optical.add(preset=preset) == {"FINISHED"}
        obj = bpy.context.object
        assert len(obj.data.polygons) > 5, preset
        for prop in ("shape", "splitter", "prism", "glass", "pattern", "model"):
            for item in obj.optical.bl_rna.properties[prop].enum_items:
                setattr(obj.optical, prop, item.identifier)
        obj.optical.shape = "BICONVEX"
        obj.optical.mirror_radius = -30
        obj.optical.focal = 5
        obj.location.x += 0.0091
        sc.view_layers[0].update()
        if preset != "TABLE":
            bpy.ops.optical.snap()
            sc.view_layers[0].update()
            close(obj.matrix_world.translation.x * 1000 / 25 % 1 % 1, 0, 1e-4, preset + " snapped to a hole")
        runtime.flush(sc)

    assert bpy.ops.optical.setup(example="MICHELSON") == {"FINISHED"}
    # Interference: fringes of a tilted mirror, piezo, picture and material
    spot(named("Screen").name)
    pat = runtime.result.patterns[named("Screen").name]
    # In a widening beam the spacing is λ / (2θ(1 - L/R)): L is the path from mirror to screen, R the radius of the wavefront
    shrink = 25.4 * (1 - 1 / optics.index("N-BK7", 632.8))
    z, zr = 650 - 2 * shrink, 0.48 / 1.7e-3
    lever = 1 - (300 - shrink) / (z + zr ** 2 / z)
    close(pat.spacing, 632.8e-6 / (2 * math.radians(0.05) * lever), 0.001, "Michelson: fringe spacing")
    assert pat.contrast > 0.999 and pat.rgb.shape == (192, 192, 3)
    img = next(i for i in bpy.data.images if i.name.startswith("OM Fringes"))
    assert not img.is_dirty, "the picture would cause an unsaved-image warning on exit"
    assert any(m.name.startswith("OM Fringes") for m in bpy.context.scene.optical.ray_object.data.materials)
    assert named("Screen").name in runtime._icons      # in background mode the icon number is always 0
    named("Mirror 2").rotation_euler.z = math.radians(90)
    spot(named("Screen").name)
    powers = []
    for k in range(9):
        named("Mirror 1").optical.piezo = 0.6328 * k / 16
        spot(named("Screen").name)
        powers.append(runtime.result.patterns[named("Screen").name].power)
    lo, hi = min(powers), max(powers)
    assert lo < 0.05 and hi > 0.95, powers
    print("  ok: power on the screen with the piezo %.3f - %.3f mW" % (lo, hi))
    named("Mirror 1").optical.piezo = 0
    named("Laser").optical.model = "LED"
    spot(named("Screen").name)
    assert not runtime.result.patterns, "an LED must not interfere"
    named("Laser").optical.model = "GAUSS"
    s = spot(named("Screen").name)
    n = optics.index("N-BK7", 632.8)
    close(s["count"], 402, 0, "Michelson: both arms joined")
    w = 0.24 * math.hypot(1, (650 - 50.8 * (1 - 1 / n)) * 1.7e-3 / 0.48)      # in glass the divergence is 1/n
    close(s["wide"][0], 2 * w, 0.001, "Michelson: beam width after 650 mm")
    close(s["power"], 0.5, 1e-9, "Michelson: power")
    close(s["opl"], 200 + 300 + 150 + (n - 1) * 25.4 * 2, 0.01, "Michelson: optical path")
    res = runtime.result
    close(res.absorbed + res.escaped + res.dropped, res.launched, 1e-9, "Michelson: power conservation")
    path = os.path.join(tempfile.mkdtemp(), "t.csv")
    assert bpy.ops.optical.export(filepath=path) == {"FINISHED"}
    with open(path, encoding="utf-8-sig") as fh:
        assert len(list(csv.reader(fh, delimiter=";"))) > 10
    render("michelson")

    assert bpy.ops.optical.setup(example="PRISM") == {"FINISHED"}
    name = named("Screen").name
    s = spot(name)
    close(s["count"], 287, 0, "prism: 7 colors on the screen")
    ys = [h.y for h in sorted(runtime.result.hits[name], key=lambda h: h.wl) if h.sample == 0]
    assert ys == sorted(ys) or ys == sorted(ys, reverse=True), ys
    print("  ok: color order of the prism, spread %.2f mm" % abs(ys[-1] - ys[0]))
    render("prism")

    # Data from any manufacturer: CODE V file, ZIP, datasheet entry, measured curves
    import test_sources
    import zipfile
    assert bpy.ops.optical.setup(example="EMPTY") == {"FINISHED"}
    sc = bpy.context.scene
    path = os.path.join(tmp, "part.zip")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("part.seq", test_sources.seq())
    assert bpy.ops.optical.import_zmx(filepath=path) == {"FINISHED"}
    p = bpy.context.object.optical
    close(optics.paraxial(p.stack()[0], 587.6)[0], 50.80, 0.05, "CODE V file (inside a ZIP): focus")
    assert bpy.ops.optical.datasheet(name="Doublet", count=2, r1=33.54, r2=-27.27, r3=-101.5, t1=8, t2=3.5,
                                   glass1="NSSK8", glass2="N-SF56", diameter=25.4) == {"FINISHED"}
    p = bpy.context.object.optical
    close(optics.paraxial(p.stack()[0], 587.6)[1], 44.89, 0.05, "manual entry from a datasheet: BFL")
    assert bpy.ops.optical.datasheet(name="M", kind="MIRROR", r1=200, t1=6) == {"FINISHED"}
    assert bpy.context.object.optical.mirror_radius == 200
    try:
        bpy.ops.optical.datasheet(name="X", glass1="QQQ")
        raise AssertionError("an unknown glass was accepted")
    except RuntimeError:
        pass
    path = os.path.join(tmp, "coating.csv")
    with open(path, "w") as fh:
        fh.write("Wavelength (nm),Reflectance (%)\n600,80\n700,90\n")
    assert bpy.ops.optical.load_curve(filepath=path) == {"FINISHED"}
    mirror = bpy.context.object
    close(runtime.curve_of(mirror.optical)[1][0][1], 0.8, 1e-9, "mirror coating curve")
    assert bpy.ops.optical.library_save() == {"FINISHED"}
    assert any(q.get("curve") for q in catalog_ui.library.items(catalog_ui.parts_dir()).values())
    assert bpy.ops.optical.clear_curve() == {"FINISHED"} and not mirror.optical.curve
    assert bpy.ops.optical.add(preset="LAMP") == {"FINISHED"}
    path = os.path.join(tmp, "led.txt")
    with open(path, "w") as fh:
        fh.write("\n".join("%d\t%f" % (w, math.exp(-((w - 525) / 18) ** 2)) for w in range(450, 601)))
    assert bpy.ops.optical.load_curve(filepath=path) == {"FINISHED"}
    waves = runtime.wavelengths(bpy.context.object.optical)
    close(waves[len(waves) // 2], 525, 0.5, "loaded LED spectrum")
    # Beam drawing: mesh of the body and its attributes
    assert bpy.ops.optical.setup(example="LENS") == {"FINISHED"}
    sc = bpy.context.scene
    mesh = sc.optical.ray_object.data
    assert {"strength", "axis", "guide", "circle"} <= set(mesh.attributes.keys()), mesh.attributes.keys()
    body = len(mesh.vertices)
    sc.optical.show = "RAYS"
    runtime.flush(sc)
    assert len(mesh.vertices) == len(runtime.result.segments) * 12 != body
    sc.optical.show = "BEAM"
    print("  ok: CODE V, ZIP, datasheet, curve loading and beam body")
    assert bpy.ops.optical.setup(example="PRISM") == {"FINISHED"}
    name = named("Screen").name

    # When the language changes, data must be kept, the choice must be permanent and objects must be named in that language
    from optical_table import i18n
    wm = bpy.context.window_manager
    sc = bpy.context.scene
    assert wm.optical_language == "en"
    om.add_component(sc, "LENS", "Çok yüzeyli", 0, 300, shape="STACK", surfaces=om.ASPHERE)
    many = named("Çok yüzeyli").optical
    many.surfaces[0].radius = 77.5
    many.surfaces[0].form = "ASPH"
    many.surfaces[0].terms = "0 1e-6"
    before = {o.name: str(o.optical.bl_rna.properties.keys()) + repr([(k, getattr(o.optical, k)) for k in o.optical.bl_rna.properties.keys()
              if isinstance(getattr(o.optical, k), (int, float, str))]) for o in sc.objects}
    rows = many.stack()
    missing, plain = set(), i18n.tr

    def watch(msg, *args):
        if i18n.current != "en" and msg not in i18n._table:
            missing.add(msg)
        return plain(msg, *args)
    i18n.tr = om.tr = watch
    for code, _name in i18n.LANGUAGES[1:] + i18n.LANGUAGES[:1]:
        wm.optical_language = code
        assert i18n.current != code, "classes must not change while the menu is drawn"
        om.set_language(code)
        with open(os.path.join(os.environ["OPTICAL_TABLE_DIR"], "settings.json")) as fh:
            assert json.load(fh) == {"language": code}
        assert wm.optical_language == code
        want = i18n.T("Lens")
        kinds = {i.identifier: i.name for i in om.OpticalObject.bl_rna.properties["kind"].enum_items}
        assert kinds["LENS"] == want, (code, kinds)
        assert bpy.ops.optical.add.get_rna_type().name == i18n.T("Add optical component")
        after = {o.name: str(o.optical.bl_rna.properties.keys()) + repr([(k, getattr(o.optical, k)) for k in o.optical.bl_rna.properties.keys()
                 if isinstance(getattr(o.optical, k), (int, float, str))]) for o in sc.objects}
        assert after == before, "component data was damaged by the language change"
        many = named("Çok yüzeyli").optical
        assert many.stack() == rows and len(many.surfaces) == len(rows[0])
        spot(name)
        om.add_component(sc, "MIRROR", None, 500, 500)
        made = bpy.context.object or sc.objects[-1]
        assert any(o.name.startswith(i18n.N("Mirror")) for o in sc.objects), (code, made.name)
        for o in [o for o in sc.objects if o.name not in before]:
            bpy.data.objects.remove(o)
    i18n.tr = om.tr = plain
    from optical_table import glasses
    glass = {str(g) for g in glasses.GLASSES} | {"CaF₂"}
    allowed = {m for m in missing if "(mm)" in m or m.startswith("n = ") or m in glass or not any(c.isalpha() for c in m)}
    assert missing == allowed, missing - allowed
    print("  ok: switching between 12 languages, data kept, permanent choice")
    bpy.data.objects.remove(named("Çok yüzeyli"))
    spot(name)

    # Polarization example: the half-wave plate splits the power as cos²(2θ); defaults of old files do not change
    back = bpy.context.scene.name
    bpy.ops.optical.setup(example="POLARIZATION")
    sc = next(x for x in bpy.data.scenes if x.name == runtime.result_scene)
    plate = next(o for o in sc.objects if o.optical.kind == "POLAR")
    ends = [o.name for o in sc.objects if o.optical.kind == "SCREEN"]
    for deg in (0, 10, 22.5, 45):
        plate.optical.axis = deg
        sc.view_layers[0].update()
        runtime.flush(sc)
        got = [sum(h.power for h in runtime.result.hits[n]) for n in ends]
        close(max(got) if deg <= 22.5 else min(got), math.cos(math.radians(2 * deg)) ** 2, 2e-3, "wave plate %.1f°" % deg)
    texts = [om.polarization_text(runtime.result.hits[n]) for n in ends]
    assert sorted(texts) == ["", om.T("Polarization: linear, %.1f°", 90)], texts      # all light in the reflected arm
    for kind in ("LINEAR", "QUARTER", "CUSTOM"):
        plate.optical.plate = kind
        assert len(plate.data.polygons) > 50
    bpy.ops.optical.setup(example="MACHZEHNDER")
    total = sum(x.power for x in runtime.result.patterns.values())
    close(total, 1.0, 2e-3, "Mach-Zehnder: total power of both outputs")
    if bpy.context.window:
        bpy.context.window.scene = bpy.data.scenes[back]
    spot(name)

    # Focus button and new examples
    def pick(sc, n):
        ob = [x for x in sc.objects if x.optical.kind == "SCREEN"][n]
        bpy.context.window.scene = sc
        bpy.context.view_layer.objects.active = ob
        return ob
    i18n.use("en")
    for ex, count in (("LENS", 1), ("DIODE", 2), ("LED", 2), ("CYL", 1)):
        bpy.ops.optical.setup(example="LENS" if ex == "CYL" else ex)
        sc = next(x for x in bpy.data.scenes if x.name == runtime.result_scene)
        assert all(om.screen_spot(sc, pick(sc, k)) for k in range(count)), ex
        if ex == "CYL":                     # an iris in between: the screen cannot reach the focus and stays in place
            om.add_component(sc, "IRIS", None, 0, 60, angle=90, aperture=1)
        ob = pick(sc, count - 1)
        old, was = ob.matrix_world.copy(), om.screen_spot(sc, ob)
        if ex == "LENS":
            for start in (0.0, 0.02, -0.03):
                ob.matrix_world = old
                ob.location.y += start
                assert bpy.ops.optical.focus() == {"FINISHED"}
                close(ob.location.y * 1000, 99.3, 0.05, "focus button: screen position")
            now = om.screen_spot(sc, ob)
            assert now["rms"] < 0.5 * was["rms"], (was["rms"], now["rms"])
        elif ex != "CYL":
            assert bpy.ops.optical.focus() in ({"FINISHED"}, {"CANCELLED"})
            sc.view_layers[0].update()
            assert om.screen_spot(sc, ob)["rms"] <= was["rms"] * 1.001
    # A narrow-band LED is drawn in its own color, a white LED in white
    lamp = next(o for o in bpy.data.objects if o.name.startswith("LED 1"))
    sc = lamp.users_scene[0]
    for white, want in ((False, {"OM Ray 525.0 nm"}), (True, {"OM Ray white"})):
        lamp.optical.linewidth, lamp.optical.white = 30, white
        sc.view_layers[0].update()
        runtime.flush(sc)
        used = {m.name for m in sc.optical.ray_object.data.materials}
        assert want <= used and ("OM Ray white" in used) == white, used
    print("  ok: color of the LED rays")
    bpy.context.window.scene = bpy.data.scenes[back]
    spot(name)

    # Spectrometer: grating, parabolic mirror, camera and power meter
    bpy.ops.optical.setup(example="SPECTROMETER")
    sc = next(x for x in bpy.data.scenes if x.name == runtime.result_scene)
    res = runtime.result
    cam, meter = (next(o for o in sc.objects if o.optical.detector == d) for d in ("CAMERA", "METER"))
    close(res.readings[cam.name], 0.8, 1e-6, "spectrometer: power on the camera")
    close(res.readings[meter.name], 0.1, 1e-6, "spectrometer: zeroth order on the power meter")
    pic = res.patterns[cam.name]
    assert not pic.fringes and pic.image is not None and meter.name not in res.patterns
    at = {}
    for h in res.hits[cam.name]:
        at.setdefault(h.wl, []).append(h.y)
    # Exact geometry, independent of the engine. Mirror: 90°, RFL = 2f; parent parabola y² = 4f·x, focus (f, 0). The ray arrives
    # at the angle δ to the axis, starts 250 mm away from the mirror center at (f, 2f) and is measured in the focal plane y = 0.
    f = 50.8
    angle = lambda wl: math.asin(0.5 - wl * 1e-6 * 300)  # noqa: E731

    def place(d):
        x0, y0, m = f + 250, 2 * f, math.tan(d)
        # y = y0 + m(x0 - x) and y² = 4f·x
        k = 4 * f
        y = (-k + math.sqrt(k * k + 4 * m * k * (y0 + m * x0))) / (2 * m) if m else y0
        x, n = y * y / k, math.hypot(k, 2 * y)
        dx, dy, nx, ny = -math.cos(d), math.sin(d), k / n, -2 * y / n
        q = 2 * (dx * nx + dy * ny)
        dx, dy = dx - q * nx, dy - q * ny
        return x - y * dx / dy - f
    for wl, ys in at.items():
        want = [place(s * (angle(wl) - angle(550.0))) for s in (1, -1)]
        got = sum(ys) / len(ys)
        close(min(abs(abs(got) - abs(w)) for w in want), 0.0, 0.03, "spectrometer: position of the %.0f nm line" % wl)
    folder = tempfile.mkdtemp()
    for ext in ("png", "csv"):
        assert bpy.ops.optical.picture(filepath=os.path.join(folder, "k." + ext), screen=cam.name) == {"FINISHED"}
    img = bpy.data.images.load(os.path.join(folder, "k.png"))
    with open(os.path.join(folder, "k.png"), "rb") as fh:
        head = fh.read(26)
    assert (head[24], head[25]) == (16, 0), "not 16-bit gray: %r" % head[24:]          # IHDR: bit depth, color type
    assert tuple(img.size) == pic.image.shape[::-1], tuple(img.size)
    img.colorspace_settings.name = "Non-Color"
    got = np.array(img.pixels[:]).reshape(*pic.image.shape, -1)[..., 0]
    assert abs(got - pic.image[:, ::-1] / pic.image.max()).max() < 2e-3, abs(got - pic.image[:, ::-1] / pic.image.max()).max()
    bpy.data.images.remove(img)
    with open(os.path.join(folder, "k.csv"), encoding="utf-8-sig") as fh:
        table = [r.split(";") for r in fh.read().split("\n") if r]
    assert len(table) == pic.image.shape[0] + 1 == len(table[0])
    assert not [x for x in bpy.data.scenes if x.name.startswith("OM Save")]
    for ob in sc.objects:
        if ob.optical.kind != "NONE":
            assert ob.data.polygons, ob.name
    cam.optical.whole = True
    grating = next(o for o in sc.objects if o.optical.kind == "GRATING")
    grating.optical.lines = 3000
    sc.view_layers[0].update()
    runtime.flush(sc)
    assert grating.name in runtime.result.no_order and cam.name not in runtime.result.patterns
    grating.optical.lines, grating.optical.grating = 300, "TRANSMIT"
    sc.view_layers[0].update()
    runtime.flush(sc)
    assert runtime.result.readings[cam.name] == 0.0 and grating.name not in runtime.result.no_order
    mirror = next(o for o in sc.objects if o.optical.kind == "MIRROR")
    from optical_table import catalog_ui, library
    part = library.clean({**catalog_ui.part_from_object(mirror), "format": library.FORMAT})
    again = catalog_ui.add_part(sc, part, 0, 200)
    assert (again.optical.mirror_form, round(again.optical.rfl, 4), part["format"]) == ("PARABOLA", 101.6, 3)
    print("  ok: saving the camera picture, grating warning, parabolic mirror in the library")

    # Tolerance analysis: the result must match really moving the part in the scene
    from optical_table import tolerance
    bpy.ops.optical.setup(example="LENS")
    sc = next(x for x in bpy.data.scenes if x.name == runtime.result_scene)
    sc.optical.tol_trials = 40
    place = {o.name: [list(r) for r in o.matrix_world] for o in sc.objects}
    assert bpy.ops.optical.tolerance() == {"FINISHED"} and runtime.job is None
    state, _settings, rep = runtime.reports[sc.name]
    assert len(rep.trials) == 40 and state == runtime._signature
    assert {o.name: [list(r) for r in o.matrix_world] for o in sc.objects} == place, "the analysis changed the scene"
    assert rep.screen not in {r[0] for r in rep.rows}, "the measuring screen must not get the common error"
    assert not {o.name for o in sc.objects if o.optical.kind == "TABLE"} & {r[0] for r in rep.rows}
    scr = sc.objects[rep.screen]
    mir = next(o for o in sc.objects if o.optical.kind == "MIRROR")
    zero = om.screen_spot(sc, scr)
    moved = []
    for sign in (1, -1):
        mir.rotation_euler.z += sign * math.radians(0.1)
        sc.view_layers[0].update()
        runtime.flush(sc)
        now = om.screen_spot(sc, scr)
        moved.append(math.hypot(now["y"] - zero["y"], now["z"] - zero["z"]))
        mir.rotation_euler.z -= sign * math.radians(0.1)
    sc.view_layers[0].update()
    runtime.flush(sc)
    turn = next(r[3] for r in rep.rows if r[:2] == (mir.name, "turn"))
    close(turn.shift, max(moved), 2e-4, "tolerance: same shift when the mirror is turned by hand")
    mir.optical.tol_mode = "NONE"
    scr.optical.tol_mode, scr.optical.tol_shift, scr.optical.tol_angle = "OWN", 0.25, 0.0
    assert runtime.tolerance_settings(sc) != _settings
    assert bpy.ops.optical.tolerance() == {"FINISHED"}
    rep = runtime.reports[sc.name][2]
    assert mir.name not in {r[0] for r in rep.rows}
    close(next(r[3] for r in rep.rows if r[:2] == (scr.name, "side")).shift, 0.25, 1e-6, "tolerance: error of the screen itself")
    path = os.path.join(tempfile.mkdtemp(), "t.csv")
    assert bpy.ops.optical.tolerance_csv(filepath=path) == {"FINISHED"}
    with open(path, encoding="utf-8-sig") as fh:
        assert len(fh.read().strip().split("\n")) == 5 + len(rep.rows) + 40
    assert {k.lower() for k in om.OpticalScene.bl_rna.properties["tol_goal"].enum_items.keys()} == set(om.LEVEL_NAMES)
    assert set(om.AXIS_NAMES) == set(tolerance.AXES)
    runtime.tolerance_start(sc, scr)
    assert runtime.tolerance_step(0.0) is None or runtime.job
    bpy.ops.optical.tolerance_stop()
    assert runtime.job is None and runtime.tolerance_step() is None

    # Diffraction: double slit and pinhole example against formulas; opening shapes and saving
    bpy.ops.optical.setup(example="DIFFRACTION")
    sc = next(x for x in bpy.data.scenes if x.name == runtime.result_scene)
    double, hole = (o for o in sorted((o for o in sc.objects if o.optical.kind == "IRIS"), key=lambda o: -o.location.y))
    show = {o.location.y > 0: o.name for o in sc.objects if o.optical.kind == "SCREEN"}
    pat = runtime.result.patterns[show[False]]
    assert pat.diffraction and not pat.fringes
    close(pat.fwhm[0], 1.029 * 632.8e-6 * 400 / 0.1, 0.05, "pinhole: width of the Airy spot")
    close(runtime.result.patterns[show[True]].fwhm[0], 632.8e-6 * 400 / 0.16 / 2, 0.05, "double slit: fringe width")
    close(optics.spot(runtime.result.hits[show[False]])["y"], 0.0, 0.01, "pinhole: position of the spot")
    for form in ("ROUND", "SLIT", "DISC"):
        hole.optical.opening = form
        assert len(hole.data.polygons) > 50
        sc.view_layers[0].update()
        runtime.flush(sc)
        assert runtime.result.patterns[show[False]].diffraction, form
    double.optical.aperture, double.optical.opening = 0.0, "ROUND"            # closed opening
    sc.view_layers[0].update()
    runtime.flush(sc)
    assert not runtime.result.hits[show[True]] and show[True] not in runtime.result.patterns
    hole.optical.opening = "ROUND"
    for o in sc.objects:                    # light that is not from a laser passes geometrically
        if o.optical.kind == "SOURCE":
            o.optical.model = "IDEAL"
    sc.view_layers[0].update()
    runtime.flush(sc)
    assert not runtime.result.patterns and runtime.result.hits[show[False]]

    # Layout plan: in all examples; the holes must stay the same when the table is turned and moved
    folder = tempfile.mkdtemp()
    for example in ("LENS", "MACHZEHNDER", "SPECTROMETER", "POLARIZATION", "PRISM"):
        bpy.ops.optical.setup(example=example)
        sc = next(x for x in bpy.data.scenes if x.name == runtime.result_scene)
        items, light, board, path = om.layout_plan(sc)
        parts = [o for o in sc.objects if o.optical.kind not in ("NONE", "TABLE")]
        assert {i.name for i in items} == {o.name for o in parts} and light and path and board == (900.0, 600.0), example
        assert items[0].label and all(i.spec and len(i.outline) > 2 for i in items), [(i.name, i.spec) for i in items]
        assert bpy.ops.optical.plan(filepath=os.path.join(folder, example + ".html")) == {"FINISHED"}
        assert bpy.ops.optical.parts_csv(filepath=os.path.join(folder, example + ".csv")) == {"FINISHED"}
        with open(os.path.join(folder, example + ".csv"), encoding="utf-8-sig") as fh:
            assert len(fh.read().strip().split("\n")) == len(parts) + 1
    bpy.ops.optical.setup(example="LENS")
    sc = next(x for x in bpy.data.scenes if x.name == runtime.result_scene)
    first = om.layout_plan(sc)
    mirror = next(i for i in first[0] if i.name == next(o for o in sc.objects if o.optical.kind == "MIRROR").name)
    obj = sc.objects[mirror.name]
    close(mirror.height, 75.0, 1e-3, "plan: height")
    close(mirror.angle, math.degrees(obj.rotation_euler.z), 1e-2, "plan: angle")
    wide = [max(p[k] for p in mirror.outline) - min(p[k] for p in mirror.outline) for k in (0, 1)]
    a = abs(obj.rotation_euler.z)
    close(wide[0], 33.4 * math.sin(a) + 6 * math.cos(a), 0.1, "plan: projection of the mirror")
    from mathutils import Matrix
    turn = Matrix.Translation((0.3, -0.2, 0.1)) @ Matrix.Rotation(math.radians(30), 4, "Z")
    for o in sc.objects:
        if o.optical.kind != "NONE":
            o.matrix_world = turn @ o.matrix_world
    sc.view_layers[0].update()
    runtime.flush(sc)
    for i, j in zip(first[0], om.layout_plan(sc)[0]):
        assert i.name == j.name and max(abs(i.x - j.x), abs(i.y - j.y), abs(i.height - j.height), abs(i.angle - j.angle)) < 1e-2, (i, j)
    print("  ok: layout plan and parts list")

    # Kinds are stored as numbers: if they changed, parts in old files would turn into other parts
    assert {i.identifier: i.value for i in om.OpticalObject.bl_rna.properties["kind"].enum_items} == {
        "NONE": 0, "SOURCE": 1, "MIRROR": 2, "LENS": 3, "SPLITTER": 4, "PRISM": 5, "IRIS": 6, "OLD7": 7, "OLD8": 8,
        "OLD9": 9, "POLAR": 10, "SCREEN": 11, "TABLE": 12, "GRATING": 13}
    kinds = {o.name: o.optical.kind for o in sc.objects}
    for old, number in (({"SCREEN": "OLD7", "TABLE": "OLD8"}, "0.5.0"), ({"POLAR": "OLD7", "SCREEN": "OLD8", "TABLE": "OLD9"}, "0.7.0")):
        scenes = [x for x in bpy.data.scenes if x.name.startswith("Optical Table")]
        before = {o.name: o.optical.kind for x in scenes for o in x.objects}
        plain = [x for x in scenes if number == "0.7.0" or not any(o.optical.kind == "POLAR" for o in x.objects)]
        for x in plain:
            for o in x.objects:
                if o.optical.detector == "SCREEN":
                    o.optical.kind = old.get(o.optical.kind, o.optical.kind)
            runtime.flush(x)
        assert {o.name: o.optical.kind for x in scenes for o in x.objects} == before, number
    assert kinds == {o.name: o.optical.kind for o in sc.objects}
    print("  ok: kinds of parts in old files")
    bpy.context.window.scene = bpy.data.scenes[back]
    spot(name)

    # The result must be the same after saving and opening
    blend = os.path.join(tempfile.mkdtemp(), "t.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    bpy.ops.wm.open_mainfile(filepath=blend)
    close(spot(name)["y"], s["y"], 1e-9, "save/open")
    # Scenes saved before 0.12.0 keep their data under another name
    for item in (*bpy.data.objects, *bpy.data.scenes):
        raw = item.bl_system_properties_get() if hasattr(item, "bl_system_properties_get") else item
        if raw and "optical" in raw:
            raw["optik"] = raw["optical"]
            del raw["optical"]
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    bpy.ops.wm.open_mainfile(filepath=blend)
    close(spot(name)["y"], s["y"], 1e-9, "file of an old version")

    om.unregister()
    print("BLENDER TESTS PASSED")


try:
    main()
except BaseException:
    traceback.print_exc()
    os._exit(1)
