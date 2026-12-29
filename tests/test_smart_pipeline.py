import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clipbot.database import Database
from clipbot.services.job_service import JobService
from clipbot.services.clip_service import ClipService
from clipbot.services.learning import build,predictor,train_if_needed,vector
from clipbot.processing.smart_candidates import proposals,pool_candidates,select,apply_semantic,parse_hint_times,forced_candidates,analyze_pool
from clipbot.processing.candidate_finder import ClipCandidate
from clipbot.processing.subtitles import write_ass
from clipbot.processing.visual import scan_visual,best_reference,frame_jpeg
from clipbot.processing.vertical_layout import build_vertical_filter


class SmartTests(unittest.TestCase):
    def test_silent_gameplay_proposal(self):
        rows=[(.01,.05,.4)]*15+[(.3,.15,.4)]*15+[(.01,.05,.4)]*30
        c=proposals([0]*120,120,[],20,(rows,2))
        self.assertTrue(30 <= (c[0].start_sec+c[0].end_sec)/2 <=60)
        self.assertGreater(c[0].features["visual_motion"],.5)
        self.assertTrue(pool_candidates(c,3))

    def test_semantic_boundaries_and_cover_relative(self):
        c=ClipCandidate(10,40,75,"",{})
        segments=[dict(start=12,end=16,text="Начало"),dict(start=27,end=30,text="Ура!")]
        apply_semantic(c,dict(score=90,start=12,end=31,category="epic",visual=80,cover_time=28,title="Победа"),segments,100,30,[15,22,28])
        self.assertEqual((c.start_sec,c.end_sec),(12,31))
        self.assertEqual(c.features["cover_time"],16)
        self.assertIn("Ура",c.transcript)
        self.assertEqual(c.features["category"],"epic")
        apply_semantic(c,dict(score=60,start=-100,end=200),segments,100,30,[15,22,28])
        self.assertEqual((c.start_sec,c.end_sec),(12,31))
        with self.assertRaises(ValueError):
            apply_semantic(c,dict(score="NaN"),segments,100,30,[15,22,28])

    def test_select_nonoverlap_and_dedup(self):
        text="раз два три четыре пять шесть семь восемь девять десять"
        candidates=[ClipCandidate(0,20,99,text,{}),ClipCandidate(10,30,95,"other",{}),
                    ClipCandidate(40,60,90,text,{}),ClipCandidate(70,90,75,"other",{})]
        self.assertEqual([x.start_sec for x in select(candidates,4)],[0,70])
        self.assertFalse(select(candidates,0))

    def test_hints(self):
        self.assertEqual(parse_hint_times("1:01, 1:02:03; 25"),[61,3723,25])
        with self.assertRaises(ValueError): parse_hint_times("1:65")
        forced=forced_candidates([40,41,999],100,30,[],3)
        self.assertEqual(len(forced),1)
        self.assertTrue(forced[0].start_sec<40<forced[0].end_sec)

    def test_vlm_requests_real_frame_data_and_uses_results(self):
        c=ClipCandidate(0,20,70,"",{})
        class AI:
            def ask(self,prompt,images):
                assert len(images)==3 and all(i=="jpeg" for i in images)
                assert "панчлайн" in prompt
                return dict(score=80,category="epic",visual=90,start=1,end=19)
        with patch("clipbot.processing.smart_candidates.frame_jpeg",return_value="jpeg"):
            self.assertEqual(analyze_pool([c],AI(),"ffmpeg","video",[],50,20,lambda:None,lambda *_:None),1)
        self.assertEqual(c.features["semantic_score"],.8)


