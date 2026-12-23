"""Import of lens files (Zemax, CODE V) and measured curves, datasheet entry, review window, glass catalogs and personal library."""
import json
import os
import tempfile

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from . import glasses, library, optics, runtime, sources, zemax
from .i18n import T, tr, visual

pending = None          # result of zemax.parse that waits for approval
_enum_cache = []        # Blender requires the texts of dynamic lists to stay alive in Python


def user_dir():
    override = os.environ.get("OPTICAL_TABLE_DIR")
    if override:
        return override
    try:
        return bpy.utils.extension_path_user(__package__, create=True)
    except ValueError:                       # running outside the extension repository (development)
        return os.path.join(tempfile.gettempdir(), "optical_table_dev")


def parts_dir():
    return os.path.join(user_dir(), "parts")


def glass_file():
    return os.path.join(user_dir(), "glasses.json")


def load_glasses():
    try:
        with open(glass_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        for name, model in data.items():
            model = glasses.valid_model(model)
            if model and name not in glasses.BUILTIN:
                glasses.GLASSES[name] = model
    except (OSError, ValueError, AttributeError):
        pass


def summary(part, wl):
    """(EFL, BFL, hatalar)"""
    s = optics.from_dicts(part["surfaces"])
    errors = optics.check_stack(s, part["diameter"], part.get("length", 0.0))
    if any(r["model"] is None for r in part["surfaces"][:-1]):
        return None, None, errors + [tr("A surface has an unknown glass")]
    try:
        return (*optics.paraxial(s, wl), errors)
    except (ValueError, ZeroDivisionError):
        return None, None, errors + [tr("Glass model is not valid at this wavelength")]


def compare(layout, label, got, want):
    """Shows the calculated and the catalog value side by side; warns if they differ by more than 1%."""
    if not want:
        layout.label(translate=False, text=T("%s calculated: %.2f mm", label, got))
        return
    diff = abs(got - want) / abs(want)
    layout.label(translate=False, text=T("%s %.2f / catalog %.2f (%.2f%%)", label, got, want, diff * 100),
                 icon="ERROR" if diff > 0.01 else "CHECKMARK")


def add_part(scene, part, x, y):
    from . import add_component
    common = {"catalog_efl": part.get("catalog_efl", 0), "catalog_bfl": part.get("catalog_bfl", 0),
              "source": part.get("source", ""), "diameter": part["diameter"],
              "curve": json.dumps(part["curve"]) if part.get("curve") else "", "curve_name": part.get("curve_name", "")}
    if part["kind"] == "MIRROR":
        if part.get("rfl"):
            common.update(mirror_form="PARABOLA", rfl=part["rfl"], off_axis=part["off_axis"])
        return add_component(scene, "MIRROR", part["name"], x, y, mirror_radius=part["radius"],
                             thickness=part.get("thickness", 6.0), **common)
    return add_component(scene, "LENS", part["name"], x, y, shape="STACK", surfaces=part["surfaces"],
                         length=part.get("length", 0.0), coated=part.get("coated", True), design_wl=part.get("design_wl", 587.6), **common)


def cursor(scene):
    mm = runtime.unit(scene)
    return tuple(round(v / mm / 25.0) * 25.0 for v in scene.cursor.location[:2])


def select(context, objs):
    for o in context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
        context.view_layer.objects.active = o
    runtime.mark()


class OPTICAL_OT_import_zmx(bpy.types.Operator, ImportHelper):
    bl_idname = "optical.import_zmx"
    bl_label = "Import lens file"
    bl_description = "Read a lens from any manufacturer's Zemax (.zmx) or CODE V (.seq) file, also inside a .zip, and show it for approval"

    filename_ext = ".zmx"
    filter_glob: StringProperty(default="*.zmx;*.ZMX;*.seq;*.SEQ;*.zip;*.ZIP", options={"HIDDEN"})

    def invoke(self, context, event):
        if self.filepath:                   # drag and drop into the window
            return self.execute(context)
        return ImportHelper.invoke(self, context, event)

    def execute(self, context):
        global pending
        try:
            data = zemax.load(self.filepath)
        except (OSError, zemax.ZemaxError) as err:
            self.report({"ERROR"}, T("Import failed: %s", err))
            return {"CANCELLED"}
        stem = os.path.splitext(os.path.basename(self.filepath))[0]
        data["name"] = (data["name"] or stem)[:60]
        data["source"] = os.path.basename(self.filepath)
        first = data["parts"][0]
        if first.get("file_rows") and all(r["model"] for r in first["file_rows"] if r["glass"]):
            rows = optics.from_dicts(first["file_rows"])
            size = first["diameter"], first.get("length", 0.0)
            if not optics.check_stack(rows, *size):
                try:
                    first["check"] = (optics.paraxial(rows, first["file_wl"])[1] if first["file_paraxial"] else
                                      optics.best_focus(rows, size[0], first["file_beam"], first["file_waves"], length=size[1]))
                except (ValueError, ZeroDivisionError):
                    pass
        pending = data
        mode = "EXEC_DEFAULT" if bpy.app.background else "INVOKE_DEFAULT"
        bpy.ops.optical.import_review(mode, name=data["name"], diameter=first["diameter"],
                                    catalog_efl=0.0, catalog_bfl=0.0)
        return {"FINISHED"}


class OPTICAL_OT_import_review(bpy.types.Operator):
    bl_idname = "optical.import_review"
    bl_label = "Check the imported values"
    bl_options = {"UNDO", "INTERNAL"}    # no REGISTER: redo would write to the library a second time

    name: StringProperty(name="Name")
    diameter: FloatProperty(name="Outer diameter (mm)", min=0.1, max=5000, precision=2,
                            description="Some files contain only the clear aperture; compare with the datasheet")
    coated: BoolProperty(name="Anti-reflection coating", default=True)
    catalog_efl: FloatProperty(name="Catalog EFL (mm)", precision=2,
                               description="Optional: effective focal length from the datasheet, compared with the calculation")
    catalog_bfl: FloatProperty(name="Catalog BFL (mm)", precision=2,
                               description="Optional: back focal length from the datasheet")
    to_library: BoolProperty(name="Also save to my library", default=True)

    def parts(self):
        out = []
        for i, p in enumerate(pending["parts"]):
            p = {**p, "name": self.name if len(pending["parts"]) == 1 else "%s-%d" % (self.name, i + 1),
                 "coated": self.coated, "design_wl": pending["design_wl"], "source": pending["source"]}
            if len(pending["parts"]) == 1:
                p.update(diameter=self.diameter, catalog_efl=self.catalog_efl, catalog_bfl=self.catalog_bfl)
            out.append(p)
        return out

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=580, confirm_text=T("Add"))

    def draw(self, context):
        lay = self.layout
        if pending is None:
            lay.label(translate=False, text=T("No file waiting"))
            return
        single = len(pending["parts"]) == 1
        lay.prop(self, "name")
        wl = pending["design_wl"]
        for part in self.parts():
            box = lay.box()
            if part["kind"] == "MIRROR":
                box.label(translate=False, text=T("Mirror: R = %s mm, diameter %.1f mm", tr("flat") if not part["radius"] else "%.2f" % part["radius"], part["diameter"]))
                continue
            grid = box.grid_flow(row_major=True, columns=4, even_columns=True, align=True)
            for h in (T("Surface"), T("R (mm)"), T("Thickness (mm)"), T("Next glass")):
                grid.label(translate=False, text=h)
            for i, s in enumerate(part["surfaces"], 1):
                last = i == len(part["surfaces"])
                grid.label(translate=False, text=str(i))
                kind = {"ASPH": "Aspheric", "CYL": "Cylindrical"}.get(s.get("form"))
                grid.label(translate=False, text=visual(("%.3f" % s["radius"] if s["radius"] else tr("flat")) + ("  " + tr(kind) if kind else "")))
                grid.label(translate=False, text="" if last else "%.3f" % s["thickness"])
                grid.label(translate=False, text=T("air") if last else s["glass"])
            f, b, errors = summary(part, wl)
            if f is not None:
                size = ("%.2f x %.2f" % (part["diameter"], part["length"]) if part.get("length")
                        else T("diameter %.2f", part["diameter"]))
                box.label(translate=False, text=T("Design wavelength: %.1f nm   %s mm", wl, size))
                compare(box, "EFL", f, part.get("catalog_efl"))
                compare(box, "BFL", b, part.get("catalog_bfl"))
                if part.get("check"):
                    got, want = part["check"], part["file_bfl"]
                    d = abs(got - want) / abs(want)
                    extra = len(part["file_rows"]) > len(part["surfaces"])
                    box.label(translate=False, text=T("%s: %.3f mm   manufacturer's file: %.3f mm   (difference %.2f%%)", T("Best focus (after the window)") if extra else T("Focus"), got, want, d * 100), icon="ERROR" if d > 0.005 else "CHECKMARK")
            for e in errors:
                box.label(translate=False, text=visual(e), icon="ERROR")
        if single:
            col = lay.column()
            col.prop(self, "diameter")
            if pending["parts"][0]["kind"] == "LENS":
                col.prop(self, "catalog_efl")
                col.prop(self, "catalog_bfl")
        for w in pending["warnings"]:
            lay.label(translate=False, text=visual(w), icon="INFO")
        lay.prop(self, "coated")
        lay.prop(self, "to_library")

    def execute(self, context):
        if pending is None:
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        x, y = cursor(context.scene)
        objs, saved = [], []
        for part in self.parts():
            thick = sum(s["thickness"] for s in part["surfaces"]) if part["kind"] == "LENS" else 0.0
            objs.append(add_part(context.scene, part, x + part["offset"] + (thick / 2 if pending["parts"][1:] else 0), y))
            if self.to_library:
                try:
                    saved.append(library.save(parts_dir(), part))
                except (OSError, ValueError) as err:
                    self.report({"WARNING"}, T("Could not save to library: %s", err))
        select(context, objs)
        if saved:
            self.report({"INFO"}, T("Saved to library: %s", ", ".join(saved)))
        return {"FINISHED"}


