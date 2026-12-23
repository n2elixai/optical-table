"""Personal parts library: one JSON file per part. Does not depend on Blender."""
import json
import math
import os
import re

from . import glasses
from .i18n import tr

# 2: aspheric/cylindrical surfaces and rectangular lenses; 3: parabolic mirrors. Old versions must not misread these.
FORMAT = 3


def _number(v, lo=-1e7, hi=1e7):
    v = float(v)
    if not (math.isfinite(v) and lo <= v <= hi):
        raise ValueError("number out of range")
    return v


def clean(part):
    """Checks a part that comes from a file; ValueError if it is damaged."""
    try:
        if part["format"] not in (1, 2, FORMAT):
            raise ValueError("unknown version")
        out = {"format": 1, "name": str(part["name"])[:60].strip() or tr("Part"), "kind": part["kind"],
               "diameter": _number(part["diameter"], 0.1, 5000),
               "design_wl": _number(part.get("design_wl", 587.6), 100, 20000),
               "catalog_efl": _number(part.get("catalog_efl", 0)), "catalog_bfl": _number(part.get("catalog_bfl", 0)),
               "coated": bool(part.get("coated", True)), "source": str(part.get("source", ""))[:300]}
        if part.get("curve"):
            kind, points = part["curve"]
            if kind not in ("R", "T") or not 2 <= len(points) <= 2000:
                raise ValueError("curve")
            out["curve"] = [kind, [[_number(w, 1, 1e5), _number(v, 0, 1)] for w, v in points]]
            out["curve_name"] = str(part.get("curve_name", ""))[:120]
        if part["kind"] == "MIRROR":
            out["radius"] = _number(part["radius"])
            out["thickness"] = _number(part.get("thickness", 6.0), 0.1, 1000)
            if part.get("rfl"):
                out["rfl"], out["off_axis"] = _number(part["rfl"], 1, 1e5), _number(part.get("off_axis", 90), 0, 120)
                out["format"] = 3
            return out
        if part["kind"] != "LENS" or not 2 <= len(part["surfaces"]) <= 12:
            raise ValueError("type")
        out["surfaces"] = []
        if part.get("length"):
            out["length"], out["format"] = _number(part["length"], 0.1, 5000), 2
        for s in part["surfaces"]:
            model = s.get("model")
            out["surfaces"].append({"radius": _number(s["radius"]), "thickness": _number(s["thickness"], 0, 5000),
                                    "glass": str(s.get("glass", ""))[:40],
                                    "model": glasses.valid_model(model) if model else None})
            if s.get("form", "SPHERE") != "SPHERE":
                if s["form"] not in ("ASPH", "CYL") or len(s.get("coefs", ())) > 10:
                    raise ValueError("surface form")
                out["surfaces"][-1].update(form=s["form"], conic=_number(s.get("conic", 0)),
                                           coefs=[_number(c) for c in s.get("coefs", ())])
                out["format"] = 2
        return out
    except (KeyError, TypeError, AttributeError, ValueError) as err:
        raise ValueError(tr("Invalid part file (%s)", err))


def slug(name):
    return re.sub(r"[^\w.-]+", "_", name).strip("._") or "part"


def save(folder, part):
    """Never overwrites an existing part; adds a number to the name if needed. Returns the saved name."""
    os.makedirs(folder, exist_ok=True)
    part = clean({**part, "format": FORMAT})
    base, n = part["name"], 1
    while True:
        path = os.path.join(folder, slug(part["name"]) + ".json")
        try:
            with open(path, "x", encoding="utf-8") as fh:
                json.dump(part, fh, ensure_ascii=False, indent=1)
            return part["name"]
        except FileExistsError:
            n += 1
            part["name"] = "%s (%d)" % (base, n)


def items(folder):
    """{file name: part}; damaged files are skipped."""
    out = {}
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder), key=str.lower):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(folder, f), encoding="utf-8") as fh:
                        out[f] = clean(json.load(fh))
                except (OSError, ValueError):
                    pass
    return out
