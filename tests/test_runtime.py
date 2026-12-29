"""Host contract tests run in plain Python, without Qt or Maya/Blender."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from workflow_studio.runtime import Job, ValidationError, capabilities, load_job, plan, run
from workflow_studio.runtime.runner import Adapter, Capabilities


class Fake(Adapter):
    capabilities = Capabilities("fake", (".scene",), ("custom", "zip"), "test")
    def __init__(self, fail=False):
        self.fail = fail
        self.called = 0
    def files(self, job):
        return [job.name+"."+fmt for fmt in job.formats]
    def export(self, job, stage):
        self.called += 1
        for name in self.files(job):
            (stage/name).write_bytes(b"sample")
            if self.fail:
                raise RuntimeError("synthetic export failure")


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root/"fixture.scene"
        self.source.write_bytes(b"synthetic scene")
        self.output = self.root/"exports"
        self.output.mkdir()
        self.raw = dict(schema=1, host="fake", source=str(self.source), output_dir=str(self.output),
                        name="result", formats=["custom", "zip"], targets=["one"], frames=[1,4], options={})

    def test_registry_contract_without_sdk(self):
        caps = {c["host"]: c for c in capabilities()}
        self.assertIn("hair-fbx", caps["maya"]["formats"])
        self.assertIn("fbx", caps["blender"]["formats"])

    def test_custom_extension_using_same_runner(self):
        fake = Fake()
        job = Job.parse(self.raw)
        self.assertEqual(plan(job, {"fake":fake})[1], ("result.custom","result.zip"))
        out = run(job, {"fake":fake})
        self.assertEqual([p.read_bytes() for p in out], [b"sample",b"sample"])
        self.assertEqual(self.source.read_bytes(), b"synthetic scene")
        with self.assertRaises(FileExistsError):
            run(job, {"fake":fake})
        self.assertEqual(fake.called, 1)

    def test_profile_validation(self):
        for changes in (
            {"schema":True}, {"schema":2}, {"name":"../break"}, {"name":"CON.txt"}, {"name":"name "},
            {"source":"relative.scene"}, {"output_dir":str(self.source)}, {"formats":["custom","custom"]},
            {"formats":["zip"]}, {"frames":[5,2]}, {"frames":[False,3]}, {"targets":["A","A"]}, {"other":True},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                Job.parse(dict(self.raw,**changes))
        path = self.root/"test.json"
        path.write_text('{"schema":1,"schema":1}',encoding="utf8")
        with self.assertRaises(ValidationError):
            load_job(path)

    def test_capability_failure(self):
        fake = Fake()
        with self.assertRaises(ValidationError):
            plan(Job.parse(dict(self.raw, formats=["fbx"])), {"fake":fake})
        self.assertEqual(fake.called, 0)

    def test_stage_cleanup_when_export_fails(self):
        with self.assertRaises(RuntimeError):
            run(Job.parse(self.raw), {"fake":Fake(True)})
        self.assertEqual(list(self.output.iterdir()), [])

    def test_publish_race_preserves_other_output(self):
        real_link = os.link
        calls = []
        def race(src, dst):
            calls.append(dst)
            if len(calls)==2:
                dst.write_bytes(b"other worker")
                raise FileExistsError("race")
            return real_link(src,dst)
        with patch("workflow_studio.runtime.runner.os.link",side_effect=race):
            with self.assertRaises(FileExistsError):
                run(Job.parse(self.raw), {"fake":Fake()})
        self.assertFalse((self.output/"result.custom").exists())
        self.assertEqual((self.output/"result.zip").read_bytes(),b"other worker")

    def test_unsupported_filesystem_is_fail_closed(self):
        with patch("workflow_studio.runtime.runner.os.link", side_effect=OSError("unsupported")):
            with self.assertRaisesRegex(RuntimeError,"exclusive hard links"):
                run(Job.parse(self.raw), {"fake":Fake()})
        self.assertEqual(list(self.output.iterdir()), [])

    def test_maya_options_and_blender_targets_strict(self):
        for host, ext, formats, targets, options in [
            ("maya",".ma",["abc"],[],{}), ("maya",".ma",["csv"],[],{}),
            ("maya",".ma",["hair-fbx"],[],{}), ("maya",".ma",["hair-fbx"],[],{"hair_target":"head"}),
            ("maya",".ma",["abc"],["body"],{"enable_pre_roll":True}), ("maya",".ma",["fbx"],["body"],{}),
            ("blender",".blend",["abc"],[],{}), ("blender",".blend",["abc"],["body"],{"unsupported":True}), ("blender",".blend",["fbx"],["body"],{"export_hair":True}),
        ]:
            source=self.root/("test"+ext);source.write_bytes(b"sample")
            with self.subTest(host=host,formats=formats), self.assertRaises(ValidationError):
                plan(Job.parse(dict(self.raw,host=host,source=str(source),formats=formats,targets=targets,options=options)))
