"""Signed standalone package entrypoint gate; no DOM or execution claims."""
import json
from pathlib import Path
import tempfile
import unittest

from workflow_studio.runtime import web_candidate, web_release

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend")
class SignedEntrypointTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.cache=root/"cache"
        self.dist=root/"dist"
        (self.dist/"assets").mkdir(parents=True)
        (self.dist/"assets"/"app.js").write_bytes(b"/* fixture */")
        (self.dist/"assets"/"app.css").write_bytes(b"/* fixture */")
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,
                                                       serialization.PublicFormat.Raw)

    def bundle(self, snippet, schema=2, version="web-1"):
        marker = '<meta name="studio-resource-version" content="'+version+'">' if schema == 2 else ""
        base = ('<html><head><meta name="studio-product-version" content="0.1.55-dev">'
                '<meta name="studio-ui-kit-version" content="1.18.2">'
                '<meta name="studio-ui-kit-commit" content="'+"c"*40+'">'+marker+snippet+'</head></html>')
        (self.dist/"index.html").write_text(base,encoding="utf8")
        # Make a signed otherwise valid malformed schema 2 candidate without
        # bypassing the verification under test through a patched validator.
        raw, archive=web_release.build(self.dist,"0.1.55-dev","1.18.2","b"*40)
        if schema==2:
            m=json.loads(raw)
            m.update(schema=2,version=version,core_version="0.1.55-dev",kit_commit="c"*40,
                     archive="studio-web-"+version+".zip")
            raw=web_release.canonical(m)
        return raw, archive

    def stage(self, raw, archive, version="web-1"):
        return web_candidate.stage_signed_candidate(raw,archive,self.key.sign(raw),trusted_public_key=self.public,
                                                    expected_version=version,cache_root=self.cache)

    def test_signed_bundle_missing_or_inert_js_entrypoint_is_not_eligible(self):
        invalid = ("",'<link rel="modulepreload" href="./assets/app.js">',
                   '<script src="./assets/app.css"></script>',
                   '<script type="application/json" src="./assets/app.js"></script>',
                   '<script type="importmap" src="./assets/app.js"></script>',
                   '<script nomodule src="./assets/app.js"></script>',
                   '<script language="vbscript" src="./assets/app.js"></script>',
                   '<template><script type="module" src="./assets/app.js"></script></template>',
                   '<noscript><script src="./assets/app.js"></script></noscript>',
                   '<!-- <script src="./assets/app.js"></script> -->',
                   '<script src="./assets/app.js"/>')
        for snippet in invalid:
            with self.subTest(snippet=snippet), self.assertRaises(ValueError):
                self.stage(*self.bundle(snippet))
            self.assertFalse(self.cache.exists())

    def test_normal_module_and_classic_script_and_legacy_compatibility(self):
        for i,snippet in enumerate((
            '<script type="module" crossorigin src="./assets/app.js"></script>',
            '<script src="./assets/app.js"></script>',
            '<script type="text/javascript" src="./assets/app.js"></script>',
        ),1):
            v="web-"+str(i)
            raw,archive=self.bundle(snippet,version=v)
            self.stage(raw,archive,v)
            web_candidate.prepare_signed_candidate(cache_root=self.cache,expected_version=v,
                                                    trusted_public_key=self.public)
        # Old schema1 signing and preparing contract remains unchanged.
        raw,archive=self.bundle("",schema=1)
        self.stage(raw,archive,"0.1.55-dev")
        web_candidate.prepare_signed_candidate(cache_root=self.cache,expected_version="0.1.55-dev",
                                                trusted_public_key=self.public)
