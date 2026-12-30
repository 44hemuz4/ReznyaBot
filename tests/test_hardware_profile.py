import unittest
from clipbot.hardware_profile import choose_profile

class HardwareProfileTests(unittest.TestCase):
    def test_low_end(self):
        p=choose_profile(8,4,50)
        self.assertEqual(p['whisper_model_default'],'base')
        self.assertEqual(p['analysis_mode'],'fast')
    def test_midrange(self):
        p=choose_profile(32,20,100,8,590)
        self.assertEqual(p['whisper_model_default'],'medium')
        self.assertEqual(p['vision_model'],'qwen2.5vl:3b')
        self.assertEqual(p['analysis_mode'],'smart')
    def test_high_end(self):
        p=choose_profile(64,24,100,16,590)
        self.assertEqual(p['whisper_model_default'],'large-v3-turbo')
        self.assertEqual(p['vision_model'],'qwen2.5vl:7b')
        self.assertFalse(any(k.startswith('preview_') for k in p))
    def test_disk(self):
        p=choose_profile(32,8,3,8,590)
        self.assertEqual(p['analysis_mode'],'fast')
        self.assertEqual(p['whisper_model_default'],'base')
