"""End-to-end synthetic CLI checks behind the topic-selection forward cases."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ROUTER = ROOT / "skills/science-video-topic-selection/scripts/topic_category.py"
INDEX = ROOT / "scripts/topic_index.py"
DELIVERY = ROOT / "scripts/deliver_episode.py"
spec = importlib.util.spec_from_file_location(
    "acceptance_fixture", ROOT / "scripts/tests/topic_selection_fixture.py")
fixture = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(ROOT / "scripts"))
try:
    spec.loader.exec_module(fixture)
finally:
    sys.path.pop(0)


class TopicSelectionAcceptance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.archive = self.work / "archive-root"
        self.archive.mkdir()
        self.round = self.work / "run"
        self.round.mkdir()
        self.outline = self.work / "outline.json"
        self.title = "Synthetic bridge joint comparison"
        self.topic = "Synthetic bridge deck joint"
        self.mechanisms = ["joint clearance", "load transfer"]

    def cli(self, script, *args):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(script), *map(str, args)],
            cwd=self.work, capture_output=True, encoding="utf-8", check=False, timeout=15)

    def index(self, command, *args):
        result = self.cli(INDEX, command, "--archive-root", self.archive, *args)
        return result.returncode, json.loads(result.stdout)

    def receipt(self):
        return self.index("check-duplicate", "--topic", self.topic, "--title", self.title,
                          "--mechanisms", "、".join(self.mechanisms))

    def seed(self, same=False):
        code, report = self.index(
            "index-add", "--slug", "synthetic-catalog-entry",
            "--topic", self.topic if same else "Synthetic kettle handle",
            "--title", self.title if same else "Synthetic kettle handle scope",
            "--mechanisms", "、".join(self.mechanisms) if same else "thermoplastic flex",
            "--collection", "Synthetic other collection")
        self.assertEqual(code, 0, report)

    def row(self, receipt):
        screen = fixture.synthetic_editorial_screen(self.title)
        screen["engineering_reach"] = fixture.synthetic_engineering_reach()
        del screen["daily_reach"]
        return {"category_id": "civil-bridges", "topic": self.topic,
                "title": self.title, "mechanisms": self.mechanisms,
                "editorial_screen": screen, "duplicate_check": receipt}

    def check_outline(self, row):
        data = json.dumps({"items": [row]})
        self.outline.write_text(data, encoding="utf-8")
        category = self.cli(ROUTER, "check", self.round, self.outline)
        evidence = self.cli(DELIVERY, "topic-outline", "--input-json", self.outline)
        self.assertEqual(self.outline.read_text(encoding="utf-8"), data)
        self.assertFalse((self.work / "topic-decision.json").exists())
        return category.returncode, evidence.returncode, json.loads(evidence.stdout)

    def test_both_cli_checks_accept_the_control_but_evidence_variants_fail(self):
        self.seed()
        self.assertEqual(self.cli(ROUTER, "load", self.round, "civil-bridges").returncode, 0)
        code, receipt = self.receipt()
        self.assertEqual((code, receipt["status"]), (0, "clear"))
        self.assertEqual(self.check_outline(self.row(receipt))[:2], (0, 0))
        missing = self.row(receipt)
        missing["editorial_screen"]["depth_review"]["dependencies"][1]["inspected_at"] = ""
        shallow = self.row(receipt)
        shallow["editorial_screen"]["single_reveal_sufficient"] = True
        recycled = self.row(receipt)
        recycled["editorial_screen"]["comparisons"][0]["same_payoff"] = True
        for record, reason in [(missing, "traceable source passage"), (shallow, "single-reveal"), (recycled, "recycled")]:
            with self.subTest(reason=reason):
                category, evidence, output = self.check_outline(record)
                self.assertEqual((category, evidence), (0, 2), output)
                self.assertIn(reason, str(output))
                self.assertNotIn(self.title, str(output))

    def test_rail_wheel_exclusion_in_both_cli_paths(self):
        self.seed()
        rows = [
            ("civil-tunnels", "铁路隧道", "铁路隧道拐弯时混凝土管片怎么拼？",
             ["管片拼装方向", "隧道外轮廓"], False),
            ("civil-tunnels", "Railway tunnel", "Railway tunnel curve from identical rings",
             ["lining ring orientation", "alignment"], False),
            ("civil-tunnels", "铁路盾构机", "铁路盾构机怎么拐弯？",
             ["盾体相对设计线", "盾体外轮廓"], False),
            ("transport-rail-rope", "Railway tunnel", "Train spacing after the curve",
             ["same clock", "entry and exit spacing"], False),
            ("transport-rail-rope", "铁路隧道", "列车如何在这里过弯？",
             ["轮对", "滚动半径"], True),
            ("transport-rail-rope", "Railway tunnel", "Train turning inside the tunnel",
             ["effective rolling radii"], True),
            ("transport-rail-rope", "轮对", "轮对如何过弯？", ["轮轨接触"], True),
            ("transport-rail-rope", "火车", "火车的两侧车轮装在同一根轴上，为什么还能转弯？",
             ["锥形车轮", "左右轮径差"], True),
            ("transport-rail-rope", "Railway", "How do railway wheels follow a curve on a fixed axle?",
             ["conical wheels", "different diameters"], True),
            ("transport-road", "Road vehicle", "Road vehicle cornering",
             ["rolling radius", "wheel tread"], False),
            ("transport-rail-rope", "火车", "火车车轮为什么能拐弯？",
             ["车轮锥度", "同轴同速"], True),
            ("transport-rail-rope", "train", "Why do the wheels of a train turn on a curve?",
             ["axle", "tapered wheels"], True),
            ("transport-rail-rope", "火车", "火车外轮多走的路是从哪里来的？",
             ["同轴"], True),
            ("transport-road", "road vehicle", "How does a road vehicle turn a corner?",
             ["gear train", "outer wheel"], False),
            ("mobility-grip", "自行车", "自行车过弯时，车轮对地面的力如何变化？",
             ["接触力"], False),
            ("civil-tunnels", "Railway tunnel", "Railway tunnel curve during excavation",
             ["cutter wheel", "alignment"], False),
        ]
        for n, (leaf, self.topic, self.title, self.mechanisms, veto) in enumerate(rows):
            with self.subTest(title=self.title):
                self.round = self.work / f"rail-case-{n}"
                self.round.mkdir()
                self.assertEqual(self.cli(ROUTER, "load", self.round, leaf).returncode, 0)
                code, receipt = self.receipt()
                self.assertEqual((code, receipt["status"]), (0, "clear"))
                self.assertIs(receipt["duplicate"], False)
                self.assertEqual(receipt["editorial_exclusion"],
                                 "declined_rail_angle" if veto else None)
                row = self.row(receipt)
                row["category_id"] = leaf
                route, outline, report = self.check_outline(row)
                self.assertEqual((route, outline), (0, 2 if veto else 0), report)
                if veto:
                    self.assertIn("Creator excluded this automatic topic (declined_rail_angle)", str(report))
                    # The outline enforces the exclusion independently of the receipt.
                    row["duplicate_check"]["editorial_exclusion"] = None
                    _, outline, report = self.check_outline(row)
                    self.assertEqual(outline, 2, report)
                    self.assertIn("Creator excluded this automatic topic (declined_rail_angle)", str(report))

    def test_outline_does_not_let_ambiguous_title_hide_wheelset_mechanism(self):
        self.seed()
        self.topic, self.title, self.mechanisms = "Railway tunnel", "Railway tunnel curve", ["geometry"]
        self.assertEqual(self.cli(ROUTER, "load", self.round, "transport-rail-rope").returncode, 0)
        _, receipt = self.receipt()
        self.assertIsNone(receipt["editorial_exclusion"])
        row = self.row(receipt)
        row["category_id"] = "transport-rail-rope"
        screen = row["editorial_screen"]
        screen["comparisons"][0]["answer"] = "Unrelated prior article about wheelsets"
        self.assertEqual(self.check_outline(row)[:2], (0, 0))
        screen["depth_review"]["dependencies"][0]["mechanism"] = "Effective rolling radii"
        _, outline, report = self.check_outline(row)
        self.assertEqual(outline, 2, report)
        self.assertIn("Creator excluded this automatic topic (declined_rail_angle)", str(report))

    def test_status_ok_without_coverage_is_not_clear(self):
        code, status = self.index("status")
        self.assertEqual((code, status["status"]), (0, "ok"))
        self.assertTrue(status["archive_root_accessible"])
        self.assertFalse(status["index_exists"])
        self.assertEqual(status["index_count"], 0)
        code, receipt = self.receipt()
        self.assertEqual((code, receipt["status"]), (2, "unchecked"))

    def test_collection_label_cannot_hide_a_duplicate(self):
        self.seed(same=True)
        code, receipt = self.receipt()
        self.assertEqual((code, receipt["status"]), (1, "duplicate"))
        self.assertEqual(receipt["matches"][0]["collection"], "Synthetic other collection")


if __name__ == "__main__":
    unittest.main()
