"""Stage publication uses private synthetic packages; no configured storage or live media."""
import os
from pathlib import Path
import unittest
from unittest import mock

import deliver_episode as delivery
import test_review_r7_delivery as fixture
from test_review_r9_transfer import contents


class StageCommitTests(unittest.TestCase):
    def setUp(self):
        c = self.c = fixture.DeliveryEvidenceTests()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.receipt()
        self.local = [*c.stage, "--local-only", "--local-out-dir", str(c.root / "local")]
        self.targets = [(c.stage, c.out / "review-pending/test"),
                        (c.release, c.out / "release-candidate/test"),
                        (self.local, c.root / "local/test")]
        self.index = c.out / delivery.topic_index.TOPIC_INDEX_FILENAME

    def test_destination_appears_or_changes_owner_during_copy(self):
        copy = delivery.copy_file_verified
        for command, dst in self.targets:
            for replace, present in ((False, False), (True, False), (True, True)):
                with self.subTest(dst=dst, replace=replace, present=present):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if present:
                        dst.mkdir()
                        (dst / "old").write_bytes(b"first owner")
                    call = [*command, "--replace"] if replace else command
                    changed = []

                    def insert(source, target):
                        if not changed:
                            if present:
                                dst.rename(dst.with_name("displaced"))
                            dst.mkdir()
                            (dst / "foreign").write_bytes(b"other task")
                            changed.append(dst.stat().st_ino)
                        return copy(source, target)

                    with mock.patch.object(delivery, "copy_file_verified", insert):
                        self.c.cli(call, 2)
                    self.assertEqual(changed, [dst.stat().st_ino])
                    self.assertEqual(contents(dst), {"foreign": b"other task"})
                    if present:
                        self.assertEqual(contents(dst.with_name("displaced")), {"old": b"first owner"})
                    self.assertFalse(self.index.exists())
                    dst.rename(dst.with_name(f"other-{replace}-{present}"))

    def test_index_failure_before_and_after_write_is_retryable_without_replace(self):
        upsert = delivery.topic_index.upsert_topic_index
        for command, dst in self.targets[:2]:
            prior = self.index.read_bytes() if self.index.exists() else None
            for after in (False, True):
                with self.subTest(dst=dst, after=after):
                    def fail(root, **fields):
                        if after:
                            upsert(root, **fields)
                        raise OSError("injected upsert failure")

                    with mock.patch.object(delivery.topic_index, "upsert_topic_index", fail):
                        self.assertIn("injected upsert failure", self.c.cli(command, 2)["message"])
                    self.assertFalse(dst.exists())
                    self.assertEqual(self.index.read_bytes() if self.index.exists() else None, prior)
            result = self.c.cli(command)
            self.assertEqual(result["topic_index_sync"]["index_path"], str(self.index))
            self.c.cli(["inspect", *self.c.base, "--tier", dst.parent.name])

    def test_empty_foreign_destination_at_the_rename_is_not_overwritten(self):
        rename = delivery._rename_no_replace
        for command, dst in self.targets:
            with self.subTest(dst=dst):
                prior = self.index.read_bytes() if self.index.exists() else None
                created = []

                def race(source, target):
                    if target == dst:
                        dst.mkdir()
                        created.append(dst.stat().st_ino)
                    rename(source, target)

                with mock.patch.object(delivery, "_rename_no_replace", race):
                    self.c.cli(command, 2)
                self.assertEqual(created, [dst.stat().st_ino])
                self.assertEqual(list(dst.iterdir()), [])
                self.assertEqual(self.index.read_bytes() if self.index.exists() else None, prior)
                self.c.cli(command, 2)
                dst.rmdir()
                self.c.cli(command)

    def test_live_index_install_failure_before_and_after_replace(self):
        replace = os.replace
        for command, dst in self.targets[:2]:
            prior = self.index.read_bytes() if self.index.exists() else None
            for after in (False, True):
                with self.subTest(dst=dst, after=after):
                    failed = []

                    def fault(source, target):
                        if target == self.index and not failed:
                            self.assertFalse(dst.exists())
                            failed.append(True)
                            if after:
                                replace(source, target)
                            raise OSError("injected index install failure")
                        replace(source, target)

                    with mock.patch.object(os, "replace", fault):
                        self.assertIn("injected index install failure", self.c.cli(command, 2)["message"])
                    self.assertEqual(failed, [True])
                    self.assertFalse(dst.exists())
                    self.assertEqual(self.index.read_bytes() if self.index.exists() else None, prior)
            self.c.cli(command)

    def test_replace_recovers_original_after_lost_ack_and_retains_it_on_success(self):
        rename = delivery._rename_no_replace
        for command, dst in self.targets:
            with self.subTest(dst=dst):
                self.c.cli(command)
                old = dst.stat().st_ino
                previous = contents(dst)
                prior = self.index.read_bytes()
                attempt = [*command, "--replace", "--notes", "changed"]
                failed = []

                def lost_ack(source, target):
                    rename(source, target)
                    if target == dst and not failed:
                        failed.append(True)
                        raise OSError("lost stage acknowledgement")

                with mock.patch.object(delivery, "_rename_no_replace", lost_ack):
                    error = self.c.cli(attempt, 2)
                self.assertEqual(failed, [True])
                self.assertEqual(dst.stat().st_ino, old)
                self.assertEqual(contents(dst), previous)
                self.assertEqual(self.index.read_bytes(), prior)
                self.assertTrue(Path(error["recovery"]["uncommitted_destination"]).is_dir())
                result = self.c.cli(attempt)
                retained = Path(result["recovery"]["previous_destination"])
                self.assertEqual(retained.stat().st_ino, old)
                self.assertEqual(contents(retained), previous)
                self.assertNotEqual(dst.stat().st_ino, old)
                self.assertNotEqual(contents(dst), previous)
                if command == self.local:
                    self.assertEqual(self.index.read_bytes(), prior)
                    self.assertEqual(result["topic_index_sync"], {"status": "skipped_local_only"})

    def test_existing_destination_conflict_after_backup_keeps_both_owners(self):
        rename = delivery._rename_no_replace
        for command, dst in self.targets:
            with self.subTest(dst=dst):
                dst.mkdir(parents=True)
                (dst / "old").write_bytes(b"original")

                def race(source, target):
                    if target == dst and not dst.exists():
                        dst.mkdir()
                        (dst / "foreign").write_bytes(b"new owner")
                    rename(source, target)

                with mock.patch.object(delivery, "_rename_no_replace", race):
                    result = self.c.cli([*command, "--replace"], 2)
                self.assertFalse(self.index.exists())
                self.assertEqual(contents(dst), {"foreign": b"new owner"})
                backup = Path(result["recovery"]["previous_destination"])
                self.assertEqual(contents(backup), {"old": b"original"})

    def test_rejects_inconsistent_private_index_before_publication(self):
        upsert = delivery.topic_index.upsert_topic_index
        for command, dst in self.targets[:2]:
            with self.subTest(dst=dst):
                def corrupt(work, **fields):
                    self.assertNotEqual(work, self.index.parent)
                    sync = upsert(work, **fields)
                    (work / self.index.name).write_bytes(b"")
                    return sync

                with mock.patch.object(delivery.topic_index, "upsert_topic_index", corrupt):
                    error = self.c.cli(command, 2)
                self.assertIn("read-back failed", error["message"])
                self.assertFalse(dst.exists())
                self.assertFalse(self.index.exists())

    def test_owner_changes_at_backup_syscall_never_publishes_or_discards_any_owner(self):
        rename = delivery._rename_no_replace
        for command, dst in self.targets:
            for obstructed in (False, True):
                with self.subTest(dst=dst, obstructed=obstructed):
                    dst.mkdir(parents=True)
                    (dst / "old").write_bytes(b"first owner")
                    displaced = dst.with_name("parked-" + str(obstructed))
                    moved = []

                    def change_owner(source, target):
                        if source == dst and not moved:
                            dst.rename(displaced)
                            dst.mkdir()
                            (dst / "foreign").write_bytes(b"other task")
                            moved.append(dst.stat().st_ino)
                            rename(source, target)
                            if obstructed:
                                dst.mkdir()
                                (dst / "new").write_bytes(b"third owner")
                        else:
                            rename(source, target)

                    with mock.patch.object(delivery, "_rename_no_replace", change_owner):
                        result = self.c.cli([*command, "--replace"], 2)
                    self.assertFalse(self.index.exists())
                    self.assertEqual(contents(displaced), {"old": b"first owner"})
                    if obstructed:
                        self.assertEqual(contents(dst), {"new": b"third owner"})
                        self.assertNotIn("previous_destination", result["recovery"])
                        other = Path(result["recovery"]["conflicting_backup"])
                    else:
                        other = dst
                    self.assertEqual(moved, [other.stat().st_ino])
                    self.assertEqual(contents(other), {"foreign": b"other task"})
                    dst.rename(dst.with_name("retained-" + str(obstructed)))

    def test_no_native_support_never_falls_back_to_overwrite(self):
        for command, dst in self.targets:
            with self.subTest(dst=dst):
                prior = self.index.read_bytes() if self.index.exists() else None
                with mock.patch.object(delivery, "_rename_no_replace", side_effect=OSError("unsupported")):
                    self.assertIn("unsupported", self.c.cli(command, 2)["message"])
                self.assertFalse(dst.exists())
                self.assertEqual(self.index.read_bytes() if self.index.exists() else None, prior)
                self.c.cli(command)
