# Studio independent UI Kit update channel

This document describes the **Qt** updater. The independent Web/Tauri interface uses the pinned Web library and complete Studio resource package; see [Web update contract](WEB_UPDATE_CONTRACT.md). The Web consumer is pinned to 1.19.1; browsing upstream component releases does not install a Studio update. The Update Manager displays the installed build and highest supported stable version found in the bounded upstream list separately; a failed refresh explicitly marks retained results as stale. The fixed native EXE is not replaced by this query. The explicit trusted browser entry can discover, verify, prepare and select an independently versioned complete Studio resource for the next launch. The trusted new native source uses a fixed-publisher verification broker and explicit next-start selection; ordinary project/native mode has no production online installer yet; see the Web update contract and publisher workflow.

The newly structured Studio bundles the verified Zgy UI Kit 1.6.1 runtime
with Apache-2.0 license/notice. The legacy ABC updater is not needed.

- GUI: click UI Kit in the graph toolbar (or ordered Studio module area).
- Check is explicit and uses the official stable release manifest. Download
  validates metadata and exact archive SHA256 before staging. Activation
  selects that exact version for the next process; nothing hot-reloads.
- The UI Kit cache is project-local at config/workflow_studio/ui_kit_cache/.
  It is separate from the installed workflow module library and workspace.
  Roll back to the previous selection or the bundled package. No network on
  startup; invalid cache falls back to bundled without rewriting user data.
- The official updater validates the immutable selection before import.
  Studio's scoped read-only source loader avoids bytecode writes to that cache
  without modifying the host-wide Python setting. A foreign UI Kit already
  imported by another tool is not forcibly unloaded: restart the host.
- Blender's native bpy panel has no Qt dependency. The Kit is used by the
  standalone/embedded Qt authoring interface, not the native bpy widgets.

Anonymous official check/download, activation in a fresh mayapy process,
immutable cache without __pycache__, rollback and unchanged module config
were actually tested on Maya2024/PySide2 and Maya2025/PySide6. Source bundle
integrity matches Zgy_UI_Kit v1.6.1 release; no user installation modified.

Current bundled release: commit `924cb0397098ced943fe2ba5daefdf735b78ed41`, archive SHA-256 `c640d9b29aceb200692b65eba40841ea0cdf80a322e6e6d867c016ac2bfc9f13`. Former light theme IDs migrate to the corresponding dark theme. If a previous Kit cache was activated, explicitly update or select the bundled version and restart the host.

## Web development build: portable pinned runtime input

This is a **build-only** path, not a Qt/Web runtime installer or online Studio
resource activation. UI Kit 1.19.1 retains the same exact tag, commit and
seven normalized runtime file hashes. The default
`python tools/build_web_studio.py` still builds the pinned Kit source using
frozen pnpm dependencies. New Kit source clones request LF checkout and verify
tracked build-relevant raw Git blob bytes before compilation; equivalent
CRLF working files can otherwise change compiler content IDs before the final
runtime hash check.

For Windows and other environments where compilation emits different chunk
IDs, explicitly use:

```sh
python tools/build_web_studio.py --kit-runtime release
```

This fetches only the fixed official Kit 1.19.1 Web manifest and two release
archives at build time. `desktop/web/kit-lock.json` pins their original exact
names, sizes and SHA-256; the upstream manifest must match the pinned
commit/version and both package identities. Only the seven existing locked
runtime JS/CSS files are staged, with their exact normalized hashes; no archive
install or package script is executed. The ordinary Studio npm/Vite build and
the existing strict Kit build gate remain in effect. The Windows real
close-admission CI uses this explicit mode. Source-build mode and independent
Web source-companion CI remain unchanged.

A developer without direct GitHub access can supply the three original pinned
files using `--kit-release-dir <directory>`. Different hashes or runtime
contents fail closed. Existing nonidentical Kit dist or modified/noncanonical
source cache is **not overwritten**; preserve the existing
`.ui-kit-web-cache` under another name, then rerun from a clean source cache.
Nothing changes workspace, configuration, signed resource selection, official
publish settings or fixed EXE. No Windows-specific alternate runtime hash is
accepted.

Build-only 两个包分别暂存和落盘，非跨包原子事务；如果发现其他进程
同时操作同一个开发缓存，停止而不是覆盖或自动回滚。已核验且已写入的一包可在下次
完全一致时复用，保持发布输入严格校验；推荐不同任务使用独立 checkout。
