import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from clipbot.config import ConfigStore
from clipbot.services.retired_components import retire_preview_components, RETIRED_FILES


class RetirementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = ConfigStore(self.root / "config.json")
        self.config.data.update(output_dir=str(self.root/"data"/"output"),
                                temp_dir=str(self.root/"data"/"temp"), preview_quality="high")
        self.config.save()
        self.running = patch("clipbot.services.retired_components._running_inside", return_value=False)
        self.running.start()
        self.addCleanup(self.running.stop)

    def put(self, rel, content=b"test"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_removes_only_retired_artifacts_and_is_idempotent(self):
        model = self.put("models/preview_runtime/weights.bin")
        translation = self.put("models/preview_translation/model.bin")
        obsolete = self.put(RETIRED_FILES[0])
        keep = [self.put("models/whisper/model.bin"), self.put("data/output/cover.png"),
                self.put("data/output/clip.mp4"), self.put("models/yamnet/model.onnx")]
        result = retire_preview_components(self.root, self.config)
        self.assertEqual(result.freed_bytes, 12)
        self.assertFalse(any(p.exists() for p in (model, translation, obsolete)))
        self.assertTrue(all(p.exists() for p in keep))
        self.assertNotIn("preview_quality", self.config.data)
        self.assertEqual(retire_preview_components(self.root, self.config).freed_bytes, 0)

    def test_custom_path_and_registered_clip_are_protected(self):
        custom = self.put("models/preview_runtime/custom/file.bin")
        clip = self.put("models/preview_translation/clip.mp4")
        self.config.data["preview_custom_root"] = str(custom.parent)
        result = retire_preview_components(self.root, self.config, [clip])
        self.assertEqual(result.freed_bytes, 0)
        self.assertTrue(custom.exists() and clip.exists())
        self.assertEqual(len(result.skipped), 2)
        self.assertIn("preview_custom_root", self.config.data)

    def test_preserve_manual_comfyui_content(self):
        cover = self.put("models/preview_runtime/ComfyUI_windows_portable/ComfyUI/output/art.png")
        model = self.put("models/preview_runtime/ComfyUI_windows_portable/ComfyUI/models/checkpoints/weight.bin")
        result = retire_preview_components(self.root, self.config)
        self.assertEqual(result.freed_bytes, 4)
        self.assertTrue(cover.exists())
        self.assertFalse(model.exists())
        self.assertEqual(retire_preview_components(self.root, self.config).freed_bytes, 0)

    def test_link_blocks_cleanup(self):
        other = self.put("personal/keep.bin")
        cache = self.root/"models"/"preview_runtime"
        cache.mkdir(parents=True)
        try:
            (cache/"reference").symlink_to(other)
        except OSError:
            self.skipTest("symlinks unavailable")
        result = retire_preview_components(self.root, self.config)
        self.assertTrue(result.skipped)
        self.assertTrue(other.exists())
        self.assertTrue((cache/"reference").is_symlink())

    def test_active_runtime_retried_later(self):
        model = self.put("models/preview_runtime/weights.bin")
        with patch("clipbot.services.retired_components._running_inside", return_value=True):
            result = retire_preview_components(self.root, self.config)
        self.assertTrue(model.exists())
        self.assertTrue(result.skipped)
        self.assertEqual(retire_preview_components(self.root, self.config).freed_bytes, 4)
