"""Reads surfaces from a CODE V .seq file and converts them to the surface format of zemax.py. Does not depend on Blender.

Supported: spherical, flat, conic, even aspheric and cylindrical surfaces curved along Y. Unknown surface
types are rejected.
"""
import math
import re

from . import glasses
from .i18n import tr
from .zemax import ZemaxError, build

UNITS = {"M": 1.0, "C": 10.0, "I": 25.4}
MIRRORS = {"REFL", "REFLECT", "MIRROR"}
TERMS = "ABCDEFGHJ"                                  # r^4, r^6, ...
# Commands that take a surface out of the supported types
REJECT = {"XTO": "cylindrical/toroidal", "AAS": "cylindrical/toroidal", "SPS": "extended asphere", "ODD": "odd asphere",
          "GRT": "diffraction grating", "DIF": "diffractive", "HOE": "diffractive", "DOE": "diffractive",
          "KFM": "diffractive", "MOD": "ideal (paraxial)", "SPL": "extended asphere"}
TILTS = {"XDE", "YDE", "ZDE", "ADE", "BDE", "CDE"}


def _commands(text):
    """(line number, words): '!' comment, ';' separator, '&' line continuation, quoted text is one word."""
    pending, start = "", 0
    for no, line in enumerate(text.splitlines(), 1):
        out, quote = "", None
        for ch in line:
            if quote:
                quote = None if ch == quote else quote
            elif ch in "'\"":
                quote = ch
            elif ch == "!":
                break
            out += "\n" if ch == ";" and not quote else ch
        start = start or no
        if out.rstrip().endswith("&"):
            pending += out.rstrip()[:-1] + " "
            continue
        for part in (pending + out).split("\n"):
            words = [a or b or c for a, b, c in re.findall(r"'([^']*)'|\"([^\"]*)\"|(\S+)", part)]
            if words:
                yield start, words
        pending, start = "", 0


def _glass(word):
    """Glass name or nd:Vd code (517642, 517.642, 1.5168:64.2) -> (name, nd, Vd)."""
    m = re.fullmatch(r"(\d{3})\.?(\d{3})", word)
    if m:
        return word, 1.0 + int(m[1]) / 1000.0, int(m[2]) / 10.0
    m = re.fullmatch(r"(\d\.\d+):(\d+\.?\d*)", word)
    if m:
        return word, float(m[1]), float(m[2])
    return glasses.find(word.rsplit("_", 1)[0]) or word.upper(), 0.0, 0.0


def parse(text):
    head = {"unit": 1.0, "name": "", "waves": [], "weights": [], "primary": 1, "count": 0, "beam": 0.0}
    surfs, cur, radius_mode = [], None, True

    def curvature(v):
        if not radius_mode:
            return v
        return 0.0 if v == 0.0 or abs(v) >= 1e10 else 1.0 / v

    for no, w in _commands(text):
        key, a = w[0].upper(), w[1:]
        num = lambda i=0: float(a[i])  # noqa: E731
        try:
            if key in ("SO", "S", "SI") or re.fullmatch(r"S\d+", key) and a and re.match(r"[-+.\d]", a[0]):
                cur = {"type": "STANDARD", "curv": curvature(num()) if a else 0.0, "disz": 0.0, "glass": None,
                       "semi": 0.0, "conic": 0.0, "parm": {}, "xdat": 0, "rect": None, "comm": "", "no": len(surfs),
                       "cyl": False, "half": [0.0, 0.0]}
                if len(a) > 1:
                    cur["disz"] = math.inf if abs(num(1)) >= 1e10 else num(1)
                for word in a[2:]:
                    if word.upper() in MIRRORS:
                        cur["glass"] = ("MIRROR", 0.0, 0.0)
                    elif cur["glass"] is None and word.upper() not in ("AIR", "REFR"):
                        cur["glass"] = _glass(word)
                surfs.append(cur)
            elif key == "RDM":
                radius_mode = not (a and a[0].upper() in ("N", "NO"))
            elif key == "CUM":
                radius_mode = bool(a and a[0].upper() in ("N", "NO"))
            elif cur is None:
                if key == "DIM":
                    if a[0].upper()[:1] not in UNITS:
                        raise ZemaxError(tr("Unknown length unit: %s", a[0]))
                    head["unit"] = UNITS[a[0].upper()[:1]]
                elif key == "TITLE" or key == "TIT":
                    head["name"] = " ".join(a).strip()
                elif key == "EPD":
                    head["beam"] = num()
                elif key == "WL":
                    head["waves"] = [float(v) for v in a]
                elif key == "WTW":
                    head["weights"] = [float(v) for v in a]
                elif key == "REF":
                    head["primary"] = int(a[0])
            elif key in REJECT:
                cur["type"] = REJECT[key]
            elif key in TILTS:
                if num() != 0.0:
                    cur["type"] = "COORDBRK"
            elif key == "PIM":
                head["paraxial"] = True
            elif key == "SLB":
                cur["comm"] = a[0] if a else ""
            elif key in ("RDY", "CUY"):
                cur["curv"] = num() if key == "CUY" else (0.0 if num() == 0.0 or abs(num()) >= 1e10 else 1.0 / num())
            elif key == "THI":
                cur["disz"] = math.inf if abs(num()) >= 1e10 else num()
            elif key in ("GLA", "GL1"):
                cur["glass"] = None if a[0].upper() == "AIR" else _glass(a[0])
            elif key == "RMD":
                if a[0].upper() in MIRRORS:
                    cur["glass"] = ("MIRROR", 0.0, 0.0)
            elif key in ("CYL", "YTO"):
                cur["cyl"] = True
            elif key in ("CUX", "RDX"):
                x = num() if key == "CUX" else (0.0 if num() == 0.0 or abs(num()) >= 1e10 else 1.0 / num())
                if x:
                    cur["type"] = "cylindrical/toroidal"
            elif key == "K":
                cur["conic"] = num()
            elif len(key) == 1 and key in TERMS:
                if num() != 0.0:
                    cur["parm"][TERMS.index(key) + 2] = num()
            elif key in ("CIR", "REX", "REY"):
                if a[0].upper() in ("OBS", "HOL"):
                    continue
                v = float(a[-1])
                if key == "CIR":
                    cur["semi"] = max(cur["semi"], v)
                else:
                    cur["half"][key == "REY"] = max(cur["half"][key == "REY"], v)
        except ZemaxError:
            raise
        except (ValueError, IndexError):
            if key in ("SO", "S", "SI", "RDY", "CUY", "THI", "GLA", "DIM", "K", "CIR", "REX", "REY", "CUX", "RDX") or (len(key) == 1 and key in TERMS):
                raise ZemaxError(tr("Line %d could not be read: %s", no, " ".join(w)[:60]))
    for s in surfs:
        if s["cyl"]:
            if s["type"] == "STANDARD":
                s["type"] = "TOROIDAL"
                s["parm"] = {i + 1: v for i, v in s["parm"].items()}
        elif s["parm"] and s["type"] == "STANDARD":
            s["type"] = "EVENASPH"
        if all(s["half"]):
            s["rect"] = tuple(s["half"])
            s["semi"] = s["semi"] or max(s["half"])
    if surfs:
        surfs[0]["disz"] = math.inf if abs(surfs[0]["disz"]) >= 1e10 else surfs[0]["disz"]
    head["count"] = len(head["waves"])
    head["waves"] = head["waves"] or [587.6]
    head["weights"] += [1.0] * (len(head["waves"]) - len(head["weights"]))
    return build(head, surfs)
