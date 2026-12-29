# -*- coding: utf-8 -*-
"""Design token correctness, safe contrast and independent package entry."""
import unittest
from zgy_ui import __version__
from zgy_ui.theme import PALETTE,THEMES,THEME_IDS,theme,stylesheet,status_colors
def rgb(value):return tuple(int(value[i:i+2],16)/255 for i in (1,3,5))

def contrast(a,b):
    def lum(value):
        channels=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in rgb(value)]
        return sum(x*y for x,y in zip(channels,(.2126,.7152,.0722)))
    x,y=sorted((lum(a),lum(b)));return (y+.05)/(x+.05)

class DaiQingThemeTests(unittest.TestCase):
    def test_cdr_palette_exact(self):
        self.assertEqual(PALETTE,{"50":"#D1FFFF","100":"#AAD9F2","200":"#85B3CB","300":"#618EA5",
            "400":"#3F6B81","500":"#2E5A6F","600":"#134155","700":"#002A3D","800":"#001325",
            "900":"#000515","950":"#000008"})
        self.assertRegex(__version__,r"^\d+\.\d+\.\d+$")
    def test_all_theme_contrasts_and_template(self):
        for identifier in THEME_IDS:
            t=THEMES[identifier]
            for a,b in (("text","canvas"),("text","surface"),("muted","surface"),("subtle","input"),
                        ("accent","accent_text"),("accent","selected"),("text","glow"),("muted","glow")):
                with self.subTest(theme=identifier,pair=(a,b)):
                    self.assertGreaterEqual(contrast(t[a],t[b]),4.5)
            for state in ("等待","导出中","完成","部分完成","失败","中断"):
                self.assertGreaterEqual(contrast(*status_colors(t,state)),4.5)
            qss=stylesheet(identifier)
            self.assertNotIn("{{",qss)
            self.assertIn("dqRoot",qss)
            self.assertIn(t["accent"],qss)

    def test_theme_index_is_stable_and_invalid_falls_back(self):
        self.assertEqual(THEME_IDS,("daiqing-dark","heritage","liquid-dark"))
        self.assertIs(theme(1),THEMES["daiqing-dark"])
        self.assertIs(theme("liquid-light"),THEMES["liquid-dark"])
        self.assertIs(theme(2),THEMES["heritage"])
        self.assertIs(theme(99),THEMES["daiqing-dark"])
        self.assertIs(theme("unknown"),THEMES["daiqing-dark"])

if __name__=="__main__": unittest.main()
