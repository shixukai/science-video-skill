"""Behavioral checks for isolated, single-category topic discovery."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/science-video-topic-selection"
SCRIPT = "scripts/topic_category.py"
STANDARDS = SKILL / "references/categories"
CIVIL_GROUP = "civil-underground"
MOTION_GROUP = "mechanisms-transmission"
CIVIL = "civil-tunnels"
BRIDGE = "civil-bridges"
MOTION = "mech-fluid-actuation"

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


sync = module("sync_companion_skills", ROOT / "scripts/sync_companion_skills.py")
router = module("topic_category", SKILL / SCRIPT)


class TopicCategoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.run_dir = self.work / "private run"
        self.run_dir.mkdir()

    def cli(self, *args, skill=SKILL, ok=True):
        result = subprocess.run([sys.executable, "-X", "utf8", str(skill / SCRIPT), *args],
                                cwd=self.work, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        if not ok:
            self.assertEqual(result.stdout, "")
        return result.stdout

    def test_routes_match_catalog_and_independent_files(self):
        series = json.loads((ROOT / "config/series-profile.json").read_text(encoding="utf-8"))
        collections = series["operations"]["douyin_collections"]["collections"]
        groups = json.loads((SKILL / "config/category-routes.json").read_text(encoding="utf-8"))
        self.assertEqual([(g["id"], g["title"]) for g in groups],
                         [(g["id"], g["title"]) for g in collections])
        self.assertEqual([len(g["leaves"]) for g in groups], [6, 6, 4, 5])
        self.assertEqual([sum(len(n["children"]) for n in g["leaves"]) for g in groups],
                         [28, 29, 24, 27])
        routes = router.routes()
        for group in groups:
            for branch in group["leaves"]:
                self.assertNotIn(branch["id"], routes)
                self.assertTrue(all(router._leaf(leaf) for leaf in branch["children"]))
        self.assertEqual(set(routes), {p.stem for p in STANDARDS.glob("*.md")})
        for key in routes:
            self.assertNotRegex(router.standard_text(key), r"\]\(|\w+\.md\b", key)

    def test_installed_cli_returns_only_the_requested_standard(self):
        home = self.work / "synthetic home"
        sync.install(sync.plan_sync(ROOT / "skills", home))
        installed = home / "skills" / SKILL.name
        self.assertTrue((installed / "SKILL.md").is_file())
        index = self.cli("index", skill=installed)
        self.assertEqual(len(index.splitlines()), len(router.routes()))
        for key in router.routes():
            with self.subTest(category=key):
                self.assertIn(key, index)
                run_dir = self.work / key
                run_dir.mkdir()
                mode = ["--commissioned"] if router.routes()[key][1].get("commissioned_only") else []
                result = self.cli("load", run_dir, key, *mode, skill=installed)
                self.assertEqual(result, (STANDARDS / f"{key}.md").read_text(encoding="utf-8"))

    def test_picker_shows_four_groups_then_selected_branch_only(self):
        root = json.loads(self.cli("choices"))
        self.assertEqual(root["path"], [])
        self.assertIsNone(root["leaf_id"])
        self.assertEqual([entry["label"] for entry in root["options"]],
                         ["透视日常造物", "解码巅峰工程", "丈量天地寰宇", "探秘生命法则"])
        self.assertTrue(all(not entry["leaf"] for entry in root["options"]))
        engine = json.loads(self.cli("choices", "peak_engineering"))
        self.assertEqual([entry["id"] for entry in engine["options"]],
                         [MOTION_GROUP, CIVIL_GROUP, "transport-systems", "energy-power",
                          "manufacturing-automation", "precision-measurement"])
        self.assertTrue(all(not entry["leaf"] for entry in engine["options"]))
        third = json.loads(self.cli("choices", "peak_engineering", CIVIL_GROUP))
        self.assertIsNone(third["leaf_id"])
        self.assertEqual(third["options"][0]["label"], "盾构与隧道工程")
        self.assertIn(BRIDGE, [entry["id"] for entry in third["options"]])
        self.assertEqual(json.loads(self.cli("choices", "peak_engineering", CIVIL_GROUP, CIVIL)),
                         {"path": ["peak_engineering", CIVIL_GROUP, CIVIL],
                          "leaf_id": CIVIL, "options": []})
        earth = json.loads(self.cli("choices", "earth_and_cosmos"))
        self.assertNotIn("astronomy-space", [entry["id"] for entry in earth["options"]])
        for path in ((CIVIL,), ("life_and_senses", CIVIL_GROUP),
                     ("peak_engineering", CIVIL), ("peak_engineering", CIVIL_GROUP, MOTION), ("earth_and_cosmos", "astronomy-space")):
            self.cli("choices", *path, ok=False)
        self.assertEqual(list(self.run_dir.iterdir()), [])

    def test_military_vehicle_leaf_stays_in_transport_and_loads_alone(self):
        leaf = "transport-military-vehicles"
        path = ("peak_engineering", "transport-systems")
        menu = json.loads(self.cli("choices", *path))
        self.assertIn(
            {"id": leaf, "label": "军用飞机与地面车辆", "leaf": True},
            menu["options"],
        )
        self.assertEqual(json.loads(self.cli("choices", *path, leaf))["leaf_id"], leaf)
        self.cli("choices", "peak_engineering", MOTION_GROUP, leaf, ok=False)
        body = self.cli("load", self.run_dir, leaf)
        self.assertEqual(body, (STANDARDS / f"{leaf}.md").read_text(encoding="utf-8"))
        self.assertIn("non-operational", body)
        self.cli("load", self.run_dir, "transport-road", ok=False)

    def test_every_open_leaf_is_reachable_without_reading_any_standard(self):
        seen = set()
        with patch.object(router, "standard_text") as read:
            def walk(path):
                menu = router.choices(path)
                self.assertEqual(menu["path"], path)
                if menu["leaf_id"]:
                    self.assertEqual(len(path), 3)
                    self.assertEqual(menu["leaf_id"], path[-1])
                    self.assertEqual(menu["options"], [])
                    self.assertNotIn(path[-1], seen)
                    seen.add(path[-1])
                else:
                    self.assertTrue(menu["options"])
                    for option in menu["options"]:
                        self.assertEqual(option["leaf"], len(path) == 2)
                        walk([*path, option["id"]])
            walk([])
            read.assert_not_called()
        self.assertEqual(seen, {key for key, (_, leaf) in router.routes().items()
                                if not leaf.get("commissioned_only")})
        self.assertEqual(list(self.run_dir.iterdir()), [])

    def test_third_level_is_picked_before_any_standard_can_be_loaded(self):
        menu = [{"id": "engineering", "title": "工程", "leaves": [
            {"id": "structures", "title": "结构", "children": [
                {"id": CIVIL, "title": "地基", "outcome": "Load path"},
                {"id": "joints", "title": "连接", "outcome": "Fit"},
                {"id": "reserved", "title": "保留", "commissioned_only": True},
            ]},
            {"id": MOTION, "title": "传动", "outcome": "Motion"},
        ]}]
        with patch.object(router, "category_index", return_value=menu), \
                patch.object(router, "standard_text", return_value="one body") as read:
            branch = router.choices(["engineering"])
            self.assertEqual([c["id"] for c in branch["options"]], ["structures", MOTION])
            self.assertFalse(branch["options"][0]["leaf"])
            second = router.choices(["engineering", "structures"])
            self.assertIsNone(second["leaf_id"])
            self.assertEqual([c["id"] for c in second["options"]], [CIVIL, "joints"])
            with self.assertRaises(ValueError):
                router.load(self.run_dir, "structures")
            with self.assertRaises(ValueError):
                router.choices(["engineering", CIVIL])
            leaf = router.choices(["engineering", "structures", CIVIL])
            self.assertEqual(leaf["leaf_id"], CIVIL)
            self.assertEqual(leaf["options"], [])
            read.assert_not_called()
            self.assertEqual(router.load(self.run_dir, leaf["leaf_id"]), "one body")
            read.assert_called_once_with(CIVIL)

    def test_one_file_read_and_no_switch_on_retry(self):
        opened = []
        original = Path.open

        def trace(p, *args, **kwargs):
            if p.suffix == ".md":
                opened.append(p)
            return original(p, *args, **kwargs)

        with patch.object(Path, "open", trace):
            router.routes()
            router.choices([])
            router.choices(["peak_engineering"])
            router.choices(["peak_engineering", CIVIL_GROUP])
            router.choices(["peak_engineering", CIVIL_GROUP, CIVIL])
            self.assertEqual(opened, [])
            router.load(self.run_dir, CIVIL)
            for sibling in (BRIDGE, MOTION):
                with self.assertRaises(ValueError):
                    router.load(self.run_dir, sibling)
            with self.assertRaises(ValueError):
                router.load(self.run_dir, CIVIL, commissioned=True)
        self.assertEqual(opened, [STANDARDS / f"{CIVIL}.md"])
        self.assertEqual(self.cli("load", self.run_dir, CIVIL), router.standard_text(CIVIL))

    def test_invalid_or_multiple_ids_do_not_bind_or_emit_a_standard(self):
        for keys in ((), ("peak_engineering",), (CIVIL_GROUP,), ("../editorial-screen",), (CIVIL, MOTION),
                     (CIVIL + "," + MOTION,), ("",)):
            self.cli("load", self.run_dir, *keys, ok=False)
        self.assertEqual(list(self.run_dir.iterdir()), [])

    def test_commissioned_only_route_cannot_enter_editorial_pool(self):
        reserved = [key for key, (_, leaf) in router.routes().items() if leaf.get("commissioned_only")]
        self.assertEqual(len(reserved), 6)
        self.cli("load", self.run_dir, "astronomy-space", "--commissioned", ok=False)
        for key in reserved:
            with self.subTest(key=key):
                run = self.work / key
                run.mkdir()
                self.cli("choices", "earth_and_cosmos", "astronomy-space", key, ok=False)
                self.cli("load", run, key, ok=False)
                self.assertEqual(list(run.iterdir()), [])
                self.cli("load", run, key, "--commissioned")
                source = self.work / "outline.json"
                source.write_text(json.dumps({"items": [{"category_id": key}]}), encoding="utf-8")
                self.cli("check", run, source, ok=False)

    def test_old_parent_binding_is_preserved_and_never_mapped_to_a_leaf(self):
        binding = self.run_dir / router.BINDING
        prior = json.dumps({"category_id": CIVIL_GROUP, "commissioned": False}).encode()
        binding.write_bytes(prior)
        self.cli("load", self.run_dir, CIVIL, ok=False)
        source = self.work / "old-outline.json"
        source.write_text(json.dumps({"items": [{"category_id": CIVIL_GROUP}]}), encoding="utf-8")
        self.cli("check", self.run_dir, source, ok=False)
        self.assertEqual(binding.read_bytes(), prior)
        new = self.work / "explicit new run"
        new.mkdir()
        self.assertEqual(self.cli("load", new, CIVIL), router.standard_text(CIVIL))

    def test_outline_requires_the_bound_leaf_on_every_row(self):
        source = self.work / "outline.json"
        row = {"category_id": CIVIL}
        valid = json.dumps({"items": [row, row]})
        source.write_text(valid, encoding="utf-8")
        self.cli("check", self.run_dir, source, ok=False)
        self.cli("load", self.run_dir, CIVIL)
        self.assertIn("topic-outline", self.cli("check", self.run_dir, source))
        for items in ([], [row, {}], [row, {"category_id": MOTION}], [row, None]):
            source.write_text(json.dumps({"items": items}), encoding="utf-8")
            self.cli("check", self.run_dir, source, ok=False)
        source.write_text('{"items":[{"category_id":"x","category_id":"civil-tunnels"}]}',
                          encoding="utf-8")
        self.cli("check", self.run_dir, source, ok=False)

    def test_missing_or_invalid_standard_fails_closed_and_same_leaf_can_retry(self):
        original = Path.read_text
        source = self.work / "outline.json"
        source.write_text(json.dumps({"items": [{"category_id": CIVIL}]}), encoding="utf-8")
        for bad in (FileNotFoundError(), "", "# Incomplete"):
            def broken(p, *args, **kwargs):
                if p == STANDARDS / f"{CIVIL}.md":
                    if isinstance(bad, Exception):
                        raise bad
                    return bad
                return original(p, *args, **kwargs)

            with patch.object(Path, "read_text", broken):
                with self.assertRaises((OSError, ValueError)):
                    router.load(self.run_dir, CIVIL)
                with self.assertRaises((OSError, ValueError)):
                    router.check(self.run_dir, source)
            with self.assertRaises(ValueError):
                router.load(self.run_dir, MOTION)
        self.assertEqual(router.load(self.run_dir, CIVIL), router.standard_text(CIVIL))

    def test_change_in_one_category_cannot_affect_another(self):
        original = Path.read_text
        before = router.load(self.run_dir, CIVIL)
        other = self.work / "other"
        other.mkdir()
        sibling = STANDARDS / f"{MOTION}.md"
        source = self.work / "outline.json"
        source.write_text(json.dumps({"items": [{"category_id": MOTION}]}), encoding="utf-8")
        routes = router.routes()

        def changed(p, *args, **kwargs):
            result = original(p, *args, **kwargs)
            return result + "\nNew machine-only rule." if p == sibling else result

        with patch.object(Path, "read_text", changed):
            self.assertIn("machine-only", router.load(other, MOTION))
            self.assertEqual(router.load(self.run_dir, CIVIL), before)
            self.assertEqual(router.routes(), routes)
            router.check(other, source)
            with self.assertRaises(ValueError):
                router.check(self.run_dir, source)

    def test_run_directory_and_corrupt_binding_fail_closed(self):
        for path in (SKILL, ROOT, STANDARDS, self.work / "missing"):
            with self.assertRaises(ValueError):
                router.binding_path(path)
        binding = self.run_dir / router.BINDING
        binding.write_bytes(b"")
        self.cli("load", self.run_dir, CIVIL, ok=False)
        self.assertEqual(binding.read_bytes(), b"")


if __name__ == "__main__":
    unittest.main()
