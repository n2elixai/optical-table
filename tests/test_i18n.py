"""Are the language files complete, are the placeholders the same, is Arabic/Hindi/Bengali text prepared correctly?"""
import ast
import glob
import os
import re
import tempfile
import unicodedata
import unittest

import test_optics  # noqa: F401  (registers the package)
from optical_table import i18n

SRC = os.path.join(os.path.dirname(__file__), "..", "optical_table")
SAME = re.compile(r"^(R\d? \(mm\)|R%d \(mm\)|n = [\d.]+|CSV|[^A-Za-z]*(%[^A-Za-z]*[a-z][^A-Za-z]*(mm)?)*)$")


def source_texts():
    """All translated texts in the code: tr/T/N calls, property names/descriptions, options, class texts."""
    out = set()

    def add(node):
        for n in ast.walk(node):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                out.add(n.value)
    for path in glob.glob(os.path.join(SRC, "*.py")):
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                fn = getattr(n.func, "id", "")
                if fn in ("tr", "T", "N") and n.args and isinstance(n.args[0], ast.Constant):
                    out.add(n.args[0].value)
                if fn in ("_f", "_mm", "_glass_field"):
                    out.update(a.value for a in (n.args[:1] if fn == "_glass_field" else n.args) if isinstance(a, ast.Constant) and isinstance(a.value, str))
                if fn.endswith("Property"):
                    for k in n.keywords:
                        if k.arg in ("name", "description") and isinstance(k.value, ast.Constant):
                            out.add(k.value.value)
                        if k.arg == "items" and isinstance(k.value, (ast.List, ast.Tuple)):
                            for item in k.value.elts:
                                if isinstance(item, ast.Tuple):
                                    for e in item.elts[1:3]:
                                        add(e)
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("bl_label", "bl_description", "_R"):
                out.add(n.value.value)
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "KINDS":
                out.update(e.value for item in n.value.elts for e in item.elts[1:3])
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PRESETS":
                out.update(v.elts[1].value for v in n.value.values)
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "action":
                out.update(e.value for e in ast.walk(n.value) if isinstance(e, ast.Constant) and isinstance(e.value, str))
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("REJECT", "AXIS_NAMES", "LEVEL_NAMES"):
                out.update(v.value for v in n.value.values)
    return {s for s in out if s and not SAME.match(s)} - {"Language", "Language of the Optical Table add-on"}