class OPTICAL_OT_import_agf(bpy.types.Operator, ImportHelper):
    bl_idname = "optical.import_agf"
    bl_label = "Import glass catalog"
    bl_description = "Permanently add the glasses from a manufacturer's .agf catalog"

    filename_ext = ".agf"
    filter_glob: StringProperty(default="*.agf;*.AGF", options={"HIDDEN"})

    def execute(self, context):
        try:
            with open(self.filepath, "rb") as fh:
                found, skipped = glasses.parse_agf(glasses.decode(fh.read(20_000_000)))
        except OSError as err:
            self.report({"ERROR"}, T("Could not read: %s", err))
            return {"CANCELLED"}
        new = {k: v for k, v in found.items() if k not in glasses.BUILTIN}
        if not found:
            self.report({"ERROR"}, T("No supported glass found in the file"))
            return {"CANCELLED"}
        glasses.GLASSES.update(new)
        try:
            os.makedirs(user_dir(), exist_ok=True)
            with open(glass_file(), "w", encoding="utf-8") as fh:
                json.dump({k: v for k, v in glasses.GLASSES.items() if k not in glasses.BUILTIN}, fh)
        except OSError as err:
            self.report({"WARNING"}, T("Added for this session but could not be saved: %s", err))
            return {"FINISHED"}
        self.report({"INFO"}, T("%d glasses added, %d skipped (unsupported formula)", len(new), skipped))
        return {"FINISHED"}


