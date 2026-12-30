"""Read-only node search; a draft's pinned modules always win over its optional library."""
from collections import defaultdict
from dataclasses import asdict

from workflow_studio.connection_choices import compatible_connections
from workflow_studio.model import ValidationError
from workflow_studio.sample_composites import authoring_registry, is_sample
from .installed import installed_registry


def node_choices(graph, host, directory, origin=None, destination=None):
    base = authoring_registry(graph.composites)
    embedded = {raw["module_id"] + "@" + raw["version"] for raw in graph.composites}
    choices = []
    truncated = False

    def matching(registry, refs, installed):
        nonlocal truncated

        def meta(ref):
            module = registry.get(ref)
            source = ("installed" if installed else
                      "embedded" if ref in embedded and not is_sample(ref, module.sha256) else "builtin")
            return dict(ref=ref, label=module.label, category=module.category,
                        sha256=module.sha256, source=source)

        if origin is not None:
            rows = compatible_connections(base, *origin, host, candidate_registry=registry, refs=refs)
            if destination is not None:
                # Splice only where *both* original endpoints accept the same
                # candidate instance. A multi-port module offers explicit pairs.
                outgoing = defaultdict(list)
                for row in compatible_connections(base, *destination, host, candidate_registry=registry, refs=refs):
                    outgoing[row.ref].append(row.port)
                pairs = []
                metadata = {}
                for row in rows:
                    for output in outgoing[row.ref]:
                        if len(choices) + len(pairs) >= 1024:
                            truncated = True
                            return pairs
                        if row.ref not in metadata:
                            metadata[row.ref] = meta(row.ref)
                        pairs.append(dict(metadata[row.ref], input=row.port, output=output, artifact=row.artifact))
                return pairs
            return [{**asdict(row), **meta(row.ref)}
                    for row in rows]
        return [meta(ref) for ref in refs if registry.visible(ref) and registry.enabled(ref)
                and registry.dcc_tags(ref) <= {host, "common"}]

    choices.extend(matching(base, base.entries, False))
    message = ""
    if directory is not None:
        try:
            installed = installed_registry(directory, graph.composites)
            # installed_registry rejects a conflicting digest; an exact duplicate is
            # already addable from the graph without any dependence on the library.
            refs = [ref for ref in installed.composites if ref not in base.entries]
            choices.extend(matching(installed, refs, True))
        except ValidationError as exc:
            message = str(exc)
    choices.sort(key=lambda c: (c["category"], c["label"], c["ref"], c.get("port", "")))
    if truncated:
        message = (message + " " if message else "") + "兼容端口组合过多，仅显示前 1024 项。"
    return choices, message
