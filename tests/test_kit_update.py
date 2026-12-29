# -*- coding: utf-8 -*-
import hashlib,io,json,os
from pathlib import Path
import stat,tempfile,unittest,zipfile
import ssl
from unittest.mock import patch
from urllib.error import HTTPError
from abc_hair_exporter import kit_update as u
PROJECT=Path(__file__).resolve().parents[1]


def fixture(version="1.6.0", extra=None, change=None):
    buf=io.BytesIO()
    raw_names=[]
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for p in (PROJECT/"zgy_ui").rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                data=p.read_bytes()
                if p.name=="__init__.py":data=data.replace(b'1.5.4',version.encode())
                if change and p.name==change[0]:data=change[1]
                z.writestr("zgy_ui/"+p.relative_to(PROJECT/"zgy_ui").as_posix(),data)
        if extra:
            for name,data in extra:
                # Windows zipfile normalizes backslashes before writing.
                # Write an equal-length harmless marker, then replace its
                # bytes in the local and central headers (outside file data).
                if isinstance(name,str) and chr(92) in name:
                    marker=name.replace(chr(92),"~")
                    raw_names.append((marker.encode("ascii"),name.encode("ascii")))
                    z.writestr(marker,data)
                else:
                    z.writestr(name,data)
    raw=buf.getvalue()
    for marker,original in raw_names:
        assert len(marker)==len(original) and raw.count(marker)==2
        raw=raw.replace(marker,original)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            assert original.decode("ascii") in [info.orig_filename for info in z.infolist()]
    m=dict(schema=1,api=1,version=version,archive="zgy_ui-"+version+".zip",
           sha256=hashlib.sha256(raw).hexdigest(),size=len(raw),commit="a"*40,
           python_min="3.8",qt=["PySide2","PySide6"])
    return raw,m


