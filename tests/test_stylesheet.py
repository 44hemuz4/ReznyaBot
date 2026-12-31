import re
import unittest
from pathlib import Path

from clipbot.ui.styles import APP_STYLE, PALETTE, THEMES, stylesheet_for_theme


class StylesheetTests(unittest.TestCase):
    def test_generic_widget_rule_does_not_paint_backgrounds(self):
        for stylesheet in (stylesheet_for_theme("dark"), stylesheet_for_theme("light")):
            match = re.search(r"QWidget\s*\{([^}]*)\}", stylesheet, re.DOTALL)
            self.assertIsNotNone(match, "Generic QWidget rule must exist")
            self.assertNotRegex(match.group(1), r"\bbackground(?:-color)?\s*:")

    def test_text_widgets_are_transparent(self):
        self.assertRegex(
            APP_STYLE,
            r"QLabel\s*,\s*QCheckBox\s*,\s*QRadioButton\s*,\s*QGroupBox\s*\{[^}]*background-color\s*:\s*transparent",
        )

    def test_both_themes_use_requested_palette(self):
        dark=stylesheet_for_theme("dark")
        for color in PALETTE.values(): self.assertIn(color,dark)
        self.assertIn("#2563EB",stylesheet_for_theme("light"))

    def test_light_and_dark_themes_are_different(self):
        self.assertNotEqual(stylesheet_for_theme("dark"), stylesheet_for_theme("light"))
        self.assertIn("QMainWindow, QDialog { background: #141414; }", stylesheet_for_theme("dark"))
        self.assertIn("QMainWindow, QDialog { background: #ECECEC; }", stylesheet_for_theme("light"))

    def test_color_only_for_action_roles(self):
        for theme,palette in THEMES.items():
            for role,color in palette.items():
                if role in {"primary","primary_hover","danger"}:
                    continue
                self.assertEqual(len({color[1:3],color[3:5],color[5:7]}),1,(theme,role,color))
            for rule in stylesheet_for_theme(theme).split("}"):
                if "#2563EB" in rule:
                    self.assertRegex(rule, r"(PrimaryButton|FeedDownloadButton:hover)")
 
    def test_invalid_theme_falls_back_to_dark_stylesheet(self):
        self.assertEqual(stylesheet_for_theme("unknown"), stylesheet_for_theme("dark"))

    def test_branding_credit_and_theme_controls_are_wired(self):
        root = Path(__file__).parents[1]
        main = (root / "clipbot/ui/main_window.py").read_text(encoding="utf-8")
        settings = (root / "clipbot/ui/pages/settings.py").read_text(encoding="utf-8")
        self.assertIn('QLabel("навайбкодил 4hemuz4")', main)
        self.assertIn('QLabel("РезняБот")', main)
        self.assertIn('self.settings.theme_changed.connect(self._apply_theme)', main)
        self.assertIn('self.theme_combo.addItem("Светлая", "light")', settings)
        self.assertIn('self.theme_combo.addItem("Тёмная", "dark")', settings)
        self.assertIn('self.theme_combo.currentIndexChanged.connect(self._save_theme)', settings)
        self.assertIn('self.config.set("theme", theme)', settings)
        self.assertIn('root.addWidget(scroll)', settings)

    def test_logo_and_subtitle_are_wired(self):
        from clipbot.ui.branding import LOGO_PATH
        root = Path(__file__).parents[1]
        main = (root / "clipbot/ui/main_window.py").read_text(encoding="utf-8")
        app = (root / "clipbot/app.py").read_text(encoding="utf-8")
        self.assertTrue(LOGO_PATH.is_file())
        self.assertEqual(LOGO_PATH.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertIn('QLabel("на тиктоки")', main)
        self.assertIn('QPixmap(str(LOGO_PATH))', main)
        self.assertIn('app.setWindowIcon(QIcon(str(ICON_PATH)))', app)

    def test_application_metadata_uses_reznyabot_brand(self):
        root = Path(__file__).parents[1]
        metadata = (root / "clipbot/__init__.py").read_text(encoding="utf-8")
        self.assertIn('APP_NAME = "РезняБот"', metadata)


if __name__ == "__main__":
    unittest.main()
