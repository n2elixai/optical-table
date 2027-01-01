"""Glass catalog: built-in glasses, AGF reader and refractive index. Does not depend on Blender.

A glass model is a list that can be written to JSON:
  ["SELLMEIER", K1, L1, K2, L2, ...]   n² = 1 + Σ K λ²/(λ² - L)
  ["SCHOTT", a0..a5]                   n² = a0 + a1λ² + a2λ⁻² + a3λ⁻⁴ + a4λ⁻⁶ + a5λ⁻⁸
  ["POLY", c0, c1, p1, c2, p2, ...]   n² = c0 + Σ c λ^p
  ["NDVD", nd, Vd]                     approximate: n = A + B/λ², visible range only
λ in micrometers.
"""
import json
import math
import os
import re

from .i18n import tr

LD, LF, LC = 0.5875618, 0.4861327, 0.6562725

# name: ((B1, B2, B3), (C1, C2, C3)), µm². Values from the SCHOTT catalog; the tests check nd and Vd.
GLASSES = {
    "N-BK7": ((1.03961212, 0.231792344, 1.01046945), (0.00600069867, 0.0200179144, 103.560653)),
    "FUSED_SILICA": ((0.6961663, 0.4079426, 0.8974794),
                     (0.0684043 ** 2, 0.1162414 ** 2, 9.896161 ** 2)),
    "N-SF11": ((1.73759695, 0.313747346, 1.89878101), (0.013188707, 0.0623068142, 155.23629)),
    "N-BAF10": ((1.5851495, 0.143559385, 1.08521269), (0.00926681282, 0.0424489805, 105.613573)),
    "CAF2": ((0.5675888, 0.4710914, 3.8484723),
             (0.050263605 ** 2, 0.1003909 ** 2, 34.649040 ** 2)),
    "N-SF5": ((1.52481889, 0.187085527, 1.42729015), (0.011254756, 0.0588995392, 129.141675)),
    "SF5": ((1.46141885, 0.247713019, 0.949995832), (0.0111826126, 0.0508594669, 112.041888)),
    "N-SF6": ((1.77931763, 0.338149866, 2.08734474), (0.0133714182, 0.0617533621, 174.01759)),
    "N-SF6HT": ((1.77931763, 0.338149866, 2.08734474), (0.0133714182, 0.0617533621, 174.01759)),
    "SF10": ((1.61625977, 0.259229334, 1.07762317), (0.0127534559, 0.0581983954, 116.60768)),
    "N-SF10": ((1.62153902, 0.256287842, 1.64447552), (0.0122241457, 0.0595736775, 147.468793)),
    "SF2": ((1.40301821, 0.231767504, 0.939056586), (0.0105795466, 0.0493226978, 112.405955)),
    "F2": ((1.34533359, 0.209073176, 0.937357162), (0.00997743871, 0.0470450767, 111.886764)),
    "N-SF8": ((1.55075812, 0.209816918, 1.46205491), (0.0114338344, 0.0582725652, 133.24165)),
    "N-LAK22": ((1.14229781, 0.535138441, 1.04088385), (0.00585778594, 0.0198546147, 100.834017)),
    "N-LAK9": ((1.46231905, 0.344399589, 1.15508372), (0.00724270156, 0.0243353131, 85.4686868)),
    "N-BAK4": ((1.28834642, 0.132817724, 0.945395373), (0.00779980626, 0.0315631177, 105.965875)),
    "N-SK16": ((1.34317774, 0.241144399, 0.994317969), (0.00704687339, 0.0229005, 92.7508526)),
    "N-SSK5": ((1.59222659, 0.103520774, 1.05174016), (0.00920284626, 0.0423530072, 106.927374)),
    "N-LASF44": ((1.78897105, 0.38675867, 1.30506243), (0.00872506277, 0.0308085023, 92.7743824)),
    "LAFN7": ((1.66842615, 0.298512803, 1.0774376), (0.0103159999, 0.0469216348, 82.5078509)),
}
GLASSES = {k: ["SELLMEIER", *(v for pair in zip(b, c) for v in pair)] for k, (b, c) in GLASSES.items()}
# Glasses that are common in aspheric lenses. CDGM/OHARA/HOYA catalog coefficients: refractiveindex.info (CC0).
GLASSES.update({
    "BK7": ["SCHOTT", 2.2718929, -1.0108077e-2, 1.0592509e-2, 2.0816965e-4, -7.6472538e-6, 4.9240991e-7],
    "S-LAH64": ["SELLMEIER", 1.83021453, 0.0090482329, 0.29156359, 0.0330756689, 1.28544024, 89.3675501],
    "D-ZK3": ["SELLMEIER", 1.33936811, 0.00760612309, 0.148690268, 0.0238444644, 1.00954033, 89.0419787],
    "D-LAK6": ["SELLMEIER", 0.477723115, 0.0226962287, 1.33623366, 0.00659605302, 1.22543438, 94.2027569],
    "D-ZLAF52LA": ["SELLMEIER", 1.88205933, 0.00984915169, 0.302908859, 0.0406191391, 1.2538738, 95.893604],
    "H-LAK54": ["SELLMEIER", 1.20772937, 0.0176389155, 0.737418371, 0.000666515982, 1.35749026, 96.9938806],
    "M-BACD12": ["SCHOTT", 2.468781, -0.01062639, 0.01325184, 0.0004048612, -2.974799e-05, 1.825884e-06],
    # Fit to the 8 points (436-656 nm) of the SCHOTT table of 1993; difference < 0.0001. Approximate outside this range.
    "B270": ["SELLMEIER", 1.2856, 0.00975, 1.01046945, 103.560653],
})


