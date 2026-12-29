# Capture feasibility — isolated host proof

This is a research record, not a released capture executor. The disabled
Maya and Blender capture modules remain disabled until their complete
job/output/receipt contracts and production acceptance are implemented.

| Host | Native viewport test | Explicit camera preview candidate |
| -- | -- | -- |
| Maya 2024 / 2025 | Standalone offscreen playblast produced three 320×180 PNGs with distinct decoded pixel hashes in each version, but no interactive model panel was present; default viewpoint was not the designated camera. | Viewport 2.0 OGS render with the named camera, three exact frames 101/102/103, distinct pixel hashes and animated translations −2/0/+2. |
| Blender 5.0 / 5.2 | Native OpenGL viewport render refused background mode because it requires an OpenGL context. | Workbench camera render produced three nonempty 320×180 PNGs at the exact frames, all distinct decoded pixel hashes. |

The synthetic scene sets FPS before adding keys. Changing Maya time units
after keying can retime the intended frames; the fixture explicitly checks
the evaluated transforms. A sequence is only valid after confirming decoded
images, dimensional consistency and exact frame identity, not merely a
successful command return or nonempty files.

Next implementation should expose two distinct policies: explicit-camera
preview in an isolated worker using the tested host-specific technique,
and true interactive viewport capture (requires a native viewer/panel).
Do not silently substitute render for viewport capture. Preserve scene
SHA256, use staged output, frame mapping and rate metadata, predictable
resolution, cancellable jobs, frame count/decoded validation and no-overwrite
publication. PNG sequences and optional explicit FFmpeg conversion to MP4
are separate capabilities; audio, overlays and production rendering remain
unverified. No live user scene or desktop recording was used.

References:
- [Maya playblast Python command](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Tech-Docs/CommandsPython/playblast.html)
- [Blender Render Operators](https://docs.blender.org/api/main/bpy.ops.render.html)
