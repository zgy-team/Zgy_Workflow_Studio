# Module registry

The official public registry is a versioned collection of data-only composite manifests in registry/index.json and registry/modules. This is an initial official catalog, not a community publication service.

* DCC is derived from the exact dependency closure: Maya, Blender, Common, or Multi-DCC.
* Maya and Blender have separate built-in versioned module identities; old identities remain readable.
* Catalog requests are explicit, restricted to the official HTTPS origin, bounded and nonredirecting. No Python/shell or executable payload is accepted.
* Every composite declares exact dependency versions and SHA-256 digests. The trusted local executor must already implement the capability. Path/object/option bindings are provided locally; catalog examples contain no scene paths or names.
* Install downloads an exact immutable version, validates the full closure, and commits it under a compare-and-swap library lock. Old versions stay installed; an existing workflow embeds its own locked manifests.
* Upgrade is a separate action for one selected instance only. Parameter interface, DCC or additional capability changes require manual review. Preview the new workflow before executing.
* Offline use is unaffected. Registry storage is distinct from the UI Kit updater and ABC configuration.

CLI:
```sh
python -m workflow_studio.registry_cli --dcc blender list
python -m workflow_studio.registry_cli --dcc blender install zgy.blender.fbx-delivery@1.0.0
python -m workflow_studio.registry_cli --dcc blender updates
python -m workflow_studio.registry_cli --dcc blender install zgy.blender.fbx-delivery@1.1.0
python -m workflow_studio.registry_cli upgrade original.json INSTANCE_ID zgy.blender.fbx-delivery@1.1.0 upgraded.json
```

A generated demo catalog can be checked with `python tools/generate_catalog.py`. An existing version may not be edited; publish a new version and update the index. Community authentication, moderation, signing and public submissions are future work. The hash binds content to the trusted official HTTPS index, not to an independent publisher signature.

The built-in declaration contract, exact project-local installation paths, legacy backup migration, and immutable index are documented in [Module standard](MODULE_STANDARD.md).