def _library_items(self, context):
    global _enum_cache
    rows = []
    for f, p in library.items(parts_dir()).items():
        forms = {s.get("form") for s in p.get("surfaces", ())}
        what = (T("Parabolic mirror") if p.get("rfl") else T("Mirror") if p["kind"] == "MIRROR" else T("Cylindrical lens") if "CYL" in forms
                else T("Aspheric lens") if "ASPH" in forms else T("Lens"))
        rows.append((f, p["name"], T("%s, diameter %.1f mm. %s", what, p["diameter"], p["source"])))
    _enum_cache = rows or [("", T("Library is empty"), "")]
    return _enum_cache


class OPTICAL_OT_library_add(bpy.types.Operator):
    bl_idname = "optical.library_add"
    bl_label = "Add from library"
    bl_description = "Add a saved part at the table hole nearest to the 3D cursor"
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "part"

    part: EnumProperty(name="Part", items=_library_items)

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        part = library.items(parts_dir()).get(self.part)
        if part is None:
            self.report({"WARNING"}, T("This part is not in the library"))
            return {"CANCELLED"}
        select(context, [add_part(context.scene, part, *cursor(context.scene))])
        return {"FINISHED"}


class OPTICAL_OT_library_delete(bpy.types.Operator):
    bl_idname = "optical.library_delete"
    bl_label = "Delete part from library"
    bl_description = "Delete the library file of the chosen part; parts in the scene are not affected"

    part: EnumProperty(name="Part", items=_library_items)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, confirm_text=T("Delete permanently"))

    def execute(self, context):
        if self.part not in library.items(parts_dir()):
            return {"CANCELLED"}
        os.remove(os.path.join(parts_dir(), self.part))
        return {"FINISHED"}


