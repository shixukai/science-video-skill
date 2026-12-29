"""Offline story review and review-delta regressions. No real production approvals."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_delta
from review_impact import IMPACT_KEYS
import story_gate as gate


from tests_story_fixture import fixture, reviewed_discourse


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

    def test_external_review_eligibility_applies_to_cold_read_and_to_revision_base(self):
        parent = self.script.parent / "original.txt"
        self._write_passed_cold_read(parent, "First. Second. Third. Fourth. Fifth. Sixth. Seventh.".replace(".", "。"))
        sidecar = gate.review_path(parent)
        prior = json.loads(sidecar.read_bytes())
        self.script.write_text(parent.read_text("utf8").replace("Third","Revised third"), "utf8")
        for change in (dict(revoked=True), dict(formal_evidence=False, purpose="G1-A"),
                       dict(internal_only=True), dict(schema=True), dict(kind="surface_study_only_v1")):
            sidecar.write_text(json.dumps(dict(prior, **change)), "utf8")
            with self.assertRaises(ValueError):
                gate.require(parent)
            with self.assertRaises(ValueError):
                gate.draft(self.script, self.script.read_bytes(), base=parent)
        sidecar.write_text(json.dumps(dict(prior, review_history=[dict(revoked=True)])), "utf8")
        self.assertTrue(gate.require(parent))
        self.assertTrue(gate.draft(self.script, self.script.read_bytes(), base=parent)["revision"])

    def test_no_stale_or_missing_review(self):
        with self.assertRaises(ValueError):
            gate.require(self.script)
        self.assertTrue(gate.require(fixture(self.script)))
        self.script.write_text("New script", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "stale"):
            gate.require(self.script)

    def test_unreviewed_or_omitted_body_question_blocks_verify(self):
        self.script.write_text("硬推阻力太大。贴得这么紧，油怎么进去？", encoding="utf8")
        sidecar = gate.review_path(fixture(self.script))
        data = json.loads(sidecar.read_text("utf8"))
        question, = data["mid_body_questions"]
        self.assertIsNone(question["natural_follow_from_previous"])
        self.assertEqual(question["reason"], "")
        for questions in ([question], [dict(question, natural_follow_from_previous=True)], []):
            data["mid_body_questions"] = questions
            sidecar.write_text(json.dumps(data), "utf8")
            with self.assertRaisesRegex(ValueError, "pause 3: .*mid-body question"):
                gate.require(self.script)

    def test_causal_statement_requires_whole_script_checks(self):
        self.script.write_text("桨和轴得抱紧，怎么还要打油？硬推阻力太大。要把它推上去，就得先打油。", "utf8")
        sidecar = gate.review_path(fixture(self.script))
        data = json.loads(sidecar.read_text("utf8"))
        self.assertEqual(data["mid_body_questions"], [])
        self.assertTrue(gate.require(self.script))
        for key in ("full_text_bare_read", "problem_solution_continuity", "no_unjustified_mid_body_questions"):
            invalid = dict(data, discourse_coherence={**data["discourse_coherence"], key: 1})
            sidecar.write_text(json.dumps(invalid), "utf8")
            with self.assertRaisesRegex(ValueError, key):
                gate.require(self.script)

    def test_door_repair_preserves_spoken_context_and_verified_question(self):
        text = "车门合上了。为什么还要动一下？门往里收了一点。看门边这圈胶条。胶条拉着门往里走。门压紧了胶条。再看旁边的窗。窗一直没动。"
        self._write_passed_cold_read(self.script, text, deps_map={2: [1], 3: [1], 5: [4], 6: [5], 7: [], 8: [7]})
        sidecar = gate.review_path(self.script)
        data = json.loads(sidecar.read_text("utf8"))
        question, = data["mid_body_questions"]
        question.update(natural_follow_from_previous=True, reason="合上以后还有动作，引出了观众的疑问。")
        data.update(decision="reject", blockers=["第5句把受压的胶条说成了主动拉门的部件"])
        data["pauses"][4]["decision"] = "reject"
        sidecar.write_text(json.dumps(data), "utf8")
        revised = self.script.with_name("revised.txt")
        revised.write_text(text.replace("胶条拉着门往里走", "连杆带着门往里收"), "utf8")
        draft = gate.draft(revised, revised.read_bytes(), base=self.script)
        self.assertEqual(draft["revision"]["required_recheck_pauses"], [4, 5, 6])
        self.assertEqual(draft["mid_body_questions"], [question])
        self.assertFalse(draft["cold_read"] or draft["discourse_coherence"]["full_text_bare_read"])
        draft.update(decision="pass", reviewer="independent reader", causal_chain="连杆带门内收，门压紧胶条。")
        draft["discourse_coherence"].update(problem_solution_continuity=True,
                                             no_unjustified_mid_body_questions=True)
        for pid, note in enumerate(("先交代胶条位置", "连杆带动门内收", "门边胶条受压"), 4):
            draft["pauses"][pid-1].update(decision="pass", understood=note)
        gate.review_path(revised).write_text(json.dumps(draft), "utf8")
        self.assertTrue(gate.require(revised))
        draft["discourse_coherence"]["problem_solution_continuity"] = False
        gate.review_path(revised).write_text(json.dumps(draft), "utf8")
        with self.assertRaisesRegex(ValueError, "problem_solution_continuity"):
            gate.require(revised)
        revised.write_text(text.replace("合上", "关上"), "utf8")
        changed = gate.draft(revised, revised.read_bytes(), base=self.script)
        self.assertIsNone(changed["mid_body_questions"][0]["natural_follow_from_previous"])

    def test_legacy_review_with_unregistered_question_keeps_hash_binding(self):
        self.script.write_text("阻力太大。怎么减阻？", "utf8")
        sidecar = gate.review_path(fixture(self.script))
        data = json.loads(sidecar.read_text("utf8"))
        del data["discourse_coherence"], data["mid_body_questions"]
        data["schema"] = 1
        del data["impact_version"]
        sidecar.write_text(json.dumps(data), "utf8")
        self.assertTrue(gate.require(self.script))
        self.script.write_text("阻力太大。怎么减阻？油怎么进去？", "utf8")
        with self.assertRaisesRegex(ValueError, "stale sha256"):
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

    def _write_passed_cold_read(self, path, text, *, deps_map=None, suggestions=None, pause_suggestions=None):
        path.write_text(text, encoding="utf8")
        data = gate.draft(path, path.read_bytes())
        reviewed_discourse(data)
        if suggestions is None:
            data.pop("suggestions", None)  # Also exercises legacy schema compatibility when None
        else:
            data["suggestions"] = suggestions
        data.update(
            author="script_author",
            reviewer="independent_critic",
            cold_read=True,
            decision="pass",
            opening="Everyday observation sets up a clear physical puzzle.",
            causal_chain="Force path moves from trigger through constraint to outcome.",
            payoff="Visible change resolves the opening puzzle cleanly.",
            possible_misreading="Listener might confuse pressure with total force; ruled out by area setup.",
        )
        for idx, row in enumerate(data["pauses"], 1):
            deps = (deps_map or {}).get(idx, [idx - 1] if idx > 1 else [])
            row.update(
                understood=f"Cold listener understanding at pause {idx} ({path.stem})",
                depends_on=deps,
                decision="pass",
            )
            if pause_suggestions and idx in pause_suggestions:
                row["suggestions"] = pause_suggestions[idx]
        gate.review_path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
        return path

    def test_minor_suggestions_batch_by_frequency_and_block_on_demonstrated_harm(self):
        v1 = self.script.parent / "v1.txt"
        clear = dict(impact_checks=dict.fromkeys(IMPACT_KEYS, False),
                     evidence="Cold read kept the same subject and sequence throughout.")
        self._write_passed_cold_read(
            v1,
            "杯里装满凉水。\n盖上一张薄纸片。\n把杯子慢慢倒过来。\n纸片稳稳托住了整杯水。\n如果在杯底扎一个小针孔。\n空气顺着小孔钻进杯顶。\n纸片和水就一起掉下来了。",
            suggestions=[
                {**clear, "owner": "captions", "root_cause": "line_break_balance", "pauses": [2, 4],
                 "issue": "Keep two-word verb phrases together on mobile", "disposition": "batch_fix"},
                "Optional rhythm preference: slightly longer breath before pause 5",
            ],
            pause_suggestions={
                2: [{**clear, "owner": "script", "root_cause": "connector_polish", "issue": "Use lighter spoken transition"}],
                6: [{**clear, "owner": "script", "root_cause": "connector_polish", "issue": "Use lighter spoken transition"}],
                5: [{"owner": "script", "root_cause": "optional_wording", "issue": "Could say 细针孔",
                     "preference_only": True}],
            },
        )
        # Non-blocking minor suggestions do not cause automatic reject
        self.assertTrue(gate.require(v1))

        summary = gate.deduplicate_suggestions(gate._collect_all_suggestions(
            json.loads(gate.review_path(v1).read_text("utf8"))
        ))
        self.assertEqual(summary["escalated_blockers"], [])
        self.assertEqual(len(summary["batched_by_owner"]["script"]), 1)
        self.assertEqual(summary["batched_by_owner"]["script"][0]["pauses"], [2, 6])
        self.assertEqual(len(summary["batched_by_owner"]["captions"]), 1)
        self.assertEqual(summary["batched_by_owner"]["captions"][0]["pauses"], [2, 4])
        self.assertEqual(len(summary["advisory_suggestions"]), 2)

        # Smuggling a hard requirement or severe error into suggestions fails closed
        bad = json.loads(gate.review_path(v1).read_text("utf8"))
        bad["suggestions"].append({"category": "science_error", "issue": "Wrong atmospheric direction"})
        gate.review_path(v1).write_text(json.dumps(bad, ensure_ascii=False), "utf8")
        with self.assertRaisesRegex(ValueError, "cannot be downgraded"):
            gate.require(v1)

        # Frequency flags a batch for review. Actual comprehension loss is a blocker.
        cum = json.loads(gate.review_path(v1).read_text("utf8"))
        cum["suggestions"] = [
            {**clear, "owner": "script", "root_cause": "additive_list_fatigue", "pauses": [1, 2, 4, 6],
             "issue": "Repeated encyclopedia connectors flatten causal momentum", "disposition": "batch_fix"}
        ]
        gate.review_path(v1).write_text(json.dumps(cum, ensure_ascii=False), "utf8")
        self.assertTrue(gate.require(v1))
        self.assertTrue(gate.deduplicate_suggestions(cum["suggestions"])["batched_by_owner"]["script"][0]["repeated"])
        for change in (dict(state="pending_sample"), dict(category="permission"), dict(category="comprehension_failure")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "cannot be downgraded"):
                gate.deduplicate_suggestions([dict(cum["suggestions"][0], **change)])
        cum["suggestions"][0].update(accumulates_to_blocker=True,
                                     impact="Repeated omissions make pressure appear to increase when it drops.")
        gate.review_path(v1).write_text(json.dumps(cum, ensure_ascii=False), "utf8")
        with self.assertRaisesRegex(ValueError, "four actual harms for P0"):
            gate.require(v1)

    def test_current_and_legacy_suggestion_boundaries(self):
        path = gate.review_path(fixture(self.script))
        current = json.loads(path.read_bytes())
        self.assertEqual((current["schema"], current["impact_version"]), (2, 1))
        legacy = dict(current, schema=1)
        del legacy["impact_version"]
        minor = dict(issue="Shorter connector", severity="P2")
        path.write_text(json.dumps(dict(legacy, suggestions=[minor])))
        self.assertTrue(gate.require(self.script))
        with self.assertRaises(ValueError):
            gate.deduplicate_suggestions([dict(issue="Unknown impact")])
        for record in (dict(legacy, suggestions=[dict(issue="No classification")]),
                       dict(legacy, impact_version=1, suggestions=[minor]),
                       dict(current, impact_version=True), dict(current, impact_version=None),
                       {k: v for k, v in current.items() if k != "impact_version"}):
            with self.subTest(record=record), self.assertRaises(ValueError):
                path.write_text(json.dumps(record))
                gate.require(self.script)
        current["pauses"][0]["suggestions"] = [minor]
        path.write_text(json.dumps(current))
        with self.assertRaisesRegex(ValueError, "impact_checks"):
            gate.main(["batch-suggestions", str(path)])
        revised = self.script.with_name("change.txt")
        revised.write_text("New text.", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "impact_checks"):
            gate.draft(revised, revised.read_bytes(), base=self.script)

    def test_scoped_revision_reuses_unchanged_and_rechecks_adjacent_and_dependents(self):
        v1 = self.script.parent / "ep_v1.txt"
        # 7 pauses: pause 6 explicitly depends on pause 3; pauses 1, 5, 7 do not depend on pause 3.
        deps = {1: [], 2: [1], 3: [2], 4: [2], 5: [1], 6: [3], 7: [5]}
        self._write_passed_cold_read(
            v1,
            "普通钢球从轨道滑下。\n磁铁吸在轨道中间。\n钢球撞上磁铁后停住了。\n右侧第一颗球几乎没动。\n现在在磁铁右边再排三颗钢球。\n左边钢球再撞上去时最右边的球猛地弹飞了。\n中间的钢球却稳稳贴在磁铁上。",
            deps_map=deps,
        )
        self.assertTrue(gate.require(v1))

        # Unchanged bytes cannot reopen a new revision review
        v_same = self.script.parent / "ep_same.txt"
        v_same.write_bytes(v1.read_bytes())
        with self.assertRaisesRegex(ValueError, "unchanged from base"):
            gate.draft(v_same, v_same.read_bytes(), base=v1)

        # Localized edit to pause 3 only
        v2 = self.script.parent / "ep_v2.txt"
        v2.write_text(
            "普通钢球从轨道滑下。\n磁铁吸在轨道中间。\n慢速钢球轻轻碰上磁铁外侧就停住了。\n右侧第一颗球几乎没动。\n现在在磁铁右边再排三颗钢球。\n左边钢球再撞上去时最右边的球猛地弹飞了。\n中间的钢球却稳稳贴在磁铁上。",
            encoding="utf8",
        )
        draft_v2 = gate.draft(v2, v2.read_bytes(), base=v1)
        # Changed: [3]; Adjacent: [2, 4]; Dependent on 3: [6]; Reused: [1, 5, 7]
        self.assertEqual(draft_v2["revision"]["changed_pauses"], [3])
        self.assertEqual(draft_v2["revision"]["required_recheck_pauses"], [2, 3, 4, 6])
        self.assertEqual(draft_v2["revision"]["reused_pauses"], [1, 5, 7])
        for pid in (1, 5, 7):
            self.assertEqual(draft_v2["pauses"][pid - 1]["decision"], "pass")
            self.assertEqual(draft_v2["pauses"][pid - 1]["reused_from"], pid)
        for pid in (2, 3, 4, 6):
            self.assertEqual(draft_v2["pauses"][pid - 1]["decision"], "pending")
            self.assertNotIn("reused_from", draft_v2["pauses"][pid - 1])

        draft_v2["reviewer"] = "scoped_critic"
        reviewed_discourse(draft_v2)
        draft_v2["decision"] = "pass"
        for pid in (2, 3, 4, 6):
            draft_v2["pauses"][pid - 1]["understood"] = f"Scoped recheck understanding for pause {pid}"
            draft_v2["pauses"][pid - 1]["decision"] = "pass"
        gate.review_path(v2).write_text(json.dumps(draft_v2, ensure_ascii=False, indent=2), "utf8")
        self.assertTrue(gate.require(v2))
        v3 = self.script.parent / "ep_v3.txt"
        v3.write_text(v2.read_text("utf8").replace("稳稳", "紧紧"), "utf8")
        clean = gate.review_path(v2).read_bytes()
        next_review = gate.draft(v3, v3.read_bytes(), base=v2)
        self.assertIn(1, next_review["revision"]["reused_pauses"])
        next_review.update(reviewer="next independent reader",decision="pass",payoff="Rechecked final position")
        reviewed_discourse(next_review)
        for pid in next_review["revision"]["required_recheck_pauses"]:
            next_review["pauses"][pid-1].update(understood=f"Next revision interpretation of pause {pid}",decision="pass")
        gate.review_path(v3).write_text(json.dumps(next_review),"utf8")
        self.assertTrue(gate.require(v3))
        for change in (dict(understood="altered prior interpretation"), dict(depends_on=[2]), dict(reused_from=2)):
            broken = json.loads(clean)
            broken["pauses"][4].update(change)
            gate.review_path(v2).write_text(json.dumps(broken),"utf8")
            with self.assertRaisesRegex(ValueError,"reused pause diverges"):
                gate.draft(v3, v3.read_bytes(), base=v2)
            next_review["revision"]["base_review_sha256"] = hashlib.sha256(gate.review_path(v2).read_bytes()).hexdigest()
            gate.review_path(v3).write_text(json.dumps(next_review),"utf8")
            with self.assertRaisesRegex(ValueError,"reused pause diverges"):
                gate.require(v3)
        gate.review_path(v2).write_bytes(clean)
        # Ancestor v1 still verifies cleanly even with descendant v2 present in the same directory
        self.assertTrue(gate.require(v1))

        # Copy-pasting old conclusions into a fake cold_read without --base is blocked
        v_fake = self.script.parent / "ep_fake.txt"
        v_fake.write_text(
            "普通钢球从轨道滑下。\n磁铁吸在轨道中间。\n换了一颗全新的重钢球撞上去。\n右侧第一颗球几乎没动。\n现在在磁铁右边再排三颗钢球。\n左边钢球再撞上去时最右边的球猛地弹飞了。\n中间的钢球却稳稳贴在磁铁上。",
            encoding="utf8",
        )
        fake_rev = gate.draft(v_fake, v_fake.read_bytes())
        reviewed_discourse(fake_rev)
        v1_rev = json.loads(gate.review_path(v1).read_text("utf8"))
        fake_rev.update(
            author="script_author", reviewer="fake_critic", cold_read=True, decision="pass",
            opening="Fake opening note", causal_chain="Fake causal chain",
            payoff="Fake payoff note", possible_misreading="Fake misreading note",
        )
        for idx, row in enumerate(fake_rev["pauses"]):
            row["decision"] = "pass"
            row["understood"] = (
                v1_rev["pauses"][idx]["understood"] if idx != 2 else "Brand new pause 3 note"
            )
        gate.review_path(v_fake).write_text(json.dumps(fake_rev, ensure_ascii=False), "utf8")
        with self.assertRaisesRegex(ValueError, "copied pause conclusions"):
            gate.require(v_fake)

        # Major rewrite (>50% clauses changed) or missing base evidence blocks scoped_revision
        v_major = self.script.parent / "ep_major.txt"
        v_major.write_text(
            "普通钢球从轨道滑下。\n完全改写的第二句。\n完全改写的第三句。\n完全改写的第四句。\n完全改写的第五句。\n中间的钢球却稳稳贴在磁铁上。",
            encoding="utf8",
        )
        with self.assertRaisesRegex(ValueError, "major script rewrite"):
            gate.draft(v_major, v_major.read_bytes(), base=v1)

        # Tampering with base script bytes invalidates scoped_revision verification
        orig_v1_bytes = v1.read_bytes()
        v1.write_text(orig_v1_bytes.decode("utf8") + "\n补充一句破坏基线哈希。", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "stale or tampered revision base hash"):
            gate.require(v2)
        v1.write_bytes(orig_v1_bytes)

    def test_severe_blocker_breakpoint_and_safe_continuation_reuse(self):
        v1 = self.script.parent / "blk_v1.txt"
        v1.write_text(
            "开场展示完整水壶。\n水烧开时壶嘴冒出白雾。\n这团白雾其实就是看不见的水蒸气。\n所以水蒸气一离开壶嘴就被我们看见了。\n换个角度看壶嘴紧贴出口的那一小段。\n紧贴壶嘴出口两厘米内反而是透明的。\n离开出口遇冷凝成小水滴才变成白雾。",
            encoding="utf8",
        )
        rev1 = gate.draft(v1, v1.read_bytes())
        rev1.update(
            author="writer_a",
            reviewer="critic_b",
            cold_read=True,
            decision="reject",
            blockers=["pause 3: factual science error equates visible mist with water vapor gas"],
        )
        # Pauses 1, 2 pass; pause 3 rejected; pause 4 (dependent on 3) marked unreviewed;
        # pauses 5, 6, 7 (independent observation from pause 1) safely continued and passed!
        rev1["pauses"][0].update(understood="Intact kettle shown on stove", depends_on=[], decision="pass")
        rev1["pauses"][1].update(understood="White mist appears above spout when boiling", depends_on=[1], decision="pass")
        rev1["pauses"][2].update(understood="Factual error claiming mist is vapor gas", depends_on=[2], decision="reject")
        rev1["pauses"][3].update(understood="", depends_on=[3], decision="unreviewed")
        rev1["pauses"][4].update(understood="Close look right at the spout lip", depends_on=[1], decision="pass")
        rev1["pauses"][5].update(understood="First 2 cm at spout exit is actually transparent", depends_on=[5], decision="pass")
        rev1["pauses"][6].update(understood="Cooling condenses vapor into droplets that look white", depends_on=[5, 6], decision="pass")
        gate.review_path(v1).write_text(json.dumps(rev1, ensure_ascii=False, indent=2), "utf8")

        with self.assertRaisesRegex(ValueError, "STORY BLOCKED"):
            gate.require(v1)

        # Repair pauses 3 and 4 in v2, reusing unaffected passed pauses (1, 6, 7; 2 & 5 are adjacent context)
        v2 = self.script.parent / "blk_v2.txt"
        v2.write_text(
            "开场展示完整水壶。\n水烧开时壶嘴冒出白雾。\n这团白雾其实不是水蒸气而是细小水滴。\n真正的水蒸气本身是透明看不见的。\n换个角度看壶嘴紧贴出口的那一小段。\n紧贴壶嘴出口两厘米内反而是透明的。\n离开出口遇冷凝成小水滴才变成白雾。",
            encoding="utf8",
        )
        draft2 = gate.draft(v2, v2.read_bytes(), base=v1)
        self.assertEqual(draft2["revision"]["reused_pauses"], [1, 6, 7])
        self.assertEqual(draft2["revision"]["required_recheck_pauses"], [2, 3, 4, 5])


class ReviewDeltaWorkflowTests(unittest.TestCase):
    def test_triage_batches_minor_halts_severe_and_preserves_isolation(self):
        segments = [
            {"id": "SH1", "depends_on": []},
            {"id": "SH2", "depends_on": ["SH1"]},
            {"id": "SH3", "depends_on": ["SH2"]},
            {"id": "SH4", "depends_on": ["SH1"]},
            {"id": "SH5", "depends_on": ["SH4"]},
        ]
        # Premature aggregation across unfinished independent Round-1 passes is rejected
        with self.assertRaisesRegex(ValueError, "complete in isolation"):
            review_delta.triage_findings({
                "segments": segments,
                "independent_passes": [
                    {"reviewer": "g5_explanation", "status": "completed", "findings": []},
                    {"reviewer": "g5_expression", "status": "in_progress", "findings": [
                        {"severity": "P2", "owner": "captions", "root_cause": "kerning", "issue": "Tighten space"}
                    ]},
                ],
            })

        # Severe blocker mixed with cross-segment minor defects and optional preference
        result = review_delta.triage_findings({
            "segments": segments,
            "independent_passes": [
                {
                    "reviewer": "g5_explanation",
                    "status": "completed",
                    "findings": [
                        {"id": "F1", "severity": "P1", "category": "key_action_obscured",
                         "owner": "animation", "segment_id": "SH2", "location": "00:12-00:18",
                         "evidence": "Valve gate occluded by opaque wall during speech beat",
                         "impact": "Viewer cannot see which port closes"},
                        {"severity": "P2", "owner": "captions", "root_cause": "unit_spacing",
                         "segment_id": "SH1", "location": "00:04", "issue": "Add thin space before MPa"},
                    ],
                },
                {
                    "reviewer": "g5_expression",
                    "status": "completed",
                    "findings": [
                        {"severity": "P2", "owner": "captions", "root_cause": "unit_spacing",
                         "segment_id": "SH4", "location": "00:29", "issue": "Add thin space before MPa"},
                        {"severity": "P2", "owner": "art", "root_cause": "rim_warmth",
                         "segment_id": "SH5", "preference_only": True, "issue": "Slightly warmer rim highlight"},
                    ],
                },
            ],
        })
        self.assertTrue(result["has_severe_blockers"])
        self.assertEqual(len(result["immediate_actions"]), 1)
        blk = result["immediate_actions"][0]
        self.assertEqual(blk["id"], "F1")
        self.assertTrue(blk["interrupt_dependent_work"])
        self.assertFalse(blk["reviewer_self_edits_allowed"])
        # SH2 blocked, SH3 depends on SH2 -> unreviewed; SH1, SH4, SH5 remain valid for safe continuation!
        self.assertEqual(result["continuation"]["blocked_segments"], ["SH2"])
        self.assertEqual(result["continuation"]["unreviewed_dependent_segments"], ["SH3"])
        self.assertEqual(result["continuation"]["safe_continue_segments"], ["SH1", "SH4", "SH5"])
        self.assertEqual(result["continuation"]["resume_breakpoint"], "SH2")
        # Duplicate minor root_cause across SH1 & SH4 collapsed into ONE batch entry for captions
        self.assertEqual(len(result["batch_table"]), 1)
        self.assertEqual(result["batch_table"][0]["segments"], ["SH1", "SH4"])
        self.assertEqual(len(result["advisory_preferences"]), 1)

        # Hard requirement cannot be disguised as minor
        with self.assertRaisesRegex(ValueError, "cannot be downgraded"):
            review_delta.triage_findings([
                {"severity": "P2", "hard_requirement": True, "issue": "Skip Mandarin clone check"}
            ])

    def test_plan_recheck_handles_no_reopen_scoped_stalled_and_missing_evidence(self):
        before = {
            "media_sha256": "a" * 64,
            "scope": "G3_sample",
            "verified": True,
            "reviewer": "rev_1",
            "evidence": "Normal-speed watch/listen receipt v1",
            "segments": [
                {"id": "SH1", "sha256": "1" * 64, "depends_on": []},
                {"id": "SH2", "sha256": "2" * 64, "depends_on": ["SH1"]},
                {"id": "SH3", "sha256": "3" * 64, "depends_on": ["SH2"]},
                {"id": "SH4", "sha256": "4" * 64, "depends_on": ["SH1"]},
                {"id": "SH5", "sha256": "5" * 64, "depends_on": ["SH4"]},
                {"id": "SH6", "sha256": "6" * 64, "depends_on": ["SH5"]},
            ],
            "open_issues": [],
        }
        # 1. Unchanged version + preference-only note does NOT reopen review
        same_plus_pref = json.loads(json.dumps(before))
        same_plus_pref["new_notes"] = [
            {"severity": "P2", "preference_only": True, "issue": "Optional camera ease"}
        ]
        no_reopen = review_delta.plan_recheck(before, same_plus_pref)
        self.assertEqual(no_reopen["mode"], "no_reopen")
        self.assertFalse(no_reopen["reopen_review"])

        # 2. Localized fix on SH2: rechecks SH2 (changed), SH1 & SH3 (adjacent/dependent), reuses SH4, SH5, SH6
        after_local = json.loads(json.dumps(before))
        after_local["media_sha256"] = "b" * 64
        after_local["segments"][1]["sha256"] = "9" * 64
        scoped = review_delta.plan_recheck(before, after_local)
        self.assertEqual(scoped["mode"], "scoped_recheck")
        self.assertEqual(scoped["changed_segments"], ["SH2"])
        self.assertEqual(scoped["required_recheck_segments"], ["SH1", "SH2", "SH3"])
        self.assertEqual(scoped["reused_segments"], ["SH4", "SH5", "SH6"])
        self.assertFalse(scoped["claims_full_final_acceptance"])

        # 3. Stalled unresolved issue halts blind retry
        before_fail = json.loads(json.dumps(before))
        before_fail["open_issues"] = [{"id": "BLK-2", "root_cause": "occluded_port", "segment_id": "SH2"}]
        after_stall = json.loads(json.dumps(after_local))
        after_stall["open_issues"] = [{"id": "BLK-2", "root_cause": "occluded_port", "segment_id": "SH2"}]
        stalled = review_delta.plan_recheck(before_fail, after_stall)
        self.assertTrue(stalled["halt_blind_retry"])
        self.assertEqual(stalled["stalled_issues"][0]["root_cause"], "occluded_port")

        # 4. Missing evidence on base segments prevents unverified reuse and forces full review
        before_unverified = json.loads(json.dumps(before))
        before_unverified["verified"] = False
        before_unverified["evidence"] = ""
        full_req = review_delta.plan_recheck(before_unverified, after_local)
        self.assertEqual(full_req["mode"], "full_review_required")
        self.assertEqual(full_req["reused_segments"], [])


if __name__ == "__main__":
    unittest.main()
