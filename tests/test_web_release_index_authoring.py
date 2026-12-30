"""Official release index is discovery + signed declarations; never ZIP activation."""
from email.message import Message
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow_studio.runtime import web_download, web_release
from workflow_studio.runtime.web_release_index import OfficialReleaseIndex
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


class TransportIndexTests(unittest.TestCase):
    def test_fixed_api_endpoint_no_redirect_no_credentials(self):
        calls = []
        class Response:
            status = 200
            headers = Message()
            data = BytesIO(b"[]")
            def read1(self, size):
                return self.data.read(size)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
        class Connection:
            def request(self, method, path, headers):
                calls.append((method, path, headers))
            def getresponse(self):
                return Response()
            def close(self):
                pass
        def connect(host, **kwargs):
            self.assertEqual(host, "api.github.com")
            self.assertLessEqual(kwargs["timeout"], 5)
            return Connection()
        self.assertEqual(web_download._fetch(web_download._INDEX_URL, 16, index=True,
                                             connection_factory=connect), b"[]")
        self.assertEqual(calls[0][0:2], ("GET", web_download._INDEX_PATH))
        self.assertEqual(set(calls[0][2]), {"Accept-Encoding", "Accept", "User-Agent"})
        with self.assertRaises(ValueError):
            web_download._fetch(web_download._INDEX_URL + "&extra=1", 16, index=True,
                                connection_factory=connect)
        Response.status = 302
        Response.headers["Location"] = "https://api.github.com/anything"
        with self.assertRaises(ValueError):
            web_download._fetch(web_download._INDEX_URL, 16, index=True,
                                connection_factory=connect)
        self.assertEqual(len(calls), 2)
        with self.assertRaises(TimeoutError):
            web_download._fetch(web_download._INDEX_URL, 16, index=True, deadline=0,
                                connection_factory=connect)
        self.assertEqual(len(calls), 2)


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend unavailable")
class SignedIndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.cache = root/"cache"
        self.source = root/"source"
        (self.source/"assets").mkdir(parents=True)
        (self.source/"assets"/"app.js").write_bytes(b"/* inert */")
        self.key = Ed25519PrivateKey.generate()
        self.config = SignedResourceConfig(self.cache,self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw))
        self.calls = []
        self.assets = {}
        self.listing = b"[]"

    def manifest(self, revision, core=__version__, native_api=1, kit="1.18.2"):
        html = ('<html><head><meta name="studio-resource-version" content="'+revision+'">'
                '<meta name="studio-product-version" content="'+core+'">'
                '<meta name="studio-ui-kit-version" content="'+kit+'">'
                '<meta name="studio-ui-kit-commit" content="'+"c"*40+'"><script src="./assets/app.js"></script></head></html>')
        (self.source/"index.html").write_text(html,encoding="utf8")
        raw, archive = web_release.build(self.source,revision,kit,"b"*40,
                                          core_version=core,kit_commit="c"*40)
        if native_api != 1:
            raw=web_release.canonical(dict(json.loads(raw),native_api=native_api))
        self.assets[web_download._url(revision,"studio-web-manifest.json")] = raw
        self.assets[web_download._url(revision,"studio-web-manifest.sig")] = self.key.sign(raw)
        self.assets[web_download._url(revision,"studio-web-"+revision+".zip")] = archive
        return raw

    def metadata(self,*versions):
        return json.dumps([dict(tag_name=version,draft=False,prerelease=False,
                         browser_download_url="https://untrusted.invalid/give-me-credentials")
                         for version in versions]).encode()

    def fetch(self,url,limit,**opts):
        self.calls.append((url,limit,opts))
        if url==web_download._INDEX_URL:
            self.assertTrue(opts["index"])
            return self.listing
        self.assertNotIn("untrusted.invalid",url)
        if url not in self.assets:
            raise OSError("private URL or secret error must not be reflected")
        return self.assets[url]

    def test_actual_manifest_signatures_compatibility_and_no_zip(self):
        self.listing=self.metadata("v0.1.56-dev","web-1","web-2","web-3","web-4","web-evil")
        first=self.manifest("web-1")
        self.manifest("web-2",core="0.1.1-dev")
        self.manifest("web-3",native_api=2)
        self.manifest("web-4")
        self.assets[web_download._url("web-4","studio-web-manifest.sig")]=b"x"*64
        with patch.object(web_download,"_fetch",side_effect=self.fetch):
            index=OfficialReleaseIndex(self.config,core_version=__version__)
            data=index.read()
        self.assertEqual(data["state"],"checked")
        self.assertGreater(data["validForSeconds"],0)
        self.assertLessEqual(data["validForSeconds"],60)
        self.assertEqual([e["state"] for e in data["entries"]],[
            "unverified","verified_incompatible_api","verified_incompatible_core","verified_compatible_manifest"])
        self.assertEqual(data["entries"][0],{"resourceVersion":"web-4","state":"unverified"})
        self.assertEqual(data["entries"][-1]["manifestSha256"],web_release.digest(first))
        self.assertEqual(data["entries"][-1]["kitVersion"],"1.18.2")
        self.assertEqual(data["entries"][-1]["kitCommit"],"c"*40)
        self.assertEqual(len(self.calls),9)
        self.assertFalse(any(url.endswith(".zip") for url, *_ in self.calls))
        self.assertFalse(self.cache.exists())

    def test_metadata_shape_duplicate_and_candidate_limits(self):
        with patch.object(web_download,"_fetch",side_effect=self.fetch):
            for malformed in [b"{}",self.metadata(*(["web-1"]*2)),
                              json.dumps([dict(tag_name="web-1",draft=False)]).encode(),
                              self.metadata(*["web-%d"%n for n in range(1,22)]),
                              b'[{"tag_name":"web-1","tag_name":"web-2","draft":false,"prerelease":false}]']:
                self.listing=malformed
                self.calls=[]
                result=OfficialReleaseIndex(self.config,core_version=__version__).read()
                self.assertEqual(result["state"],"index_unavailable")
                self.assertEqual(len(self.calls),1)
            self.listing=self.metadata(*["web-%d"%n for n in range(1,11)])
            self.calls=[]
            result=OfficialReleaseIndex(self.config,core_version=__version__).read()
            self.assertEqual(result["state"],"checked")
            self.assertTrue(result["truncated"])
            self.assertEqual([e["resourceVersion"] for e in result["entries"]],
                             ["web-%d"%n for n in range(10,4,-1)])
            self.assertEqual(len(self.calls),7) # list then missing manifest for each allowed candidate
        self.assertFalse(self.cache.exists())

    def test_ttl_force_and_network_failure_do_not_keep_stale_choices(self):
        self.listing=self.metadata("web-1")
        self.manifest("web-1")
        with patch("workflow_studio.runtime.web_release_index.time.monotonic",return_value=100), \
                patch.object(web_download,"_fetch",side_effect=self.fetch):
            index=OfficialReleaseIndex(self.config,core_version=__version__)
            initial=index.read()
            initial["entries"].clear()
            self.assertEqual(len(index.read()["entries"]),1)
            self.assertEqual(len(self.calls),3)
            self.listing=b"bad"
            failure=index.read(force=True)
            self.assertEqual(failure["state"],"index_unavailable")
            self.assertEqual(failure["entries"],[])
            self.assertEqual(failure["validForSeconds"],0)
            self.assertEqual(index.read()["entries"],[])
            self.assertEqual(len(self.calls),5)
            self.listing=self.metadata("web-1")
            index.read(force=True)
        with patch("workflow_studio.runtime.web_release_index.time.monotonic",return_value=161), \
                patch.object(web_download,"_fetch",side_effect=OSError("secret URL")):
            self.assertEqual(index.read(),dict(state="index_unavailable",entries=[],
                                               truncated=False,validForSeconds=0))

    def test_relabelled_valid_signature_unverified_and_prepare_digest_pin(self):
        first=self.manifest("web-1")
        self.listing=self.metadata("web-1")
        with patch.object(web_download,"_fetch",side_effect=self.fetch):
            data=OfficialReleaseIndex(self.config,core_version=__version__).read()
            old_digest=data["entries"][0]["manifestSha256"]
            self.assertEqual(old_digest,web_release.digest(first))
            self.manifest("web-1",kit="1.18.3")
            self.calls.clear()
            with self.assertRaises(ValueError):
                web_download.download_and_prepare(self.config,resource_version="web-1",
                    core_version=__version__,expected_manifest_sha256=old_digest)
            self.assertEqual(len(self.calls),2)
            self.assertFalse(self.cache.exists())
            self.listing=self.metadata("web-2")
            self.assets[web_download._url("web-2","studio-web-manifest.json")]=first
            self.assets[web_download._url("web-2","studio-web-manifest.sig")]=self.key.sign(first)
            result=OfficialReleaseIndex(self.config,core_version=__version__).read()
            self.assertEqual(result["entries"],[dict(resourceVersion="web-2",state="unverified")])


    def test_draft_prerelease_and_global_deadline_skip_requests(self):
        self.listing=json.dumps([
            dict(tag_name="web-9",draft=True,prerelease=False),
            dict(tag_name="web-8",draft=False,prerelease=True),
            dict(tag_name="web-3",draft=False,prerelease=False),
            dict(tag_name="web-2",draft=False,prerelease=False),
            dict(tag_name="web-1",draft=False,prerelease=False),
        ]).encode()
        self.manifest("web-3")
        self.manifest("web-2")
        now=[100]
        def slow(url,limit,**opts):
            result=self.fetch(url,limit,**opts)
            if url.endswith("web-3/studio-web-manifest.sig"):
                now[0]=146
            return result
        with patch("workflow_studio.runtime.web_release_index.time.monotonic",side_effect=lambda:now[0]), \
                patch.object(web_download,"_fetch",side_effect=slow):
            data=OfficialReleaseIndex(self.config,core_version=__version__).read()
        self.assertTrue(data["truncated"])
        self.assertEqual([row["resourceVersion"] for row in data["entries"]],["web-3","web-2","web-1"])
        self.assertEqual([row["state"] for row in data["entries"]],
                         ["verified_compatible_manifest","unverified","unverified"])
        self.assertEqual(len(self.calls),3)