def part_from_object(obj):
    p = obj.optical
    base = {"name": obj.name, "diameter": p.diameter, "coated": p.coated, "source": p.source,
            "design_wl": p.design_wl, "catalog_efl": p.catalog_efl, "catalog_bfl": p.catalog_bfl}
    if runtime.curve_of(p):
        base.update(curve=json.loads(p.curve), curve_name=p.curve_name)
    if p.kind == "MIRROR":
        if p.mirror_form == "PARABOLA":
            base.update(rfl=p.rfl, off_axis=p.off_axis)
        return {**base, "kind": "MIRROR", "radius": p.mirror_radius, "thickness": p.thickness}
    if p.shape == "STACK":
        rows = []
        for s in p.surfaces:
            rows.append({"radius": s.radius, "thickness": s.thickness, "glass": s.glass, "model": s.model()})
            form = s.shape()
            if form:
                rows[-1].update(form=form[0], conic=form[1], coefs=list(form[2]))
        rows[-1].update(thickness=0.0, glass="", model=None)
        base["length"] = p.length
    else:
        R1, R2, ct, _ = p.lens_design()
        flat = lambda r: 0.0 if r in (optics.INF, -optics.INF) else r  # noqa: E731
        rows = [{"radius": flat(R1), "thickness": ct, "glass": p.glass, "model": glasses.GLASSES[p.glass]},
                {"radius": flat(R2), "thickness": 0.0, "glass": "", "model": None}]
    return {**base, "kind": "LENS", "surfaces": rows}


class OPTICAL_OT_library_save(bpy.types.Operator):
    bl_idname = "optical.library_save"
    bl_label = "Save selected to library"
    bl_description = "Add the selected lens or mirror to your personal library"

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.optical.kind in {"LENS", "MIRROR"}

    def execute(self, context):
        try:
            name = library.save(parts_dir(), part_from_object(context.object))
        except (OSError, ValueError) as err:
            self.report({"ERROR"}, T("Could not save: %s", err))
            return {"CANCELLED"}
        self.report({"INFO"}, T("Saved to library: %s", name))
        return {"FINISHED"}


class OPTICAL_OT_surface(bpy.types.Operator):
    bl_idname = "optical.surface"
    bl_label = "Add/remove surface"
    bl_description = "Add a surface at the end of the lens or remove the last one"
    bl_options = {"REGISTER", "UNDO"}

    remove: BoolProperty(options={"HIDDEN"})

    def execute(self, context):
        p = context.object.optical
        if self.remove:
            if len(p.surfaces) <= 2:
                return {"CANCELLED"}
            p.surfaces.remove(len(p.surfaces) - 1)
        else:
            if len(p.surfaces) >= 12:
                return {"CANCELLED"}
            last = p.surfaces[-1]
            last.thickness, last.glass = max(last.thickness, 2.0), last.glass or "SF5"
            p.surfaces.add()
        runtime.rebuild(context.object, context.scene)
        runtime.mark()
        return {"FINISHED"}


