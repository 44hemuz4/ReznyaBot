import os
import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock,patch
from types import SimpleNamespace
import numpy as np
from clipbot.database import Database
from clipbot.services.job_service import JobService
from clipbot.services.clip_service import ClipService
from clipbot.processing.highlights import requested_count, pause_cuts, kept_intervals
from clipbot.processing.candidate_finder import ClipCandidate
from clipbot.processing.smart_candidates import select, semantic_prompt, apply_semantic, proposals
from clipbot.processing.whisper_audio import transcribe_chunks
from clipbot.processing.audio_events import classify_waveform
from clipbot.services.model_manager import model_groups, remove_model_group

class ComfortTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def wav(self,length=6):
        path=self.root/"sample.wav"
        with wave.open(str(path),"wb") as w:
            w.setparams((1,2,16000,0,"NONE","not compressed"))
            w.writeframes(np.zeros(16000*length,dtype="<i2").tobytes())
        return path
    def test_prompt_count_and_migration(self):
        db=Database(self.root/"x.sqlite")
        jobs=JobService(db)
        jid=jobs.create_job("https://www.twitch.tv/videos/123456",5,30,"9:16","720p",editor_prompt="Сделай 1 клип, где я рейджу",game_profile="dota",trim_pauses=True)
        j=jobs.get_job(jid)
        self.assertEqual(j["clip_count"],1)
        self.assertEqual(j["game_profile"],"dota")
        self.assertEqual(j["trim_pauses"],1)
        self.assertEqual(j["editor_prompt"],"Сделай 1 клип, где я рейджу")
        self.assertEqual(requested_count("фейлы на 20 минуте",5),5)
        self.assertEqual(requested_count("два ролика",5),2)
        with self.assertRaises(ValueError): requested_count("99 клипов",5)
        db.execute("UPDATE jobs SET status='paused' WHERE id=?",(jid,))
        self.assertEqual(jobs.resume_paused(),1)
        self.assertEqual(jobs.get_job(jid)["status"],"queued")
    def test_query_requires_semantic_match_and_history_dedup(self):
        requested=ClipCandidate(10,30,70,"фейл",{"semantic_available":1,"query_match":.9})
        unrelated=ClipCandidate(40,60,99,"случайный крик",{"semantic_available":1,"query_match":.4})
        unknown=ClipCandidate(70,90,100,"фейл",{})
        self.assertEqual(select([requested,unrelated,unknown],3,editor_prompt="фейлы"),[requested])
        self.assertFalse(select([requested],1,history=[ClipCandidate(12,32,1,"",{})]))
    def test_prompt_context_and_potential(self):
        c=ClipCandidate(10,40,50,"",{})
        prompt=semantic_prompt(c,[],[15,20,30],100,30,"","all","ищи фейлы","Dota")
        self.assertIn("ищи фейлы",prompt); self.assertIn("Dota",prompt)
        apply_semantic(c,dict(score=80,query_match=90,audience=77,start=10,end=40),[],100,30,[15,20,30])
        self.assertEqual(c.features["audience_potential"],77)
        self.assertEqual(c.features["query_match"],.9)
    def test_pause_cut_protects_speech_and_movement(self):
        quiet=[0]*20; rows=[(0.,0.,0.)]*20
        cuts=pause_cuts(0,20,quiet,[dict(start=3,end=6)],(rows,1))
        self.assertTrue(cuts)
        self.assertTrue(all(not(a<6 and b>3) for a,b in cuts))
        self.assertGreaterEqual(sum(b-a for a,b in kept_intervals(20,cuts)),8)
        self.assertEqual(pause_cuts(0,20,quiet,[],([(1.,0.,0.)]*20,1)),[])
        self.assertEqual(pause_cuts(0,20,quiet,[],None),[])
    def test_yamnet_score_mapping(self):
        session=Mock()
        scores=np.zeros((10,521),dtype=np.float32); scores[2,13]=.8; scores[4,9]=.6
        session.run.return_value=[scores]; session.get_inputs.return_value=[SimpleNamespace(name="waveform")]
        laugh,shout=classify_waveform(self.wav(),session,lambda:None)
        self.assertEqual(len(laugh),6); self.assertAlmostEqual(max(laugh),.8)
        self.assertAlmostEqual(max(shout),.6)
        c=proposals([0]*20,20,[],10,laughter=[.9]*20,shouting=[.7]*20,audio_model="yamnet")[0]
        self.assertAlmostEqual(c.features["laugh_signal"],.9)
        self.assertAlmostEqual(c.features["shout_signal"],.7)
    def test_whisper_resumes_completed_chunks(self):
        model=Mock(); model.transcribe.return_value=([SimpleNamespace(start=0.,end=1.,text="слово",words=[])],None)
        checkpoint=self.root/"cp.json"; path=self.wav(6)
        def report(pos,total):
            if pos>=2: raise RuntimeError("pause")
        with self.assertRaisesRegex(RuntimeError,"pause"):
            transcribe_chunks(model,path,checkpoint,["same"],lambda:None,report,chunk_seconds=2)
        state=json.loads(checkpoint.read_text()); self.assertEqual(state["next_frame"],32000)
        model.reset_mock()
        transcribe_chunks(model,path,checkpoint,["same"],lambda:None,lambda *_:None,chunk_seconds=2)
        self.assertEqual(model.transcribe.call_count,2)
        self.assertEqual(json.loads(checkpoint.read_text())["next_frame"],96000)
    def test_publish_status_and_undo(self):
        db=Database(self.root/"x.sqlite"); jobs=JobService(db)
        jid=jobs.create_job("https://www.twitch.tv/videos/123456",1,30,"9:16","720p")
        service=ClipService(db)
        clip=dict(id="c",job_id=jid,file_path=str(self.root/"c.mp4"),title="x",start_sec=0,end_sec=10,duration=10)
        service.add_clip(clip); service.save_feedback("c",1); service.set_published("c",True)
        service.add_clip(clip)
        self.assertEqual(service.list_clips()[0]["rating"],1)
        self.assertEqual(service.get_clip("c")["published"],1)
        service.clear_feedback("c"); self.assertEqual(service.list_clips()[0]["rating"],0)
    def test_model_delete_allowlist(self):
        p=self.root/"whisper"; p.mkdir(); (p/"data").write_bytes(b"abc")
        self.assertIn(("whisper","Whisper · речь",3),list(model_groups(self.root)))
        with self.assertRaises(ValueError): remove_model_group(self.root,"..")
        remove_model_group(self.root,"whisper"); self.assertFalse(p.exists())
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_ffmpeg_cuts_keep_audio_video_in_sync(self):
        try:
            from clipbot.processing.clip_worker import ClipProcessingWorker
            from clipbot.config import ConfigStore
        except ImportError: self.skipTest("PySide6 unavailable")
        source=self.root/"source.mp4"; output=self.root/"cut.mp4"
        subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=size=160x90:rate=25","-f","lavfi","-i","sine=frequency=600:sample_rate=16000","-t","12","-c:v","libx264","-c:a","aac",str(source)],check=True)
        worker=ClipProcessingWorker("test",ConfigStore(self.root/"config.json"))
        worker._remove_pauses("ffmpeg",source,output,12,[(4,8)],True)
        data=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(output)]))
        self.assertAlmostEqual(float(data["format"]["duration"]),8,delta=.2)
        self.assertEqual({s["codec_type"] for s in data["streams"]},{"audio","video"})
