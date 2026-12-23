"""Reads lens and mirror data from a Zemax .zmx file. Does not depend on Blender.

Reads spherical, flat, conic, even aspheric and cylindrical surfaces. Geometry it cannot read is rejected, never silently approximated.
"""
import io
import math
import zipfile

from . import glasses
from .i18n import tr


class ZemaxError(ValueError):
    pass


UNITS = {"MM": 1.0, "CM": 10.0, "METER": 1000.0, "M": 1000.0, "IN": 25.4, "INCH": 25.4}
TYPES = {"ODDASPHE": "odd asphere", "XASPHERE": "extended asphere", "TOROIDAL": "toroidal",
         "BICONICX": "cylindrical/toroidal", "COORDBRK": "tilted/decentered", "DGRATING": "diffraction grating",
         "BINARY_2": "diffractive", "PARAXIAL": "ideal (paraxial)"}


def _num(s):
    if s.upper().startswith("INF"):
        return math.inf
    return float(s)


def _surfaces(text):
    head = {"unit": 1.0, "name": "", "waves": [], "weights": [], "primary": 1,
            "count": 0, "beam": 0.0}
    surfs, cur = [], None
    for lineno, line in enumerate(text.splitlines(), 1):
        w = line.split()
        if not w:
            continue
        key, a = w[0].upper(), w[1:]
        try:
            if key == "SURF":
                cur = {"type": "STANDARD", "curv": 0.0, "disz": 0.0, "glass": None, "semi": 0.0,
                       "conic": 0.0, "parm": {}, "xdat": 0, "rect": None, "comm": "", "no": int(a[0])}
                surfs.append(cur)
            elif cur is None:
                if key == "UNIT":
                    if a[0].upper() not in UNITS:
                        raise ZemaxError(tr("Unknown length unit: %s", a[0]))
                    head["unit"] = UNITS[a[0].upper()]
                elif key == "NAME":
                    head["name"] = line.split(None, 1)[1].strip().strip('"').strip()
                elif key == "WAVM":
                    head["waves"].append(_num(a[1]) * 1e3)
                    head["weights"].append(_num(a[2]) if len(a) > 2 else 1.0)
                elif key == "FTYP" and len(a) > 3:
                    head["count"] = int(a[3])          # number of active wavelengths in the list
                elif key == "ENPD":
                    head["beam"] = _num(a[0])
                elif key == "WAVL" and not head["waves"]:
                    head["waves"] = [_num(v) * 1e3 for v in a]
                elif key == "PWAV":
                    head["primary"] = int(a[0])
            elif key == "COMM":
                cur["comm"] = " ".join(a).strip('"').strip()
            elif key == "TYPE":
                cur["type"] = a[0].upper()
            elif key == "CURV":
                cur["curv"] = _num(a[0])
            elif key == "DISZ":
                cur["disz"] = _num(a[0])
            elif key == "CONI":
                cur["conic"] = _num(a[0])
            elif key == "PARM" and _num(a[1]) != 0.0:
                cur["parm"][int(a[0])] = _num(a[1])
            elif key == "XDAT" and int(a[0]) == 1:
                cur["xdat"] = _num(a[1])               # number of extra (Zernike) terms of a toroidal surface
            elif key == "SQAP":
                cur["rect"] = (_num(a[0]), _num(a[1]))
            elif key in ("DIAM", "MEMA"):
                v = _num(a[0])
                if math.isfinite(v):
                    cur["semi"] = max(cur["semi"], v)
            elif key == "GLAS":
                nd, vd = (_num(a[3]) if len(a) > 3 else 0.0), (_num(a[4]) if len(a) > 4 else 0.0)
                if (nd, vd) == (1.5, 40.0) and a[1] != "1":
                    nd = vd = 0.0                      # Zemax placeholder, not the value of the glass
                cur["glass"] = (a[0].upper(), nd, vd)
        except ZemaxError:
            raise
        except (ValueError, IndexError):
            if key in ("SURF", "CURV", "DISZ", "GLAS", "UNIT", "CONI", "TYPE", "DIAM", "PARM", "XDAT", "SQAP"):
                raise ZemaxError(tr("Line %d could not be read: %s", lineno, line.strip()[:60]))
    return head, surfs


