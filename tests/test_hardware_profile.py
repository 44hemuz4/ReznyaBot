import unittest
from clipbot.hardware_profile import choose_profile

class HardwareProfileTests(unittest.TestCase):
    def test_low_end(self):
        p=choose_profile(8,4,50)
        self.assertEqual(p['whisper_model_default'],'base')
        self.assertFalse(p['preview_supported'])
    def test_midrange(self):
        p=choose_profile(32,20,100,8,590)
        self.assertEqual(p['whisper_model_default'],'medium')
        self.assertTrue(p['preview_supported'])
        self.assertEqual(p['preview_quality'],'standard')
    def test_high_end(self):
        p=choose_profile(64,24,100,16,590)
        self.assertEqual(p['whisper_model_default'],'large-v3-turbo')
        self.assertEqual(p['preview_quality'],'high')
    def test_old_driver(self):
        self.assertFalse(choose_profile(32,8,100,8,550)['preview_supported'])
    def test_disk(self):
        self.assertFalse(choose_profile(32,8,3,8,590)['preview_disk_ready'])
        self.assertEqual(choose_profile(32,8,3,8,590)['whisper_model_default'],'base')
