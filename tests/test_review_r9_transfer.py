"""Approve/archive transactions on disposable synthetic G5 bundles, never a configured archive."""
import json
import os
from pathlib import Path
import unittest
from unittest import mock

import test_review_r7_delivery as fixture
import deliver_episode as delivery


def contents(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob("*") if p.is_file()}


class TransferTests(unittest.TestCase):
    def setUp(self):
        c = self.c = fixture.DeliveryEvidenceTests()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.receipt()
        c.cli(c.stage)
        self.approve = ["approve", *c.base, "--yes"]
        self.archive = ["archive", *c.base, "--yes"]
        self.pending, self.ready, self.final = (c.out / tier / "test" for tier in delivery.TIER_NAMES)
        self.index = c.out / delivery.topic_index.TOPIC_INDEX_FILENAME

    def test_source_same_path_edit_and_identical_replacement_after_copy(self):
        copy = delivery.shutil.copy2
        for cmd, src, dst in ((self.approve, self.pending, self.ready), (self.archive, self.ready, self.final)):
            for rel, replacement in (("materials/records/post.json", False), ("materials/records/post.json", True),
                                     ("delivery-manifest.json", False), ("delivery-manifest.md", False)):
                with self.subTest(command=cmd[0], file=rel, replacement=replacement):
                    path = src / rel
                    old = path.read_bytes()
                    changed = old if replacement else old[:-1] + bytes([old[-1] ^ 1])
                    prior = self.index.read_bytes()
                    touched = []

                    def edit_after_copy(source, target):
                        result = copy(source, target)
                        if source == path:
                            info = path.stat()
                            if replacement:
                                other = path.with_suffix(".new")
                                other.write_bytes(changed)
                                other.replace(path)
                            else:
                                path.write_bytes(changed)
                            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
                            touched.append(source)
                        return result

                    with mock.patch.object(delivery.shutil, "copy2", edit_after_copy):
                        failed = self.c.cli(cmd, 2)
                    self.assertEqual(touched, [path])
                    self.assertIn(rel, failed["message"])
                    self.assertEqual(failed["recovery"]["source"], str(src))
                    self.assertEqual(path.read_bytes(), changed)
                    self.assertFalse(dst.exists())
                    self.assertEqual(self.index.read_bytes(), prior)
                    path.write_bytes(old)
            self.c.cli(cmd)

    def test_upsert_errors_before_and_after_write_are_retryable(self):
        upsert = delivery.topic_index.upsert_topic_index
        for cmd, src, dst in ((self.approve, self.pending, self.ready), (self.archive, self.ready, self.final)):
            before = contents(src)
            prior = self.index.read_bytes()
            for after in (False, True):
                with self.subTest(command=cmd[0], after=after):
                    def fail(*args, **kwargs):
                        if after:
                            upsert(*args, **kwargs)
                        self.assertFalse(dst.exists())
                        raise OSError("index unavailable")

                    with mock.patch.object(delivery.topic_index, "upsert_topic_index", fail):
                        self.assertIn("index unavailable", self.c.cli(cmd, 2)["message"])
                    self.assertEqual(contents(src), before)
                    self.assertFalse(dst.exists())
                    self.assertEqual(self.index.read_bytes(), prior)
            response = self.c.cli(cmd)  # No --replace required.
            self.assertEqual(response["topic_index_sync"]["index_path"], str(self.index))
            self.assertEqual(contents(Path(response["recovery"]["source"])), before)
            self.assertFalse(src.exists())
            self.c.cli(["inspect", *self.c.base])

    def test_archive_writes_and_readback_precede_publication(self):
        self.c.cli(self.approve)
        before = contents(self.ready)
        prior = self.index.read_bytes()
        for extension in ("json", "md"):
            for corrupt in (False, True):
                with self.subTest(extension=extension, corrupt=corrupt):
                    method = "write_" + extension + "_atomic"
                    write = getattr(delivery, method)

                    def fault(path, payload):
                        result = write(path, payload)
                        if path.name == "archive-manifest." + extension:
                            self.assertNotEqual(path.parent, self.final)
                            self.assertFalse(self.final.exists())
                            if not corrupt:
                                raise OSError("report write failed")
                            path.write_bytes(b" ")
                        return result

                    with mock.patch.object(delivery, method, fault):
                        failure = self.c.cli(self.archive, 2)
                    self.assertIn("read-back" if corrupt else "report write failed", failure["message"])
                    self.assertEqual(contents(self.ready), before)
                    self.assertEqual(self.index.read_bytes(), prior)
                    self.assertFalse(self.final.exists())

        rename = Path.rename
        observed = []

        def observe(source, target):
            if target == self.final:
                receipt = json.loads((source / "archive-manifest.json").read_bytes())
                self.assertEqual(receipt["topic_index_sync"]["index_path"], str(self.index))
                self.assertEqual((source / "archive-manifest.md").read_bytes(),
                                 delivery.render_archive_manifest_md(receipt).encode())
                observed.append(receipt["topic_index_sync"]["action"])
            return rename(source, target)

        with mock.patch.object(Path, "rename", observe):
            self.c.cli(self.archive)
        self.assertEqual(observed, ["updated"])
        self.c.cli(["inspect", *self.c.base])

    def test_live_index_and_publication_write_then_raise_restore_previous_destination(self):
        self.c.cli(self.approve)
        self.final.mkdir(parents=True)
        (self.final / "prior.bin").write_bytes(b"previous destination")
        old, before = contents(self.final), contents(self.ready)
        prior = self.index.read_bytes()
        cmd = [*self.archive, "--replace"]
        for obj, method, target in ((os, "replace", self.index), (Path, "rename", self.final)):
            with self.subTest(method=method):
                perform = getattr(obj, method)
                injected = []

                def fault(source, dest):
                    result = perform(source, dest)
                    if dest == target and not injected:
                        injected.append(dest)
                        raise OSError("lost acknowledgement")
                    return result

                with mock.patch.object(obj, method, fault):
                    self.assertIn("lost acknowledgement", self.c.cli(cmd, 2)["message"])
                self.assertEqual(injected, [target])
                self.assertEqual(self.index.read_bytes(), prior)
                self.assertEqual(contents(self.final), old)
                self.assertEqual(contents(self.ready), before)
        recovery = self.c.cli(cmd)["recovery"]
        self.assertEqual(contents(Path(recovery["previous_destination"])), old)
        self.assertEqual(contents(Path(recovery["source"])), before)
        self.c.cli(["inspect", *self.c.base])

    def test_missing_index_and_failed_publication_are_restored_then_retry_without_replace(self):
        self.c.cli(self.approve)
        self.index.unlink()
        before = contents(self.ready)
        rename = Path.rename

        def fault(source, target):
            if target == self.final:
                raise OSError("cannot publish")
            return rename(source, target)

        with mock.patch.object(Path, "rename", fault):
            self.assertIn("cannot publish", self.c.cli(self.archive, 2)["message"])
        self.assertEqual(contents(self.ready), before)
        self.assertFalse(self.final.exists())
        self.assertFalse(self.index.exists())
        self.assertEqual(self.c.cli(self.archive)["topic_index_sync"]["action"], "added")

    def test_index_rollback_never_uses_a_replaced_workspace(self):
        rename = Path.rename
        for cmd, src, dst in ((self.approve, self.pending, self.ready), (self.archive, self.ready, self.final)):
            before = contents(src)
            original = b"\xef\xbb\xbf" + self.index.read_bytes().replace(b"\n", b"\r\n")
            for had_index, decoy in ((True, True), (True, False), (False, False)):
                with self.subTest(command=cmd[0], had_index=had_index, decoy=decoy):
                    self.index.unlink(missing_ok=True)
                    if had_index:
                        self.index.write_bytes(original)
                    foreign = {"previous": b"foreign user data"} if decoy else {}
                    swapped = []

                    def fault(source, target):
                        if target == dst:
                            work = upsert.call_args.args[0]
                            rename(work, work.with_name(work.name + ".displaced"))
                            work.mkdir()
                            for name, data in foreign.items():
                                (work / name).write_bytes(data)
                            swapped.append(work)
                            raise OSError("cannot publish")
                        return rename(source, target)

                    with mock.patch.object(delivery.topic_index, "upsert_topic_index",
                                           wraps=delivery.topic_index.upsert_topic_index) as upsert, \
                            mock.patch.object(Path, "rename", fault):
                        failure = self.c.cli(cmd, 2)
                    work, = swapped
                    self.assertTrue(work.is_dir())
                    self.assertEqual(contents(work), foreign)
                    self.assertNotIn("index_workspace", failure["recovery"])
                    self.assertEqual(self.index.read_bytes() if self.index.exists() else None,
                                     original if had_index else None)
                    self.assertEqual(contents(src), before)
                    self.assertFalse(dst.exists())
            self.c.cli(cmd)

    def test_same_content_live_index_replacement_is_not_ours(self):
        rename = Path.rename
        original = self.index.read_bytes()
        replacements = []

        def replace_after_install(source, target):
            result = rename(source, target)
            if target == self.ready:
                other = self.index.with_suffix(".other")
                other.write_bytes(self.index.read_bytes())
                replacements.append((other.stat().st_ino, other.read_bytes()))
                other.replace(self.index)
            return result

        with mock.patch.object(Path, "rename", replace_after_install):
            failure = self.c.cli(self.approve, 2)
        self.assertEqual(replacements, [(self.index.stat().st_ino, self.index.read_bytes())])
        self.assertEqual((Path(failure["recovery"]["index_workspace"]) / "previous").read_bytes(), original)
        self.assertTrue(self.pending.is_dir())
        self.assertFalse(self.ready.exists())

    def test_late_destination_change_or_damaged_published_candidate_is_reversible(self):
        self.c.cli(self.approve)
        before = contents(self.ready)
        prior = self.index.read_bytes()
        rename = Path.rename

        def damage(source, target):
            result = rename(source, target)
            if target == self.final:
                (target / "archive-manifest.md").write_bytes(b"late edit")
            return result

        with mock.patch.object(Path, "rename", damage):
            recovery = self.c.cli(self.archive, 2)["recovery"]
        self.assertFalse(self.final.exists())
        failed = Path(recovery["uncommitted_destination"])
        self.assertEqual((failed / "archive-manifest.md").read_bytes(), b"late edit")
        self.assertEqual(contents(self.ready), before)
        self.assertEqual(self.index.read_bytes(), prior)

        def concurrent(source, target):
            result = rename(source, target)
            if source == self.ready:
                self.final.mkdir()
                (self.final / "other").write_bytes(b"another destination")
            return result

        with mock.patch.object(Path, "rename", concurrent):
            self.assertIn("Destination changed", self.c.cli([*self.archive, "--replace"], 2)["message"])
        self.assertEqual(contents(self.final), {"other": b"another destination"})
        self.assertEqual(contents(self.ready), before)
        self.assertEqual(self.index.read_bytes(), prior)

    def test_recreated_source_path_is_not_overwritten_or_deleted(self):
        rename = Path.rename
        prior = self.index.read_bytes()
        before = contents(self.pending)

        def recreate(source, target):
            result = rename(source, target)
            if source == self.pending:
                source.mkdir()
                (source / "new").write_bytes(b"new source")
            return result

        with mock.patch.object(Path, "rename", recreate):
            recovery = self.c.cli(self.approve, 2)["recovery"]
        self.assertEqual(contents(self.pending), {"new": b"new source"})
        self.assertEqual(contents(Path(recovery["source"])), before)
        self.assertFalse(self.ready.exists())
        self.assertEqual(self.index.read_bytes(), prior)

    def test_destination_replaced_during_last_source_check_is_not_accepted(self):
        verify = delivery._SourceSnapshot.verify
        for cmd, src, dst in ((self.approve, self.pending, self.ready), (self.archive, self.ready, self.final)):
            with self.subTest(command=cmd[0]):
                before, prior = contents(src), self.index.read_bytes()

                def swap(snapshot, directory):
                    if directory.suffix == ".recovery" and dst.exists():
                        dst.rename(dst.with_suffix(".displaced"))
                        dst.mkdir()
                        (dst / "new").write_bytes(b"another owner")
                    verify(snapshot, directory)

                with mock.patch.object(delivery._SourceSnapshot, "verify", swap):
                    failure = self.c.cli(cmd, 2)
                self.assertEqual(contents(dst), {"new": b"another owner"})
                self.assertEqual(contents(src), before)
                self.assertEqual(failure["recovery"]["source"], str(src))
                self.assertEqual(self.index.read_bytes(), prior)
                dst.rename(dst.with_suffix(".foreign"))
                self.c.cli(cmd)

    def test_failure_does_not_clean_another_directory_at_a_private_path(self):
        for cmd, src, dst in ((self.approve, self.pending, self.ready), (self.archive, self.ready, self.final)):
            for slot in ("transfer", "index"):
                with self.subTest(command=cmd[0], slot=slot):
                    before, prior = contents(src), self.index.read_bytes()
                    swapped = []

                    def swap(work, **kwargs):
                        path = work if slot == "index" else next(dst.parent.glob(".*.transfer"))
                        path.rename(path.with_name(path.name + ".displaced"))
                        (src / "late").write_bytes(b"only copy")
                        swapped.append(src.rename(path))
                        raise OSError("interrupted before publication")

                    with mock.patch.object(delivery.topic_index, "upsert_topic_index", swap):
                        failure = self.c.cli(cmd, 2)
                    path, = swapped
                    self.assertEqual(contents(path), {**before, "late": b"only copy"})
                    self.assertEqual(failure["recovery"]["source"], str(path))
                    self.assertFalse(dst.exists())
                    self.assertEqual(self.index.read_bytes(), prior)
                    path.rename(src)
                    (src / "late").unlink()
            self.c.cli(cmd)

    def test_occupied_recovery_name_is_not_reported_as_the_source(self):
        held = self.pending.with_name(".test.collision.recovery")
        held.mkdir()
        with mock.patch.object(delivery, "uuid4", return_value=mock.Mock(hex="collision")):
            failure = self.c.cli(self.approve, 2)
        self.assertEqual(failure["recovery"]["source"], str(self.pending))
        self.assertTrue(held.is_dir())

    @unittest.skipUnless(os.name == "posix", "POSIX open-handle semantics")
    def test_preexisting_writer_during_and_after_publish_and_metadata_retention(self):
        rel = "materials/records/post.json"
        source = self.pending / rel
        old = source.read_bytes()
        metadata = self.pending / "qa/.DS_Store"
        metadata.write_bytes(b"excluded from payload")
        prior = self.index.read_bytes()
        rename = Path.rename
        with source.open("ab", buffering=0) as writer:
            def append(source_dir, target):
                result = rename(source_dir, target)
                if target == self.ready:
                    writer.write(b"late")
                return result

            with mock.patch.object(Path, "rename", append):
                self.c.cli(self.approve, 2)
            self.assertEqual(source.read_bytes(), old + b"late")
            self.assertFalse(self.ready.exists())
            self.assertEqual(self.index.read_bytes(), prior)
            source.write_bytes(old)
            held = Path(self.c.cli(self.approve)["recovery"]["source"])
            writer.write(b"even later")
        self.assertEqual((held / rel).read_bytes(), old + b"even later")
        self.assertEqual((held / "qa/.DS_Store").read_bytes(), b"excluded from payload")
        self.assertFalse((self.ready / "qa/.DS_Store").exists())
        self.assertEqual((self.ready / rel).read_bytes(), old)
        status = self.c.cli(["status", "--archive-root", str(self.c.out)])
        self.assertEqual(status["tiers"]["review-pending"]["episode_count"], 0)
        self.assertEqual(status["tiers"]["release-candidate"]["episode_count"], 1)