def _shape(s, k):
    """Fields {'form', 'conic', 'coefs'} of the surface (empty for spherical and flat ones); k: unit -> mm."""
    kind, parm = s["type"], s["parm"]
    if kind == "STANDARD":
        form, terms = "ASPH", {}
    elif kind == "EVENASPH" and all(1 <= i <= 8 for i in parm):
        form, terms = "ASPH", parm                                   # PARM i -> r^(2i)
    elif kind == "TOROIDAL" and s["xdat"] == 0 and 1 not in parm and all(2 <= i <= 8 for i in parm):
        form, terms = "CYL", {i - 1: v for i, v in parm.items()}     # PARM 1: radius of rotation, then y^2, y^4...
    else:
        raise ZemaxError(tr("Surface %d is %s; this surface type is not supported yet", s["no"], tr(TYPES.get(kind, kind))))
    coefs = [terms.get(i, 0.0) * k ** (1 - 2 * i) for i in range(1, max(terms, default=0) + 1)]
    if (form == "CYL" and s["curv"]) or (s["conic"] and s["curv"]) or coefs:
        return {"form": form, "conic": s["conic"] if s["curv"] else 0.0, "coefs": coefs}
    return {}


def _check(s):
    if _shape(s, 1.0):
        raise ZemaxError(tr("Surface %d is an aspheric or cylindrical mirror; not supported yet", s["no"]))


def _window(part):
    return part["kind"] == "LENS" and all(not s["radius"] and "form" not in s for s in part["surfaces"])


def parse(text):
    head, surfs = _surfaces(text)
    head["paraxial"] = any(line.split()[:1] in (["MAZH"], ["PZUP"]) for line in text.splitlines() if line.strip())
    return build(head, surfs)


