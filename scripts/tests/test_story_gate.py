"""Offline story review regressions. No real production approvals."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import story_gate as gate


from tests_story_fixture import fixture


class StoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.script = Path(temp.name) / "text.txt"
        self.script.write_text("先用普通白球，再换成重白球。换回普通白球，球又退回来了。", encoding="utf8")

    def test_bad_opening_even_with_pass_labels(self):
        self.script.write_text("这一杆，白球怎么也进袋了？换回普通白球，它又退回来了。右边那颗更重。", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "换回"):
            gate.require(fixture(self.script))

    def test_no_stale_or_missing_review(self):
        with self.assertRaises(ValueError):
            gate.require(self.script)
        self.assertTrue(gate.require(fixture(self.script)))
        self.script.write_text("New script", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "stale"):
            gate.require(self.script)

    def test_fail_closed(self):
        for mutate in (lambda d:d.update(decision="reject"), lambda d:d.update(blockers=["missing setup"]),
                       lambda d:d.update(reviewer=d["author"]), lambda d:d.update(cold_read=False),
                       lambda d:d.update(payoff=""), lambda d:d["pauses"].pop(),
                       lambda d:d["pauses"][0].update(depends_on=[3]),
                       lambda d:d["pauses"][1].update(decision="reject"),
                       lambda d:d["pauses"][1].update(quote="fake")):
            p = gate.review_path(fixture(self.script))
            data = json.loads(p.read_text("utf8"))
            mutate(data)
            p.write_text(json.dumps(data),"utf8")
            with self.assertRaisesRegex(ValueError, "STORY BLOCKED"):
                gate.require(self.script)

    def test_unreviewed_offline_entrypoints(self):
        import blender_batch, colab_cli, gemini_api_cli
        from unittest.mock import Mock, patch
        from types import SimpleNamespace
        for name in ("image", "video"):
            runner = Mock()
            with self.assertRaisesRegex(ValueError, "STORY BLOCKED"):
                getattr(gemini_api_cli,"cmd_"+name)(SimpleNamespace(dry_run=False), runner=runner)
            runner.assert_not_called()
        with self.assertRaisesRegex(ValueError,"STORY BLOCKED"):
            blender_batch.main(["run","job","--blender","blender","--story-script",str(self.script)])
        for cmd, flags in [("blender-stills",["--frames","1","--out-dir","stills","--visual-plan",str(self.script)]),
                           ("blender-render",["--frame-start","1","--frame-end","4","--output","video.mp4","--visual-review",str(self.script)])]:
            args = colab_cli.build_parser().parse_args([cmd,"-s","story-test","--blend",str(self.script),*flags])
            with patch.object(colab_cli.visual_gate,"plan"), patch.object(colab_cli.visual_gate,"review"), patch.object(colab_cli,"resolve_transport") as transport:
                self.assertEqual(args.func(args),2)
                transport.assert_not_called()
