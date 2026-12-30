"""Build-only release evidence and safe cache staging; no network or npm scripts."""
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from tools import kit_build_release as release


class BuildReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.assets=self.root/"assets"
        self.assets.mkdir()
        self.cache=self.root/"cache"
        for pkg in release.PACKAGES:
            (self.cache/"web/packages"/pkg).mkdir(parents=True)
        self.data={"tokens/dist/index.js":b"tokens\r\n","vue/dist/index.js":b"vue\n"}
        self.lock={"repository":release.REPOSITORY,"version":"1.19.1","commit":"a"*40,
                   "runtimeSha256":{k:release.normalized(v) for k,v in self.data.items()}}
        self.make_assets()

    def make_assets(self, extra=None):
        records={}
        for pkg in release.PACKAGES:
            archive=io.BytesIO()
            with tarfile.open(fileobj=archive,mode="w:gz") as tar:
                members={"package/package.json":json.dumps({"name":"@zgy-ui/"+pkg,"version":"1.19.1",
                                                           "license":"Apache-2.0"}).encode(),
                         "package/dist/index.d.ts": b"declaration not extracted",
                         "package/dist/index.js":self.data[pkg+"/dist/index.js"]}
                if extra and pkg=="vue":
                    members[extra]=b"unexpected"
                for name, data in members.items():
                    info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
            raw=archive.getvalue()
            name=f"zgy-ui-{pkg}-1.19.1.tgz"
            (self.assets/name).write_bytes(raw)
            records[pkg]={"name":name,"size":len(raw),"sha256":release.sha(raw)}
        manifest=json.dumps(dict(schema=1,version="1.19.1",commit="a"*40,packages={
            "@zgy-ui/"+p:{"archive":records[p]["name"],"size":records[p]["size"],"sha256":records[p]["sha256"]}
            for p in release.PACKAGES})).encode()
        (self.assets/"zgy-ui-web-manifest.json").write_bytes(manifest)
        records["manifest"]={"name":"zgy-ui-web-manifest.json","size":len(manifest),"sha256":release.sha(manifest)}
        self.lock["buildRelease"]=records

    def test_verified_exact_runtime_only_and_repeatable(self):
        self.assertEqual(release.collect(self.lock,self.assets),self.data)
        release.prepare(self.cache,self.lock,self.assets)
        release.prepare(self.cache,self.lock,self.assets)
        for path,data in self.data.items():
            self.assertEqual((self.cache/"web/packages"/path).read_bytes(),data)
        self.assertFalse(list(self.cache.rglob("*.d.ts")))

    def test_wrong_archive_or_unexpected_runtime_never_staged(self):
        path=self.assets/"zgy-ui-vue-1.19.1.tgz"
        path.write_bytes(path.read_bytes()+b"tampered")
        with self.assertRaisesRegex(ValueError,"digest/size"):
            release.prepare(self.cache,self.lock,self.assets)
        self.make_assets("package/dist/extra.js")
        with self.assertRaisesRegex(ValueError,"Unexpected runtime"):
            release.prepare(self.cache,self.lock,self.assets)
        self.assertFalse(list(self.cache.rglob("dist")))

    def test_path_traversal_and_existing_dist_preserved(self):
        self.make_assets("package/../escape.js")
        with self.assertRaisesRegex(ValueError,"Unsafe Kit archive path"):
            release.prepare(self.cache,self.lock,self.assets)
        self.make_assets()
        dest=self.cache/"web/packages/vue/dist"
        dest.mkdir()
        (dest/"index.js").write_bytes(b"local file")
        with self.assertRaisesRegex(ValueError,"Existing Kit dist differs"):
            release.prepare(self.cache,self.lock,self.assets)
        self.assertEqual((dest/"index.js").read_bytes(),b"local file")
        self.assertFalse((self.cache/"web/packages/tokens/dist").exists())

    def test_normalized_hash_does_not_override_release_bytes(self):
        release.prepare(self.cache,self.lock,self.assets)
        path=self.cache/"web/packages/tokens/dist/index.js"
        path.write_bytes(b"tokens\n")
        with self.assertRaisesRegex(ValueError,"Existing Kit dist differs"):
            release.prepare(self.cache,self.lock,self.assets)
        self.assertEqual(path.read_bytes(),b"tokens\n")
