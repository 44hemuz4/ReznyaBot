import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from clipbot.services import preview_prompt as p
from clipbot.services import preview_runtime as r

def noop(*args): pass
def never(): return False

class PromptTests(unittest.TestCase):
    def test_exact_user_prompt_preserves_scene_and_extracts_title(self):
        text='сделай превью где мой аватар - слайм держиться за голову с шоком, а сверху на него падают счета и надписи "ДОЛГ" а на фоне логотип chat gpt и minecraft'
        scene,caption=p.split_scene_and_caption(text)
        self.assertEqual(caption,"ДОЛГ")
        for word in ("слайм","счета","chat gpt","minecraft"):
            self.assertIn(word,scene)
        self.assertNotIn("ДОЛГ",scene)
        self.assertFalse(scene.startswith("сделай"))
        self.assertTrue(p.needs_translation(scene))

    def test_other_quotes_and_no_false_game_title(self):
        self.assertEqual(p.split_scene_and_caption('сделай обложку: слайм, текст «ОПЯТЬ»')[1],"ОПЯТЬ")
        self.assertEqual(p.split_scene_and_caption('game "Minecraft"')[1],"")

    def test_english_skips_local_model(self):
        self.assertEqual(p.translate_local("a green slime",noop,never),"a green slime")

    def test_local_cpu_translation_and_no_remote_call_for_installed_model(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in p.FILES:(root/name).write_bytes(b"x")
            sp=Mock(); sp.encode.return_value=["word"]; sp.decode.return_value="a shocked slime"
            translator=Mock()
            translator.translate_batch.return_value=[SimpleNamespace(hypotheses=[["a","shocked","slime"]])]
            fake_ct2=SimpleNamespace(Translator=Mock(return_value=translator))
            download=Mock()
            with patch.dict(sys.modules,{"ctranslate2":fake_ct2,"sentencepiece":SimpleNamespace(SentencePieceProcessor=Mock(return_value=sp)),"huggingface_hub":SimpleNamespace(hf_hub_download=download)}):
                self.assertEqual(p.translate_local("слайм",noop,never,root),"a shocked slime")
            download.assert_not_called()
            self.assertEqual(fake_ct2.Translator.call_args.kwargs["device"],"cpu")
            self.assertEqual(fake_ct2.Translator.call_args.kwargs["compute_type"],"int8")

    def test_style_and_text_space(self):
        text=p.compose_prompt("a green slime", "meme", "ДОЛГ")
        self.assertIn("cartoon",text)
        self.assertIn("no lettering",text)
        self.assertNotIn("ДОЛГ",text)

    def test_img2img_workflow_uses_real_latent_and_strength(self):
        graph=r.workflow("green slime","9:16",42,quality="high",reference_name="reference.png",denoise=.45)
        self.assertNotIn("4",graph)
        self.assertEqual(graph["8"]["inputs"]["image"],"reference.png")
        self.assertEqual(graph["9"]["inputs"]["width"],720)
        self.assertEqual(graph["9"]["inputs"]["height"],1280)
        self.assertEqual(graph["10"]["inputs"]["pixels"],["9",0])
        self.assertEqual(graph["5"]["inputs"]["latent_image"],["10",0])
        self.assertEqual(graph["5"]["inputs"]["denoise"],.45)

    def test_optional_checkpoint_and_sampler(self):
        graph=r.workflow("test","16:9",5,quality="high",model="juggernaut")
        self.assertIn("Juggernaut",graph["1"]["inputs"]["ckpt_name"])
        self.assertEqual(graph["5"]["inputs"]["steps"],32)
        self.assertEqual(graph["5"]["inputs"]["sampler_name"],"dpmpp_2m")
        self.assertEqual(graph["4"]["inputs"]["width"],1280)

    def test_optional_model_marker_independent_of_existing_base(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); base=root/r.MODEL_RELATIVE; base.parent.mkdir(parents=True)
            base.write_bytes(b"test")
            r.record_model_verified(base)
            self.assertTrue(r.model_ready(root,"base"))
            self.assertFalse(r.model_ready(root,"juggernaut"))

    def test_reference_copy_and_validation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            original=root/"аватар.png"; original.write_bytes(b"png")
            stage=root/"input"; stage.mkdir()
            self.assertEqual(r.prepare_reference(original,None,stage,never),"reference.png")
            self.assertEqual((stage/"reference.png").read_bytes(),b"png")
            with self.assertRaises(ValueError):
                r.prepare_reference(root/"missing.png",None,stage,never)

    def test_reference_frame_extracts_real_video_when_ffmpeg_available(self):
        ffmpeg,_=r.find_ffmpeg_pair()
        if not ffmpeg: self.skipTest("ffmpeg unavailable")
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); video=root/"source.mp4"; stage=root/"in"; stage.mkdir()
            subprocess.run([ffmpeg,"-loglevel","error","-f","lavfi","-i","color=c=red:s=64x64:d=1","-c:v","libx264","-y",str(video)],check=True)
            name=r.prepare_reference(video,.5,stage,never)
            self.assertTrue((stage/name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

if __name__=="__main__": unittest.main()
