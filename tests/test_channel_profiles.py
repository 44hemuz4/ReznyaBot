import os
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from clipbot.config import ConfigStore
from clipbot.database import Database
from clipbot.services.channel_profiles import ChannelProfileService, template, profile_settings, apply_job_snapshot
from clipbot.services.job_service import JobService
from clipbot.services.clip_service import ClipService
from clipbot.processing.vertical_layout import build_vertical_filter

class ChannelProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.config=ConfigStore(self.root/"config.json")
        self.db=Database(self.root/"db.sqlite")
        self.profiles=ChannelProfileService(self.db)
        self.jobs=JobService(self.db,self.config)
        self.gaming=self.profiles.create("Gaming","игры",template("gaming",self.config))
        self.irl=self.profiles.create("IRL","разговоры",template("irl",self.config))

    def job(self,pid):
        return self.jobs.create_job("https://www.twitch.tv/videos/123456",3,30,"9:16","720p",streamer_profile_id=pid)

    def test_two_profiles_persist_and_freeze_at_enqueue(self):
        game_settings=profile_settings(self.profiles.get(self.gaming),self.config)
        irl_settings=profile_settings(self.profiles.get(self.irl),self.config)
        self.assertEqual(game_settings["avatar_rect"],[0,62,33,38])
        self.assertEqual(irl_settings["avatar_rect"],[72,0,28,30])
        jid=self.job(self.gaming); second=self.job(self.irl)
        game_settings.update(avatar_rect=[10,70,20,20],subtitles="off")
        self.profiles.update(self.gaming,"Renamed","updated",game_settings)
        self.config.set("avatar_rect",[0,0,80,80])
        first=apply_job_snapshot(self.config.data,self.jobs.get_job(jid))
        other=apply_job_snapshot(self.config.data,self.jobs.get_job(second))
        self.assertEqual(first["avatar_rect"],[0,62,33,38])
        self.assertEqual(other["avatar_rect"],[72,0,28,30])
        self.assertNotEqual(first["subtitles"],"off")
        self.assertEqual(self.jobs.get_job(jid)["profile_notes"],"игры")
        self.assertEqual(self.jobs.get_job(jid)["profile_name"],"Gaming")
        reopened=ChannelProfileService(Database(self.db.path))
        self.assertEqual(profile_settings(reopened.get(self.gaming))["avatar_rect"],[10,70,20,20])
        self.assertEqual(profile_settings(reopened.get(self.irl))["avatar_rect"],[72,0,28,30])

    def test_delete_profile_retains_jobs_and_clips(self):
        jid=self.job(self.irl)
        service=ClipService(self.db)
        service.add_clip(dict(id="c",job_id=jid,file_path=str(self.root/"a.mp4"),title="x",start_sec=0,end_sec=10,duration=10))
        service.save_feedback("c",1)
        self.profiles.delete(self.irl)
        self.assertEqual(service.list_clips()[0]["profile_name"],"IRL")
        self.assertEqual(service.list_clips()[0]["streamer_profile_id"],self.irl)
        self.assertEqual(service.list_clips()[0]["rating"],1)
        self.assertEqual(apply_job_snapshot(self.config.data,self.jobs.get_job(jid))["avatar_rect"],[72,0,28,30])
        with self.assertRaises(ValueError): self.job(self.irl)

    def test_only_content_keys_override_worker(self):
        job={"profile_settings_json":json.dumps({"avatar_rect":[72,0,28,30],"output_dir":"evil","cookies_file":"secret","max_temp_gb":0})}
        runtime=apply_job_snapshot(self.config.data,job)
        self.assertEqual(runtime["avatar_rect"],[72,0,28,30])
        for key in ("output_dir","cookies_file","max_temp_gb"): self.assertEqual(runtime[key],self.config.get(key))

    def test_legacy_profile_inherits_global_until_saved(self):
        self.db.execute("INSERT INTO streamer_profiles(id,name,notes,created_at) VALUES('legacy','Old','old notes','2026')")
        self.config.set("avatar_rect",[70,5,20,25])
        profile=profile_settings(self.profiles.get("legacy"),self.config)
        self.assertEqual(profile["avatar_rect"],[70,5,20,25])
        jid=self.job("legacy")
        self.assertEqual(self.jobs.get_job(jid)["profile_notes"],"old notes")
        self.assertEqual(apply_job_snapshot(self.config.data,self.jobs.get_job(jid))["avatar_rect"],[70,5,20,25])

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg unavailable")
    def test_actual_ffmpeg_uses_distinct_camera_regions(self):
        import numpy as np
        colors=[]
        for pid in (self.gaming,self.irl):
            cfg=apply_job_snapshot(self.config.data,self.jobs.get_job(self.job(pid)))
            graph=build_vertical_filter(90,160,cfg["vertical_layout_mode"],cfg["avatar_rect"],cfg["avatar_height"])
            source="color=c=blue:s=320x180:r=1,drawbox=x=0:y=110:w=106:h=70:color=red:t=fill,drawbox=x=230:y=0:w=90:h=54:color=green:t=fill"
            raw=subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i",source,"-filter_complex_threads","1","-filter_complex",graph,"-map","[vout]","-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
            frame=np.frombuffer(raw,dtype=np.uint8).reshape((160,90,3))
            colors.append(frame[148,45].tolist())
        self.assertGreater(colors[0][0],200)
        self.assertLess(colors[0][1],40)
        self.assertGreater(colors[1][1],80)
        self.assertLess(colors[1][0],40)

    def test_qt_profile_switch_populates_form_and_keeps_saved_crop(self):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        try:
            from PySide6.QtWidgets import QApplication
            from clipbot.ui.pages.streamers import StreamersPage
            from clipbot.ui.pages.new_task import NewTaskPage
        except ImportError: self.skipTest("PySide6 unavailable")
        app=QApplication.instance() or QApplication([])
        page=StreamersPage(self.db,self.config)
        page.selector.setCurrentIndex(page.selector.findData(self.gaming))
        self.assertEqual(page.vertical.values()["avatar_rect"],[0,62,33,38])
        page.vertical._set_rect([5,65,30,30])
        page.clip_count.setValue(8)
        self.assertTrue(page._save())
        page.selector.setCurrentIndex(page.selector.findData(self.irl))
        self.assertEqual(page.vertical.values()["avatar_rect"],[72,0,28,30])
        task=NewTaskPage(self.jobs,self.config)
        task.profile.setCurrentIndex(task.profile.findData(self.gaming))
        self.assertEqual(task.clip_count.value(),8)
        task.profile.setCurrentIndex(task.profile.findData(self.irl))
        self.assertEqual(task.clip_count.value(),5)
        page.selector.setCurrentIndex(page.selector.findData(self.gaming))
        self.assertEqual(page.vertical.values()["avatar_rect"],[5,65,30,30])
        self.assertEqual(self.config.get("avatar_rect"),[0,62,33,38])
