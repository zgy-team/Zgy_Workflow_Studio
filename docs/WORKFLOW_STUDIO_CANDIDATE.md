# Workflow Studio — isolated candidate

> Historical validation / candidate record. The old standalone ABC UI, single-job Qt editor and old launch/installer files were later removed; see [current architecture](ARCHITECTURE.md) and [migration](STRUCTURE_MIGRATION.md). Historical commands refer to their original release, not the current tree.


This branch is a local product experiment, not a new release. Existing published
Zgy Export Workbench 1.10.0 and Maya installation remain unchanged. The product
direction is a general animation production workflow, not an export-only tool.

## Try the vertical slice

Run `launch_workflow_studio.py` with a Python interpreter that already provides
PySide2 or PySide6. Maya mayapy 2024/2025 are verified test interpreters; no Maya
scene is opened merely by starting the editor. Choose actual mayapy or Blender
executables in the bottom area. Drag from the module shelf into the sequential
flow, reorder with drag or arrow controls, and edit named parameters at right.

Example: Scene Source → Output Location → Selection → Frame Range → ABC → FBX.
Source and output must be absolute existing paths. Every export has a separate
default name suffix; select a different output name if necessary. Preview shows
complete expected files. It does not load the source into the host or guarantee
that every target exists. The trusted host adapter checks the actual scene at run
time. No files are overwritten; conflicts prevent execution. On the same
destination filesystem as output, the verified existing exporter requires
exclusive hard-link publication support. There is no fallback that copies large
files or overwrites a destination.

Select steps and use “封装选中步骤” to create an immutable local module
definition. Path, object, range, name and option values are formal parameters
with neutral defaults; the instance must be configured before use. A composite
can contain another composite. Exact versions, content hashes and dependency
hashes travel with the local versioned definitions. No online sharing,
authentication, downloading arbitrary scripts, or public registry is implemented.
The manifest contains visibility metadata for a future service; local JSON is a
backup/workspace format, not the product's proposed sharing experience.

## Current capability boundary

| Module | Maya | Blender | Implementation |
|---|---|---|---|
| Scene Source, Output Location, Selection, Frame Range | yes | yes | context |
| Alembic ABC, animation FBX | yes | yes | verified CLI task |
| Hair Ctrl FBX, sampled CSV | yes | no | verified CLI task |
| Output ZIP alongside a format | yes | yes | verified CLI task option |
| Replace references, bake, Playblast, scene validation, transcode, organize, independent ZIP | planned | planned | disabled, not executable |

The original complete Maya GUI remains independent and retains its advanced
capabilities: reference replacement, baking, exact geometry export, legacy
queue/drag-drop, config, size/ETA, resume and UI Kit updates. Existing advanced
Maya compound operations have not been decomposed into individual Studio stages.
There is no shared in-memory Maya scene across the current independent CLI
steps. A future same-worker scene session must declare this explicitly; it
must not silently reload a changed scene or apply transformations to the user's
source file.

## Execution semantics

- A sequential model is a constrained first slice, not an arbitrary DAG.
  Modules declare typed ports: Scene, Selection, FrameRange, OutputLocation,
  GeometryCache, FBX, CSV, Video, Report, FileSet. Context operations supply
  state; exports produce typed file references. Arbitrary graph links, branching,
  artifact fan-in and media operations require next-stage implementation.
- Planner expands version-pinned composites with recursion/depth/step bounds,
  validates explicit host and source type, selected target requirements, frames,
  format options, multiple-output collisions and existing destinations.
- Execution rechecks source identity (resolved file, device/inode, size, mtime)
  and output availability before each task. This is a change-detection guard,
  not proof against a maliciously replaced identical-metadata file.
- Child processes reuse the installed verified CLI and strict run receipts.
  No shell, no default auto-execution, no user scene writes, no host script
  downloads. A failed, unknown or cancelled current module stops later nodes.
  Completed output files are retained, not automatically overwritten or
  deleted. Forced termination may leave staging artifacts. Unlike the legacy
  Maya queue this candidate does not yet offer retry/resume.
- Each run creates a separate local JSON ledger of expanded node states.
  A ledger write failure prevents further tasks and produces unknown status,
  never a success claim. Crash recovery UI and durable resume are pending.
- Local modules and workspace draft (including incomplete JSON field edits,
  selected theme and executable paths) are persisted in dedicated
  `config/workflow_studio/`; not in original Maya config. Explicit workflow
  save/load is also supported. A stale writer or invalid file is reported;
  original file is retained. No network startup.

## Security before online module center

Publish only a sanitized executable-free manifest with immutable
`moduleId@version`, content digest, dependencies, declared capabilities,
authors and visibility. The server must separately validate publication and
namespaces, authenticate owners, review permissions and enforce user-approved
dependency installation. Do not send local paths, scene objects, credentials,
logs, executables, raw local workflows, or source files. The local compose
function removes built-in private parameter values, but labels and imported
local manifests can still contain private data: the public-share sanitization
and review gate is *not yet implemented*. Never treat a hash alone as proof of
trust; execute only locally trusted built-in executors, never remote arbitrary
Python. A module catalog service and UI require their own separate acceptance
and threat model.

## Candidate validation

- Tests: `python -m unittest discover -s tests -p test_workflow.py`.
- Qt5 and Qt6: `mayapy tests/workflow_qt_smoke.py` under an isolated
  `MAYA_APP_DIR` and offscreen Qt. Actual Qt external-drop event,
  reorder, invalid JSON recovery, local composition, explicit save/load, workspace
  restoration and controlled process failure/cancel/source-mutation tests.
- Actual DCC chain: `mayapy tests/workflow_host_smoke.py --blender <exe>`;
  Maya2024+Blender5.2, Maya2025+Blender5.0 tested on generated synthetic scenes.
  Four independent background subprocesses per pair, exact receipts, CSV
  values 1/3/5, all artifacts nonempty, original source SHA256 unchanged,
  duplicate rerun rejected without overwriting. This is not a production
  Maya viewport or real Playblast test.
- UI candidate uses bundled UI Kit 1.5.4. No Maya plugin update or user
  installation was performed. UI Kit 1.6.0 portable updater integration,
  fully refined visual module editor, responsive compact layout, workflow
  node graph, actual capture/media chain and online module center remain
  product iterations.
