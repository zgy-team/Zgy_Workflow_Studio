"""Build-only portable inputs for the pinned UI Kit Web library.

Not an installer, never imports a downloaded module or executes a package
script. The existing Vite runtime SHA gate is still authoritative.
"""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile
import tempfile
import urllib.parse
import urllib.request

OFFICIAL = "https://github.com/zgy-team/Zgy_UI_Kit/releases/download/"
REPOSITORY = "https://github.com/zgy-team/Zgy_UI_Kit.git"
SHA = re.compile(r"[0-9a-f]{64}\Z")
VERSION = re.compile(r"1\.(?:0|[1-9][0-9]{0,3})\.(?:0|[1-9][0-9]{0,3})\Z")
RELEASE_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
PACKAGES = ("tokens", "vue")
MAX_ARCHIVE = 8 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_MEMBERS = 512


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalized(data):
    return sha(data.decode("utf8").replace("\r\n", "\n").encode("utf8"))


def ordinary(path, test):
    try:
        info = Path(path).lstat()
    except OSError:
        return False
    return test(info.st_mode) and not bool(getattr(info, "st_file_attributes", 0) &
                                           getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024))


def safe_relative(name):
    require(isinstance(name, str) and not any(c in name for c in ("\\", ":", "\x00", "\r", "\n")),
            "Unsafe Kit archive path")
    path = PurePosixPath(name)
    require(bool(path.parts) and not path.is_absolute() and path.as_posix() == name
            and all(re.fullmatch(r"[A-Za-z0-9_.@+-]+", p) and not p.endswith(".")
                    and p.split(".")[0].upper() not in {"CON","PRN","AUX","NUL",
                      *("COM"+str(i) for i in range(1,10)),*("LPT"+str(i) for i in range(1,10))}
                    and p not in (".","..") for p in path.parts), "Unsafe Kit archive path")
    return path


