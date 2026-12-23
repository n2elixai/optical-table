"""Tests the installed extension: blender --background --python-exit-code 1 --python tests/installed_test.py"""
import bpy
from bl_ext.user_default.optical_table import runtime

airy = 2.616            # 0.1 mm pinhole, 400 mm away: full width at half maximum of the Airy spot
assert bpy.ops.optical.setup(example="DIFFRACTION") == {"FINISHED"}
widths = {k: p.fwhm[0] for k, p in runtime.result.patterns.items()}
assert len(widths) == 2 and any(abs(w - airy) < 0.01 for w in widths.values()), widths
print("THE INSTALLED EXTENSION WORKS", bpy.app.version_string)
