import os
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from clipbot.config import ConfigStore
from clipbot.database import Database
from clipbot.processing.portrait_detection import parse_detection, stable_region, locate_portrait
from clipbot.processing.vertical_layout import build_vertical_filter
from clipbot.services.channel_profiles import ChannelProfileService, template, profile_settings, job_snapshot, apply_job_snapshot


def reply(box): return {"found":True,"bbox_2d":box}


class PortraitDetectionTests(unittest.TestCase):
    def test_detect_all_corners_and_reject_invalid_or_main_scene(self):
        for x,y in [(0,0),(750,0),(0,700),(750,700)]:
            self.assertEqual(parse_detection(reply([x,y,x+250,y+300]),"webcam"),[x//10,y//10,25,30])
        self.assertIsNone(parse_detection(reply([400,400,600,600]),"webcam"))
        self.assertIsNone(parse_detection(reply([0,0,1000,1000]),"vtuber"))
        self.assertIsNone(parse_detection(reply([0,0,float("nan"),200]),"vtuber"))
        self.assertIsNone(parse_detection(reply([0,0,1200,300]),"vtuber"))
        self.assertIsNone(parse_detection({"found":False},"vtuber"))

    def test_stability(self):
        self.assertEqual(stable_region([(1,[70,0,30,30]),(2,[71,1,29,30]),(3,[0,70,30,30])]),([70,0,30,31],1))
        self.assertIsNone(stable_region([(1,[0,0,20,20]),(2,[80,80,20,20])]))
        self.assertIsNone(stable_region([(1,[0,0,20,20])]))

    @patch("clipbot.processing.portrait_detection.frame_jpeg",return_value="current")
    @patch("clipbot.processing.portrait_detection._run",return_value=b"jpeg")
    def test_reference_reused_by_appearance_and_not_position(self,run,frame):
        ai=Mock()
        ai.ask.side_effect=[reply([0,600,300,1000]),reply([10,610,300,1000]),{"found":False}]
        rect,ref=locate_portrait(ai,"ffmpeg","video",[1,2,3],"vtuber",{},lambda:None)
        self.assertEqual(rect,[0,60,30,40]); self.assertEqual(ref["kind"],"vtuber")
        ai.reset_mock(); ai.ask.side_effect=[reply([750,0,1000,300])]*3
        rect,new=locate_portrait(ai,"ffmpeg","other-video",[1,2,3],"vtuber",ref,lambda:None)
        self.assertEqual(rect,[75,0,25,30]); self.assertFalse(new)
        self.assertEqual(ai.ask.call_args.args[1],[ref["image"],"current"])
        self.assertEqual(run.call_count,1)

    @patch("clipbot.processing.portrait_detection.frame_jpeg",return_value="current")
    def test_no_guess_on_inconsistent_frames(self,frame):
        ai=Mock(); ai.ask.side_effect=[reply([0,0,250,250]),reply([750,750,1000,1000]),{"found":False}]
        self.assertEqual(locate_portrait(ai,"ffmpeg","video",[1,2,3],"webcam",{},lambda:None),(None,{}))

    def test_presets_snapshot_and_reference_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            config=ConfigStore(Path(d)/"config.json")
            db=Database(Path(d)/"db.sqlite")
            svc=ChannelProfileService(db)
            a=svc.create("A","",template("vtuber",config))
            b=svc.create("B","",template("webcam",config))
            c=svc.create("C","",template("custom",config))
            self.assertEqual(profile_settings(svc.get(a))["portrait_preset"],"vtuber")
            self.assertEqual(profile_settings(svc.get(b))["portrait_preset"],"webcam")
            self.assertEqual(profile_settings(svc.get(c))["portrait_preset"],"custom")
            self.assertTrue(svc.remember_reference(a,"vtuber",{"kind":"vtuber","image":"image"}))
            self.assertFalse(svc.remember_reference(a,"vtuber",{"kind":"vtuber","image":"new"}))
            self.assertFalse(svc.reference(b,"vtuber"))
            self.assertEqual(svc.reference(a,"vtuber")["image"],"image")
            svc.reset_reference(a); self.assertFalse(svc.reference(a,"vtuber"))
            snapshot=job_snapshot(svc.get(b),config)
            self.assertEqual(apply_job_snapshot(config.data,{"profile_settings_json":json.dumps(snapshot)})["portrait_preset"],"webcam")

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg unavailable")
    def test_separate_main_and_camera_regions_really_render(self):
        import numpy as np
        source="color=c=blue:s=320x180:r=1,drawbox=x=0:y=0:w=100:h=180:color=red:t=fill,drawbox=x=230:y=0:w=90:h=54:color=green:t=fill"
        graph=build_vertical_filter(90,160,"panel",[72,0,28,30],30,[0,0,30,100])
        raw=subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i",source,"-filter_complex_threads","1","-filter_complex",graph,"-map","[vout]","-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
        frame=np.frombuffer(raw,dtype=np.uint8).reshape((160,90,3))
        self.assertGreater(frame[40,45,0],200)
        self.assertGreater(frame[145,45,1],80)

    def test_qt_auto_and_custom_forms(self):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        try:
            from PySide6.QtWidgets import QApplication
            from clipbot.ui.pages.streamers import StreamersPage
        except ImportError: self.skipTest("PySide6 unavailable")
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            config=ConfigStore(Path(d)/"config.json")
            db=Database(Path(d)/"db.sqlite")
            svc=ChannelProfileService(db)
            a=svc.create("A","",template("vtuber",config))
            b=svc.create("B","",template("custom",config))
            page=StreamersPage(db,config)
            self.assertEqual(page.preset.currentData(),"vtuber")
            self.assertTrue(page.crop_panel.isHidden())
            page.selector.setCurrentIndex(page.selector.findData(b))
            self.assertFalse(page.crop_panel.isHidden())
            page.vertical.selection.setCurrentIndex(1)
            page.vertical._selection_rect([10,10,50,80])
            self.assertTrue(page._save())
            self.assertEqual(profile_settings(svc.get(b))["content_rect"],[10,10,50,80])