class OPTICAL_FH_zmx(bpy.types.FileHandler):
    bl_idname = "OPTICAL_FH_zmx"
    bl_label = "Lens file"
    bl_import_operator = "optical.import_zmx"
    bl_file_extensions = ".zmx;.seq;.zip"

    @classmethod
    def poll_drop(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D"


# --- measured curves ---------------------------------------------------------------------------------------

CURVE_KINDS = {"SOURCE": "S", "MIRROR": "R", "SPLITTER": "R", "LENS": "T", "PRISM": "T", "GRATING": "R"}
curves = None           # waiting for a choice (object name, file name, [(title, points, percent)])


def _curve_items(self, context):
    global _curve_cache
    rows = [(str(i), "%s  (%.0f-%.0f nm)" % (n[:60], p[0][0], p[-1][0]), "") for i, (n, p, _) in enumerate(curves[2])] if curves else []
    _curve_cache = rows or [("0", "-", "")]
    return _curve_cache


_curve_cache = []


def set_curve(obj, name, column, kind):
    """Attaches the curve to the component: a spectrum for sources, reflectance (R) or transmittance (T) for the others."""
    p = obj.optical
    title, points, percent = column
    points = [[round(w, 3), float("%.6g" % v)] for w, v in sources.thin(points)]
    p.curve_name = ("%s: %s" % (name, title))[:120]
    if p.kind == "SOURCE":
        p.spectrum = json.dumps(points)
    else:
        k = 0.01 if percent else 1.0
        p.curve = json.dumps([kind, [[w, round(min(max(v * k, 0.0), 1.0), 6)] for w, v in points]])
    runtime.mark()


class OPTICAL_OT_curve(bpy.types.Operator, ImportHelper):
    bl_idname = "optical.load_curve"
    bl_label = "Load measured curve"
    bl_description = ("Load the manufacturer's raw data for the selected component from a CSV, TXT or XLSX file: "
                      "spectrum of a source, reflectance of a mirror or splitter, efficiency of a grating, transmission of a lens or prism")

    filename_ext = ".csv"
    filter_glob: StringProperty(default="*.csv;*.CSV;*.txt;*.TXT;*.tsv;*.dat;*.xlsx;*.XLSX", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.optical.kind in CURVE_KINDS

    def invoke(self, context, event):
        if self.filepath:
            return self.execute(context)
        return ImportHelper.invoke(self, context, event)

    def execute(self, context):
        global curves
        try:
            with open(self.filepath, "rb") as fh:
                raw = fh.read(20_000_001)
            if len(raw) > 20_000_000:
                raise sources.CurveError(tr("File is too large"))
            found = sources.read_table(raw)
        except (OSError, ValueError) as err:
            self.report({"ERROR"}, T("Import failed: %s", err))
            return {"CANCELLED"}
        obj = context.object
        curves = obj.name, os.path.basename(self.filepath), found
        kind = CURVE_KINDS[obj.optical.kind]
        if obj.optical.kind in ("SPLITTER", "LENS", "PRISM"):     # lens coatings are mostly given as reflectance
            title = found[0][0].strip().lower()
            if "refl" in title or title.startswith(("r%", "r ", "%r")):
                kind = "R"
            elif "tran" in title or title.startswith(("t%", "t ", "%t")):
                kind = "T"
        ask = not bpy.app.background and (len(found) > 1 or obj.optical.kind != "SOURCE")
        bpy.ops.optical.pick_curve("INVOKE_DEFAULT" if ask else "EXEC_DEFAULT", kind=kind if kind != "S" else "R")
        return {"FINISHED"}


class OPTICAL_OT_curve_pick(bpy.types.Operator):
    bl_idname = "optical.pick_curve"
    bl_label = "Choose the data"
    bl_options = {"UNDO", "INTERNAL"}

    column: EnumProperty(name="Column", items=_curve_items)
    kind: EnumProperty(name="Meaning", items=[
        ("R", "Reflectance", "Part of the light that is reflected; for lenses and prisms, at each glass surface"),
        ("T", "Transmission", "Part of the light that passes through the whole component")])

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        self.layout.prop(self, "column")
        obj = bpy.data.objects.get(curves[0]) if curves else None
        if obj and obj.optical.kind != "SOURCE":
            self.layout.row().prop(self, "kind", expand=True)

    def execute(self, context):
        obj = bpy.data.objects.get(curves[0]) if curves else None
        if obj is None:
            return {"CANCELLED"}
        set_curve(obj, curves[1], curves[2][int(self.column or 0)], self.kind)
        return {"FINISHED"}


class OPTICAL_OT_curve_clear(bpy.types.Operator):
    bl_idname = "optical.clear_curve"
    bl_label = "Remove measured curve"
    bl_description = "Use the entered values again instead of the measured curve"
    bl_options = {"UNDO"}

    def execute(self, context):
        p = context.object.optical
        p.curve = p.spectrum = p.curve_name = ""
        return {"FINISHED"}


class OPTICAL_FH_curve(bpy.types.FileHandler):
    bl_idname = "OPTICAL_FH_curve"
    bl_label = "Measured optical data"
    bl_import_operator = "optical.load_curve"
    bl_file_extensions = ".csv;.xlsx;.txt"

    @classmethod
    def poll_drop(cls, context):
        return (context.area is not None and context.area.type == "VIEW_3D"
                and context.object is not None and context.object.optical.kind in CURVE_KINDS)


def draw_curve(col, p):
    """The curve row in the panel."""
    if p.spectrum or p.curve:
        row = col.row(align=True)
        row.label(translate=False, text=p.curve_name or "-", icon="FCURVE")
        row.operator("optical.clear_curve", text="", icon="X")
        if p.spectrum:
            waves = runtime.wavelengths(p)
            col.label(translate=False, text=T("Spectrum: %.0f to %.0f nm", waves[0], waves[-1]))
        else:
            kind, points = runtime.curve_of(p) or ("R", [(0, 0), (1, 0)])
            wl = p.design_wl if p.kind == "LENS" else 632.8
            name = tr("Efficiency") if p.kind == "GRATING" else tr("Reflectance") if kind == "R" else tr("Transmission")
            col.label(translate=False, text=T("%s at %.1f nm: %.2f%%", name, wl, 100 * sources.value(points, wl)))
    else:
        col.operator("optical.load_curve", translate=False, icon="FCURVE",
                     text=T("Load spectrum") if p.kind == "SOURCE" else T("Load efficiency data") if p.kind == "GRATING" else T("Load coating data"))


# --- manual entry from a datasheet --------------------------------------------------------------------------

def _glass_names(self, context, text):
    text = text.upper()
    return sorted((g for g in glasses.GLASSES if text in g), key=lambda g: (not g.startswith(text), g))


def _mm(name, default, lo=0.0, hi=5000.0, desc="", precision=3):
    return FloatProperty(name=name, default=default, min=lo, max=hi, description=desc, precision=precision)


def _glass_field(name, default):
    return StringProperty(name=name, default=default, search=_glass_names,
                          description="Glass name from the datasheet, for example N-BK7, S-LAH64 or H-K9L")


_R = "Positive if the center is on the side the light travels to, 0: flat"


class OPTICAL_OT_datasheet(bpy.types.Operator):
    bl_idname = "optical.datasheet"
    bl_label = "Enter datasheet values"
    bl_description = "Build a component from the numbers printed in any manufacturer's datasheet, without a design file"
    bl_options = {"UNDO"}

    name: StringProperty(name="Name", description="Manufacturer and part number")
    kind: EnumProperty(name="Type", items=[("LENS", "Lens", ""), ("CYL", "Cylindrical lens", ""), ("MIRROR", "Mirror", "")])
    count: IntProperty(name="Number of glasses", default=1, min=1, max=3, description="1: single lens, 2: achromatic doublet, 3: triplet")
    diameter: _mm("Outer diameter (mm)", 25.4, 0.1)
    r1: _mm("R1 (mm)", 51.68, -1e7, 1e7, _R)
    r2: _mm("R2 (mm)", 0, -1e7, 1e7, _R)
    r3: _mm("R3 (mm)", 0, -1e7, 1e7, _R)
    r4: _mm("R4 (mm)", 0, -1e7, 1e7, _R)
    t1: _mm("Thickness 1 (mm)", 5, 0.01)
    t2: _mm("Thickness 2 (mm)", 2.5, 0.01)
    t3: _mm("Thickness 3 (mm)", 2.5, 0.01)
    glass1: _glass_field("Glass 1", "N-BK7")
    glass2: _glass_field("Glass 2", "N-SF5")
    glass3: _glass_field("Glass 3", "N-BK7")
    design_wl: _mm("Design wavelength (nm)", 587.6, 250, 2300, "Wavelength at which the focal length is defined", 1)
    catalog_efl: _mm("Catalog EFL (mm)", 0, -1e6, 1e6, "Effective focal length from the datasheet; 0: none", 2)
    catalog_bfl: _mm("Catalog BFL (mm)", 0, -1e6, 1e6, "Back focal length from the datasheet; 0: none", 2)
    coated: BoolProperty(name="Anti-reflection coating", default=True)
    to_library: BoolProperty(name="Also save to my library", default=True)

    def part(self):
        base = {"name": self.name.strip() or tr("Part"), "diameter": self.diameter, "coated": self.coated,
                "design_wl": self.design_wl, "source": tr("Datasheet"),
                "catalog_efl": self.catalog_efl, "catalog_bfl": self.catalog_bfl}
        if self.kind == "MIRROR":
            return {**base, "kind": "MIRROR", "radius": self.r1, "thickness": self.t1}
        rows = []
        for i in range(1, self.count + 2):
            last = i > self.count
            name = "" if last else getattr(self, "glass%d" % i).strip().upper()
            known = glasses.find(name) or glasses.equivalent(name) if name else None
            rows.append({"radius": getattr(self, "r%d" % i), "thickness": 0.0 if last else getattr(self, "t%d" % i),
                         "glass": known or name, "model": list(glasses.GLASSES[known]) if known else None})
            if self.kind == "CYL" and rows[-1]["radius"]:
                rows[-1]["form"] = "CYL"
        return {**base, "kind": "LENS", "surfaces": rows}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420, confirm_text=T("Add"))

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "name")
        col.row().prop(self, "kind", expand=True)
        col.prop(self, "diameter")
        if self.kind == "MIRROR":
            col.prop(self, "r1")
            col.prop(self, "t1", translate=False, text=T("Thickness (mm)"))
            col.label(translate=False, text=T("0: flat, positive: concave (f = R/2), negative: convex"), icon="INFO")
        else:
            col.prop(self, "count")
            for i in range(1, self.count + 2):
                col.prop(self, "r%d" % i)
                if i <= self.count:
                    row = col.row(align=True)
                    row.prop(self, "t%d" % i)
                    row.prop(self, "glass%d" % i, text="")
            for n in ("design_wl", "catalog_efl", "catalog_bfl", "coated"):
                col.prop(self, n)
            part = self.part()
            f, b, errors = summary(part, self.design_wl)
            if f is not None:
                compare(col, "EFL", f, self.catalog_efl)
                compare(col, "BFL", b, self.catalog_bfl)
            for e in errors:
                col.label(translate=False, text=visual(e), icon="ERROR")
        col.prop(self, "to_library")

    def execute(self, context):
        part = self.part()
        if part["kind"] == "LENS":
            f, _b, errors = summary(part, self.design_wl)
            if errors or f is None:
                self.report({"ERROR"}, visual(errors[0]) if errors else T("Invalid values"))
                return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        select(context, [add_part(context.scene, part, *cursor(context.scene))])
        if self.to_library:
            try:
                self.report({"INFO"}, T("Saved to library: %s", library.save(parts_dir(), part)))
            except (OSError, ValueError) as err:
                self.report({"WARNING"}, T("Could not save to library: %s", err))
        return {"FINISHED"}


