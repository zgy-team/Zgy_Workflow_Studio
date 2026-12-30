"""Independent review-only corresponding-source companion for schema 2 Web resources.

No signing, publishing, npm execution, runtime archive path changes or network
downloads. All source bytes come from identified Git trees and verified inputs.
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workflow_studio.runtime import web_release

KIT_REPO = "https://github.com/zgy-team/Zgy_UI_Kit.git"
STUDIO_REPO = "https://github.com/zgy-team/Zgy_Workflow_Studio.git"
VUE_REPO = "https://github.com/vuejs/core.git"
VUE_VERSION = "3.5.30"
VUE_COMMIT = "fdd863f617f98c3d41cb8b2401d8e550d8a44d34"
VUE_RUNTIME = ("vue", "@vue/shared", "@vue/reactivity", "@vue/runtime-core", "@vue/runtime-dom")
MAX_SOURCE = 64 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_PATHS = 10000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit=MAX_FILE):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "Missing ordinary review input: " + path.name)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, "Oversized review input")
    return data


def relative(name):
    require(isinstance(name, str) and not any(c in name for c in ("\\", ":", "\x00", "\r", "\n", "\t")),
            "Invalid source path")
    p = PurePosixPath(name)
    require(bool(p.parts) and not p.is_absolute() and p.as_posix() == name and all(x not in (".", "..") for x in p.parts),
            "Noncanonical source path")
    return name


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], timeout=45)


def clean_source(root, expected, tag=None, allow_dist=False):
    root = Path(root)
    require(git(root, "rev-parse", "--show-prefix").strip() == b"", "Expected a Git worktree root")
    actual = git(root, "rev-parse", "HEAD").decode().strip()
    require(actual == expected and web_release.COMMIT.fullmatch(actual), "Source commit does not match review identity")
    if tag:
        actual_tag = git(root, "rev-parse", "refs/tags/" + tag + "^{commit}").decode().strip()
        require(actual_tag == expected, "Source release tag does not point to expected commit")
    paths = [".", ":(exclude)desktop/web/dist"] if allow_dist else ["."]
    status = git(root, "status", "--porcelain=v1", "--untracked-files=no", "--", *paths)
    require(not status.strip(), "Tracked source is dirty outside generated Web dist")
    tree = git(root, "rev-parse", "HEAD^{tree}").decode().strip()
    require(web_release.COMMIT.fullmatch(tree), "Invalid Git tree identity")
    return tree


def studio_excluded(path):
    if path in ("launchers/windows/native/ZgyWorkflowStudio.exe", "launchers/windows/ZgyWorkflowStudio.exe"):
        return "historical prebuilt EXE, not Web corresponding source"
    if path.startswith("desktop/native/embedded/"):
        return "historical generated embedded frontend, not this resource"
    if path.startswith("desktop/web/dist/"):
        return "generated project frontend; schema 2 resource ZIP supplied separately"
    return None


def kit_excluded(path):
    if path.startswith("docs/") and Path(path).suffix.lower() in (".mp4", ".webm", ".mov", ".mp3", ".wav", ".ogg"):
        return "documentation preview media, not corresponding Web source"
    return None


def source_files(root, commit, exclude=lambda p: None):
    """Read exact Git tree bytes, checking mode, count, blob SHA1 and sizes."""
    entries = {}
    total = 0
    raw = git(root, "ls-tree", "-r", "-l", "-z", "--full-tree", commit)
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        mode, kind, blob, size = meta.decode("ascii").split()
        name = relative(path.decode("utf8"))
        require(mode in ("100644", "100755") and kind == "blob" and web_release.COMMIT.fullmatch(blob),
                "Unsupported Git entry")
        require(name not in entries and 0 <= int(size) <= MAX_FILE, "Duplicate or oversized Git source")
        entries[name] = (mode, blob, int(size))
        total += int(size)
    require(0 < len(entries) <= MAX_PATHS and total <= MAX_SOURCE, "Git source tree exceeds review limits")
    # git archive can rewrite text according to eol/export attributes (the
    # actual Studio .cmd files use CRLF checkout conversion). Read the canonical
    # blob objects directly, not the exported worktree representation.
    request = b"".join((blob + "\n").encode("ascii") for _, blob, _ in entries.values())
    raw_objects = subprocess.run(["git", "-C", str(root), "cat-file", "--batch"],
                                 input=request, stdout=subprocess.PIPE,
                                 check=True, timeout=45).stdout
    require(len(raw_objects) <= MAX_SOURCE + MAX_PATHS * 128, "Git source object stream too large")
    stream = io.BytesIO(raw_objects)
    files, excluded = {}, []
    for name, (mode, blob, size) in entries.items():
        header = stream.readline(128)
        require(header == f"{blob} blob {size}\n".encode("ascii"), "Git object response differs from tree")
        data = stream.read(size)
        require(len(data) == size and stream.read(1) == b"\n" and
                hashlib.sha1(b"blob " + str(size).encode() + b"\0" + data).hexdigest() == blob,
                "Git source blob bytes differ from tree")
        reason = exclude(name)
        if reason:
            excluded.append(dict(path=name, blob=blob, size=size, reason=reason, sha256=sha(data)))
        else:
            files[name] = (data, mode, blob)
    require(not stream.read(1), "Unexpected trailing Git source objects")
    return files, sorted(excluded, key=lambda x: x["path"])


def material(files, name):
    require(name in files, "Required tracked source missing: " + name)
    return files[name][0]


def runtime_materials(kit, lock):
    root = Path(kit) / "web/packages"
    actual = {}
    for pkg in ("tokens", "vue"):
        package = json.loads(read(root / pkg / "package.json"))
        require(package.get("name") == "@zgy-ui/" + pkg and package.get("version") == lock["version"],
                "UI Kit source package differs from lock")
        dist = root / pkg / "dist"
        require(dist.is_dir() and not dist.is_symlink(), "Missing Kit runtime dist")
        for path in sorted(dist.rglob("*")):
            require(not path.is_symlink(), "Unexpected symlink in Kit runtime dist")
            if path.suffix in (".js", ".mjs", ".css") and path.is_file():
                name = path.relative_to(root).as_posix()
                actual[name] = read(path)
    normalized = {name: sha(data.decode("utf8").replace("\r\n", "\n").encode("utf8"))
                  for name, data in actual.items()}
    require(normalized and normalized == lock["runtimeSha256"], "Kit runtime differs from locked normalized bytes")
    return actual, normalized


def npm_evidence(directory, app_lock, vue_source):
    records, files = [], {}
    for name in VUE_RUNTIME:
        short = name.split("/")[-1]
        info = app_lock["packages"]["node_modules/" + name]
        require(info.get("version") == VUE_VERSION and info.get("license") == "MIT", "Unexpected Vue runtime lock")
        resolved = info["resolved"]
        url = f"https://registry.npmjs.org/{name}/-/{short}-{VUE_VERSION}.tgz"
        allowed = (url, url.replace("registry.npmjs.org", "registry.npmmirror.com"))
        require(resolved in allowed, "Unexpected Vue runtime source")
        member_name = short + "-" + VUE_VERSION + ".tgz"
        data = read(Path(directory) / member_name)
        sri = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")
        require(sri == info.get("integrity"), "Original Vue npm integrity mismatch: " + name)
        wanted = {"package/package.json", "package/LICENSE"}
        pkgfiles = {}
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for i, entry in enumerate(archive, 1):
                require(i <= MAX_PATHS, "Vue npm archive too many members")
                if entry.name in wanted:
                    require(entry.isfile() and entry.name not in pkgfiles and 0 < entry.size <= MAX_FILE,
                            "Invalid Vue npm declaration member")
                    pkgfiles[entry.name] = archive.extractfile(entry).read(entry.size + 1)
        require(set(pkgfiles) == wanted, "Vue npm original license/declaration missing")
        package = json.loads(pkgfiles["package/package.json"])
        require(package.get("name") == name and package.get("version") == VUE_VERSION and package.get("license") == "MIT",
                "Vue npm declaration differs from lock")
        source = json.loads(material(vue_source, f"packages/{short}/package.json"))
        require(source.get("name") == name and source.get("version") == VUE_VERSION and source.get("license") == "MIT",
                "Vue official source package differs from lock")
        prefix = "vue-npm/" + short + "/"
        files[prefix + member_name] = data
        files[prefix + "LICENSE"] = pkgfiles["package/LICENSE"]
        files[prefix + "package.json"] = pkgfiles["package/package.json"]
        records.append(dict(name=name, version=VUE_VERSION, lockResolved=resolved, officialTarball=url,
                            integrity=sri, archiveSha256=sha(data), licenseSha256=sha(pkgfiles["package/LICENSE"]),
                            packageDeclarationSha256=sha(pkgfiles["package/package.json"]),
                            sourceDeclarationSha256=sha(material(vue_source, f"packages/{short}/package.json"))))
    return records, files


def zip_bytes(files):
    total = sum(len(data) for data, _ in files.values())
    require(len(files) <= MAX_PATHS and total <= MAX_SOURCE, "Source companion exceeds limits")
    out = io.BytesIO()
    seen = set()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, (data, mode) in sorted(files.items()):
            relative(name)
            require(name.casefold() not in seen and len(data) <= MAX_FILE, "Duplicate or oversized companion entry")
            seen.add(name.casefold())
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | (0o755 if mode == "100755" else 0o644)) << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, data)
    require(len(out.getvalue()) <= MAX_SOURCE, "Companion ZIP exceeds limits")
    return out.getvalue()


def actual_dist(studio, built, m):
    root = Path(studio) / "desktop/web/dist"
    require(root.is_dir() and not root.is_symlink(), "Missing actual generated Web dist")
    actual = set()
    for path in root.rglob("*"):
        require(not path.is_symlink(), "Unexpected actual dist symlink")
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
        else:
            require(path.is_dir() and path.relative_to(root).as_posix() == "assets",
                    "Unexpected actual dist directory")
    require(actual == {row["path"] for row in m["files"]}, "Actual generated dist file set differs from resource")
    for name in actual:
        require(read(root / name) == built.read(name), "Actual generated dist bytes differ from resource: " + name)


def tool_evidence(path):
    data = read(path, 4096)
    value = json.loads(data)
    keys = {"python", "node", "npm", "pnpm", "git"}
    require(isinstance(value, dict) and set(value) == keys and all(
        isinstance(v,str) and 0 < len(v) <= 128 and re.fullmatch(r"[A-Za-z0-9.+() _-]+", v)
        for v in value.values()), "Invalid observed build tool version evidence")
    return data, value


def generate(args):
    manifest = read(args.resource_manifest, 128 * 1024)
    resource_zip = read(args.resource_zip, web_release.MAX_ARCHIVE)
    m = web_release.verify(manifest, resource_zip, expected_manifest_sha256=args.manifest_sha256)
    require(m["schema"] == web_release.RESOURCE_SCHEMA and web_release.canonical(m) == manifest,
            "Only canonical complete schema 2 resource candidates are supported")
    require(Path(args.resource_zip).name == m["archive"], "Resource ZIP filename differs from manifest")
    studio_tree = clean_source(args.studio, m["commit"], allow_dist=True)
    studio, omitted = source_files(args.studio, m["commit"], studio_excluded)
    version_file = material(studio, "workflow_studio/version.py").decode()
    versions = re.findall(r'^__version__ = "([^"]+)"$', version_file, flags=re.MULTILINE)
    require(versions == [m["core_version"]], "Studio source core differs from resource")
    package = json.loads(material(studio, "desktop/web/package.json"))
    require(package.get("version") == m["core_version"] and package.get("dependencies", {}).get("vue") == VUE_VERSION,
            "Studio Web source package differs from resource")
    lock = json.loads(material(studio, "desktop/web/kit-lock.json"))
    require(lock["repository"] == KIT_REPO and lock["version"] == m["kit_version"] and lock["commit"] == m["kit_commit"],
            "Studio lock/manifest Kit identity differs")
    kit_tree = clean_source(args.kit, m["kit_commit"], "v" + m["kit_version"])
    kit, kit_omitted = source_files(args.kit, m["kit_commit"], kit_excluded)
    vue_tree = clean_source(args.vue_source, VUE_COMMIT, "v" + VUE_VERSION)
    vue, vue_omitted = source_files(args.vue_source, VUE_COMMIT)
    require(not vue_omitted, "Unexpected Vue source exclusions")
    runtimes, normalized = runtime_materials(args.kit, lock)
    app_lock = json.loads(material(studio, "desktop/web/package-lock.json"))
    npm, npm_files = npm_evidence(args.vue_npm, app_lock, vue)
    with zipfile.ZipFile(io.BytesIO(resource_zip)) as built:
        actual_dist(args.studio, built, m)
        require(built.read("UI-KIT-LICENSE.txt") == material(kit, "LICENSE") and
                built.read("UI-KIT-NOTICE.txt") == material(kit, "NOTICE") and
                built.read("VUE-LICENSE.txt") == npm_files["vue-npm/vue/LICENSE"],
                "Resource original license/notice differs from pinned sources")
    require(material(studio, "LICENSE") and material(vue, "LICENSE"), "Original project/source license missing")
    snapshot = material(studio, "desktop/web/src/snapshot.json")
    require(read(Path(args.studio) / "desktop/web/src/snapshot.json") == snapshot,
            "Generated Web snapshot bytes differ from tracked source")
    tool_raw, tool_versions = tool_evidence(args.build_tools)
    # Complete tracked source trees, excluding only explicitly identified Studio
    # generated/historical binaries; separate runtime/npm evidence is data-only.
    files = {}
    trees = []
    for prefix, source, commit, tree, repo, exclusions in (
        ("studio", studio, m["commit"], studio_tree, STUDIO_REPO, omitted),
        ("kit", kit, m["kit_commit"], kit_tree, KIT_REPO, kit_omitted),
        ("vue-source", vue, VUE_COMMIT, vue_tree, VUE_REPO, []),
    ):
        rows = []
        for name, (data, mode, blob) in sorted(source.items()):
            files[prefix + "/" + name] = (data, mode)
            rows.append(dict(path=name, blob=blob, mode=mode, bytes=len(data), sha256=sha(data)))
        trees.append(dict(prefix=prefix, repository=repo, commit=commit, tree=tree, files=rows, excluded=exclusions))
    for name, data in runtimes.items():
        files["kit-runtime/" + name] = (data, "100644")
    for name, data in npm_files.items():
        files[name] = (data, "100644")
    files["resource/studio-web-manifest.json"] = (manifest, "100644")
    files["BUILD-TOOLS.json"] = (tool_raw, "100644")
    build_steps = f"""# Review only; not release approval or proof of byte-reproducible compilation

