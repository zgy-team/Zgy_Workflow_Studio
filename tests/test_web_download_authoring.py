"""Fixture-only approved publisher download; no actual network or activation."""
from email.message import Message
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow_studio.runtime import web_download, web_release, web_selection
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


class Reply:
    def __init__(self, body=b"", status=200, **headers):
        self.status = status
        self.body = BytesIO(body)
        self.headers = Message()
        for name, value in headers.items():
            self.headers[name] = value
    def read1(self, size):
        return self.body.read(size)
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.body.close()


class TransportTests(unittest.TestCase):
    def fetch(self, responses, limit=16):
        calls = []
        responses = iter(responses)
        class Connection:
            def request(self, method, path, headers):
                calls.append((self.host, method,path,headers))
            def getresponse(self):
                return next(responses)
            def close(self):
                pass
        def connect(host, **kwargs):
            connection = Connection()
            connection.host = host
            self.assertTrue(kwargs["timeout"] <= 5)
            return connection
        url = web_download._url("web-1", "studio-web-manifest.sig")
        return lambda: web_download._fetch(url, limit, connection_factory=connect), calls

    def test_official_redirect_and_no_credentials(self):
        get, calls = self.fetch([Reply(status=302, Location="https://release-assets.githubusercontent.com/fixture?asset=1"),
                                 Reply(b"data")])
        self.assertEqual(get(), b"data")
        self.assertEqual([c[0] for c in calls], ["github.com", "release-assets.githubusercontent.com"])
        for host, method, path, headers in calls:
            self.assertEqual(method, "GET")
            self.assertEqual(set(headers), {"Accept-Encoding", "User-Agent"})

    def test_origin_and_size_fail_closed(self):
        for origin in ["http://release-assets.githubusercontent.com/a", "https://example.invalid/a",
                       "https://release-assets.githubusercontent.com@example.invalid/a",
                       "https://release-assets.githubusercontent.com:444/a"]:
            get, calls = self.fetch([Reply(status=302, Location=origin)])
            with self.assertRaises(ValueError):
                get()
            self.assertEqual(len(calls),1)
        for response in [Reply(b"a"*17), Reply(b"a", **{"Content-Length":"17"}),
                         Reply(b"a", **{"Content-Encoding":"gzip"}), Reply(b"a", **{"Content-Length":"2"}),
                         Reply(b"a", **{"Content-Length":"1","Transfer-Encoding":"chunked"})]:
            get, _ = self.fetch([response])
            with self.assertRaises(ValueError):
                get()


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend")
class DownloadContractTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.cache=root/"cache"
        self.source=root/"source"
        (self.source/"assets").mkdir(parents=True)
        (self.source/"assets"/"demo.js").write_bytes(b"/* data */")
        self.key=Ed25519PrivateKey.generate()
        self.config=SignedResourceConfig(self.cache,self.key.public_key().public_bytes(
            serialization.Encoding.Raw,serialization.PublicFormat.Raw))
        self.calls=[]

    def bundle(self, version="web-1", core=__version__):
        html=('<html><head><meta name="studio-product-version" content="'+core+'">'
              '<meta name="studio-resource-version" content="'+version+'">'
              '<meta name="studio-ui-kit-version" content="1.16.0">'
              '<meta name="studio-ui-kit-commit" content="'+"a"*40+'"><script src="./assets/demo.js"></script></head></html>')
        (self.source/"index.html").write_text(html,encoding="utf8")
        return web_release.build(self.source,version,"1.16.0","b"*40,core_version=core,kit_commit="a"*40)

    def download(self, manifest, archive, signature=None, version="web-1"):
        values=[manifest, self.key.sign(manifest) if signature is None else signature, archive]
        def fetch(url, limit):
            self.calls.append(url)
            return values[len(self.calls)-1]
        with patch.object(web_download,"_fetch",side_effect=fetch):
            return web_download.download_and_prepare(self.config,resource_version=version,core_version=__version__)

    def test_valid_stage_no_selection_and_preserve_existing(self):
        manifest, archive=self.bundle()
        result=self.download(manifest,archive)
        self.assertEqual(result["version"],"web-1")
        self.assertFalse((self.cache/"selection").exists())
        web_selection.select_prepared_version(cache_root=self.cache,expected_version="web-1",
            expected_manifest_sha256=result["manifestSha256"],trusted_public_key=self.config.public_key,
            expected_core_version=__version__)
        pointer=self.cache/"selection"/"pending.json"
        before=pointer.read_bytes()
        self.calls=[]
        second=self.bundle("web-2")
        self.download(*second,version="web-2")
        self.assertEqual(pointer.read_bytes(),before)

    def test_bad_signature_or_core_does_not_fetch_archive(self):
        for manifest, archive, sig in [(*self.bundle(),b"x"*64),(*self.bundle(core="0.1.1-dev"),None)]:
            self.calls=[]
            with self.assertRaises(ValueError):
                self.download(manifest,archive,sig)
            self.assertEqual(len(self.calls),2)
            self.assertFalse(self.cache.exists())

    def test_signed_excessive_size_or_wrong_selected_id(self):
        import json
        manifest, archive=self.bundle()
        oversized=json.loads(manifest)
        oversized["archive_size"]=web_release.MAX_ARCHIVE+1
        for candidate, requested in [(web_release.canonical(oversized),"web-1"),(manifest,"web-2")]:
            self.calls=[]
            with self.assertRaises(ValueError):
                self.download(candidate,archive,version=requested)
            self.assertEqual(len(self.calls),2)
            self.assertFalse(self.cache.exists())

    def test_unknown_resource_no_network(self):
        with self.assertRaises(ValueError):
            self.download(*self.bundle(),version="../bad")
        self.assertEqual(self.calls,[])
