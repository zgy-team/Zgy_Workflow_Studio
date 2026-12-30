"""Review-only evidence for the exact WebView2 SDK loader in a Windows native build.

Not a redistribution/license verdict. Does not fetch, execute, or copy any
binary into its output; CI obtains pinned upstream materials separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import tomllib
from zipfile import ZipFile

TARGET = "x86_64-pc-windows-msvc"
VERSION = "0.39.1"
CRATE = f"webview2-com-sys-{VERSION}"
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
UPSTREAM_COMMIT = "edc2caf886175ccaebe86078c9cfe1ae2a187328"
UPSTREAM_URL = "https://raw.githubusercontent.com/wravery/webview2-rs/" + UPSTREAM_COMMIT + "/"
SDK_VERSION = "1.0.3800.47"
SDK_URL = ("https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/"
           f"{SDK_VERSION}/microsoft.web.webview2.{SDK_VERSION}.nupkg")
SDK_SHA = "56c9f26bdd07916a2d1949fb58a5c7e434dfa1173577dca879206050c4e718db"
SDK_SOURCE_SHA = "69ff64b5d3612d94a19c4aed43aa923f941e9c947776021ffa9beb2ff8ce0325"
RUST_LICENSE_SHA = "0dcf41516e608bbcb6cdc5229feb7b86fe4a643b85e7df251133c93408fdac73"
LOADER = "x64/WebView2LoaderStatic.lib"
SDK_LOADER = "build/native/" + LOADER


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(value, message):
    if not value:
        raise ValueError(message)


def read(path, limit=64 * 1024 * 1024):
    path = Path(path)
    check(path.is_file() and not path.is_symlink(), "Missing ordinary evidence file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    check(len(data) <= limit, "Evidence file too large")
    return data


def archive_file(archive, name):
    matches = [item for item in archive.getmembers() if item.name == name]
    check(len(matches) == 1 and matches[0].isfile() and matches[0].size <= 64 * 1024 * 1024,
          "Missing or nonordinary crate entry")
    return archive.extractfile(matches[0]).read()


def only(values, error):
    check(len(values) == 1, error)
    return values[0]


def collect(args):
    metadata = json.loads(read(args.metadata))
    package = only([p for p in metadata["packages"] if p["name"] == "webview2-com-sys"
                    and p["version"] == VERSION and p["source"] == REGISTRY],
                   "Expected exact locked SDK binding crate")
    package_id = package["id"]
    check(any(n["id"] == package_id for n in metadata["resolve"]["nodes"]),
          "SDK binding not resolved for target")
    locked = only([p for p in tomllib.loads(read(args.lock).decode())["package"]
                   if p["name"] == package["name"] and p["version"] == VERSION and p["source"] == REGISTRY],
                  "Expected exact locked SDK binding archive")
    root = Path(package["manifest_path"]).parent.resolve()
    cargo_home = Path(args.cargo_home).resolve()
    check(root.parent.parent == cargo_home / "registry" / "src" and root.name == CRATE,
          "Unexpected Cargo source directory")
    crate = cargo_home / "registry" / "cache" / root.parent.name / (CRATE + ".crate")
    check(sha(read(crate)) == locked["checksum"], "Locked original crate checksum mismatch")
    names = ("build.rs", "src/lib.rs", ".cargo_vcs_info.json", LOADER)
    with tarfile.open(crate, "r:gz") as archive:
        raw = {name: archive_file(archive, CRATE + "/" + name) for name in names}
    for name, data in raw.items():
        check(read(root / name) == data, "Unpacked SDK binding differs from locked original: " + name)
    vcs = json.loads(raw[".cargo_vcs_info.json"])
    check(vcs["git"]["sha1"] == UPSTREAM_COMMIT and vcs["path_in_vcs"] == "crates/bindings",
          "Unreviewed upstream SDK binding source revision")
    check(b'link(name = "WebView2LoaderStatic", kind = "static")' in raw["src/lib.rs"]
          and b'target_env = "msvc"' in raw["src/lib.rs"]
          and b'"x86_64" => "x64"' in raw["build.rs"],
          "Unreviewed native loader linkage")
    events = [json.loads(line) for line in read(args.build_events).splitlines() if line.strip()]
    check(any(e.get("reason") == "build-finished" and e.get("success") is True for e in events),
          "Missing successful actual build")
    binding = only([e for e in events if e.get("reason") == "compiler-artifact"
                    and e.get("package_id") == package_id and "lib" in e["target"]["kind"]],
                   "Missing actual compiled SDK binding")
    build = only([e for e in events if e.get("reason") == "build-script-executed"
                  and e.get("package_id") == package_id],
                 "Missing actual SDK build-script result")
    output = Path(build["out_dir"]).resolve()
    target_dir = Path(metadata["target_directory"]).resolve() / TARGET / "release"
    check(output.is_relative_to(target_dir / "build"), "Build script did not target requested MSVC release")
    link = only([Path(p.removeprefix("native=")).resolve() for p in build["linked_paths"]
                 if p.startswith("native=") and Path(p.removeprefix("native=")).resolve() == output / "x64"],
                "Expected actual native x64 SDK link-search path")
    linked = read(link / "WebView2LoaderStatic.lib")
    check(linked == raw[LOADER], "Actual linked loader differs from locked crate")
    check(any(Path(p).resolve().is_relative_to(target_dir) for p in binding["filenames"]),
          "Expected actual target binding artifact")
    executable = only([e for e in events if e.get("reason") == "compiler-artifact"
                       and e.get("target", {}).get("name") == "zgy-workflow-studio"
                       and e.get("executable") and "custom-protocol" in e.get("features", [])],
                      "Missing actual custom-protocol executable")
    exe = Path(executable["executable"]).resolve()
    check(exe.is_relative_to(target_dir) and exe.suffix.lower() == ".exe",
          "Executable does not match exact target build")

    update = read(args.upstream_update_source)
    rust_license = read(args.upstream_license)
    check(sha(update) == SDK_SOURCE_SHA and sha(rust_license) == RUST_LICENSE_SHA
          and b'WEBVIEW2_VERSION: &str = "1.0.3800.47"' in update,
          "Original pinned upstream SDK provenance mismatch")
    sdk_file = Path(args.nuget_package)
    check(sha(read(sdk_file)) == SDK_SHA, "Official Microsoft NuGet package checksum mismatch")
    with ZipFile(sdk_file) as sdk:
        documents = {}
        for name in (SDK_LOADER, "LICENSE.txt", "NOTICE.txt", "Microsoft.Web.WebView2.nuspec"):
            info = only([i for i in sdk.infolist() if i.filename == name], "Missing SDK package member")
            check(info.file_size <= 64 * 1024 * 1024, "Oversized SDK package member")
            documents[name] = sdk.read(info)
    check(documents.pop(SDK_LOADER) == linked, "Official Microsoft SDK differs from actual linked loader")
    check(b'<license type="file">LICENSE.txt</license>' in documents["Microsoft.Web.WebView2.nuspec"]
          and b'<version>1.0.3800.47</version>' in documents["Microsoft.Web.WebView2.nuspec"],
          "Unexpected SDK package license declaration")
    evidence = Path(args.output) / "webview2-sdk"
    evidence.mkdir(parents=False, exist_ok=False)
    evidence_files = {
        "crate-build.rs": raw["build.rs"], "crate-lib.rs": raw["src/lib.rs"],
        "crate-cargo-vcs-info.json": raw[".cargo_vcs_info.json"],
        "upstream-update-bindings.rs": update, "upstream-RUST-LICENSE": rust_license,
        **documents,
    }
    for name, data in evidence_files.items():
        (evidence / name).write_bytes(data)
    result = {
        "reviewOnly": True,
        "target": TARGET, "features": ["custom-protocol"],
        "sourceCommit": args.source_commit,
        "crate": {"name": package["name"], "version": VERSION, "source": REGISTRY,
                  "declaredLicense": package.get("license"), "originalArchiveSha256": locked["checksum"]},
        "source": {"commit": UPSTREAM_COMMIT, "url": UPSTREAM_URL,
                   "sdkVersionEvidence": "crates/update-bindings/src/main.rs",
                   "rustLicenseEvidence": "LICENSE"},
        "actualBuild": {"scriptResult": "build-script-executed", "linkSearchRelative": "out/x64",
                        "bindingArtifactFresh": binding.get("fresh"), "loader": "WebView2LoaderStatic.lib",
                        "loaderSha256": sha(linked), "loaderSize": len(linked),
                        "executableSha256": sha(read(exe)), "buildEventsSha256": sha(read(args.build_events)),
                        "linkage": "MSVC static attribute + actual Cargo native link-search input; not a binary symbol map"},
        "sdk": {"name": "Microsoft.Web.WebView2", "version": SDK_VERSION, "downloadUrl": SDK_URL,
                "packageSha256": SDK_SHA, "loaderMember": SDK_LOADER,
                "loaderExactMatch": True, "licenseFile": "LICENSE.txt", "noticeFile": "NOTICE.txt"},
        "files": {k: {"sha256": sha(v), "size": len(v)} for k,v in evidence_files.items()},
        "manualReview": ["Microsoft SDK LICENSE and NOTICE are distinct from Rust bindings license.",
                         "Verify all redistribution conditions and corresponding notices/source obligations.",
                         "No final binary link map or permission to distribute is established by this inventory."],
    }
    (evidence / "evidence.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for name in ("metadata", "build-events", "lock", "cargo-home", "nuget-package",
                 "upstream-update-source", "upstream-license", "output", "source-commit"):
        parser.add_argument("--" + name, required=True)
    collect(parser.parse_args())
