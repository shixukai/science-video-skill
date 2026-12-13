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
        return {"category_id": "civil-underground", "topic": self.topic,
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
        self.assertEqual(self.cli(ROUTER, "load", self.round, "civil-underground").returncode, 0)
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
