"""Fixed, review-only original-source supplement for five missing crate notices.

Never clears inventory gaps or declares distribution compliance. All source
identities come from the locked original archives, and materials are pinned.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import stat
import tempfile
import tomllib
import urllib.request

if __package__:
    from . import native_license_inventory as inventory
else:
    import native_license_inventory as inventory

REGISTRY = inventory.REGISTRY
MAX = inventory.MAX_FILE
MPL_URL = "https://www.mozilla.org/media/MPL/2.0/index.txt"
MPL_SHA = "3f3d9e0024b1921b067d6f7f88deb4a60cbe7a78e76c64e3f1d7fc3b779b9d04"
WEBVIEW_LICENSE_SHA = "0dcf41516e608bbcb6cdc5229feb7b86fe4a643b85e7df251133c93408fdac73"

# Exact archive, repo/ref/path and upstream raw materials observed independently.
# A future version requires a reviewed identity and new material digests.
SPECS = {
    "alloc-stdlib": ("0.3.0", "0b5c1865780388bfa186411ab5f247819487fc4864c6e9c3106611fa347586e1",
        "BSD-3-Clause", "dropbox/rust-alloc-no-stdlib", "0a81fd6928ea3b33c8cd484aa4575d50ffb98012",
        "alloc-stdlib", "13c6e8d5ec2e75ae6b66542498e049e1100e71ef25e29ccb9cb083b40d6279ea",
        "c0c56f26d9c051cac4d200c34c84e7ae9aaa853e01a982a1df08b09931e518ae", None),
    "selectors": ("0.41.0", "8322aebea94a6cc288ff884e8a49bdbceef60206c400c6c46d22e62fc4fd91a6",
        "MPL-2.0", "servo/stylo", "34d25f741765a0bdb894f8271852e633299352d8", "selectors",
        "83a81d4b9309f7a2eefa9e2309c30d131b18e2d6737a2057bcb1583f2a465fb3", MPL_SHA, None),
    "webview2-com": ("0.39.1", "3f89fca7a704cee10dcb3654c1dbb8941d1783132f1917358af75bec37a7d7e6",
        "MIT", "wravery/webview2-rs", "edc2caf886175ccaebe86078c9cfe1ae2a187328", "crates/webview2-com",
        "bee8a11a0f7c152ff835ea5ca64bcb5558e8a6079be56eccc4086dddb383288c", WEBVIEW_LICENSE_SHA,
        "86df68bbb014e816ac356a462838914d813ce6aaa1d11b2aa284941701c6c7c2"),
    "webview2-com-macros": ("0.8.1", "67a921c1b6914c367b2b823cd4cde6f96beec77d30a939c8199bb377cf9b9b54",
        "MIT", "wravery/webview2-rs", "dffa41a8a46d3f5565eefbff2de57d38d399f158", "crates/callback-macros",
        "a615e325d5acebc64f6553724028cd5e3639397e534cef107f172540cb78d0fd", WEBVIEW_LICENSE_SHA,
        "5d0444d55131aa8a4290fc3cd54bd8598e9528577ddf5c3368ee48a02e297f6d"),
    "webview2-com-sys": ("0.39.1", "b3a07132775117d6065853d9d1178157b8c90e228de47129d6bce2c7edebedfb",
        "MIT", "wravery/webview2-rs", "edc2caf886175ccaebe86078c9cfe1ae2a187328", "crates/bindings",
        "00229c125c597e4f0ddb9e598738ee5b38a9086fd59eea6d2577cdda5f8e5875", WEBVIEW_LICENSE_SHA,
        "86df68bbb014e816ac356a462838914d813ce6aaa1d11b2aa284941701c6c7c2"),
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def raw_materials(name, spec):
    _, _, _, repo, ref, path, package_sha, license_sha, workspace_sha = spec
    base = f"https://raw.githubusercontent.com/{repo}/{ref}/"
    files = {"upstream-package-Cargo.toml": (base + path + "/Cargo.toml", package_sha)}
    if name == "selectors":
        files["mozilla-MPL-2.0.txt"] = (MPL_URL, license_sha)
        files["upstream-lib.rs"] = (base + path + "/lib.rs",
                                    "d54c6e13e9e952dac17d209171df8657e3cae93beaddace4906150cdec8d02e9")
    else:
        files["upstream-LICENSE"] = (base + "LICENSE", license_sha)
    if workspace_sha:
        files["upstream-workspace-Cargo.toml"] = (base + "Cargo.toml", workspace_sha)
    return files


def bounded(path):
    data = inventory.read_bounded(path)
    check(0 < len(data) <= MAX, "Original material size invalid")
    return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Pinned material must not redirect")


def fetch(materials):
    materials.mkdir(parents=True, exist_ok=False)
    opener = urllib.request.build_opener(NoRedirect())
    cache = {}
    for name, spec in SPECS.items():
        directory = materials / (name + "-" + spec[0])
        directory.mkdir()
        for filename, (url, digest) in raw_materials(name, spec).items():
            if url not in cache:
                with opener.open(url, timeout=30) as response:
                    data = response.read(MAX + 1)
                check(0 < len(data) <= MAX and sha(data) == digest, "Pinned material mismatch: " + filename)
                cache[url] = data
            data = cache[url]
            check(sha(data) == digest, "Pinned material mismatch: " + filename)
            (directory / filename).write_bytes(data)


def archive_evidence(path, name, version, include_notice):
    names = {"Cargo.toml", "Cargo.toml.orig", ".cargo_vcs_info.json"}
    if include_notice:
        names.add("lib.rs")
    prefix = name + "-" + version + "/"
    out = {}
    with tarfile.open(path, "r:gz") as archive:
        for count, entry in enumerate(archive, 1):
            check(count <= inventory.MAX_MEMBERS, "Crate archive member limit")
            if not entry.name.startswith(prefix):
                continue
            rel = entry.name[len(prefix):]
            if rel not in names:
                continue
            check(entry.isfile() and 0 < entry.size <= MAX and rel not in out,
                  "Invalid original crate source member")
            with archive.extractfile(entry) as stream:
                data = stream.read(MAX + 1)
            check(len(data) == entry.size, "Incomplete original crate source member")
            out[rel] = data
    check(set(out) == names, "Original crate source evidence missing")
    return out


def generate(inventory_path, lock_path, cargo_home, materials, output):
    raw_inventory = inventory.read_bounded(inventory_path)
    report = json.loads(raw_inventory)
    raw_lock = inventory.read_bounded(lock_path)
    lock_digest = sha(raw_lock)
    check(report.get("reviewOnly") is True and report.get("releaseApproved") is False
          and report.get("cargoLockSha256") == lock_digest, "Wrong review inventory/lock identity")
    locked = {(p["name"], p["version"], p.get("source")): p
              for p in tomllib.loads(raw_lock.decode())["package"]}
    rows = []
    output.mkdir(parents=True, exist_ok=False)
    for name, spec in SPECS.items():
        version, crate_sha, license_id, repo, ref, path, _, _, workspace_sha = spec
        key = (name, version, REGISTRY)
        matches = [p for p in report["packages"] if (p["name"], p["version"], p["source"]) == key]
        check(len(matches) == 1 and matches[0].get("archiveVerified") is True
              and matches[0].get("crateSha256") == crate_sha
              and matches[0].get("license") == license_id
              and "no original license/notice text" in matches[0].get("manualReview", []),
              "Expected unresolved exact review row: " + name)
        check(locked.get(key, {}).get("checksum") == crate_sha, "Locked archive changed: " + name)
        archive = inventory.find_archive(cargo_home, name, version, crate_sha)
        check(archive is not None, "Original archive unavailable: " + name)
        raw = archive_evidence(archive, name, version, name == "selectors")
        check(json.loads(raw[".cargo_vcs_info.json"]) == {"git": {"sha1": ref}, "path_in_vcs": path},
              "Archive VCS identity differs: " + name)
        manifest = tomllib.loads(raw["Cargo.toml"].decode())["package"]
        check(manifest.get("name") == name and manifest.get("version") == version
              and manifest.get("license") == license_id
              and manifest.get("repository") == "https://github.com/" + repo,
              "Archive license declaration differs: " + name)
        foldername = name + "-" + version
        check(inventory.ordinary(materials, stat.S_ISDIR) and
              inventory.ordinary(materials / foldername, stat.S_ISDIR),
              "Original material directory is not ordinary")
        files = {}
        for filename, (url, expected) in raw_materials(name, spec).items():
            data = bounded(materials / foldername / filename)
            check(sha(data) == expected, "Pinned upstream material mismatch: " + filename)
            files[filename] = (data, url, "upstream")
        check(files["upstream-package-Cargo.toml"][0] == raw["Cargo.toml.orig"],
              "Upstream package manifest differs from archived original: " + name)
        source_manifest = tomllib.loads(raw["Cargo.toml.orig"].decode())["package"]
        declared = source_manifest.get("license")
        if workspace_sha:
            check(declared == {"workspace": True}, "Expected inherited license declaration: " + name)
            workspace = tomllib.loads(files["upstream-workspace-Cargo.toml"][0].decode())["workspace"]["package"]
            check(workspace.get("license") == license_id and workspace.get("repository") == "https://github.com/" + repo,
                  "Upstream workspace license differs: " + name)
        else:
            check(declared == license_id, "Original upstream direct license differs: " + name)
        if name == "selectors":
            check(files["upstream-lib.rs"][0] == raw["lib.rs"] and b"https://mozilla.org/MPL/2.0/" in raw["lib.rs"],
                  "MPL source notice differs from archive")
            data, url, _ = files["mozilla-MPL-2.0.txt"]
            files["mozilla-MPL-2.0.txt"] = (data, url, "canonical steward text; not a repository file")
        for filename, data in raw.items():
            dst_name = "archive-" + filename.removeprefix(".")
            files[dst_name] = (data, f"{name}-{version}.crate/{filename}", "locked original archive")
        destination = output / foldername
        destination.mkdir()
        evidence = []
        for filename, (data, source, kind) in sorted(files.items()):
            (destination / filename).write_bytes(data)
            evidence.append(dict(path=foldername + "/" + filename, source=source, origin=kind,
                                 sha256=sha(data), bytes=len(data)))
        rows.append(dict(name=name, version=version, crateSha256=crate_sha, license=license_id,
                         repository="https://github.com/" + repo, upstreamCommit=ref, upstreamPath=path,
                         files=evidence, originalCrateGapPreserved=True,
                         manualReview="License/source obligations remain unreviewed. " +
                         ("Microsoft SDK separately evidenced; MIT bindings text is not SDK terms."
                          if name.startswith("webview2") else
                          "Canonical MPL text from Mozilla, not asserted to be a repository LICENSE file."
                          if name == "selectors" else "Root LICENSE at archived source commit.")))
    result = dict(schema=1, reviewOnly=True, releaseApproved=False, originalInventoryUnchanged=True,
                  inventorySha256=sha(raw_inventory), cargoLockSha256=lock_digest,
                  sourceCommit=report.get("sourceCommit"), packages=rows)
    (output / "supplement.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def compare(actual, expected):
    check(inventory.ordinary(actual, stat.S_ISDIR), "Invalid supplement root")
    a = {p.relative_to(actual): p for p in actual.rglob("*")}
    b = {p.relative_to(expected): p for p in expected.rglob("*")}
    check(set(a) == set(b), "Supplement file set mismatch")
    for rel in b:
        if b[rel].is_dir():
            check(inventory.ordinary(a[rel], stat.S_ISDIR), "Invalid supplement directory")
        else:
            check(inventory.ordinary(a[rel], stat.S_ISREG) and a[rel].read_bytes() == b[rel].read_bytes(),
                  "Supplement evidence mismatch: " + rel.as_posix())


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for option in ("inventory", "lock", "cargo-home", "materials", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fetch", action="store_true", help="Fetch only fixed digest-pinned source materials")
    mode.add_argument("--verify", action="store_true", help="Recompute and compare an existing supplement")
    args = parser.parse_args()
    if args.fetch:
        fetch(args.materials)
    if args.verify:
        with tempfile.TemporaryDirectory() as temporary:
            expected = Path(temporary) / "review"
            generate(args.inventory, args.lock, args.cargo_home, args.materials, expected)
            compare(args.output, expected)
    else:
        generate(args.inventory, args.lock, args.cargo_home, args.materials, args.output)
    print("Review-only original-source supplement verified; five archive gaps and manual obligations remain.")


if __name__ == "__main__":
    main()