def release_fixture(raw,m):
    tag="v"+m["version"]
    prefix="https://github.com/"+u.REPO+"/releases/download/"+tag+"/"
    metadata=json.dumps(m).encode()
    release=dict(tag_name=tag,body="changelog",draft=False,prerelease=False,
        assets=[dict(name="zgy-ui-manifest.json",size=len(metadata),browser_download_url=prefix+"zgy-ui-manifest.json"),
                dict(name=m["archive"],size=len(raw),browser_download_url=prefix+m["archive"])])
    return release,metadata,prefix


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=u.Store(self.tmp.name,"PySide2")
        self.raw,self.m=fixture()
        self.candidate={"manifest":self.m,"tag":"v1.6.0","notes":""}

    def test_check_release_explicit_public_api_only(self):
        release,meta,prefix=release_fixture(self.raw,self.m)
        calls=[]
        def getter(url,limit):
            calls.append(url)
            return {u.API:json.dumps(release).encode(),prefix+"zgy-ui-manifest.json":meta}[url]
        result=u.check_release("PySide2",getter)
        self.assertEqual(result["manifest"],self.m)
        self.assertEqual(calls,[u.API,prefix+"zgy-ui-manifest.json"])
        self.assertFalse(self.store.root.exists())

    def test_release_digest_when_available_must_match(self):
        release,meta,prefix=release_fixture(self.raw,self.m)
        release["assets"][0]["digest"]="sha256:"+hashlib.sha256(meta).hexdigest()
        release["assets"][1]["digest"]="sha256:"+self.m["sha256"]
        getter=lambda url,_:json.dumps(release).encode() if url==u.API else meta
        self.assertEqual(u.check_release("PySide2",getter)["manifest"],self.m)
        release["assets"][1]["digest"]="sha256:"+"0"*64
        with self.assertRaisesRegex(ValueError,"摘要"):u.check_release("PySide2",getter)
        release["assets"][0]["digest"]="sha256:"+"0"*64
        with self.assertRaisesRegex(ValueError,"摘要"):u.check_release("PySide2",getter)

    def test_malicious_asset_url_rejected_before_fetch(self):
        release,meta,prefix=release_fixture(self.raw,self.m)
        release["assets"][0]["browser_download_url"]="https://evil.example/manifest"
        with self.assertRaises(ValueError):u.check_release("PySide2",lambda *_:json.dumps(release).encode())

    def test_release_mismatch_draft_and_pre(self):
        for field,value in [("tag_name","v1.1.0"),("draft",True),("prerelease",True)]:
            r,_,_=release_fixture(self.raw,self.m);r[field]=value
            with self.assertRaises(ValueError):u.check_release("PySide2",lambda *_:json.dumps(r).encode())

    def test_manifest_compatibility_matrix(self):
        for change in [{"version":"1.1.0"},{"version":"2.0.0"},{"api":True},{"api":2},{"size":True},
                       {"size":u.MAX_ARCHIVE+1},{"qt":["Other"]},{"python_min":"3.99"},{"commit":"short"},
                       {"sha256":"../path"},{"archive":"../../bad.zip"},{"schema":2}]:
            with self.subTest(change=change),self.assertRaises(ValueError):u.manifest(dict(self.m,**change),"PySide2")

    def test_cache_atomic_stage_then_activate_rollback(self):
        self.assertIsNone(self.store.selected())
        ident=self.store.stage(self.candidate,lambda *_:self.raw)
        self.assertIsNone(self.store.selected())
        self.store.activate(ident);self.assertTrue(self.store.selected().is_dir())
        raw,m=fixture("1.7.0")
        other=self.store.stage({"manifest":m,"tag":"v1.7.0"},lambda *_:raw)
        self.store.activate(other)
        with self.assertRaises(ValueError):self.store.activate(ident)
        self.store.rollback();self.assertEqual(self.store.pointer()["active"],ident)
        self.store.rollback(True);self.assertIsNone(self.store.selected())
        self.assertEqual(set(Path(self.tmp.name).iterdir()),{self.store.root})

    def test_hash_wrong_cannot_activate_or_create_cache(self):
        with self.assertRaises(ValueError):self.store.stage(self.candidate,lambda *_:self.raw+b"x")
        self.assertFalse(self.store.root.exists())

    def test_traversal_case_collision_and_non_package(self):
        for name in ("zgy_ui/../x.py","zgy_ui\\evil.py","other/a.py","/zgy_ui/x.py","zgy_ui/C:foo.py","zgy_ui/CON.py","zgy_ui/Theme.py","zgy_ui/evil.exe"):
            raw,m=fixture(extra=[(name,b"x")])
            with self.subTest(name=name),self.assertRaises(ValueError):u.archive_files(raw,m)

    def test_symlink_zip_and_interface_validation(self):
        info=zipfile.ZipInfo("zgy_ui/link.py");info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
        for raw,m in (fixture(extra=[(info,b"../victim")]),fixture(change=("theme.py",b"x=1")),fixture(change=("__init__.py",b'__version__="1.9.0"'))):
            with self.assertRaises(ValueError):u.archive_files(raw,m)

    def test_preflight_never_executes_code(self):
        raw,m=fixture(change=("__init__.py",b'__version__="1.6.0"\nraise RuntimeError("not executable in check")\n'))
        ident=self.store.stage({"manifest":m,"tag":"v1.6.0"},lambda *_:raw)
        self.assertIsNotNone(self.store.validate(ident))

    def test_cache_tampering_and_builtin_recovery(self):
        ident=self.store.stage(self.candidate,lambda *_:self.raw)
        self.store.activate(ident);pkg=self.store.selected()
        (pkg/"theme.py").write_bytes(b"x")
        with self.assertRaises(ValueError):self.store.selected()
        self.store.rollback(True);self.assertIsNone(self.store.selected())
        (self.store.root/"activation.json").write_text("broken",encoding="utf-8")
        self.store.rollback(True);self.assertIsNone(self.store.selected())

    def test_cache_symlink_rejected(self):
        other=Path(self.tmp.name)/"outside";other.mkdir()
        try:self.store.root.symlink_to(other,target_is_directory=True)
        except (OSError,NotImplementedError):self.skipTest("symlink unavailable")
        with self.assertRaises(ValueError):self.store.stage(self.candidate,lambda *_:self.raw)
        self.assertEqual(list(other.iterdir()),[])

    def test_rate_limit_reports_retry_and_keeps_offline(self):
        err=HTTPError(u.API,403,"rate limit",{"X-RateLimit-Remaining":"0","Retry-After":"60"},None)
        with patch("urllib.request.build_opener") as build:
            build.return_value.open.side_effect=err
            with self.assertRaisesRegex(RuntimeError,"60 秒后"):
                u.fetch(u.API,u.MAX_JSON)
        self.assertFalse(self.store.root.exists())

    def test_fallback_only_when_first_api_lookup_transient(self):
        raw,m=fixture()
        calls=[]
        def api(url,limit):
            calls.append(url)
            raise u.ReleaseUnavailable("rate limited")
        def latest():
            calls.append(u.LATEST_MANIFEST)
            return json.dumps(m).encode(),"v"+m["version"]
        candidate=u.check_release("PySide2",api,latest)
        self.assertEqual(candidate["source"],"manifest")
        self.assertIn("API 资产摘要暂不可用",candidate["notes"])
        self.assertEqual(calls,[u.API,u.LATEST_MANIFEST])
        staged=self.store.stage(candidate,lambda url,_:(self.assertEqual(url,"https://github.com/"+u.REPO+"/releases/download/v1.6.0/"+m["archive"]),raw)[1])
        self.assertTrue(self.store.validate(staged).is_dir())
        self.assertIsNone(self.store.selected())

    def test_nontransient_and_security_errors_never_fallback(self):
        raw,m=fixture()
        release,meta,prefix=release_fixture(raw,m)
        def alternate():self.fail("unexpected fallback")
        for code in (401,403,404):
            with patch("urllib.request.build_opener") as build:
                build.return_value.open.side_effect=HTTPError(u.API,code,"error",{},None)
                with self.assertRaises(RuntimeError) as result:u.check_release("PySide2",latest_getter=alternate)
                self.assertNotIsInstance(result.exception,u.ReleaseUnavailable)
        with patch("urllib.request.build_opener") as build:
            from urllib.error import URLError
            build.return_value.open.side_effect=URLError(ssl.SSLCertVerificationError("certificate fail"))
            with self.assertRaisesRegex(RuntimeError,"TLS"):u.check_release("PySide2",latest_getter=alternate)
        def manifest_failed(url,_):
            if url==u.API:return json.dumps(release).encode()
            raise u.ReleaseUnavailable("manifest unavailable")
        with self.assertRaises(u.ReleaseUnavailable):u.check_release("PySide2",manifest_failed,alternate)
        with self.assertRaises(ValueError):u.check_release("PySide2",lambda *_:b"bad JSON",alternate)

    def test_fallback_http_transient_classification(self):
        for code,headers in [(429,{}),(403,{"X-RateLimit-Remaining":"0"}),(503,{})]:
            with patch("urllib.request.build_opener") as build:
                build.return_value.open.side_effect=HTTPError(u.API,code,"temporary",headers,None)
                with self.assertRaises(u.ReleaseUnavailable):u.fetch(u.API,u.MAX_JSON)
        with patch("urllib.request.build_opener") as build:
            build.return_value.open.side_effect=ConnectionResetError("reset")
            with self.assertRaises(u.ReleaseUnavailable):u.fetch(u.API,u.MAX_JSON)

    def test_fallback_redirect_must_pin_exact_repo_tag_before_cdn(self):
        prefix="https://github.com/"+u.REPO+"/releases/download/"
        exact=prefix+"v1.6.0/zgy-ui-manifest.json"
        cdn="https://release-assets.githubusercontent.com/file?sig=opaque"
        for bad in ("https://release-assets.githubusercontent.com/file",prefix+"v2.0.0/zgy-ui-manifest.json",
                    prefix+"v1.6.0/anything.zip",prefix+"v1.6.0/zgy-ui-manifest.json?query",
                    "http://github.com/"+u.REPO+"/releases/download/v1.6.0/zgy-ui-manifest.json",
                    "https://github.com/evil/repo/releases/download/v1.6.0/zgy-ui-manifest.json"):
            self.assertFalse(u._LatestManifestRedirect().permit(u.LATEST_MANIFEST,bad))
        chain=u._LatestManifestRedirect()
        self.assertTrue(chain.permit(u.LATEST_MANIFEST,exact))
        self.assertEqual(chain.tag,"v1.6.0")
        self.assertTrue(chain.permit(exact,cdn))
        for bad in ("https://release-assets.githubusercontent.com.evil/file",
                    "http://release-assets.githubusercontent.com/file",
                    "https://user@release-assets.githubusercontent.com/file",
                    prefix+"v1.7.0/zgy-ui-manifest.json"):
            self.assertFalse(chain.permit(exact,bad))

    def test_fallback_wrong_version_incompatible_and_offline(self):
        raw,m=fixture()
        def api(*_):raise u.ReleaseUnavailable("API offline")
        for value,tag in [(m,"v1.7.0"),(dict(m,api=2),"v1.6.0"),(dict(m,sha256="bad"),"v1.6.0"),
                          (m,"v1.1.0"),(m,"v2.0.0")]:
            with self.subTest(tag=tag,value=value),self.assertRaisesRegex(RuntimeError,"备用清单"):
                u.check_release("PySide2",api,lambda:(json.dumps(value).encode(),tag))
        def offline():raise u.ReleaseUnavailable("CDN offline")
        with self.assertRaisesRegex(RuntimeError,"API offline.*备用清单|备用清单检查未完成"):
            u.check_release("PySide2",api,offline)
        self.assertFalse(self.store.root.exists())

    def test_url_allowlist(self):
        initial="https://github.com/"+u.REPO+"/releases/download/v1.6.0/zgy_ui-1.6.0.zip"
        for url in ("http://github.com/"+u.REPO+"/releases/download/v1.6.0/zgy_ui-1.6.0.zip",
                    "https://github.com/other/repo/releases/download/v1.6.0/zgy_ui-1.6.0.zip",
                    "https://release-assets.githubusercontent.com.evil.example/a","https://user@release-assets.githubusercontent.com/a"):
            self.assertFalse(u._url_allowed(url,initial))
        self.assertTrue(u._url_allowed(initial,initial))
        self.assertTrue(u._url_allowed("https://release-assets.githubusercontent.com/a?sig=123",initial))


if __name__=="__main__":unittest.main()
