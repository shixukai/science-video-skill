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
        self.choice=dict(use=False,reason="Unrestricted camera orbit",shot_scope="All shots",
                         treatment="Native workshop",
                         review=dict(status="pass",frame=ref(self.root,"whole_scene.png"),
                                     observation="Synthetic native room with attached supports"))
        self.data["design"]["cinematic_2d_background"]=self.choice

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

    def test_location_plan_and_full_host_cannot_replace_the_decision(self):
        for bad in [None,0,1,"no","yes",[]]:
            self.choice["use"]=bad
            self.assertIn("separate true/false",str(self.errors(False)))
        self.data["design"].pop("cinematic_2d_background")
        self.assertIn("cinematic_2d_background",str(self.errors(False)))

    def test_visible_panorama_requires_source_and_occlusion(self):
        self.choice.update(use=True,treatment="Visible spherical panorama")
        self.assertIn("requires source",str(self.errors(False)))
        self.choice["source"]="Synthetic panoramic environment"
        self.assertIn("depth_and_occlusion",str(self.errors(False)))
        self.choice["depth_and_occlusion"]="Foreground stays in front of the panorama"
        self.choice["review"]["observation"]="Synthetic visible room with clear mount"
        self.assertEqual(self.errors(),[])

    def test_negative_decision_needs_a_reason_and_an_alternative(self):
        self.choice.pop("reason")
        self.choice.pop("treatment")
        issues=str(self.errors(False))
        self.assertIn("requires reason",issues)
        self.assertIn("requires treatment",issues)

    def test_review_is_distinct_and_binds_actual_bytes(self):
        self.hook["host_relation"]="standalone"
        self.choice["review"]["status"]="pending"
        self.assertEqual(self.errors(False),[])
        self.assertIn("own visual review",str(self.errors()))
        self.choice["review"]["status"]="pass"
        self.choice["review"]["frame"]["sha256"]="0"*64
        self.assertIn("hash stale",str(self.errors()))

    def test_non_blender_route_also_requires_a_decision(self):
        self.hook["host_relation"]="standalone"
        self.data["design"]={"production_route":"google_flow"}
        self.assertIn("cinematic_2d_background",str(self.errors(False)))
