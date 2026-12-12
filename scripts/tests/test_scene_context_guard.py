"""Synthetic assembly evidence. These tests cannot confirm geometry or user intent."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from stage_checks import Checks
from scene_context_guard import validate_scene_context
from cover_fixture import png, ref


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.frames={}
        for i,name in enumerate(("whole_scene","object_midshot","mechanism_closeup")):
            filename=name+".png"
            png(self.root/filename,48,27,(i*50,60,80))
            self.frames[name]=dict(ref(self.root,filename),note="Synthetic observation "+name)
        self.frames["whole_scene"].update(complete_host_visible=True,setting_fits_action=True)
        self.frames["object_midshot"].update(mounting_visible=True,same_host=True)
        self.frames["mechanism_closeup"].update(local_reveal_only=True,same_host=True)
        self.hook=dict(host_relation="part_of_host",host_system="synthetic machine",
                       whole_to_part_bridge="Follow the belt to the pulley")
        self.plan=dict(setting="bench",activity="test",why_here="securing assembly",
                       support_and_drive="motor and bolted mount",local_reveal="hide only cap",
                       return_to_host="restore cap and pull back")
        self.data={"topic_alignment":{"opening":{"hook":self.hook}},
                   "design":{"production_route":"controlled_3d","scene_context":self.plan,
                             "keyframe_scales":self.frames}}

    def errors(self,full=True):
        c=Checks(self.data,self.root)
        validate_scene_context(c,inspect_frames=full)
        return c.errors

    def test_plan_does_not_need_renders_but_sample_does(self):
        self.assertEqual(self.errors(),[])
        self.frames.clear()
        self.assertEqual(self.errors(False),[])
        self.assertTrue(self.errors())

    def test_incomplete_or_unexplained_scene_fails(self):
        for field in tuple(self.plan):
            value=self.plan.pop(field)
            self.assertIn(field,str(self.errors(False)))
            self.plan[field]=value
        self.hook.pop("host_relation")
        self.assertTrue(self.errors(False))

    def test_disconnected_part_or_unsuitable_setting_blocks_sample(self):
        for frame in self.frames.values():
            for key in [k for k,v in frame.items() if v is True]:
                frame[key]=False
                self.assertIn(key,str(self.errors()))
                frame[key]=True

    def test_renaming_one_closeup_does_not_show_an_assembly(self):
        a=self.frames["mechanism_closeup"]
        self.frames["whole_scene"].update(file=a["file"],sha256=a["sha256"])
        self.assertIn("distinct view",str(self.errors()))

    def test_standalone_does_not_invent_parent(self):
        self.hook["host_relation"]="standalone"
        self.frames.clear()
        self.assertEqual(self.errors(),[])
        self.plan.pop("why_here")
        self.assertTrue(self.errors())