Resource {m["version"]}, core {m["core_version"]}; exact Git tree IDs and raw hashes are in SOURCE-COMPANION.json.

The source snapshots are tracked Git blobs, except the listed Studio generated/historical binaries
and Kit documentation preview media (not Web source).
Do not execute unreviewed scripts from an archive. Reacquire the exact Studio and UI Kit Git checkouts
from their recorded official repositories/commits and Kit tag before building in an isolated environment.
Compare source tree IDs and archived blobs; do not use a newer branch/tag.
The expected CI recipe uses Python 3.12, Node 24, npm and pnpm 11.7.0.
BUILD-TOOLS.json records separately supplied observed versions from the actual build environment,
not a cryptographic proof of compiler execution. Actual dist bytes were compared to every
resource ZIP member, and the generated snapshot was required to match the tracked source bytes.
The existing tools/build_web_studio.py runs frozen Kit pnpm installs/builds with ignore-scripts,
exports the Studio Python graph/module snapshot, npm ci --ignore-scripts and Vite build.
Set STUDIO_WEB_RESOURCE_VERSION={m["version"]}, run the trusted source build, then
tools/build_web_release.py --resource-version {m["version"]} --output <fresh directory>.
Verify the original resource manifest/ZIP and this companion separately. A source checkout or
matching source identity alone does not demonstrate compiler or dependency source completeness.
Vue runtime npm archives are exact package-lock SRI bytes; the official Vue source tag is
preserved separately, not a claim that the npm binaries were independently reproduced.
All license/notice obligations, other build dependencies and final distribution still require review.
"""
    files["BUILD-REVIEW.md"] = (build_steps.encode(), "100644")
    archived = zip_bytes(files)
    name = f"studio-web-source-review-{m['version']}.zip"
    report = dict(schema=1, reviewOnly=True, releaseApproved=False, runtimeInstallable=False,
                  resource=dict(version=m["version"], core=m["core_version"], manifestSha256=sha(manifest),
                                archive=m["archive"], archiveSha256=sha(resource_zip)),
                  studioCommit=m["commit"], studioTree=studio_tree,
                  buildInputs=dict(studioPackageLockSha256=sha(material(studio,"desktop/web/package-lock.json")),
                                   kitLockSha256=sha(material(studio,"desktop/web/kit-lock.json")),
                                   trackedSnapshotSha256=sha(snapshot), generatedSnapshotExactMatch=True,
                                   actualDistExactMatch=True,
                                   kitPnpmLockSha256=sha(material(kit,"web/pnpm-lock.yaml")),
                                   observedToolVersions=tool_versions,
                                   observedToolVersionsSha256=sha(tool_raw)),
                  kit=dict(version=m["kit_version"], commit=m["kit_commit"], tree=kit_tree,
                           tag="v" + m["kit_version"], runtime=[dict(path=p, rawSha256=sha(d),
                           normalizedSha256=normalized[p], bytes=len(d)) for p,d in sorted(runtimes.items())]),
                  vue=dict(version=VUE_VERSION, sourceTag="v"+VUE_VERSION, sourceCommit=VUE_COMMIT,
                           sourceTree=vue_tree, npm=npm),
                  sourceTrees=trees, archive=name, archiveSha256=sha(archived), archiveBytes=len(archived),
                  files=[dict(path=p, bytes=len(d), sha256=sha(d), mode=mode)
                         for p,(d,mode) in sorted(files.items())],
                  manualReview=["No release approval or production signing.",
                                "Git source identities and npm SRI are not independent binary reproducibility.",
                                "Original AGPL, Apache LICENSE/NOTICE, Vue source and npm LICENSE remain distinct.",
                                "Verify all corresponding-source and third-party obligations before distribution."])
    return name, archived, web_release.canonical(report)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for key in ("studio", "kit", "vue-source", "vue-npm", "resource-manifest", "resource-zip", "build-tools", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    name, archive, report = generate(args)
    if args.verify:
        require(args.output.is_dir() and not args.output.is_symlink()
                and {p.name for p in args.output.iterdir()} == {name, "SOURCE-COMPANION.json"},
                "Unexpected companion file set")
        require(read(args.output / name, MAX_SOURCE) == archive and
                read(args.output / "SOURCE-COMPANION.json", MAX_SOURCE) == report,
                "Source companion differs from exact verified inputs")
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / name).write_bytes(archive)
        (args.output / "SOURCE-COMPANION.json").write_bytes(report)
    print("Verified review-only Web source companion; no release approval:", name, len(archive))


if __name__ == "__main__":
    main()