class LearningTests(unittest.TestCase):
    def rows(self):
        # Base score deliberately uninformative; visual evidence reliably
        # distinguishes likes from dislikes across independent VODs.
        return [dict(group_id=f"vod{i}",rating=1 if j%2 else -1,features_json=json.dumps(
            dict(ranker="smart_v3",base_score=.5,visual_motion=float(j%2),visual_sustained=float(j%2))))
            for i in range(8) for j in range(10)]

    def test_model_learns_and_beats_baseline(self):
        state=build(self.rows())
        self.assertTrue(state["active"],state)
        self.assertGreater(state["blended_auc"],state["baseline_auc"])
        p=predictor(state)
        self.assertGreater(p(dict(visual_motion=1)),p(dict(visual_motion=0)))

    def test_no_training_from_single_vod_or_few_labels(self):
        self.assertFalse(build(self.rows()[:10])["active"])
        self.assertFalse(build([dict(r,group_id="one") for r in self.rows()])["active"])

    def test_db_state_cached_and_migrated(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Database(Path(tmp)/"db.sqlite")
            jobs=JobService(db); svc=ClipService(db)
            job=jobs.create_job("https://youtu.be/example",2,30,"9:16","720p")
            svc.add_clip(dict(id="c",job_id=job,file_path="c.mp4",title="title",start_sec=0,end_sec=10,duration=10,
                features=dict(ranker="smart_v3",base_score=.4)))
            svc.save_feedback("c",1)
            state=train_if_needed(db)
            self.assertEqual(state["samples"],1)
            self.assertEqual(train_if_needed(db),state)
            db.execute("DELETE FROM jobs WHERE id=?",(job,))
            row=db.fetch_one("SELECT source_group,job_id FROM feedback")
            self.assertEqual(row["source_group"],"https://youtu.be/example")
            self.assertIsNone(row["job_id"])

    def test_local_job_persists_without_copying(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"my video.mp4"; f.write_bytes(b"placeholder")
            db=Database(Path(tmp)/"db.sqlite")
            svc=JobService(db)
            job=svc.create_job(str(f),3,30,"9:16","720p",moment_type="epic",hint_times="1:10")
            row=svc.get_job(job)
            self.assertEqual(row["source"],"local")
            self.assertEqual(row["moment_type"],"epic")
            self.assertEqual(json.loads(row["hint_times"]),[70])
            self.assertEqual(f.read_bytes(),b"placeholder")


class SubtitleTests(unittest.TestCase):
    def test_word_timing_clips_to_range_and_escapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"captions.ass"
            n=write_ass(f,[dict(words=[dict(start=9.8,end=10.4,word="Привет"),dict(start=10.4,end=10.8,word="{bad}"),dict(start=11,end=11.2,word="мир")])],10,11,720,1280,"pop",37)
            s=f.read_text(encoding="utf-8-sig")
            self.assertEqual(n,2)
            self.assertIn("0:00:00.00,0:00:00.40",s)
            self.assertIn("Привет",s)
            self.assertNotIn("{bad}",s)
            self.assertIn(r"\c&H00E5FF&",s)

    @unittest.skipUnless(shutil.which("ffmpeg"),"ffmpeg missing")
    def test_real_render_and_visual_scan(self):
        ffmpeg=shutil.which("ffmpeg")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); video=root/"source.mp4"; ass=root/"captions.ass"
            subprocess.run([ffmpeg,"-v","error","-y","-f","lavfi","-i","testsrc2=s=320x180:r=8:d=4","-c:v","libx264","-threads","1",str(video)],check=True)
            rows,interval=scan_visual(ffmpeg,video,lambda:None,interval=1)
            self.assertEqual(len(rows),4)
            self.assertGreater(max(row[0] for row in rows),0)
            self.assertTrue(0<=best_reference(ffmpeg,video,4,lambda:None)<4)
            self.assertTrue(frame_jpeg(ffmpeg,video,1,lambda:None).startswith("/9j/"))
            write_ass(ass,[dict(words=[dict(start=0,end=2,word="ПРИВЕТ")])],0,4,180,320,"pop",30)
            graph=build_vertical_filter(180,320,"panel",[0,62,33,38],30)
            cmd=[ffmpeg,"-v","error","-ss","0","-i",str(video),"-filter_complex_threads","2","-filter_complex"]
            common=["-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"]
            before=subprocess.run(cmd+[graph,"-map","[vout]"]+common,cwd=root,capture_output=True,check=True).stdout
            after=subprocess.run(cmd+[graph+";[vout]ass=filename=captions.ass[captioned]","-map","[captioned]"]+common,cwd=root,capture_output=True,check=True).stdout
            self.assertEqual(len(before),180*320*3)
            self.assertEqual(len(after),len(before))
            self.assertNotEqual(before,after)