class Catalogs(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.use, "en")

    def test_order(self):
        self.assertEqual(i18n.CODES[:2], ("en", "tr"))
        self.assertEqual(len(set(i18n.CODES)), 12)
        files = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(SRC, "locale", "*.json"))}
        self.assertEqual(files, set(i18n.CODES) - {"en"})

    def test_complete(self):
        texts = source_texts()
        self.assertGreater(len(texts), 180)
        for code in i18n.CODES[1:]:
            missing = texts - set(i18n.read(code))
            self.assertFalse(missing, (code, sorted(missing)))

    def test_nothing_unused(self):
        """Every key of a translation file must appear in the code (including constant lists and ray events)."""
        literals = set()
        for path in glob.glob(os.path.join(SRC, "*.py")):
            with open(path, encoding="utf-8") as fh:
                literals |= {n.value for n in ast.walk(ast.parse(fh.read())) if isinstance(n, ast.Constant)}
        for code in i18n.CODES[1:]:
            self.assertFalse(set(i18n.read(code)) - literals, code)

    def test_placeholders(self):
        def spec(s):
            return re.findall(r"%[+.\d]*[a-z]", s.replace("%%", ""))
        for code in i18n.CODES[1:]:
            for k, v in i18n.read(code).items():
                self.assertEqual(spec(k), spec(v), (code, k))
                self.assertTrue(v.strip(), (code, k))
                units = r"(?<![^\W_])(?:n[md]|mm|mW|EFL|BFL|zmx|agf|CSV|Zemax|R[12])(?![a-zçğıöşü])"
                self.assertEqual(set(re.findall(units, k)), set(re.findall(units, v)), (code, k, v))

    def test_no_raw_text_in_panels(self):
        for path in glob.glob(os.path.join(SRC, "*.py")):
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if isinstance(n, ast.keyword) and n.arg == "text":
                    parts = [n.value.body, n.value.orelse] if isinstance(n.value, ast.IfExp) else [n.value]
                    for v in parts:
                        if isinstance(v, ast.Constant):
                            self.assertIn(v.value, ("", "CSV"), path)

    def test_label_length(self):
        """Blender cuts operator and panel titles at 63 bytes."""
        for path in glob.glob(os.path.join(SRC, "*.py")):
            with open(path, encoding="utf-8") as fh:
                labels = re.findall(r'bl_label = "(.*)"', fh.read())
            for code in i18n.CODES:
                table = i18n.read(code)
                for k in labels:
                    n = len(i18n.visual(table.get(k, k), code).encode())
                    self.assertLessEqual(n, 63, (code, k, table.get(k)))

    def test_language_script(self):
        """Every translation must use its own script; no characters of other languages."""
        want = {"zh": "CJK", "hi": "DEVANAGARI", "ar": "ARABIC", "bn": "BENGALI", "ja": ("CJK", "HIRAGANA", "KATAKANA")}
        for code in i18n.CODES[1:]:
            for k, v in i18n.read(code).items():
                for ch in v:
                    if ch.isalpha() and ch not in "σλ" and ord(ch) > 0x24F and not unicodedata.name(ch).startswith(
                            ("MODIFIER", "KATAKANA-HIRAGANA", *([w] if isinstance(w := want.get(code, "-"), str) else w))):
                        self.fail((code, k, ch))

    def test_unknown_language_and_settings(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a", "settings.json")
            i18n.load(path)
            self.assertEqual(i18n.current, "en")
            i18n.save(path, "fr")
            i18n.load(path)
            self.assertEqual((i18n.current, i18n.tr("Mirror")), ("fr", "Miroir"))
            for bad in ('{"language": "xx"}', "[]", "{", '{"language": ["tr"]}'):
                with open(path, "w") as fh:
                    fh.write(bad)
                i18n.load(path)
                self.assertEqual((i18n.current, i18n.tr("Mirror")), ("en", "Mirror"))

    def test_missing_text_is_english(self):
        i18n.use("tr")
        self.assertEqual(i18n.tr("no such text %d", 3), "no such text 3")


class Shaping(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.use, "en")

    def test_arabic_joining(self):
        # مرآة: meem (initial) + reh (final) | alef madda (isolated) | teh marbuta (isolated); right to left on the display
        self.assertEqual(i18n.visual("مرآة", "ar"), "\uFE93\uFE81\uFEAE\uFEE3")
        # عدسة: ain (initial) dal (final) | seen (initial) teh marbuta (final)
        self.assertEqual(i18n.visual("عدسة", "ar"), "\uFE94\uFEB3\uFEAA\uFECB")
        self.assertEqual(i18n.visual("لا", "ar"), "\uFEFB")             # lam-alef becomes one letter

    def test_arabic_order(self):
        s = i18n.visual("القطر (mm)", "ar")
        self.assertTrue(s.startswith("(mm) "), s)
        s = i18n.visual("البعد البؤري: -12.50 mm", "ar")
        self.assertTrue(s.startswith("-12.50 mm :"), s)
        s = i18n.visual("استيراد ملف Zemax (.zmx)", "ar")
        self.assertTrue(s.startswith("Zemax (.zmx) "), s)
        self.assertTrue(i18n.visual("استيراد كتالوج الزجاج (.agf)", "ar").startswith("(.agf) "))
        self.assertEqual(i18n.visual("R1 = 5 mm", "ar"), "R1 = 5 mm")
        self.assertIn("(D4σ)", i18n.visual("عرض الحزمة (D4σ)", "ar"))

    def test_prepared_once(self):
        i18n.use("ar")
        inner = i18n.T("flat")
        self.assertEqual(i18n.T("Source: %s", inner), i18n.T("Source: %s", i18n.tr("flat")))
        self.assertEqual(i18n.visual(inner), inner)
        self.assertEqual(i18n.N("Mirror"), "Mirror")

    def test_wrap(self):
        s = i18n.visual("حزمة " * 30, "ar", wrap=40)
        self.assertTrue(all(len(x) <= 40 for x in s.split("\n")) and s.count("\n") >= 3)

    def test_indic_vowels(self):
        self.assertEqual(i18n.visual("कि", "hi"), "\u093f\u0915")
        self.assertEqual(i18n.visual("কে কো কি", "bn"), "\u09c7\u0995 \u09c7\u0995\u09be \u09bf\u0995")


if __name__ == "__main__":
    unittest.main()
