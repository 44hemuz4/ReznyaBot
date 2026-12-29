import shutil
import subprocess
import unittest
from pathlib import Path

from clipbot.processing.vertical_layout import build_vertical_filter, validated_rect


class VerticalLayoutTests(unittest.TestCase):
    def test_validate_rectangle(self):
        self.assertEqual(validated_rect([75,65,25,35]), (75,65,25,35))
        for value in ([80,80,30,30], [-1,0,10,10], [0,0,0,10], [1,2]):
            with self.assertRaises(ValueError):
                validated_rect(value)

    def test_valid_modes_have_labeled_output(self):
        for mode in ("center", "overlay", "panel"):
            graph = build_vertical_filter(1080,1920,mode,[75,65,25,35])
            self.assertTrue(graph.endswith("[vout]"))
            self.assertNotIn("pad=", graph)
        with self.assertRaises(ValueError):
            build_vertical_filter(1080,1920,"bad",[75,65,25,35])

    def test_worker_connects_complex_filter_and_original_audio(self):
        source = (Path(__file__).parents[1] / "clipbot/processing/clip_worker.py").read_text(encoding="utf-8")
        self.assertIn('if aspect_ratio == "9:16":', source)
        self.assertIn('"-filter_complex", graph, "-map", "[captioned]" if has_ass else "[vout]"', source)
        self.assertIn('"-map", "0:a:0?"', source)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg unavailable")
    def test_actual_ffmpeg_pixel_layout(self):
        # Synthetic video: red left, green center, blue lower right (avatar).
        # Test that the gameplay center fills the frame and avatar is recomposed at bottom.
        for mode in ("center","overlay","panel"):
            with self.subTest(mode=mode):
                graph = build_vertical_filter(180,320,mode,[75,65,25,35],30)
                result = subprocess.run(
                    ["ffmpeg","-v","error","-filter_complex_threads","2",
                     "-f","lavfi","-i","color=c=green:s=640x360:r=2,drawbox=x=0:y=0:w=150:h=360:color=red:t=fill,drawbox=x=480:y=234:w=160:h=126:color=blue:t=fill",
                     "-filter_complex",graph,"-map","[vout]","-frames:v","1",
                     "-pix_fmt","rgb24","-f","rawvideo","pipe:1"],
                    capture_output=True, check=True, timeout=30
                )
                raw = result.stdout
                self.assertEqual(len(raw),180*320*3)
                def pixel(x,y):
                    i=(y*180+x)*3
                    return tuple(raw[i:i+3])
                r,g,b=pixel(90,40)
                self.assertGreater(g, r+40)
                self.assertGreater(g, b+40)
                r,g,b=pixel(90,310)
                if mode == "center":
                    self.assertGreater(g,b+40)
                else:
                    self.assertGreater(b,g+100)
                    self.assertGreater(b,r+100)
