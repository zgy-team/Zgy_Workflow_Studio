"""Review-only Windows Cargo dependency evidence. Python 3.11+.

No build, network, release approval, or legal conclusion. Use metadata/tree
from the exact locked target/features in the developer CI checkout. Compare
original .crate archives (Cargo.lock SHA) with the unpacked dependency files.
"""
import argparse
from collections import defaultdict, deque
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tarfile
import tempfile
import tomllib

TARGET = "x86_64-pc-windows-msvc"
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_MEMBERS = 50000
MAX_INPUT = 32 * 1024 * 1024
SHA = re.compile(r"[0-9a-f]{64}\Z")
SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}\Z")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def ordinary(path, kind):
    try:
        info = path.lstat()
    except OSError:
        return False
    return kind(info.st_mode) and not bool(getattr(info, "st_file_attributes", 0) &
                                           getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024))


def relative(value):
    if not isinstance(value, str) or "\\" in value or ":" in value or "\x00" in value:
        raise ValueError("nonportable relative path")
    parts = value.split("/")
    if any(not p or p in (".", "..") for p in parts):
        raise ValueError("nonportable relative path")
    return PurePosixPath(value).as_posix()


def roles(metadata):
    packages = {p["id"]: p for p in metadata["packages"]}
    nodes = {n["id"]: n for n in metadata["resolve"]["nodes"]}
    root = metadata["resolve"]["root"]
    if root not in packages or packages[root]["name"] != "zgy-workflow-studio":
        raise ValueError("wrong native root package")
    seen = defaultdict(set)
    todo = deque([(root, "normal")])
    while todo:
        ident, role = todo.popleft()
        if role in seen[ident]:
            continue
        seen[ident].add(role)
        for edge in nodes[ident]["deps"]:
            child = edge["pkg"]
            proc = any("proc-macro" in t["kind"] for t in packages[child]["targets"])
            for entry in edge["dep_kinds"]:
                kind = entry["kind"]
                if kind == "dev":
                    continue
                if kind not in (None, "build"):
                    raise ValueError("unknown cargo dependency kind")
                todo.append((child, "build" if role == "build" or kind == "build" or proc else "normal"))
    return [(packages[i], sorted(r)) for i, r in seen.items()]


def license_name(rel):
    terms = ("license", "licence", "copying", "notice", "copyright", "third_party", "third-party", "thirdpartynotices")
    return any(part.lower().startswith(terms) for part in PurePosixPath(rel).parts)


def find_archive(home, name, version, expected):
    root = home / "registry" / "cache"
    if not ordinary(root, stat.S_ISDIR):
        return None
    for index, directory in enumerate(sorted(root.iterdir())):
        if index >= 64:
            raise ValueError("too many registry cache directories")
        if not ordinary(directory, stat.S_ISDIR):
            continue
        path = directory / (name + "-" + version + ".crate")
        if ordinary(path, stat.S_ISREG) and file_sha(path) == expected:
            return path
    return None


def read_source(source, rel):
    path = source.joinpath(*PurePosixPath(relative(rel)).parts)
    if source.resolve() not in path.resolve().parents or not ordinary(path, stat.S_ISREG):
        raise ValueError("invalid unpacked source file")
    for parent in path.parents:
        if not ordinary(parent, stat.S_ISDIR):
            raise ValueError("invalid unpacked directory")
        if parent == source:
            break
    if path.stat().st_size > MAX_FILE:
        raise ValueError("source evidence too large")
    return path.read_bytes()


def read_archive(path, name, version, explicit):
    prefix = name + "-" + version + "/"
    files = {}
    total = 0
    with tarfile.open(path, "r:gz") as archive:
        for count, member in enumerate(archive, 1):
            if count > MAX_MEMBERS:
                raise ValueError("archive exceeds member limit")
            if member.name.rstrip("/") == prefix.rstrip("/"):
                continue
            if not member.name.startswith(prefix):
                raise ValueError("archive unexpected root")
            rel = relative(member.name[len(prefix):].rstrip("/") if member.isdir() else member.name[len(prefix):])
            if rel != "Cargo.toml" and rel != explicit and not license_name(rel):
                continue
            if member.isdir():
                continue
            if not member.isfile() or member.size > MAX_FILE or rel in files:
                raise ValueError("invalid license evidence member")
            total += member.size
            if total > MAX_TOTAL:
                raise ValueError("license evidence too large")
            with archive.extractfile(member) as reader:
                data = reader.read(MAX_FILE + 1)
            if len(data) != member.size:
                raise ValueError("incomplete license evidence")
            files[rel] = data
    return files