def build(head, surfs):
    """Returns {'name', 'design_wl', 'parts', 'warnings'}. Lengths in mm, R=0 is a flat surface."""
    if not surfs:
        raise ZemaxError(tr("This file has no lens surface data"))
    k, warnings, parts = head["unit"], [], []
    z, i = 0.0, 0
    started = False
    gaps = []                   # air gap behind each lens

    def radius(s):
        return k / s["curv"] if s["curv"] else 0.0

    while i < len(surfs):
        s = surfs[i]
        if s["glass"] is None:
            if s["type"] == "COORDBRK":
                _shape(s, k)
            if started and math.isfinite(s["disz"]):
                z += s["disz"] * k
            i += 1
            continue
        if s["glass"][0] == "MIRROR":
            _check(s)
            parts.append({"kind": "MIRROR", "radius": -radius(s), "diameter": 2 * s["semi"] * k, "offset": z})
            if any(q["glass"] for q in surfs[i + 1:]):
                warnings.append(tr("Parts after the mirror were skipped"))
            break
        # Glasses in contact become one part; the first surface without glass is the back face.
        run = []
        while i < len(surfs) and surfs[i]["glass"] and surfs[i]["glass"][0] != "MIRROR":
            run.append(surfs[i])
            i += 1
        if i == len(surfs) or surfs[i]["glass"]:
            raise ZemaxError(tr("The last glass is not followed by air; this layout is not supported"))
        run.append(surfs[i])
        out, semi = [], 0.0
        for n, q in enumerate(run):
            semi = max(semi, q["semi"])
            row = {"radius": radius(q), "thickness": 0.0, "glass": "", "model": None, **_shape(q, k)}
            if n < len(run) - 1:
                t = q["disz"] * k
                if not (math.isfinite(t) and t > 0.0):
                    raise ZemaxError(tr("Surface %d: invalid glass thickness", q["no"]))
                name, nd, vd = q["glass"]
                row["thickness"] = t
                known = glasses.find(name) or glasses.equivalent(name)
                if known and not glasses.find(name):
                    warnings.append(tr("Glass %s is an old name; its equivalent %s is used", name, known))
                if known:
                    row["glass"], row["model"] = known, list(glasses.GLASSES[known])
                else:
                    row["glass"] = "MODEL" if name.startswith("___") else name
                    row["model"] = glasses.valid_model(["NDVD", nd, vd]) if nd > 1.0 else None
                    if row["model"]:
                        warnings.append(tr("%s is not in the catalog; approximated from nd and Vd in the file", row["glass"]))
                    else:
                        warnings.append(tr("Glass %s is unknown; add its AGF catalog first", row["glass"]))
            out.append(row)
        if semi <= 0.0:
            semi = 12.7 / k
            warnings.append(tr("No diameter in the file; 25.4 mm assumed"))
        parts.append({"kind": "LENS", "surfaces": out, "diameter": 2 * semi * k, "offset": z})
        rect = next((q["rect"] for q in run if q["rect"]), None)
        if rect:
            parts[-1].update(diameter=2 * rect[1] * k, length=2 * rect[0] * k)   # Zemax Y -> local Y, X -> local Z
        gaps.append(run[-1]["disz"] * k)
        started = True
        z += sum(r["thickness"] for r in out)
        if math.isfinite(run[-1]["disz"]):
            z += run[-1]["disz"] * k
        i += 1
    if not parts:
        raise ZemaxError(tr("No lens or mirror found in the file"))
    waves = [w for w in head["waves"] if 100 < w < 20000]
    # Manufacturers write the part number in the comment of the first glass surface; NAME is often a long description.
    comm = next((s["comm"] for s in surfs if s["glass"]), "")
    p = head["primary"] - 1
    wl = waves[p] if 0 <= p < len(waves) else (waves[0] if waves else 587.6)
    last = max((n for n, s in enumerate(surfs) if s["glass"]), default=0) + 1
    if (all(p["kind"] == "LENS" for p in parts) and math.isinf(surfs[0]["disz"]) and head["beam"] > 0
            and head["waves"] and all(math.isfinite(g) and g for g in gaps) and all(g > 0 for g in gaps[:-1])
            and not any(s["disz"] for s in surfs[last + 1:])):
        # For comparison with the manufacturer's own focal length: all glasses of the file in a row
        rows = []
        for q, gap in zip(parts, gaps):
            rows += [dict(s) for s in q["surfaces"]]
            rows[-1]["thickness"] = gap
        rows[-1]["thickness"] = 0.0
        n = head["count"] or 1
        weights = head["weights"] or [1.0] * len(head["waves"])
        parts[0].update(file_bfl=gaps[-1], file_rows=rows, file_beam=head["beam"] * k,
                        file_paraxial=head.get("paraxial", False), file_wl=wl,
                        file_waves=list(zip(head["waves"][:n], weights[:n])))
    if len(parts) > 1 and not _window(parts[0]) and all(_window(q) for q in parts[1:]):
        # Files of molded lenses also contain the window of the laser diode; it is not part of the product.
        warnings.append(tr("Separate flat window in the file (%s) was skipped", ", ".join(
            "%.2f mm %s" % (q["surfaces"][0]["thickness"], q["surfaces"][0]["glass"]) for q in parts[1:])))
        parts = parts[:1]
    return {"name": comm or head["name"], "design_wl": wl, "parts": parts, "warnings": list(dict.fromkeys(warnings))}


LIMIT = 5_000_000


def load(path):
    """Zemax .zmx, CODE V .seq or a .zip that contains one of them."""
    from . import codev
    with open(path, "rb") as fh:
        raw = fh.read(LIMIT * 4 + 1)
    name, extra = path, 0
    if raw[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                found = sorted((i for i in z.infolist() if i.filename.lower().endswith((".zmx", ".seq"))
                                and not i.filename.startswith("__MACOSX")),
                               key=lambda i: (i.filename.lower().endswith(".seq"), i.filename))
                if not found:
                    raise ZemaxError(tr("The archive contains no .zmx or .seq file"))
                if found[0].file_size > LIMIT:
                    raise ZemaxError(tr("File is too large"))
                name, raw = found[0].filename, z.read(found[0])
                extra = len({i.filename.rsplit(".", 1)[0] for i in found}) - 1
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, OSError):
            raise ZemaxError(tr("The archive could not be opened"))
    if path.lower().endswith(".zar") or raw[:2] in (b"\xea\x00", b"\xec\x03"):
        raise ZemaxError(tr("This is a Zemax archive (.zar); download the .zmx or .seq file instead"))
    if len(raw) > LIMIT:
        raise ZemaxError(tr("File is too large"))
    text = glasses.decode(raw)
    data = codev.parse(text) if name.lower().endswith(".seq") else parse(text)
    if extra > 0:
        data["warnings"].append(tr("The archive has %d more lens files; only %s was read", extra, name.rsplit("/", 1)[-1]))
    return data
