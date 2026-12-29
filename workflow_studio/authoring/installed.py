"""Read-only installed module catalog, separate from the pinned draft registry."""
from workflow_studio.graph import ports
from workflow_studio.model import Registry, ValidationError, ModuleInstance
from workflow_studio.sample_composites import authoring_registry, is_sample
from workflow_studio.storage import ModuleLibrary
from dataclasses import asdict


def installed_registry(directory, composites):
    # A malformed library must never become the authority for existing graphs.
    if directory is None:
        return Registry()
    try:
        installed = Registry(ModuleLibrary(directory).load())
        base = authoring_registry(composites)
        for ref, module in installed.composites.items():
            if ref in base.entries and base.get(ref).sha256 != module.sha256:
                raise ValidationError("Immutable module conflict: "+ref)
        return installed
    except (ValidationError, OSError, RuntimeError, ValueError, RecursionError) as exc:
        raise ValidationError("已安装模块库不可用，请先在模块中心检查完整性；现有草稿不受影响。") from exc


def catalog_entries(registry, host):
    result = []
    for ref, module in registry.composites.items():
        if is_sample(ref, module.sha256):
            continue
        if not registry.visible(ref) or not registry.enabled(ref) or not registry.dcc_tags(ref) <= {host, "common"}:
            continue
        inputs, outputs = ports(module)
        result.append(dict(ref=ref, sha256=module.sha256, label=module.label,
                           category=module.category, dcc=registry.dcc_label(ref),
                           inputs=[asdict(p) for p in inputs], outputs=[asdict(p) for p in outputs]))
    return sorted(result, key=lambda row: (row["label"], row["ref"]))


def pinned_manifests(registry, op, host):
    # Never substitute another installed version or trust the browser's manifest.
    ref = op["ref"]
    if not isinstance(ref, str) or not isinstance(op["sha256"], str):
        raise ValidationError("Invalid installed module identity")
    module = registry.composites.get(ref)
    if module is None or module.sha256 != op["sha256"] or is_sample(ref, module.sha256):
        raise ValidationError("已安装模块版本或摘要已变化，请刷新模块库。")
    if not registry.enabled(ref) or not registry.visible(ref) or not registry.dcc_tags(ref) <= {host, "common"}:
        raise ValidationError("Module is not available for this DCC")
    return registry.manifests_for([ModuleInstance(op["id"],ref,op["params"])])
