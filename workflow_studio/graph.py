"""Versioned graph documents, typed connection validation and deterministic order."""
from dataclasses import dataclass
import hashlib
import math
from .model import Registry, Workflow, ModuleInstance, Composite, expand, MAX_STEPS
from .catalog import ModuleSpec,PortSpec
from workflow_studio.runtime.model import ValidationError,read_document
from workflow_studio.runtime.task_profile import _bytes

@dataclass(frozen=True)
class GraphNode:
    instance: ModuleInstance
    x: float
    y: float
    @property
    def id(self):return self.instance.id
    def document(self):return dict(self.instance.document(),x=self.x,y=self.y)

@dataclass(frozen=True)
class Edge:
    source: str
    output: str
    target: str
    input: str
    def document(self):return dict(source=self.source,output=self.output,target=self.target,input=self.input)

def ports(spec):
    if isinstance(spec,ModuleSpec):return spec.inputs,spec.outputs
    if isinstance(spec,Composite) and spec.graph:
        try:return tuple(PortSpec(p["name"],p["artifact"],p["required"]) for p in spec.raw["inputs"]),tuple(PortSpec(p["name"],p["artifact"],p["required"]) for p in spec.raw["outputs"])
        except (KeyError,TypeError):raise ValidationError("Invalid graph composite interface")
    return (),()

@dataclass(frozen=True)
class GraphWorkflow:
    name: str
    nodes: tuple
    edges: tuple
    composites: tuple
    @classmethod
    def parse(cls,raw):
        if not isinstance(raw,dict) or set(raw)!={"schema","name","nodes","edges","composites"} or type(raw["schema"]) is not int or raw["schema"]!=2:
            raise ValidationError("Invalid graph schema")
        if not isinstance(raw["name"],str) or len(raw["name"])>100 or "\x00" in raw["name"]:raise ValidationError("Invalid graph name")
        if not isinstance(raw["nodes"],list) or len(raw["nodes"])>MAX_STEPS or not isinstance(raw["composites"],list):raise ValidationError("Invalid graph nodes")
        registry=Registry(raw["composites"])
        nodes={}
        for row in raw["nodes"]:
            if not isinstance(row,dict) or set(row)!={"id","ref","params","x","y"}:raise ValidationError("Invalid graph node")
            if any(type(row[k]) not in (int,float) or abs(row[k])>100000 or not math.isfinite(row[k]) for k in ("x","y")):raise ValidationError("Invalid graph position")
            instance=registry.normalize(ModuleInstance.parse({k:row[k] for k in ("id","ref","params")}))
            if instance.id in nodes:raise ValidationError("Duplicate graph node")
            nodes[instance.id]=GraphNode(instance,row["x"],row["y"])
        edges=[];bound=set()
        if not isinstance(raw["edges"],list) or len(raw["edges"])>MAX_STEPS*8:raise ValidationError("Invalid graph edges")
        for row in raw["edges"]:
            if not isinstance(row,dict) or set(row)!={"source","output","target","input"} or not all(isinstance(x,str) for x in row.values()):raise ValidationError("Invalid graph edge")
            e=Edge(**row)
            if e.source not in nodes or e.target not in nodes or e.source==e.target:raise ValidationError("Invalid edge endpoints")
            source=registry.get(nodes[e.source].instance.ref);target=registry.get(nodes[e.target].instance.ref)
            out={p.name:p for p in ports(source)[1]}.get(e.output);inp={p.name:p for p in ports(target)[0]}.get(e.input)
            if out is None or inp is None or out.artifact!=inp.artifact:raise ValidationError("Port type mismatch")
            if (e.target,e.input) in bound:raise ValidationError("Input already connected")
            bound.add((e.target,e.input));edges.append(e)
        result=cls(raw["name"],tuple(nodes.values()),tuple(edges),tuple(raw["composites"]))
        result.order()
        for ref in registry.composites:registry.enabled(ref)
        tuple(expand(tuple(n.instance for n in result.nodes),registry))
        _bytes(result.document())
        return result

    def order(self):
        import heapq
        incoming={n.id:0 for n in self.nodes};outgoing={n.id:[] for n in self.nodes}
        for e in self.edges:
            incoming[e.target]+=1;outgoing[e.source].append(e.target)
        ready=[k for k,v in incoming.items() if not v];heapq.heapify(ready)
        ordered=[]
        while ready:
            ident=heapq.heappop(ready);ordered.append(ident)
            for other in outgoing[ident]:
                incoming[other]-=1
                if incoming[other]==0:heapq.heappush(ready,other)
        if len(ordered)!=len(incoming):raise ValidationError("Graph contains a cycle")
        return tuple(ordered)

    def document(self):
        return dict(schema=2,name=self.name,nodes=[n.document() for n in self.nodes],
                    edges=[e.document() for e in self.edges],composites=list(self.composites))


def load_graph(path):
    return GraphWorkflow.parse(read_document(path))


def migrate_workflow(workflow):
    """Explicit conversion to a graph snapshot; original workflow is not edited."""
    wf=Workflow.parse(workflow.document() if isinstance(workflow,Workflow) else workflow)
    reg=Registry(wf.composites);nodes=[];edges=[];context={}
    index=0
    for row in expand(wf.steps,reg):
        spec=reg.get(row.instance.ref)
        ident="g_"+hashlib.sha256("/".join(row.path).encode()).hexdigest()[:24]
        instance=ModuleInstance(ident,row.instance.ref,row.instance.params)
        if spec.executor=="context.scene":context={}
        for port in spec.inputs:
            if port.artifact in context:
                src,out=context[port.artifact]
                edges.append(Edge(src,out,ident,port.name).document())
        if spec.executor=="context.reference":context={}
        for out in spec.outputs:
            if out.artifact in {"Scene","Selection","FrameRange","OutputLocation"}:context[out.artifact]=(ident,out.name)
        nodes.append(GraphNode(instance,80+260*(index//4),60+170*(index%4)).document());index+=1
    return GraphWorkflow.parse(dict(schema=2,name=wf.name,nodes=nodes,edges=edges,composites=[]))


def parse_document(value):
    raw=value.document() if isinstance(value,(Workflow,GraphWorkflow)) else value
    return GraphWorkflow.parse(raw) if isinstance(raw,dict) and raw.get("schema")==2 else Workflow.parse(raw)

def load_document(path):
    return parse_document(read_document(path))

def save_graph(path,graph,replace=False):
    from pathlib import Path
    from workflow_studio.runtime.task_profile import _replace
    import os
    target=Path(path)
    if target.suffix.lower()!=".json":raise ValidationError("Graph requires JSON")
    payload=_bytes(GraphWorkflow.parse(graph.document() if isinstance(graph,GraphWorkflow) else graph).document())
    if replace:_replace(target,payload)
    else:
        with target.open("xb") as f:f.write(payload);f.flush();os.fsync(f.fileno())