def _lowered(model, wavelength, drop):
    """Keeps the shape of the dispersion and lowers the index by drop at the given wavelength."""
    n2 = index(model, wavelength) ** 2
    k = ((math.sqrt(n2) - drop) ** 2 - 1.0) / (n2 - 1.0)
    return [model[0], *(v if i % 2 else v * k for i, v in enumerate(model[1:]))]




def index(glass, wavelength):
    """glass: catalog name or model list; wavelength: nm."""
    model = GLASSES[glass] if isinstance(glass, str) else glass
    kind, c = model[0], model[1:]
    lam = wavelength * 1e-3
    l2 = lam * lam
    if kind == "SELLMEIER":
        n2 = 1.0 + sum(k * l2 / (l2 - p) for k, p in zip(c[::2], c[1::2]))
    elif kind == "SCHOTT":
        n2 = c[0] + c[1] * l2 + sum(a / l2 ** i for i, a in enumerate(c[2:], 1))
    elif kind == "POLY":
        n2 = c[0] + sum(k * lam ** p for k, p in zip(c[1::2], c[2::2]))
    else:
        nd, vd = c
        b = (nd - 1.0) / vd / (LF ** -2 - LC ** -2) if vd else 0.0
        return nd + b * (1.0 / l2 - LD ** -2)
    if not n2 >= 1.0:
        raise ValueError(tr("Glass model is not valid at %.0f nm", wavelength))
    return math.sqrt(n2)


# Molded glasses: the CDGM data for fast cooling (-25 °C/hour), lowered by the difference found from Thorlabs
# design files. D-ZK3M: C240TMD-A (780 nm) and C330TMD-A (830 nm) give the same difference (0.0019).
# D-LAK6_MOLD: from A240TM (780 nm) only. Approximate in the visible range.
GLASSES["D-ZK3M"] = _lowered(["SELLMEIER", 1.24347604, 108.031442, 0.918798491, 0.0139520404,
                              0.567180042, 0.00127620015], 800.0, 0.0019)
GLASSES["D-LAK6_MOLD"] = _lowered(["SELLMEIER", 1.22299893, 94.0859262, 0.471209941, 0.0227830104,
                                   1.33928922, 0.00665285316], 780.0, 0.00347)
LISTED = tuple(GLASSES)          # shown in the list of the simple lens; the order is kept for old files
# SCHOTT, OHARA, HOYA, CDGM, SUMITA and HIKARI catalogs: refractiveindex.info (CC0)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "glassdata.json"), encoding="utf-8") as _fh:
    GLASSES = {**json.load(_fh), **GLASSES}
BUILTIN = frozenset(GLASSES)


def _bare(name):
    return re.sub(r"[^A-Z0-9]", "", name.upper())


_by_bare = {_bare(k): k for k in reversed(list(GLASSES))}
# Other names of the same material in lens files: Zemax MISC catalog, common abbreviation
for _name in ("SILICA", "F_SILICA"):
    _by_bare.setdefault(_bare(_name), "FUSED_SILICA")


def find(name):
    """Catalog name; also accepts spellings without dashes (NBK7, LBAL35). None if unknown."""
    name = name.strip().upper()
    if name in GLASSES:
        return name
    return _by_bare.get(_bare(name))


def equivalent(name):
    """The new glass with the same nd and Vd for old SCHOTT names (BAFN10, LAKN22 -> N-BAF10, N-LAK22)."""
    m = re.fullmatch(r"([A-Z]{2,5})N(\d+)", _bare(name))
    return find("N-%s%s" % m.groups()) if m else None


def abbe(glass):
    return (index(glass, LD * 1e3) - 1.0) / (index(glass, LF * 1e3) - index(glass, LC * 1e3))


def valid_model(model):
    """Checks a model that comes from outside; returns a list if valid, else None."""
    try:
        kind, c = model[0], [float(v) for v in model[1:]]
        ok = {"SELLMEIER": 2 <= len(c) <= 12 and len(c) % 2 == 0,
              "SCHOTT": len(c) == 6, "POLY": 3 <= len(c) <= 21 and len(c) % 2 == 1, "NDVD": len(c) == 2}[kind]
        if not ok or not all(map(math.isfinite, c)):
            return None
        out = [kind, *c]
        return out if 1.0 <= index(out, 587.6) < 6.0 else None
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
        return None


def decode(raw):
    """Zemax text files can be UTF-16 or single-byte."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if raw[1:2] == b"\0":
        return raw.decode("utf-16-le", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def parse_agf(text):
    """AGF catalog -> ({name: model}, number of skipped glasses). Formulas 1, 2, 6 and 11 only."""
    out, skipped, name, formula = {}, 0, None, 0
    for line in text.splitlines():
        w = line.split()
        if not w:
            continue
        try:
            if w[0] == "NM":
                name, formula = w[1].upper(), int(float(w[2]))
            elif w[0] == "CD" and name:
                c = [float(v) for v in w[1:]]
                model = None
                if formula == 1:
                    model = ["SCHOTT", *(c + [0.0] * 6)[:6]]
                elif formula in (2, 6, 11):
                    count = {2: 6, 6: 8, 11: 10}[formula]
                    model = ["SELLMEIER", *(c + [0.0] * count)[:count]]
                model = model and valid_model(model)
                if model:
                    out[name] = model
                else:
                    skipped += 1
                name = None
        except (ValueError, IndexError):
            skipped += 1
            name = None
    return out, skipped
