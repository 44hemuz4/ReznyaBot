import unittest
from clipbot.ui.feed_geometry import feed_geometry


class FeedGeometryTests(unittest.TestCase):
    def test_exact_ratio_and_fit_for_desktop_sizes(self):
        for width, height in [(820, 610), (1120, 780), (1650, 980), (2250, 1300), (1200, 1700)]:
            with self.subTest(width=width, height=height):
                g = feed_geometry(width, height)
                self.assertEqual(g.stage_width * 16, g.stage_height * 9)
                self.assertLessEqual(g.stage_width + g.info_width + g.rail_width + 120, width)
                self.assertLessEqual(g.stage_height + 94, height)
                self.assertGreaterEqual(g.info_width, 218)

    def test_large_screen_no_old_700_px_cap(self):
        small = feed_geometry(1120, 780)
        large = feed_geometry(1650, 980)
        self.assertGreater(large.stage_height, 850)
        self.assertGreater(large.stage_height, small.stage_height)
        self.assertGreater(large.info_width, small.info_width)

    def test_wide_header_uses_height_and_narrow_page_uses_width(self):
        self.assertEqual(feed_geometry(1600, 900).stage_height, 800)
        self.assertLess(feed_geometry(820, 1600).stage_height, 800)


if __name__ == "__main__":
    unittest.main()
