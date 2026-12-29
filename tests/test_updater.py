import tempfile, unittest, zipfile
from pathlib import Path
from clipbot.updater import apply, version
class UpdaterTests(unittest.TestCase):
    def test_version(self): self.assertGreater(version('v0.2.18'),version('0.2.9'))
    def test_preserve(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/'config.json').write_text('private'); z=root/'update.zip'
            with zipfile.ZipFile(z,'w') as f:
                for name in ('VERSION','START.bat','clipbot/__init__.py','config.json'): f.writestr(name,'new')
            apply(root,z); self.assertEqual((root/'config.json').read_text(),'private'); self.assertEqual((root/'VERSION').read_text(),'new')
    def test_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); z=root/'update.zip'
            with zipfile.ZipFile(z,'w') as f: f.writestr('../evil','bad')
            with self.assertRaises(ValueError): apply(root,z)