class OPTICAL_PT_catalog(bpy.types.Panel):
    bl_label = "Catalog and library"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Optics"
    bl_order = 1

    def draw(self, context):
        col = self.layout.column(align=True)
        col.operator("optical.import_zmx", translate=False, text=T("Import lens file"), icon="IMPORT")
        col.operator("optical.datasheet", icon="TEXT")
        col.operator("optical.import_agf", translate=False, text=T("Import glass catalog (.agf)"), icon="MATERIAL")
        col = self.layout.column(align=True)
        col.operator("optical.library_add", icon="ASSET_MANAGER")
        col.operator("optical.library_save", icon="FILE_TICK")
        col.operator("optical.library_delete", translate=False, text=T("Delete from library"), icon="TRASH")


CLASSES = (OPTICAL_OT_import_zmx, OPTICAL_OT_import_review, OPTICAL_OT_import_agf, OPTICAL_OT_library_add,
           OPTICAL_OT_library_delete, OPTICAL_OT_library_save, OPTICAL_OT_surface, OPTICAL_FH_zmx,
           OPTICAL_OT_curve, OPTICAL_OT_curve_pick, OPTICAL_OT_curve_clear, OPTICAL_FH_curve, OPTICAL_OT_datasheet, OPTICAL_PT_catalog)
