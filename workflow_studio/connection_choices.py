
"""Host-aware typed port suggestions shared by any future canvas frontend."""
from dataclasses import dataclass
from .graph import ports
from .model import Composite,MAX_DEPTH,ValidationError
from .runtime.task_profile import host_specs

@dataclass(frozen=True)
class ConnectionChoice:
    ref:str
    port:str
    artifact:str
    output:bool
    hosts:tuple

def _port_hosts(reg,ref,name,output,stack=()):
    spec=reg.get(ref)
    if ref in stack or len(stack)>MAX_DEPTH:raise ValidationError("Composite port host recursion")
    if isinstance(spec,Composite) and spec.graph:
        entry=next((p for p in spec.raw["outputs" if output else "inputs"] if p["name"]==name),None)
        if entry is None:raise ValidationError("Unknown composite port")
        children={s.id:s.ref for s in spec.steps}
        links=[entry["source"]] if output else entry["targets"]
        allowed=set(host_specs())
        for ident,child_port in links:
            allowed&=_port_hosts(reg,children[ident],child_port,output,stack+(ref,))
        return allowed
    if isinstance(spec,Composite):
        tags=reg.dcc_tags(ref)
        return set(host_specs()) if tags=={"common"} else set(tags)&set(host_specs())
    return set(spec.hosts)

def compatible_connections(reg,ref,port_name,output,host_filter=None,*,candidate_registry=None,refs=None):
    """Enumerate exact opposite ports with matching artifact and host scope.

    Input fan-out inside a composite must accept the same host at all mapped
    child endpoints. The compiler still checks scene provenance and remaining
    required inputs, so suggestions are structural, not execution guarantees.
    """
    spec=reg.get(ref)
    origin=next((p for p in ports(spec)[int(output)] if p.name==port_name),None)
    if origin is None:raise ValidationError("Unknown origin port")
    allowed=_port_hosts(reg,ref,port_name,output)
    if host_filter:allowed&={host_filter}
    # Keep the pinned origin and an optional installed catalog in separate registries.
    candidates=reg if candidate_registry is None else candidate_registry
    choices=[]
    for candidate in candidates.entries if refs is None else refs:
        other=candidates.get(candidate)
        if not candidates.visible(candidate) or not candidates.enabled(candidate):continue
        if host_filter and not candidates.dcc_tags(candidate)<={host_filter,"common"}:continue
        for port in ports(other)[int(not output)]:
            if port.artifact!=origin.artifact:continue
            hosts=allowed&_port_hosts(candidates,candidate,port.name,not output)
            if hosts:choices.append(ConnectionChoice(candidate,port.name,port.artifact,not output,tuple(sorted(hosts))))
    return tuple(sorted(choices,key=lambda choice:(candidates.get(choice.ref).category,candidates.get(choice.ref).label,choice.ref,choice.port)))
