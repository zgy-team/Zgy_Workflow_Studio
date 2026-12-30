"""Validate signed HTML identity and fixed local references."""
from html.parser import HTMLParser
import re

from . import web_release


# A script nested in raw/inert content is not a normal HTML script element.
# This is a conservative structure check, not a browser/rendering simulator.
_INERT = {"template", "noscript", "textarea", "title", "style", "iframe", "xmp",
          "noembed", "noframes", "plaintext", "svg", "math"}
_SCRIPT_TYPES = {"", "module", "text/javascript", "application/javascript",
                 "text/ecmascript", "application/ecmascript"}


class _Identity(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.head = False
        self.started = self.closed = 0
        self.identities = {}
        self.references = []
        self.scripts = []
        self.inert = []
        self.invalid_script = False

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.started += 1
            self.head = True
        fields = dict(attrs)
        if tag in _INERT:
            self.inert.append(tag)
        if tag == "base":
            raise ValueError("Base URLs are not supported")
        if tag in ("script", "link"):
            ref = fields.get("src" if tag == "script" else "href")
            if (len(fields) != len(attrs) or not isinstance(ref, str)
                    or not ref.startswith("./") or not web_release.ASSET.fullmatch(ref[2:])):
                raise ValueError("Resource reference is not a local build asset")
            self.references.append(ref[2:])
            if tag == "script":
                kind = fields.get("type") or ""
                language = fields.get("language") or ""
                executable = (ref.endswith(".js") and kind.strip().lower() in _SCRIPT_TYPES
                              and ("type" in fields or not language.strip() or
                                   language.strip().lower() in {"javascript", "ecmascript"})
                              and "nomodule" not in fields)
                if not executable:
                    self.invalid_script = True
                if executable and not self.inert:
                    self.scripts.append(ref[2:])
        if tag != "meta":
            return
        if any(key == "http-equiv" and value and value.lower().strip() == "refresh" for key, value in attrs):
            raise ValueError("Publisher HTML refresh is not supported")
        names = [value for key, value in attrs if key == "name" and value]
        if not any(name.lower().startswith("studio-") for name in names):
            return
        if len(attrs) != len(fields) or len(names) != 1:
            raise ValueError("Ambiguous Studio identity")
        name = names[0]
        if (not self.head or name not in {
                "studio-product-version", "studio-ui-kit-version", "studio-ui-kit-commit",
                "studio-resource-version"}
                or name in self.identities or set(fields) != {"name", "content"}):
            raise ValueError("Unexpected Studio identity")
        self.identities[name] = fields["content"]

    def handle_startendtag(self, tag, attrs):
        if tag == "script":
            # HTML script is not a void element; self-closing markup must
            # not count as a valid entrypoint.
            self.invalid_script = True
        super().handle_startendtag(tag, attrs)

    def handle_endtag(self, tag):
        if self.inert and self.inert[-1] == tag:
            self.inert.pop()
        if tag == "head":
            self.closed += 1
            self.head = False


def check_html(data, manifest):
    text = data.decode("utf-8")
    parser = _Identity()
    parser.feed(text)
    parser.close()
    # The HTTP host inserts its own session/core tags at the actual canonical
    # head end. A second apparent close in a comment/script is not accepted.
    if (parser.started != 1 or parser.closed != 1 or text.count("</head>") != 1
            or len(re.findall(r"</head\s*>", text, flags=re.I)) != 1):
        raise ValueError("Invalid Studio document head")
    expected = {
        "studio-product-version": web_release.core_version(manifest),
        "studio-ui-kit-version": manifest["kit_version"],
    }
    if manifest["schema"] == web_release.RESOURCE_SCHEMA:
        expected.update({"studio-resource-version": manifest["version"],
                         "studio-ui-kit-commit": manifest["kit_commit"]})
    elif "studio-resource-version" in parser.identities:
        raise ValueError("Legacy Web bundle cannot declare standalone resource identity")
    for name, value in expected.items():
        if parser.identities.get(name) != value or (
                '<meta name="' + name + '" content="' + value + '">' not in text):
            raise ValueError("Signed Studio build identity mismatch")
    declared = {row["path"] for row in manifest["files"]}
    if not all(ref in declared for ref in parser.references):
        raise ValueError("HTML references an undeclared resource")
    if manifest["schema"] == web_release.RESOURCE_SCHEMA and (
            parser.invalid_script or not parser.scripts):
        raise ValueError("Standalone Web resource lacks a valid executable local script entrypoint")
    commit = parser.identities.get("studio-ui-kit-commit")
    if not isinstance(commit, str) or not web_release.COMMIT.fullmatch(commit):
        raise ValueError("Missing UI Kit build commit")
    return commit


