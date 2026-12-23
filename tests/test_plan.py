"""Layout plan: hole numbers, outlines, grouping and the generated document."""
import math
import random
import unittest
import xml.dom.minidom

import test_optics  # noqa: F401  (registers the package)
from optical_table import i18n, optics as o, plan

TABLE = (900.0, 600.0)


def item(name="A", x=0.0, y=0.0, label="Mirror", spec="Ø 25.4 mm", r=12.0, **kw):
    return plan.Item(name, label, spec, "", x, y, 75.0, 0.0, outline=[(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)], **kw)


class Plan(unittest.TestCase):
    def test_holes(self):
        self.assertEqual(plan.holes(*TABLE), (17, 11))
        self.assertEqual(plan.nearest_hole(0, 0, TABLE), (18, 12, 0.0, 0.0))
        self.assertEqual(plan.nearest_hole(-425, -275, TABLE), (1, 1, 0.0, 0.0))
        self.assertEqual(plan.nearest_hole(427, 270, TABLE), (35, 23, 2.0, -5.0))
        self.assertIsNone(plan.nearest_hole(440, 0, TABLE))

    def test_place(self):
        self.assertEqual(plan.place(item(x=25.01), TABLE), ("19 ; 12", "0"))
        self.assertEqual(plan.place(item(x=30, y=-26.5), TABLE), ("19 ; 11", "+5.0 ; -1.5"))
        self.assertEqual(plan.place(item(x=30, y=-26.5), None), ("—", "30.0 ; -26.5"))
        self.assertEqual(plan.place(item(x=600), TABLE)[0], "—")

    def test_hull(self):
        dice = random.Random(3)
        circle = [(10 * math.cos(a / 8), 10 * math.sin(a / 8)) for a in range(50)]
        inner = [(dice.uniform(-6, 6), dice.uniform(-6, 6)) for _ in range(200)]
        h = plan.hull(circle + inner)
        self.assertTrue(all(math.hypot(*p) > 9.9 for p in h))
        self.assertEqual(plan.hull([(0, 0), (1, 0), (1, 1), (0, 1), (0.5, 0), (0.5, 0.5)]), [(0, 0), (1, 0), (1, 1), (0, 1)])

    def test_grouped(self):
        got = plan.grouped([item("a"), item("b", spec="x"), item("c")])
        self.assertEqual(got, [(2, "Mirror", "Ø 25.4 mm", "", [1, 3]), (1, "Mirror", "x", "", [2])])

    def test_colors(self):
        self.assertEqual(plan.css_color([440, 550, 660]), "#777777")
        r, g, b = (int(plan.css_color([632.8])[i:i + 2], 16) for i in (1, 3, 5))
        self.assertGreater(r, 150)
        self.assertLess(max(g, b), 90)

    def test_beams(self):
        seg = [o.Segment((0, 0, 0), (100, 0, 0), w, 1.0, None, k) for w in (440, 550, 660) for k in (0, 1)]
        got = plan.beams(seg, lambda p: (p[1], p[0], p[2]))
        self.assertEqual([(b.p0, b.p1, b.color) for b in got], [((0, 0), (0, 100), "#777777")])

    def test_badges_avoid_everything(self):
        items = [item("a", 0, 0), item("b", 150, 0), item("c", 150, 150)]
        light = [plan.Beam((0, 0), (150, 0), "#f00"), plan.Beam((150, 0), (150, 150), "#f00")]
        spots = plan._badges(items, light, 3.0, (-60, -60, 210, 210))
        for p in spots:
            self.assertGreater(min(plan._gap(p, b.p0, b.p1) for b in light), 3.0)
            self.assertTrue(all(max(abs(p[0] - it.x), abs(p[1] - it.y)) > 14 for it in items))

    def test_page(self):
        """The document must be closed, without external links and with escaped names in every language."""
        self.addCleanup(i18n.use, "en")
        items = [item('<b>"x" & y'), item("b", 100, 25, tilt=2.0)]
        light = [plan.Beam((0, 0), (2000, 0), "#ff0000")]
        for code in i18n.CODES:
            i18n.use(code)
            for table in (TABLE, None):
                text = plan.page("P <1>", items, light, table, [("L", "b", "x", 100.0)])
                self.assertNotIn("<b>", text)
                self.assertNotIn("<script", text)
                self.assertEqual(text.count("http"), 1)         # only the SVG namespace
                xml.dom.minidom.parseString(text[text.index("<svg"):text.index("</svg>") + 6])
                self.assertEqual(text.count("<tr>"), text.count("</tr>"))
        self.assertIn("<h1>", plan.page("Boş", [], [], TABLE, []))


if __name__ == "__main__":
    unittest.main()
