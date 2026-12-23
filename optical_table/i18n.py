"""Interface languages. Does not depend on Blender.

Source strings are English; locale/<code>.json maps them to a translation. A missing entry falls back to English.
Blender draws text without shaping it (no Arabic joining, no right-to-left order, no Indic vowel reordering),
so `visual` prepares those scripts before they are shown. Logic modules use `tr`, interface code uses `T`.
"""
import json
import os
import re
import textwrap
import unicodedata

# English, Turkish, then by total number of speakers (Ethnologue 2026)
LANGUAGES = (("en", "English"), ("tr", "Türkçe"), ("zh", "简体中文"), ("hi", "हिन्दी"), ("es", "Español"),
             ("ar", "العربية"), ("fr", "Français"), ("bn", "বাংলা"), ("pt", "Português"), ("id", "Bahasa Indonesia"),
             ("de", "Deutsch"), ("ja", "日本語"))
CODES = tuple(c for c, _ in LANGUAGES)
SHAPED = {"hi", "ar", "bn"}

current = "en"
_table = {}


def read(code):
    if code == "en":
        return {}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale", code + ".json")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def use(code):
    """Switches language; an unknown code or unreadable file means English."""
    global current, _table
    try:
        current, _table = (code, read(code)) if code in CODES else ("en", {})
    except (OSError, ValueError):
        current, _table = "en", {}


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            use(json.load(fh)["language"])
    except (OSError, ValueError, KeyError, TypeError):
        use("en")


def save(path, code):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"language": code}, fh)


class Shown(str):
    """Text already prepared for display; keeps the logical text so it is never prepared twice."""
    logical = ""


def tr(msg, *args):
    """Translated text in logical (normal) character order."""
    out = _table.get(msg) or msg
    return out % tuple(getattr(a, "logical", a) for a in args) if args else out


def visual(text, code=None, wrap=0):
    if isinstance(text, Shown):
        return text
    code = code or current
    lines = text.split("\n")
    if wrap and code in ("zh", "ja"):
        lines = [s[i:i + wrap // 2] for s in lines for i in range(0, max(len(s), 1), wrap // 2)]
    elif wrap and code in SHAPED:           # wrapped here, because Blender would break reordered lines wrongly
        lines = [w for s in lines for w in textwrap.wrap(s, wrap) or [""]]
    prepare = {"ar": _arabic, "hi": _hindi, "bn": _bengali}.get(code, str)
    out = Shown("\n".join(map(prepare, lines)))
    out.logical = text
    return out


def T(msg, *args):
    """Translated text ready to be drawn."""
    return visual(tr(msg, *args))


def N(msg):
    """Name for a new object: stored as data, so scripts that need `visual` stay in English."""
    return msg if current in SHAPED else tr(msg)


# --- Indic scripts: vowel signs written before the consonant are stored after it ------------------------------

def _hindi(s):
    return re.sub("([\u0915-\u0939\u0958-\u095f]\u093c?)\u093f", "\u093f\\1", s)


def _bengali(s):
    s = s.replace("\u09cb", "\u09c7\u09be").replace("\u09cc", "\u09c7\u09d7")
    return re.sub("([\u0995-\u09b9\u09ce\u09dc-\u09df]\u09bc?)([\u09bf\u09c7\u09c8])", "\\2\\1", s)


# --- Arabic: contextual letter forms, then right-to-left order --------------------------------------------------

_forms = {}


def _arabic_forms():
    if not _forms:
        for cp in range(0xFE70, 0xFEFD):
            d = unicodedata.decomposition(chr(cp)).split()
            if d and d[0] in ("<isolated>", "<initial>", "<medial>", "<final>") and d[1] != "0020":
                _forms.setdefault("".join(chr(int(x, 16)) for x in d[1:]), {})[d[0][1:-1]] = chr(cp)
    return _forms


def _join(s):
    forms, out, i, linked = _arabic_forms(), [], 0, False
    while i < len(s):
        key = s[i:i + 2] if s[i:i + 2] in forms and len(s[i:i + 2]) == 2 else s[i]
        f = forms.get(key)
        i += len(key)
        if not f:
            out.append(key)
            linked = key == "\u0640"
            continue
        after = i < len(s) and (s[i] == "\u0640" or "final" in forms.get(s[i], ()))
        ahead = after and "initial" in f            # letters without an initial form do not join forward
        linked_here = linked and "final" in f
        kind = ("medial" if ahead else "final") if linked_here else ("initial" if ahead else "isolated")
        out.append(f.get(kind) or f.get("isolated") or key)
        linked = ahead
    return "".join(out)


_MIRROR = str.maketrans("()[]<>", ")(][><")
_LTR = re.compile(r"[+\-−]?\d+(?:[.,:/]\d+)*(?:\s?[%°])?|(?<!\w)\.?[^\W\d_\u0600-\u06ff]+[\d.%²⁴⁶σ]*")


def _arabic(s):
    kind = ["N"] * len(s)
    for m in _LTR.finditer(s):
        kind[m.start():m.end()] = "L" * (m.end() - m.start())
    for i, c in enumerate(s):
        if "\u0600" <= c <= "\u06ff":
            kind[i] = "R"
    for m in re.finditer(r"\([^()]*\)", s):          # brackets follow their content and the text before them
        a, b = m.start(), m.end() - 1
        before = next((k for k in reversed(kind[:a]) if k != "N"), "R")
        kind[a] = kind[b] = "L" if before == "L" and "R" not in kind[a:b] and "L" in kind[a:b] else "R"
    i = 0
    while i < len(s):                               # neutral text between two left-to-right runs belongs to them
        j = i
        while j < len(s) and kind[j] == "N":
            j += 1
        if j > i:
            side = "L" if i and j < len(s) and kind[i - 1] == kind[j] == "L" else "R"
            kind[i:j] = side * (j - i)
        i = max(j, i + 1)
    runs = []
    for c, k in zip(s, kind):
        if runs and runs[-1][0] == k:
            runs[-1][1] += c
        else:
            runs.append([k, c])
    return "".join(t if k == "L" else _join(t)[::-1].translate(_MIRROR) for k, t in reversed(runs))
