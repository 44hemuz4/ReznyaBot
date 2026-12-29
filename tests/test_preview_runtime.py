import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from clipbot.services import preview_runtime as r

def noop(*args):
    pass

def never():
    return False

class Response(io.BytesIO):
    def __init__(self, data, status=200, headers=None):
        super().__init__(data)
        self.status=status
        self.headers=headers or {"Content-Length": str(len(data))}

class PreviewTests(unittest.TestCase):
    def test_graph_formats_and_model(self):
        for ratio, dims in r.FORMATS.items():
            graph=r.workflow("gaming",ratio,42)
            self.assertEqual(graph["1"]["inputs"]["ckpt_name"],r.MODEL_NAME)
            self.assertEqual((graph["4"]["inputs"]["width"],graph["4"]["inputs"]["height"]),dims)
            self.assertEqual(graph["2"]["inputs"]["text"],"gaming")
            self.assertEqual(graph["5"]["inputs"]["seed"],42)

    def test_validation(self):
        for prompt,ratio in ((" ","16:9"),("hello","1:1")):
            with self.assertRaises(ValueError):
                r.workflow(prompt,ratio,1)

    @patch.object(r.request,"urlopen")
    def test_verified_download_and_cache(self, open_url):
        data=b"test model bytes"
        open_url.return_value=Response(data)
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"model"
            sha=hashlib.sha256(data).hexdigest()
            r.verified_download("https://example.test/model",target,sha,"test",noop,never)
            self.assertEqual(target.read_bytes(),data)
            self.assertFalse(target.with_name("model.part").exists())
            r.verified_download("https://example.test/model",target,sha,"test",noop,never)
            self.assertEqual(open_url.call_count,1)

    @patch.object(r.request,"urlopen")
    def test_resume_uses_range_and_appends(self, open_url):
        data=b"test model bytes"
        open_url.return_value=Response(data[5:],206,{"Content-Length":str(len(data)-5),"Content-Range":f"bytes 5-{len(data)-1}/{len(data)}"})
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"model"
            target.with_name("model.part").write_bytes(data[:5])
            r.verified_download("https://example.test/model",target,hashlib.sha256(data).hexdigest(),"test",noop,never)
            self.assertEqual(target.read_bytes(),data)
            self.assertEqual(open_url.call_args.args[0].get_header("Range"),"bytes=5-")

    @patch.object(r.request,"urlopen")
    def test_range_ignored_restarts(self, open_url):
        data=b"full"
        open_url.return_value=Response(data)
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"model"
            target.with_name("model.part").write_bytes(b"partial")
            r.verified_download("https://example.test/model",target,hashlib.sha256(data).hexdigest(),"test",noop,never)
            self.assertEqual(target.read_bytes(),data)

    @patch.object(r.request,"urlopen",return_value=Response(b"corrupt"))
    def test_bad_hash_never_promoted(self, open_url):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"model"
            with self.assertRaisesRegex(RuntimeError,"Контрольная сумма"):
                r.verified_download("https://example.test/model",target,"0"*64,"test",noop,never)
            self.assertFalse(target.exists())

    def test_cancel_before_network_preserves_partial(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"model"
            part=target.with_name("model.part"); part.write_bytes(b"partial")
            with patch.object(r.request,"urlopen") as opener:
                with self.assertRaises(r.PreviewCancelled):
                    r.verified_download("https://example.test/model",target,"0"*64,"test",noop,lambda:True)
                opener.assert_not_called()
            self.assertEqual(part.read_bytes(),b"partial")

    def test_verified_marker_invalidated_on_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/r.MODEL_RELATIVE; p.parent.mkdir(parents=True)
            p.write_bytes(b"test")
            self.assertFalse(r.model_ready(root))
            r.record_model_verified(p)
            self.assertTrue(r.model_ready(root))
            p.write_bytes(b"changed")
            self.assertFalse(r.model_ready(root))

    @patch.object(r,"api")
    def test_render_writes_only_png(self, api):
        image=b"\x89PNG\r\n\x1a\nimage"
        history={"test":{"outputs":{"7":{"images":[{"filename":"test.png","subfolder":"","type":"output"}]}}}}
        api.side_effect=[json.dumps({"prompt_id":"test"}).encode(),json.dumps(history).encode(),image]
        proc=Mock(); proc.poll.return_value=None
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"cover.png"
            self.assertEqual(r.render("http://127.0.0.1:1234",proc,{},output,noop,never),str(output))
            self.assertEqual(output.read_bytes(),image)

    @patch.object(r,"api")
    def test_render_detects_backend_error(self, api):
        api.side_effect=[b'{"prompt_id":"test"}', b'{"test":{"status":{"status_str":"error"}}}']
        proc=Mock(); proc.poll.return_value=None
        with self.assertRaisesRegex(RuntimeError,"Ошибка генерации"):
            r.render("http://127.0.0.1:1234",proc,{},Path("unused"),noop,never)

    @patch.object(r,"api")
    def test_render_rejects_non_png(self, api):
        history={"test":{"outputs":{"7":{"images":[{"filename":"test.png","subfolder":"","type":"output"}]}}}}
        api.side_effect=[b'{"prompt_id":"test"}',json.dumps(history).encode(),b"invalid"]
        proc=Mock(); proc.poll.return_value=None
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"cover.png"
            with self.assertRaisesRegex(RuntimeError,"не вернул PNG"):
                r.render("http://127.0.0.1:1234",proc,{},output,noop,never)
            self.assertFalse(output.exists())

    def test_managed_process_is_stopped_on_success_and_failure(self):
        for failure in (False,True):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as d:
                root=Path(d)/"runtime"; root.mkdir()
                process=Mock()
                with patch.object(r,"ensure_runtime"), patch.object(r,"wait_ready"), patch.object(r,"stop_process") as stop, patch.object(r.subprocess,"Popen",return_value=process) as popen, patch.object(r,"render") as render:
                    if failure:
                        render.side_effect=RuntimeError("test")
                        with self.assertRaisesRegex(RuntimeError,"test"):
                            r.generate_preview("test","16:9",Path(d)/"out.png",noop,never,root,Path(d)/"log")
                    else:
                        render.return_value="output"
                        self.assertEqual(r.generate_preview("test","16:9",Path(d)/"out.png",noop,never,root,Path(d)/"log"),"output")
                    stop.assert_called_once_with(process)
                    args=popen.call_args.args[0]
                    self.assertIn("127.0.0.1",args)
                    self.assertIn("--lowvram",args)
                    self.assertIn("--disable-api-nodes",args)
                    self.assertNotIn("--auto-launch",args)

if __name__=="__main__":
    unittest.main()
