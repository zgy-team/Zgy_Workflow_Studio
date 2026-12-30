"""Validate signed HTML identity and fixed local references."""
from html.parser import HTMLParser
import re

from . import web_release


class _Identity(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.head = False
        self.started = self.closed = 0
        self.identities = {}
        self.references = []

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.started += 1
            self.head = True
        fields = dict(attrs)
        if tag == "base":
            raise ValueError("Base URLs are not supported")
        if tag in ("script", "link"):
            ref = fields.get("src" if tag == "script" else "href")
            if (len(fields) != len(attrs) or not isinstance(ref, str)
                    or not ref.startswith("./") or not web_release.ASSET.fullmatch(ref[2:])):
                raise ValueError("Resource reference is not a local build asset")
            self.references.append(ref[2:])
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

    def handle_endtag(self, tag):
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
    commit = parser.identities.get("studio-ui-kit-commit")
    if not isinstance(commit, str) or not web_release.COMMIT.fullmatch(commit):
        raise ValueError("Missing UI Kit build commit")
    return commit


