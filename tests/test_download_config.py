import json
import tempfile
import unittest
from pathlib import Path

from clipbot.config import ConfigStore


class DownloadConfigTests(unittest.TestCase):
    def test_default_fragment_concurrency_is_balanced(self):
        with tempfile.TemporaryDirectory() as directory:
            config = ConfigStore(Path(directory) / "config.json")
            self.assertEqual(config.get("download_concurrent_fragments"), 4)

    def test_existing_config_keeps_values_and_gets_new_download_setting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({"max_temp_gb": 25}), encoding="utf-8")
            config = ConfigStore(path)
            self.assertEqual(config.get("max_temp_gb"), 25)
            self.assertEqual(config.get("download_concurrent_fragments"), 4)

    def test_fragment_concurrency_setting_is_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = ConfigStore(path)
            config.set("download_concurrent_fragments", 6)
            reloaded = ConfigStore(path)
            self.assertEqual(reloaded.get("download_concurrent_fragments"), 6)


if __name__ == "__main__":
    unittest.main()