def inspect(pkg, role, locked, home, output):
    name, version, source = pkg["name"], pkg["version"], pkg.get("source")
    row = dict(name=name, version=version, source=source, roles=role, license=pkg.get("license"),
               licenseFile=None, archiveVerified=False, files=[], manualReview=[])

    def issue(reason):
        if reason not in row["manualReview"]:
            row["manualReview"].append(reason)

    if source is None:
        row["localProject"] = True
        return row
    if source != REGISTRY or not SAFE.fullmatch(name) or not SAFE.fullmatch(version):
        issue("unsupported registry/package identity")
        return row
    expected = locked.get((name, version, source), {}).get("checksum")
    row["crateSha256"] = expected
    if not isinstance(expected, str) or not SHA.fullmatch(expected):
        issue("locked checksum missing")
        return row
    try:
        path = find_archive(home, name, version, expected)
        if path is None:
            issue("matching original .crate unavailable")
            return row
        row["archiveVerified"] = True
        src = Path(pkg["manifest_path"]).parent
        registry_src = home / "registry" / "src"
        if (src.name != name + "-" + version or registry_src.resolve() not in src.resolve().parents or
                not ordinary(src, stat.S_ISDIR) or not ordinary(src.parent, stat.S_ISDIR) or
                not ordinary(registry_src, stat.S_ISDIR)):
            raise ValueError("invalid crate source location")
        explicit = pkg.get("license_file")
        if explicit:
            p = Path(explicit)
            explicit = relative(p.relative_to(src).as_posix() if p.is_absolute() else p.as_posix())
        row["licenseFile"] = explicit
        files = read_archive(path, name, version, explicit)
        manifest = files.pop("Cargo.toml", None)
        if manifest is None or read_source(src, "Cargo.toml") != manifest:
            issue("unpacked Cargo manifest differs")
            return row
        declared = tomllib.loads(manifest.decode("utf8"))["package"]
        declared_file = declared.get("license-file")
        if declared_file is not None:
            declared_file = relative(declared_file)
        if (declared.get("name") != name or declared.get("version") != version or
                declared.get("license") != row["license"] or declared_file != explicit):
            issue("license/package declaration differs")
            return row
        if explicit and explicit not in files:
            issue("declared license-file unavailable")
        if not files:
            issue("no original license/notice text")
        if not row["license"] or not isinstance(row["license"], str):
            issue("SPDX expression absent or invalid; inspect license-file")
        if name.startswith("webview2-com"):
            issue("review actual Microsoft static loader SDK provenance/terms separately")
        for rel, data in sorted(files.items()):
            if read_source(src, rel) != data:
                issue("unpacked license bytes differ: " + rel)
                continue
            dst = output / "licenses" / (name + "-" + version)
            dst = dst.joinpath(*PurePosixPath(rel).parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            with dst.open("xb") as stream:
                stream.write(data)
            row["files"].append(dict(path=dst.relative_to(output).as_posix(), sourcePath=rel,
                                     sha256=sha(data), bytes=len(data)))
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, UnicodeError):
        issue("archive/source evidence incomplete")
    return row


def read_bounded(path):
    if not ordinary(path, stat.S_ISREG) or path.stat().st_size > MAX_INPUT:
        raise ValueError("missing or oversized evidence input")
    return path.read_bytes()


def generate(metadata_path, tree_path, lock_path, cargo_home, output, source_commit):
    if not re.fullmatch("[0-9a-f]{40}", source_commit):
        raise ValueError("exact source commit required")
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=lock_path.resolve().parent,
                               text=True).strip() != source_commit:
        raise ValueError("source commit mismatch")
    raw = read_bounded(metadata_path)
    meta = json.loads(raw)
    tree_raw = read_bounded(tree_path)
    lock_raw = read_bounded(lock_path)
    locked = {(p["name"], p["version"], p.get("source")): p for p in tomllib.loads(lock_raw.decode())["package"]}
    output.mkdir(parents=True, exist_ok=False)
    rows = [inspect(pkg, role, locked, cargo_home, output) for pkg, role in sorted(
        roles(meta), key=lambda pair: (pair[0]["name"], pair[0]["version"], pair[0].get("source") or ""))]
    summary = dict(schema=1, reviewOnly=True, releaseApproved=False, target=TARGET, features=["custom-protocol"],
                   sourceCommit=source_commit, cargoLockSha256=sha(lock_raw), metadataSha256=sha(raw),
                   cargoTreeSha256=sha(tree_raw), packages=rows, manualReview=[
                       "Actual linked WebView2 SDK loader provenance and license; embedded Web runtime notices; matching AGPL corresponding source; inspect actual terms of every license expression. This is a build-dependency projection, not proof of final link set or compliance."])
    (output / "inventory.json").write_text(json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf8")
    (output / "THIRD_PARTY_LICENSES.md").write_text(
        "# Review-only native dependency inventory\n\nNot a release approval. See inventory.json for original-byte evidence and manual review.\n\n" +
        "\n".join("- " + r["name"] + " " + r["version"] + " — " + str(r["license"]) + " (" +
                  ", ".join(r["roles"]) + "); evidence: " + str(len(r["files"])) + "; outstanding: " +
                  str(len(r["manualReview"])) for r in rows) + "\n", encoding="utf8")
    return summary


def evidence_tree(root):
    if not ordinary(root, stat.S_ISDIR):
        raise ValueError("invalid inventory directory")
    files = {}
    for path in root.rglob("*"):
        if ordinary(path, stat.S_ISDIR):
            continue
        if not ordinary(path, stat.S_ISREG):
            raise ValueError("invalid inventory file type")
        files[path.relative_to(root).as_posix()] = file_sha(path)
    return files


def verify(metadata, tree, lock, home, output, commit):
    # Independently regenerate in a fresh sibling temporary directory, then
    # match *all* files (including the inventory itself) by SHA. Never accept
    # added or tampered license text or an edited releaseApproved claim.
    with tempfile.TemporaryDirectory(prefix="native-license-verify-", dir=output.parent) as temp:
        fresh = Path(temp) / "inventory"
        generate(metadata, tree, lock, home, fresh, commit)
        if evidence_tree(output) != evidence_tree(fresh):
            raise ValueError("inventory evidence is incomplete or differs from a fresh projection")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    for name in ("metadata", "tree", "lock", "cargo-home", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    values = (args.metadata, args.tree, args.lock, args.cargo_home, args.output, args.source_commit)
    if args.verify:
        verify(*values)
        print("Review-only dependency evidence verified; NOT a release approval.")
    else:
        summary = generate(*values)
        print("Review-only dependency evidence:", len(summary["packages"]), "packages;")
        print(sum(bool(p["manualReview"]) for p in summary["packages"]), "package evidence gaps; all terms require review.")


if __name__ == "__main__":
    main()
