# Typed workflow graph (v1.12.0)

The free-node canvas is an additive editor, not a replacement for the original
workflow or the original Maya exporter. Start `python launch_workflow_studio.py`
or choose **节点画布** from the existing Studio. The latter creates a migrated
copy of the current ordered workflow when no saved graph draft exists. When a
graph draft already exists it restores that draft instead. Explicit **打开 /
迁移** opens a schema-1 workflow and creates a separate graph snapshot; the
original JSON is not changed.

## Editing

Drag an available module from the library onto the canvas, move nodes, connect
an output port by dragging to an input port or by clicking output then input.
Port colors and labels show the artifact type. Select a node to edit its
parameters in the form (path picker, host choice, frame range, object list,
checkbox, numeric and text input). Advanced options are editable through
parameter JSON. Apply or discard edits explicitly before changing or running
the graph. Invalid edits are retained in the local workspace rather than
silently discarded. Delete selected nodes or selected wires with the delete
button; Ctrl-wheel zooms, Fit adjusts the canvas.

The graph shelf reuses the trusted installed module library with real DCC
labels. Install or update a version using the existing Studio Module Center,
then click the graph's refresh-module button. Existing graph instances remain
version-pinned; graph-specific version-upgrade and graph composition UI are
not implemented. Existing self-contained sequential composite modules can be
placed as isolated graph nodes. They retain their immutable definitions and
execute using the existing expansion/receipt contract; graph-level typed
composite ports and reusable subgraphs are future work.

## Runtime semantics and boundaries

Schema 2 contains nodes with stable IDs, parameters and finite bounded
positions; directed edges identify source port and target port. Graph drafts
can have unconnected nodes, but execution requires each required input.
Edge types must match exactly; one producer per input, no self-edge, no
cycle. Optional frame/selection ports are handled from their specific
connected providers, never the last-edited global context. Scene origins
must match across all inputs of a consumer. Identical source file paths on
separate source nodes do not imply the same logical scene origin.

The compiler chooses a deterministic topological order using stable node IDs,
then compiles each branch using its own explicit source/output/selection/frame
inputs and the existing strict job preflight. Output collisions across all
branches, even before any node begins, prevent the full run. Independent
branches currently execute in that deterministic sequence, not in parallel.
A failure, cancellation or unknown receipt stops subsequent tasks; already
verified outputs are retained. Existing safe no-overwrite publication, actual
host execution, source identity and exact receipt semantics remain unchanged.

Available graph operations are source, output, object selection, frame range
and the current Maya or Blender export modules. Unimplemented scene mutation,
Playblast/capture, transcode, organize, independent packaging and other
artifact-consuming nodes remain disabled. Arbitrary asset dependency
processing and parallel scheduling are future work: do not interpret the
typed ports as proof that unsupported executors exist.

Graph and sequential documents use the same compile_workflow execution
entry, including Qt WorkflowProcess and Blender-native NativeWorkflowRun.
Embedded host filters and actual compiler checks prevent other-DCC execution
in host-owned workspaces. Standalone explicitly supports independent source
branches in Maya and Blender. An isolated graph workspace persists under
config/workflow_studio/graph/{maya,blender,standalone}/workspace.json with
atomic writes, local lock, stale-writer detection, pending input text and
executable paths. It does not replace the existing sequential workspace.

## Validation

- Pure model: graph branch isolation, deterministic ordering, incompatible
  ports, missing inputs, duplicate bindings, cycles, mixed-source context,
  cross-DCC rejection, output collisions, schema-1 migration, self-contained
  composites, huge coordinate rejection, workspace compare-and-swap.
- Maya2024 Qt5 and Maya2025 Qt6: actual Qt drop event, output/input port clicks,
  actual mouse node move, edge deletion, invalid graph preflight, typed form
  edits, pending multi-selection retention, save/load/restore, existing Studio
  graph entry. No real interactive Maya main window is opened.
- Actual independent branch execution and geometry reimport:
  Maya2024 + Blender5.2; Maya2025 + Blender5.0. Both Maya ABC branches export
  different selected shapes; Blender ABC and FBX likewise different siblings.
  Re-imported artifacts contain only their intended geometry, original scene
  hashes unchanged, repeat run refused. Four verified real backend processes
  per host-version pair.
- Blender native schema-2 genuine bpy preflight, execution of two real
  child exports with verified receipts and unchanged source hashes on Blender
  5.0 and 5.2. The full visual authoring UI remains Qt companion, not bpy.

## Integrated release validation

The final integrated 1.12.0 code (including license-package changes) ran 254
unit tests three times in each of Maya2024/PySide2 and Maya2025/PySide6.
The final rounded-node/filter canvas passed three interactive Qt smoke runs
per binding. Legacy editor, native host ownership, online module center and
ABC layout smoke tests passed on both binding versions. An independent
four-branch real-host run per Maya/Blender version pair used separate
selection, frame-range and destination branches and reimported each ABC/FBX
to verify only the requested geometry and unchanged source SHA256. Native
Blender graph and previous native sequential workflow smoke tests passed
on both 5.0 and 5.2. These are generated fixtures in isolated host processes,
not a production-scene or interactive native-window acceptance claim.
