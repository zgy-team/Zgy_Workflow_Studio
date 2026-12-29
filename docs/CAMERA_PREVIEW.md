# Background camera preview (Maya / Blender)

This is an independent camera-render preview capability. It does not record a
computer screen, audio, or the current interactive viewport. Previously
published Playblast modules retain their original immutable IDs and are still
unavailable. The new executable modules are:

- `builtin.maya.capture.camera-preview@1.0.0`: Maya Viewport 2.0 OGS
  explicit-camera render in isolated mayapy.
- `builtin.blender.capture.camera-preview@1.0.0`: Blender Workbench camera
  render in isolated background Blender. Blender OpenGL viewport render
  cannot run in this background context and is never silently substituted.

Connect the scene, output directory and explicit Frame Range nodes to the
camera-preview node. Set the exact camera name (Maya DAG transform/shape,
short name only when unambiguous; Blender exact object name), dimensions,
playback FPS and output name. Current safe initial bounds: 1–500 inclusive
integer frames, 64–1920 pixels wide and 64–1080 high, 1–120 integer playback
FPS. The source scene's evaluated frames/time unit are never retimed. A source
scene with 30 fps can be rendered at its original frame indices and the ZIP can
describe a requested playback rate of 25 fps; both values are recorded.
No implicit fallback to perspective or active camera is used.

## CLI contract

Existing Job schema 1 and exact completion receipt remain unchanged.
`formats: ["camera-preview"]` is independent from ABC/FBX/CSV and does not
accept selected geometry targets. Options:

```json
{
  "capture_camera": "CaptureCamera",
  "capture_width": 320,
  "capture_height": 180,
  "capture_fps": 25
}
```

The job requires an explicit `frames: [101, 103]` range and existing absolute
source and output paths. The generated artifact is a `FileSet`, not a Video:
`<name>_preview.zip`, containing fixed ordinal paths
`frames/frame_000001.png`, `frames/frame_000002.png`, etc. Ordinal filenames
are independent of source filename and can map to zero or negative scene
frames. The ZIP contains a manifest with schema, host, requested camera,
resolved camera identity, dimensions, source and playback FPS, start/end,
render mode, source SHA256, and each ordinal/scene-frame mapping with both
PNG and decoded pixel SHA256.

Before launch, a conservative disk estimate includes the staged PNG sequence
and its stored ZIP together; remaining frame/complete archive estimate is
checked per frame and before packaging. Every frame is PNG CRC/bounds/size
validated, strictly decompressed to expected dimensions, filters reconstructed
and decoded pixels hashed. Ancillary chunk payloads are not interpreted
(including the malformed EXIF seen in actual Maya outputs). The archive is
verified after creation. The source SHA is checked before and after rendering.
The existing exclusive hard-link publication prevents overwrites, uses the
same destination filesystem as the staging area and refuses unsupported
filesystems. The background run uses existing cancellation and exact receipt
semantics. A failure or cancellation stops later modules; forced cancellation
can leave temporary staging artifacts, but never reports an incomplete ZIP as
published.

No MP4 is claimed by this ZIP-only implementation. Optional encoder integration
can consume verified PNG paths and explicit FPS without changing the retained
original PNG bytes.

## Verified isolated tests

- Maya2024 + Blender5.2 and Maya2025 + Blender5.0: synthetic animated cube,
  exact camera, each host produces 3 frames 101–103 at 320×180. All three
  decoded hashes differ; readback PNG+pixel digests match manifest. Source
  30fps, requested 25fps, source scene SHA unchanged.
- Missing camera fails and skips the following task; duplicate output fails
  before launch. Real background Blender cancellation after the first
  validated frame stops the current preview and skips the following Maya
  task; no final partial archive, source hashes unchanged.
- Native Blender 5.0 and 5.2 each execute a composed graph camera preview,
  three distinct decoded frames with exact completion receipt.
- Pure tests cover invalid format mix, frame limits, resolution/camera
  validation, insufficient disk space, corrupted PNG/CRC and dimension,
  negative scene frames, source mutation, no overwrite and template privacy.
- Direct comparison confirms all 33 previously existing ModuleSpec hashes
  are unchanged. Actual user scenes, interactive viewport, audio and
  production rendering fidelity have not been tested.