def validate_lock(lock):
    version = lock.get("version")
    require(lock.get("repository") == REPOSITORY and isinstance(version,str) and VERSION.fullmatch(version)
            and re.fullmatch(r"[0-9a-f]{40}", lock.get("commit", "")), "Invalid pinned Kit source")
    assets = lock.get("buildRelease")
    require(isinstance(assets,dict) and set(assets) == {"manifest", *PACKAGES},
            "Missing exact build release asset lock")
    names = {"manifest": "zgy-ui-web-manifest.json",
             **{p: f"zgy-ui-{p}-{version}.tgz" for p in PACKAGES}}
    for key, record in assets.items():
        require(isinstance(record,dict) and set(record) == {"name","size","sha256"}
                and record["name"] == names[key] and type(record["size"]) is int
                and 0 < record["size"] <= MAX_ARCHIVE and isinstance(record["sha256"],str)
                and SHA.fullmatch(record["sha256"]), "Invalid pinned build asset identity")
    runtimes = lock.get("runtimeSha256")
    require(isinstance(runtimes,dict) and 0 < len(runtimes) <= MAX_MEMBERS,
            "Missing exact Kit runtime lock")
    for name, digest in runtimes.items():
        path = safe_relative(name)
        require(len(path.parts) >= 3 and path.parts[0] in PACKAGES and path.parts[1] == "dist"
                and path.suffix in (".js",".mjs",".css")
                and isinstance(digest,str) and SHA.fullmatch(digest), "Invalid Kit runtime identity")
    require(all(any(n.startswith(p + "/dist/") for n in runtimes) for p in PACKAGES),
            "Incomplete Kit runtime lock")


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urllib.parse.urlsplit(newurl)
        require(url.scheme == "https" and url.hostname in RELEASE_HOSTS and not url.username
                and not url.password and url.port in (None,443), "Unexpected Kit release redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_asset(lock, key, directory=None):
    record = lock["buildRelease"][key]
    if directory is not None:
        path = Path(directory) / record["name"]
        require(ordinary(directory,stat.S_ISDIR) and ordinary(path,stat.S_ISREG),
                "Missing ordinary local release asset")
        with path.open("rb") as stream:
            data = stream.read(record["size"] + 1)
    else:
        url = OFFICIAL + "v" + lock["version"] + "/" + record["name"]
        opener = urllib.request.build_opener(ReleaseRedirect())
        with opener.open(url, timeout=60) as stream:
            data = stream.read(record["size"] + 1)
    require(len(data) == record["size"] and sha(data) == record["sha256"],
            "Pinned Kit release asset digest/size mismatch: " + key)
    return data


def collect(lock, directory=None):
    """Verify original release and all runtime bytes before returning any file."""
    validate_lock(lock)
    raw = {key: read_asset(lock,key,directory) for key in ("manifest", *PACKAGES)}
    manifest = json.loads(raw["manifest"])
    expected = dict(schema=1, version=lock["version"], commit=lock["commit"], packages={
        "@zgy-ui/" + p: {"archive": lock["buildRelease"][p]["name"],
                         "sha256": lock["buildRelease"][p]["sha256"],
                         "size": lock["buildRelease"][p]["size"]} for p in PACKAGES})
    require(manifest == expected, "Pinned Kit release manifest differs")
    files = {}
    for pkg in PACKAGES:
        paths = {name.split("/",1)[1] for name in lock["runtimeSha256"] if name.startswith(pkg + "/")}
        seen = set()
        declaration = None
        total = 0
        with tarfile.open(fileobj=io.BytesIO(raw[pkg]), mode="r:gz") as archive:
            for count, entry in enumerate(archive,1):
                require(count <= MAX_MEMBERS, "Kit archive member limit")
                path = safe_relative(entry.name)
                require(len(path.parts) >= 2 and path.parts[0] == "package"
                        and entry.isfile() and 0 <= entry.size <= MAX_ARCHIVE
                        and entry.name.casefold() not in seen, "Unexpected Kit archive member")
                seen.add(entry.name.casefold())
                total += entry.size
                require(total <= MAX_TOTAL, "Kit archive payload limit")
                rel = PurePosixPath(*path.parts[1:]).as_posix()
                # Only the seven exact locked runtime entries ever become files.
                # Declarations and other package data are never extracted.
                runtime = rel.startswith("dist/") and path.suffix in (".js",".mjs",".css")
                if runtime:
                    require(rel in paths, "Unexpected runtime in Kit release archive")
                    data = archive.extractfile(entry).read(entry.size + 1)
                    require(len(data) == entry.size and normalized(data) == lock["runtimeSha256"][pkg + "/" + rel],
                            "Kit release runtime bytes differ from lock")
                    files[pkg + "/" + rel] = data
                elif rel == "package.json":
                    declaration = json.loads(archive.extractfile(entry).read(entry.size+1))
        require(isinstance(declaration,dict) and declaration.get("name") == "@zgy-ui/" + pkg
                and declaration.get("version") == lock["version"] and declaration.get("license") == "Apache-2.0",
                "Kit release package declaration differs")
    require(set(files) == set(lock["runtimeSha256"]), "Incomplete Kit release runtime set")
    return files


def exact_existing(root, expected):
    if not ordinary(root,stat.S_ISDIR):
        return False
    actual = {}
    for path in root.rglob("*"):
        if ordinary(path,stat.S_ISDIR):
            continue
        if not ordinary(path,stat.S_ISREG):
            return False
        if path.suffix in (".js",".mjs",".css"):
            relative = path.relative_to(root).as_posix()
            if relative not in expected or path.stat().st_size != len(expected[relative]):
                return False
            actual[relative] = path.read_bytes()
    return actual == expected


def prepare(cache, lock, directory=None):
    """Stage verified files; preserve existing nonidentical build outputs."""
    files = collect(lock,directory)
    cache = Path(cache)
    packages = cache / "web/packages"
    require(all(ordinary(p,stat.S_ISDIR) for p in (cache,cache/"web",packages)),
            "Kit source cache is not an ordinary directory")
    missing = []
    expected = {}
    for pkg in PACKAGES:
        folder = packages / pkg
        require(ordinary(folder,stat.S_ISDIR), "Invalid Kit source package directory")
        dest = folder / "dist"
        expected[pkg] = {name.split("/dist/",1)[1]: data for name,data in files.items()
                         if name.startswith(pkg + "/dist/")}
        if os.path.lexists(dest):
            require(exact_existing(dest,expected[pkg]),
                    "Existing Kit dist differs from verified release; preserve it and use a clean source cache: " + pkg)
        else:
            missing.append(pkg)
    # Complete validation and staging precede the first destination modification.
    with tempfile.TemporaryDirectory(prefix=".studio-kit-build-", dir=str(packages)) as temporary:
        stage = Path(temporary)
        for pkg in missing:
            for name,data in expected[pkg].items():
                dest = stage / pkg / safe_relative(name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as stream:
                    stream.write(data)
            require(exact_existing(stage/pkg,expected[pkg]), "Kit staging verification failed")
        for pkg in missing:
            dest = packages / pkg / "dist"
            require(not os.path.lexists(dest), "Kit dist was created concurrently; preserve it")
            os.rename(stage/pkg,dest)
    require(all(exact_existing(packages/pkg/"dist",expected[pkg]) for pkg in PACKAGES),
            "Kit build inputs differ after staging")
    print("Verified official build-only Kit release runtime:",lock["version"],lock["commit"],len(files),"files")
