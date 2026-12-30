"""Read-only projection of a pinned composite instance in a saved graph."""
from dataclasses import asdict
from workflow_studio.graph import ports
from workflow_studio.graph_composite import project_composite
from workflow_studio.model import Composite, Registry, ValidationError, MAX_DEPTH


def describe_module(module):
    inputs, outputs = ports(module)
    return dict(ref=module.ref, label=module.label,
        category=getattr(module,"category","复合节点"),
        description=getattr(module,"description",getattr(module,"raw",{}).get("description","")),
        inputs=[asdict(p) for p in inputs], outputs=[asdict(p) for p in outputs],
        parameters=[asdict(p) for p in module.parameters],
        composite=isinstance(module,Composite) and module.graph)


def graph_module_specs(graph, registry=None):
    # The saved graph is authoritative even if its original module library has
    # changed. Project only used refs, no unrelated user library disclosure.
    registry = registry if registry is not None else Registry(graph.composites)
    return [describe_module(registry.get(ref)) for ref in
            dict.fromkeys(node.instance.ref for node in graph.nodes)]


def inspect_composite(graph, path):
    if (not isinstance(path, list) or not 1 <= len(path) <= MAX_DEPTH
            or not all(isinstance(part, str) and 0 < len(part) <= 128 for part in path)):
        raise ValidationError("Invalid composite instance path")
    registry = Registry(graph.composites)
    instances = {node.id: node.instance for node in graph.nodes}
    for part in path:
        instance = instances.get(part)
        if instance is None:
            raise ValidationError("Unknown composite instance")
        spec, children = project_composite(registry, instance)
        instances = {child.id: child for child in children}
    edges = spec.raw["edges"]
    # Stable left-to-right layout from the already-validated DAG.
    levels = {child.id: 0 for child in children}
    for _ in children:
        for edge in edges:
            levels[edge["target"]] = max(levels[edge["target"]], levels[edge["source"]] + 1)
    rows, nodes, modules = {}, [], {}
    for child in children:
        column = levels[child.id]
        row = rows.get(column, 0)
        rows[column] = row + 1
        nodes.append(dict(child.document(), x=column*320, y=row*250))
        modules[child.ref] = describe_module(registry.get(child.ref))
    return dict(path=list(path), ref=spec.ref, sha256=spec.sha256,
                graph=dict(name=spec.label,nodes=nodes,edges=edges),
                inputs=spec.raw["inputs"], outputs=spec.raw["outputs"],
                bindings=spec.raw["bindings"], modules=list(modules.values()))
