# -*- coding: utf-8 -*-
"""Design token correctness, safe contrast and independent package entry."""
import unittest
from zgy_ui import __version__
from zgy_ui.theme import PALETTE,THEMES,THEME_IDS,theme,stylesheet,status_colors
from test_theme import contrast

class DaiQingThemeTests(unittest.TestCase):
    def test_cdr_palette_exact(self):
        self.assertEqual(PALETTE,{"50":"#D1FFFF","100":"#AAD9F2","200":"#85B3CB","300":"#618EA5",
            "400":"#3F6B81","500":"#2E5A6F","600":"#134155","700":"#002A3D","800":"#001325",
            "900":"#000515","950":"#000008"})
        self.assertEqual(__version__,"1.5.4")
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
    def test_bundled_kit_namespace_is_separate_from_standalone_package(self):
        import zgy_ui
        import sys
        from abc_hair_exporter.ui_kit_boundary import kit, ALIAS, load_kit
        self.assertIsNot(kit,zgy_ui)
        self.assertIs(sys.modules["zgy_ui"],zgy_ui)
        self.assertIs(sys.modules[ALIAS],kit)
        self.assertIs(kit,load_kit())
        self.assertEqual(kit.PALETTE,zgy_ui.PALETTE)
        self.assertEqual(kit.__version__,zgy_ui.__version__)

    def test_theme_index_is_stable_and_invalid_falls_back(self):
        self.assertEqual(THEME_IDS,("daiqing-dark","daiqing-light","heritage","liquid-dark","liquid-light"))
        self.assertIs(theme(1),THEMES["daiqing-light"])
        self.assertIs(theme(99),THEMES["daiqing-dark"])
        self.assertIs(theme("unknown"),THEMES["daiqing-dark"])

if __name__=="__main__": unittest.main()
