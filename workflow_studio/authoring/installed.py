"""Local module catalog and explicit immutable saves, separate from draft editing."""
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

def embedded_closure(composites, host, ref, sha256):
    """Resolve from draft manifests only; never inspect canvas instance parameters."""
    if not isinstance(ref, str) or not isinstance(sha256, str):
        raise ValidationError("无效的草稿模块标识")
    draft = Registry(composites)
    module = draft.composites.get(ref)
    if (module is None or module.sha256 != sha256 or not module.graph
            or module.raw["visibility"] != "private" or is_sample(ref, sha256)):
        raise ValidationError("请选择当前草稿内的私有复合节点，并确认版本及摘要未变。")
    if not draft.visible(ref) or not draft.enabled(ref) or not draft.dcc_tags(ref) <= {host, "common"}:
        raise ValidationError("该模块与当前 DCC 不兼容或不可用。")
    return draft.manifests_for([ModuleInstance("template", ref, {})])


def save_local_closure(directory, manifests):
    """Commit only the selected dependency closure through the standard library CAS."""
    if directory is None:
        raise ValidationError("未配置本地模块库。请启动编辑模式并指定模块库目录。")
    library = ModuleLibrary(directory)
    try:
        existing = library.load()
        # Enforce the same immutable identity (including official samples) as
        # catalog/add-installed. The index commit contains *only* local entries.
        def identity(raw):
            return raw["module_id"] + "@" + raw["version"]
        known = {identity(raw): raw["sha256"] for raw in existing}
        missing = []
        for raw in manifests:
            ref = identity(raw)
            if ref in known:
                if known[ref] != raw["sha256"]:
                    raise ValidationError("本地模块库已有同版本、不同摘要的模块：" + ref)
            else:
                missing.append(raw)
        merged = existing + missing
        authoring_registry(merged)
        # Revalidate even for idempotent saves, without rewriting an identical index.
        library.save(merged)
        return len(missing)
    except RuntimeError as exc:
        raise RuntimeError("本地模块库正在更新或已变化，请刷新后重试。") from exc
    except OSError as exc:
        raise ValidationError("无法读写本地模块库，请检查其路径与权限。") from exc
