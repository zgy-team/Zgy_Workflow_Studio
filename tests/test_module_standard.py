"""Builtin manifest identity and private versioned-library migration gates."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from workflow_studio.catalog import BUILTIN_ROOT, BUILTIN_INDEX_SHA256, builtins, digest, load_builtin_catalog
from workflow_studio.model import Registry, ValidationError, compose
from workflow_studio.module_paths import manifest_path, dcc_scope
from workflow_studio.registry import CatalogClient, parse_index, relative_manifest
from workflow_studio.storage import ModuleLibrary
from workflow_studio import storage

ROOT=Path(__file__).resolve().parents[1]
PUBLIC=ROOT/"registry"
OLD="zgy.maya.abc-delivery@1.0.0"
NEW="zgy.maya.abc-delivery@1.1.0"
GRAPH="zgy.blender.dual-graph@1.0.0"
# Exact shipped 35 identities from v2.0.0; new module versions append only.
OLD_BUILTIN_LOCKS={
    "builtin.scene.source@1.0.0": "ece507cbfc10c138667c9b9a57b8969028d182b14380ada56d194d0fbdd96e74",
    "builtin.context.output@1.0.0": "d43a10a8e6d035bfb27d6e83cb4d939c84d87bde2177e67a9384c145692b1607",
    "builtin.context.selection@1.0.0": "ce5931d3ad26d8e6744aec230dee9bb3911cc731b2712459f3d0243055dce46f",
    "builtin.context.frames@1.0.0": "6f921cc00291aa40cfb6e744bbe50cd6ad7a879ef53958c12679d8f7df6830e0",
    "builtin.export.abc@1.0.0": "02a41ea4d340e3f4650289ccc91689c62df71e1c30012b65074223aa9d6f5c05",
    "builtin.export.fbx@1.0.0": "99349abd25085be3935476323b3e9eb5e83634221ecd5a5afd50d3a62ff3f451",
    "builtin.export.hair-fbx@1.0.0": "0948880736a606710d71492858984804aeed06a09d9b01bcef2948fd007b4f16",
    "builtin.export.csv@1.0.0": "c73c13d5d69335a1ae89cb221339a2d5a3617ee0e061f4e3109d9f9c19b955dc",
    "builtin.scene.reference-swap@1.0.0": "024fb87920254dd1c5ee64199b3b29859e12afc61c4d4808e2489a6153304c20",
    "builtin.scene.bake@1.0.0": "6fc2551d9d746123c957e37c16d08af406a8ef1d91fac0b13e5cb9242cf50b2d",
    "builtin.capture.playblast@1.0.0": "670dcbd7e3b2d533470c2a45537e15a9402931a9e1d9409ca1432f8dab4f371f",
    "builtin.inspect.scene@1.0.0": "4d22e26b6d36ce5f2c956d3e6bee322872a8e1e40afa535b2c5d27fceb113766",
    "builtin.media.transcode@1.0.0": "e1fe12b40f3288b6230c2e46533c6c4abd102bdf916fc45c4c8ed85e378936da",
    "builtin.files.organize@1.0.0": "2f5b96862a3673c0cecd6f89c61e63252c58968f23324bda8efb63e074fab6c0",
    "builtin.archive.zip@1.0.0": "8b1e01f443f95c528c081810b4813c5d1e78668b682a6f8a2eccabaff4757ef7",
    "builtin.maya.scene.source@1.0.0": "f38cf142ed296d906a22843ffe937c55a37a9b5c1fef2911499336385fe06404",
    "builtin.blender.scene.source@1.0.0": "deead7dd443b86a862e5c5802bfbb9c3fcdd65858d518f47bc9b609fca9625ca",
    "builtin.maya.context.selection@1.0.0": "b2536e5e3e517039fad6daf81c1b04fddcefe5e86c3cab297142cc300dad290f",
    "builtin.blender.context.selection@1.0.0": "b8be3746dd2bdacb94d757b1b0dcdeed0e7fa03905dd102ab7aedbcbec37e2b6",
    "builtin.maya.context.frames@1.0.0": "2d9766bfacfa10e14eea4135d0ef3db7376d2407852f6a97f3121b93a1717985",
    "builtin.blender.context.frames@1.0.0": "2eb619f487b30e1e03fae414068819ddc2ff15c648f467f07923816076af363c",
    "builtin.maya.export.abc@1.0.0": "95083ea9e68dbe81119ac97a349e29f0db5b46caaed459b9c6a58d96fba69650",
    "builtin.blender.export.abc@1.0.0": "bf441202e4af11d453986f1d12f37448b545a4e2d9dc0646798e8278d5c680d9",
    "builtin.blender.export.fbx@1.0.0": "4802e592069a2ebbab8f1be3866366134c9fcd77e1f73d8ee67f0b8250e851ef",
    "builtin.maya.export.hair-fbx@1.0.0": "45200ef83c4294f53fcdd07e1cf2252bfa3f6f26f129d43eff46941f49df0907",
    "builtin.maya.export.csv@1.0.0": "9bac02f588d46e848acf839ce3ddf93e185e973e951adf37ebd342f3278f7363",
    "builtin.maya.scene.reference-swap@1.0.0": "a53a264d5f11f51f0747f87b5ea64cf4904215b02b3687796daae5ec9d143a0a",
    "builtin.maya.scene.bake@1.0.0": "dfd29aeef4a13aea5851c68ae6e3d76b44ee99f5e8b86e054db99672a84501c0",
    "builtin.blender.scene.bake@1.0.0": "87a82573de1ed43fc35018bff64f810524219e3f89cf1b7b8021bdce8360bb32",
    "builtin.maya.capture.playblast@1.0.0": "821893728ca54f84edcc0f90048f05526a5c25f9110cf2380e58ff86422c0948",
    "builtin.blender.capture.playblast@1.0.0": "428b60cbcc633f8a29885ded376c4d18afb6badc27583dad2a09f34d4bdfc49c",
    "builtin.maya.inspect.scene@1.0.0": "61464ccb9b7d14231ff589df9783e0d6c69494fc7d03b7724477210b66a1058b",
    "builtin.blender.inspect.scene@1.0.0": "bf62a6acc8c2ab9b19dd082d9a0e8beff253155dad6d2e5c9500babf1356c007",
    "builtin.maya.capture.camera-preview@1.0.0": "f3a9b10ab0c90a49a72855a422ce5737baa4aece46f63a424db0d24b2252f6c1",
    "builtin.blender.capture.camera-preview@1.0.0": "799b39a56813c448e73159e3675cb0e298131b97cf0ab21867e7e89ac6136c66",
}


def read(path):return json.loads(path.read_bytes())

def encoded(value):return (json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode("utf8")

def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(encoded(value))

def public(ref):return read(PUBLIC/relative_manifest(ref))


class BuiltinTests(unittest.TestCase):
    def test_public_dependency_and_old_builtin_hashes_are_identical(self):
        reg=Registry();self.assertEqual({ref:reg.get(ref).sha256 for ref in OLD_BUILTIN_LOCKS},OLD_BUILTIN_LOCKS)
        self.assertEqual([ref for ref in reg.entries if ref in OLD_BUILTIN_LOCKS],list(OLD_BUILTIN_LOCKS))
        index=read(BUILTIN_ROOT/"index.json")
        self.assertEqual(digest(index),BUILTIN_INDEX_SHA256)
        self.assertEqual(list(reg.entries),[entry["ref"] for entry in index["entries"]])
        for entry in index["entries"]:
            path=manifest_path(BUILTIN_ROOT,entry["dcc"],entry["ref"],builtin=True)
            doc=read(path);self.assertEqual(doc["sha256"],reg.get(entry["ref"]).sha256)
            self.assertEqual(doc["availability"],"implemented" if reg.enabled(entry["ref"]) else "planned")
        with tempfile.TemporaryDirectory() as td:
            client=CatalogClient(lambda rel,_:(PUBLIC/rel).read_bytes())
            entries=client.refresh();self.assertEqual(len(entries),6)
            library=ModuleLibrary(Path(td)/"cfg")
            for entry in entries:client.install(entry.ref,library)
            self.assertEqual(len(library.load()),6)

    def test_registry_defaults_are_not_shared(self):
        ref="builtin.maya.context.selection@1.0.0"
        a=builtins();a[ref].parameters[0].default.append("SYNTHETIC")
        self.assertEqual(builtins()[ref].parameters[0].default,[])

    def test_cached_snapshot_avoids_filesystem_reads_on_registry_refresh(self):
        # First startup validates the entire trust root; later Registry calls
        # (canvas drag, property edit, shelf refresh) don't reread it.
        from workflow_studio import catalog
        catalog._builtin_snapshot.cache_clear()
        try:
            Registry()
            with patch.object(catalog,"read_bytes",side_effect=AssertionError("unexpected reread")):
                for _ in range(100):assert Registry().entries
        finally:catalog._builtin_snapshot.cache_clear()

    def test_indexed_data_only_ignore_unknown_python(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"modules";shutil.copytree(BUILTIN_ROOT,root)
            unknown=root/"evil.py";unknown.write_text("raise RuntimeError('MUST NOT RUN')",encoding="utf8")
            self.assertEqual(len(load_builtin_catalog(root)),len(builtins()))
            index=read(root/"index.json");entry=index["entries"][0]
            path=manifest_path(root,entry["dcc"],entry["ref"],builtin=True)
            doc=read(path);doc["spec"]["label"]="tampered";write(path,doc)
            with self.assertRaises(ValidationError):load_builtin_catalog(root)
            # Updating only the index cannot silently establish a new trust root.
            index["entries"][0]["sha256"]="0"*64;write(root/"index.json",index)
            with self.assertRaises(ValidationError):load_builtin_catalog(root)

    def test_even_resealed_manifest_rejects_executor_or_false_dcc(self):
        for change in ("executor","dcc","unknown-field"):
            with self.subTest(change=change),tempfile.TemporaryDirectory() as td:
                root=Path(td)/"modules";shutil.copytree(BUILTIN_ROOT,root)
                index=read(root/"index.json")
                entry=next(e for e in index["entries"] if e["dcc"]=="maya")
                original=manifest_path(root,entry["dcc"],entry["ref"],builtin=True)
                doc=read(original)
                if change=="executor":doc["spec"]["executor"]="python.exec"
                elif change=="dcc":doc["dcc"]=entry["dcc"]="blender";doc["spec"]["hosts"]=["blender"]
                else:doc["spec"]["script"]="raise RuntimeError('MUST NOT RUN')"
                doc["sha256"]=entry["sha256"]=digest(doc["spec"])
                write(manifest_path(root,entry["dcc"],entry["ref"],builtin=True),doc)
                write(root/"index.json",index)
                with self.assertRaises(ValidationError):load_builtin_catalog(root,expected_sha=digest(index))

    def test_missing_manifest_and_duplicate_json_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"modules";shutil.copytree(BUILTIN_ROOT,root)
            entry=read(root/"index.json")["entries"][0]
            path=manifest_path(root,entry["dcc"],entry["ref"],builtin=True)
            raw=path.read_bytes();path.write_bytes(raw.replace(b'"schema": 1,',b'"schema": 1, "schema": 1,',1))
            with self.assertRaises(ValidationError):load_builtin_catalog(root)
            path.unlink()
            with self.assertRaises(ValidationError):load_builtin_catalog(root)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="zgy-module-test-")
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)/"cfg"
        self.library=ModuleLibrary(self.directory)

    def seed_legacy(self,manifests):
        self.directory.mkdir(parents=True,exist_ok=True)
        raw=b"\xef\xbb\xbf"+encoded({"schema":1,"modules":manifests})
        self.library.legacy_path.write_bytes(raw)
        return raw

    def test_readonly_legacy_and_explicit_migration_both_schemas(self):
        docs=[public(OLD),public(GRAPH)]
        before=self.seed_legacy(docs)
        self.assertEqual(self.library.load(),docs)
        self.assertFalse(self.library.root.exists())
        self.assertEqual(self.library.legacy_path.read_bytes(),before)
        self.library.save(docs)
        self.assertEqual(self.library.legacy_path.read_bytes(),before)
        index=read(self.library.path)
        self.assertEqual(index["legacy_sha256"],__import__("hashlib").sha256(before).hexdigest())
        self.assertEqual(self.library._legacy_backup_path(index["legacy_sha256"]).read_bytes(),before)
        self.assertEqual([row["dcc"] for row in index["entries"]],["maya","blender"])
        for ref,doc in ((OLD,docs[0]),(GRAPH,docs[1])):
            entry=next(e for e in index["entries"] if e["ref"]==ref)
            self.assertEqual(read(manifest_path(self.library.root,entry["dcc"],ref)),doc)
        store=ModuleLibrary(self.directory);self.assertEqual(store.load(),docs)
        store.save(docs+[public(NEW)])
        self.assertEqual(ModuleLibrary(self.directory).load(),docs+[public(NEW)])
        self.assertEqual(self.library.legacy_path.read_bytes(),before)

    def test_common_and_multi_storage_is_derived_from_exact_dependency_closure(self):
        reg=Registry()
        common=compose([reg.instance("builtin.context.output@1.0.0")],reg,"Common test")
        multi=compose([reg.instance("builtin.maya.scene.source@1.0.0"),
                       reg.instance("builtin.blender.scene.source@1.0.0")],reg,"Multi test")
        docs=[common,multi]
        self.library.load();self.library.save(docs)
        entries=read(self.library.path)["entries"]
        self.assertEqual([e["dcc"] for e in entries],["common","multi"])
        for doc,entry in zip(docs,entries):
            self.assertEqual(read(manifest_path(self.library.root,entry["dcc"],entry["ref"])),doc)
        self.assertEqual(self.library.load(),docs)

    def test_old_writer_backup_drift_fails_closed_before_and_after_migration(self):
        docs=[public(OLD)]
        before=self.seed_legacy(docs);self.library.load()
        new_bytes=encoded({"schema":1,"modules":docs+[public(NEW)]})
        self.library.legacy_path.write_bytes(new_bytes)
        with self.assertRaises(RuntimeError):self.library.save(docs)
        self.assertFalse(self.library.path.exists())
        self.assertEqual(self.library.legacy_path.read_bytes(),new_bytes)
        self.library.legacy_path.write_bytes(before);self.library.load();self.library.save(docs)
        index_before=self.library.path.read_bytes()
        self.library.legacy_path.write_bytes(new_bytes)
        with self.assertRaises(ValidationError):ModuleLibrary(self.directory).load()
        with self.assertRaises(ValidationError):self.library.save(docs+[public(NEW)])
        self.assertEqual(self.library.path.read_bytes(),index_before)
        self.assertEqual(self.library.legacy_path.read_bytes(),new_bytes)
        backup=read(self.library.path)["legacy_sha256"]
        self.assertEqual(self.library._legacy_backup_path(backup).read_bytes(),before)

    def test_new_library_rejects_legacy_file_appearing_after_install(self):
        doc=public(OLD);self.library.load();self.library.save([doc])
        prior=self.library.path.read_bytes()
        self.seed_legacy([doc])
        with self.assertRaises(ValidationError):ModuleLibrary(self.directory).load()
        self.assertEqual(self.library.path.read_bytes(),prior)

    def test_manifest_tamper_or_missing_is_not_replaced(self):
        self.library.load();self.library.save([public(OLD)])
        index_before=self.library.path.read_bytes()
        path=manifest_path(self.library.root,"maya",OLD)
        original=path.read_bytes();doc=read(path);doc["name"]="changed"
        doc["sha256"]=digest({k:v for k,v in doc.items() if k!="sha256"})
        write(path,doc);bad=path.read_bytes()
        with self.assertRaises(ValidationError):ModuleLibrary(self.directory).load()
        with self.assertRaises(ValidationError):self.library.save([public(OLD),public(NEW)])
        self.assertEqual(path.read_bytes(),bad)
        self.assertEqual(self.library.path.read_bytes(),index_before)
        path.write_bytes(original);path.unlink()
        with self.assertRaises(ValidationError):ModuleLibrary(self.directory).load()
        self.assertFalse(path.exists())

    def test_fake_dcc_and_unsafe_ref_are_rejected(self):
        self.library.load();self.library.save([public(OLD)])
        index=read(self.library.path)
        index["entries"][0]["dcc"]="blender"
        write(manifest_path(self.library.root,"blender",OLD),public(OLD))
        write(self.library.path,index)
        with self.assertRaises(ValidationError):ModuleLibrary(self.directory).load()
        for ref in ("con.foo@1.0.0","evil..id@1.0.0","evil.@1.0.0","evil/../id@1.0.0"):
            with self.subTest(ref=ref):
                with self.assertRaises(ValidationError):manifest_path(self.library.root,"maya",ref)
                raw=read(PUBLIC/"index.json");raw["entries"][0]["ref"]=ref
                with self.assertRaises(ValidationError):parse_index(raw)

    def test_immutable_legacy_backup_corruption_fails_closed(self):
        before=self.seed_legacy([public(OLD)])
        docs=self.library.load();self.library.save(docs)
        index=self.library.path.read_bytes();sha=read(self.library.path)["legacy_sha256"]
        backup=self.library._legacy_backup_path(sha);backup.write_bytes(b"bad")
        with self.assertRaises(ValidationError):ModuleLibrary(self.directory).load()
        with self.assertRaises(ValidationError):self.library.save(docs)
        self.assertEqual(self.library.path.read_bytes(),index)
        self.assertEqual(self.library.legacy_path.read_bytes(),before)
        self.assertEqual(backup.read_bytes(),b"bad")

    def test_unindexed_data_ignored_and_complete_orphan_reused_after_failure(self):
        doc=public(OLD);self.library.load()
        with patch.object(storage,"_replace",side_effect=OSError("injected index failure")):
            with self.assertRaises(OSError):self.library.save([doc])
        path=manifest_path(self.library.root,"maya",OLD)
        self.assertEqual(read(path),doc);self.assertFalse(self.library.path.exists())
        (path.parent/"untrusted.py").write_text("raise RuntimeError('MUST NOT RUN')",encoding="utf8")
        clean=ModuleLibrary(self.directory);self.assertEqual(clean.load(),[])
        clean.save([doc]);self.assertEqual(ModuleLibrary(self.directory).load(),[doc])

    def test_immutable_orphan_conflict_cannot_overwrite(self):
        self.library.load()
        path=manifest_path(self.library.root,"maya",OLD)
        doc=public(OLD);doc["description"]="conflict"
        doc["sha256"]=digest({k:v for k,v in doc.items() if k!="sha256"})
        write(path,doc);before=path.read_bytes()
        with self.assertRaises(ValidationError):self.library.save([public(OLD)])
        self.assertEqual(path.read_bytes(),before);self.assertFalse(self.library.path.exists())

    def test_symlinked_index_root_or_manifest_fails_closed(self):
        self.directory.mkdir(parents=True,exist_ok=True)
        outside=Path(self.temp.name)/"outside";outside.mkdir()
        try:self.library.root.symlink_to(outside,target_is_directory=True)
        except OSError:self.skipTest("symlinks unavailable")
        with self.assertRaises(ValidationError):self.library.load()
        self.assertEqual(list(outside.iterdir()),[])
        self.library.root.unlink();self.library.load();self.library.save([public(OLD)])
        path=manifest_path(self.library.root,"maya",OLD);raw=path.read_bytes()
        victim=outside/"manifest.json";victim.write_bytes(raw);path.unlink();path.symlink_to(victim)
        with self.assertRaises(ValidationError):ModuleLibrary(self.directory).load()
        self.assertEqual(victim.read_bytes(),raw)

    def test_same_lock_serializes_real_process_writer(self):
        self.library.load();self.directory.mkdir(parents=True,exist_ok=True)
        child_code="from workflow_studio.storage import _module_lock;from pathlib import Path;import sys;\nwith _module_lock(Path(sys.argv[1])):\n print('LOCKED',flush=True);sys.stdin.readline()"
        env=dict(os.environ,PYTHONPATH=str(ROOT),PYTHONDONTWRITEBYTECODE="1")
        child=subprocess.Popen([sys.executable,"-B","-c",child_code,str(self.directory)],stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
        try:
            self.assertEqual(child.stdout.readline().strip(),"LOCKED")
            with self.assertRaises(RuntimeError):self.library.save([public(OLD)])
            self.assertFalse(self.library.path.exists())
            child.stdin.write("\n");child.stdin.flush();self.assertEqual(child.wait(timeout=10),0)
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=10)
            for stream in (child.stdin,child.stdout,child.stderr):stream.close()
        self.library.save([public(OLD)]);self.assertEqual(self.library.load(),[public(OLD)])


if __name__=="__main__":unittest.main()
