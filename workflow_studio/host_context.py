"""Restrict embedded workflows to their current DCC."""
from .model import Registry, expand

def require_host(workflow,host):
    registry=Registry(workflow.composites)
    for node in expand(workflow.steps,registry):
        spec=registry.get(node.instance.ref)
        if host not in spec.hosts:
            raise ValueError("Module belongs to another DCC: "+spec.label)
        if spec.executor=="context.scene" and node.instance.params["host"]!=host:
            raise ValueError("This embedded workspace only executes "+host+" workflows; use standalone Studio for other hosts")
    return workflow
