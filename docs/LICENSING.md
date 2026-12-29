# License scope / 授权边界

| Scope | SPDX license | License text |
| --- | --- | --- |
| Project-owned core, UI, workflow compiler, Maya adapter, original project-owned legacy exporter, tests and official templates | AGPL-3.0-only | [LICENSE](../LICENSE) |
| workflow_studio_blender/ and workflow_studio/runtime/adapters/blender/ (all Blender-specific adapter files) | GPL-3.0-or-later | [GPL v3](../LICENSES/GPL-3.0-or-later.txt) |
| zgy_ui/ vendored Zgy UI Kit (v1.6.0) | Apache-2.0 | [LICENSE](../zgy_ui/LICENSE.txt), [NOTICE](../zgy_ui/NOTICE.txt) |

Copyright (c) 2026 ZGY Team (zgy-team) and contributors, as applicable to project-owned code. Third-party rights, names and runtimes are not relicensed. Apply the stated SPDX scope to future contributions; preserve the licensing and attribution notices in distributions. The root license applies except for expressly scoped components and independent third-party material.

The AGPL allows commercial use, modification and redistribution under its terms. Where a modified AGPL program supports remote network interaction, section 13 requires offering corresponding source to the users interacting with it. GPLv3 and AGPLv3 section 13 expressly allow a combination under their respective terms; it is not an exemption from the source obligations, nor does our GPL adapter alone certify Blender Extensions Platform eligibility. Blender users may install the GitHub ZIP directly. No Autodesk, Qt, PySide or Blender SDK binaries are shipped. Their use and distribution remain subject to their respective license terms; the project does not purport to grant rights to those libraries or certify every possible combination.

User-authored animation, source scenes, images, exported FBX/ABC/CSV, and independent workflow data are not automatically covered merely by use of Studio. Templates copied from licensed code or official templates must respect applicable rights. Graph publication drafts require an explicit publisher-chosen license (AGPL-3.0-only, Apache-2.0, MIT, CC-BY-4.0 or CC0-1.0) bound to the immutable manifest digest. Independent templates keep that declaration; their dependency licenses remain intact. A future community registry will require publisher provenance, distinguish independent workflow data from combined executable modules, and prevent users from placing confidential files/paths or third-party material in public templates. This document is an engineering policy for licensing scope, not a substitute for review of particular combinations.

These license scopes cover the project-owned sources going forward, including the specified vendored UI Kit snapshot. Existing tags and previously uploaded assets are left immutable. New packages include complete applicable license and notice text.
