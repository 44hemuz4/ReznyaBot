import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clipbot.runtime_tools import find_ffmpeg_pair, find_runtime_binary


class RuntimeToolsTests(unittest.TestCase):
    def test_discovers_ffmpeg_and_ffprobe_inside_winget_package(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bin_dir = (
                root / "Microsoft" / "WinGet" / "Packages" / "Gyan.FFmpeg.Shared_9.1_x64"
                / "ffmpeg-9.1-full_build-shared" / "bin"
            )
            bin_dir.mkdir(parents=True)
            ffmpeg = bin_dir / "ffmpeg.exe"
            ffprobe = bin_dir / "ffprobe.exe"
            ffmpeg.touch()
            ffprobe.touch()
            with patch.dict(os.environ, {"LOCALAPPDATA": str(root), "PATH": ""}, clear=False):
                found_ffmpeg, found_ffprobe = find_ffmpeg_pair()
            self.assertEqual(Path(found_ffmpeg), ffmpeg.resolve())
            self.assertEqual(Path(found_ffprobe), ffprobe.resolve())

    def test_discovers_explicit_environment_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ffmpeg = root / "ffmpeg.exe"
            ffprobe = root / "ffprobe.exe"
            ffmpeg.touch()
            ffprobe.touch()
            with patch.dict(
                os.environ,
                {
                    "CLIPBOT_FFMPEG_PATH": str(ffmpeg),
                    "CLIPBOT_FFPROBE_PATH": str(ffprobe),
                    "PATH": "",
                },
                clear=False,
            ):
                found_ffmpeg, found_ffprobe = find_ffmpeg_pair()
            self.assertEqual(Path(found_ffmpeg), ffmpeg.resolve())
            self.assertEqual(Path(found_ffprobe), ffprobe.resolve())

    def test_launcher_supports_existing_python_314_and_installs_static_ffmpeg(self):
        launcher = Path(__file__).parents[1] / "scripts" / "start.ps1"
        source = launcher.read_text(encoding="utf-8-sig")
        self.assertIn("(3,14)", source)
        self.assertIn("Gyan.FFmpeg", source)
        self.assertIn("WinGet\\Packages", source)
        self.assertIn("CLIPBOT_FFPROBE_PATH", source)

    def test_diagnostics_page_reports_external_media_runtimes(self):
        diagnostics = Path(__file__).parents[1] / "clipbot" / "ui" / "pages" / "diagnostics.py"
        source = diagnostics.read_text(encoding="utf-8")
        self.assertIn("get_runtime_status", source)
        self.assertIn('self.values["ffmpeg"]', source)
        self.assertIn('self.values["ffprobe"]', source)
        self.assertIn('self.values["deno"]', source)

    def test_deno_is_discovered_from_winget_package(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            package_dir = root / "Microsoft" / "WinGet" / "Packages" / "DenoLand.Deno_2.9.10_x64"
            package_dir.mkdir(parents=True)
            deno = package_dir / "deno.exe"
            deno.touch()
            with patch.dict(os.environ, {"LOCALAPPDATA": str(root), "PATH": ""}, clear=False):
                found = find_runtime_binary("deno")
            self.assertEqual(Path(found), deno.resolve())


if __name__ == "__main__":
    unittest.main()
