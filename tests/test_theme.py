# -*- coding: utf-8 -*-
"""国风颜色与语义对比度契约，不依赖 Maya/Qt。"""
import unittest
from pathlib import Path
from abc_hair_exporter.ui_style import PALETTE, CANVAS, SURFACE, INPUT, STATE_STYLE, rgb

def luminance(color):
    def channel(x):
        return x/12.92 if x<=0.04045 else ((x+0.055)/1.055)**2.4
    r,g,b=[channel(c) for c in rgb(color)]
    return r*0.2126+g*0.7152+b*0.0722

def contrast(a,b):
    x,y=sorted([luminance(a),luminance(b)])
    return (y+0.05)/(x+0.05)

class ThemeTests(unittest.TestCase):
    def test_exact_user_palette_is_used_in_both_scoped_styles(self):
        self.assertEqual(PALETTE,dict(cinnabar="#9D2933",gold="#D4AF37",green="#4A5F44",
                                      navy="#2C3E50",tea="#C8A276",moon="#F2E8D5"))
        root=Path(__file__).resolve().parents[1]/"abc_hair_exporter"/"resources"
        for filename in ("dark.qss","qt-dark.qss"):
            style=(root/filename).read_text(encoding="utf8")
            self.assertTrue(all(value in style for value in PALETTE.values()))
        self.assertTrue((root/"icons"/"chevron-down.svg").is_file())

    def test_primary_and_other_semantic_contrast(self):
        pairs=[(PALETTE["gold"],CANVAS),(PALETTE["moon"],CANVAS),
               (PALETTE["moon"],SURFACE),(PALETTE["moon"],PALETTE["navy"]),
               (PALETTE["tea"],INPUT)]
        pairs.extend(STATE_STYLE.values())
        for a,b in pairs:
            with self.subTest(a=a,b=b):
                self.assertGreaterEqual(contrast(a,b),4.5)

if __name__=="__main__":
    unittest.main()
