"""Typed composite graph templates. Local, immutable, executable-free."""
import copy
import hashlib
import uuid
from .model import Composite, ModuleInstance, Registry, ValidationError, PARAM_KEY, MAX_STEPS, MAX_DEPTH
from .catalog import ModuleSpec, digest
from .graph import GraphWorkflow, GraphNode, Edge, ports

PRIVATE_KINDS={"source","directory","string","strings","frames","options"}
NEUTRAL={"source":"","directory":"","string":"","strings":[],"frames":None,"options":{}}

def _private(parameter):
    return parameter.parameterize or parameter.kind in PRIVATE_KINDS

def _neutral(p):
    return copy.deepcopy(NEUTRAL.get(p.kind,p.default))

def validate_graph_manifest(comp,reg):
    raw=comp.raw;steps={s.id:s for s in comp.steps}
    formal={p.key:p for p in comp.parameters}
    inbound={};adj={k:[] for k in steps};degree={k:0 for k in steps}
    def endpoint(value,out):
        if not isinstance(value,list) or len(value)!=2 or not all(isinstance(x,str) for x in value) or value[0] not in steps:
            raise ValidationError("Invalid graph composite endpoint")
        spec=reg.get(steps[value[0]].ref)
        found={p.name:p for p in ports(spec)[int(out)]}.get(value[1])
        if found is None:raise ValidationError("Unknown graph composite port")
        return found
    def claim(value):
        key=tuple(value)
        if key in inbound:raise ValidationError("Duplicate graph composite input")
        inbound[key]=True
    edges=raw["edges"]
    if not isinstance(edges,list) or len(edges)>MAX_STEPS*8:raise ValidationError("Invalid composite edges")
    for row in edges:
        if not isinstance(row,dict) or set(row)!={"source","output","target","input"}:raise ValidationError("Invalid composite edge")
        a=[row["source"],row["output"]];b=[row["target"],row["input"]]
        op=endpoint(a,True);ip=endpoint(b,False)
        if a[0]==b[0] or op.artifact!=ip.artifact:raise ValidationError("Composite edge type mismatch")
        claim(b);adj[a[0]].append(b[0]);degree[b[0]]+=1
    ready=[k for k,v in degree.items() if not v];count=0
    while ready:
        k=ready.pop();count+=1
        for dest in adj[k]:
            degree[dest]-=1
            if not degree[dest]:ready.append(dest)
    if count!=len(steps):raise ValidationError("Composite graph contains cycle")
    for direction in ("inputs","outputs"):
        entries=raw[direction]
        if not isinstance(entries,list) or len(entries)>MAX_STEPS*8:raise ValidationError("Invalid composite interface")
        seen=set()
        for entry in entries:
            field="targets" if direction=="inputs" else "source"
            if not isinstance(entry,dict) or set(entry)!={"name","artifact","required",field} or not isinstance(entry["name"],str) or not PARAM_KEY.fullmatch(entry["name"]) or entry["name"] in seen or type(entry["required"]) is not bool:
                raise ValidationError("Invalid composite interface port")
            seen.add(entry["name"])
            if direction=="inputs":
                targets=entry[field]
                if not isinstance(targets,list) or not targets or len(targets)>MAX_STEPS:raise ValidationError("Invalid composite input mapping")
                required=False
                for target in targets:
                    p=endpoint(target,False);claim(target);required|=p.required
                    if p.artifact!=entry["artifact"]:raise ValidationError("Composite port type mismatch")
                if required!=entry["required"]:raise ValidationError("Composite input required status mismatch")
            else:
                p=endpoint(entry[field],True)
                if p.artifact!=entry["artifact"] or p.required!=entry["required"]:raise ValidationError("Composite output mismatch")
    bound={(b["step_id"],b["field"]):b["parameter"] for b in raw["bindings"]}
    for step in comp.steps:
        spec=reg.get(step.ref)
        if isinstance(spec,Composite) and not spec.graph:
            raise ValidationError("Legacy composites can execute unchanged but cannot be embedded in graph templates; migrate their workflow first")
        for port in ports(spec)[0]:
            if port.required and (step.id,port.name) not in inbound:raise ValidationError("Required composite input not mapped")
        for p in spec.parameters:
            if _private(p):
                f=bound.get((step.id,p.key))
                if not f or step.params.get(p.key)!=_neutral(p) or formal[f].default!=_neutral(p):
                    raise ValidationError("Private parameter not neutralized in template")


def compose_graph(graph,selected,name,module_id=None,version="1.0.0"):
    """Return (manifest, replacement graph) while preserving private instance values."""
    graph=GraphWorkflow.parse(graph.document() if isinstance(graph,GraphWorkflow) else graph)
    reg=Registry(graph.composites);chosen={n.id:n for n in graph.nodes if n.id in selected}
    if not chosen or set(selected)!=set(chosen):raise ValidationError("Select graph nodes")
    ids={ident:"n%d"%(i+1) for i,ident in enumerate(k for k in graph.order() if k in chosen)}
    params=[];bindings=[];actual={};steps=[];deps={};caps=set()
    for ident,newid in ids.items():
        inst=chosen[ident].instance;spec=reg.get(inst.ref)
        if isinstance(spec,Composite) and not spec.graph:raise ValidationError("Migrate legacy composite before nesting")
        child=inst.document();child["id"]=newid
        for p in spec.parameters:
            if not _private(p):continue
            key=newid+"_"+p.key
            if len(key)>64:key=newid+"_"+digest(p.key)[:24]
            default=_neutral(p)
            params.append(dict(key=key,kind=p.kind,label=spec.label+" / "+p.label,default=default,description="",parameterize=True))
            actual[key]=copy.deepcopy(inst.params[p.key]);child["params"][p.key]=default
            bindings.append(dict(parameter=key,step_id=newid,field=p.key))
        steps.append(child);deps[spec.ref]=spec.sha256;caps.update(spec.capabilities)
    internal=[];inputs=[];outputs=[];incoming={};outgoing={};external_in={};external_out={}
    for edge in graph.edges:
        a=edge.source in chosen;b=edge.target in chosen
        if a and b:
            internal.append(dict(source=ids[edge.source],output=edge.output,target=ids[edge.target],input=edge.input))
            incoming[(edge.target,edge.input)]=True
        elif b:external_in[(edge.target,edge.input)]=(edge.source,edge.output)
        elif a:external_out[(edge.source,edge.output)]=True
        if a and b:outgoing[(edge.source,edge.output)]=True
    groups={}
    for ident,newid in ids.items():
        spec=reg.get(chosen[ident].instance.ref)
        for port in ports(spec)[0]:
            key=(ident,port.name)
            if key in incoming:continue
            origin=external_in.get(key)
            group=("connected",)+origin if origin else ("unbound",ident,port.name)
            if group not in groups:
                entry=dict(name="in_%d"%(len(inputs)+1),artifact=port.artifact,required=port.required,targets=[])
                groups[group]=entry;inputs.append(entry)
            entry=groups[group];entry["required"]|=port.required;entry["targets"].append([newid,port.name])
        for port in ports(spec)[1]:
            key=(ident,port.name)
            if key not in outgoing or key in external_out:
                outputs.append(dict(name="out_%d"%(len(outputs)+1),artifact=port.artifact,required=port.required,source=[newid,port.name]))
    raw=dict(schema=2,module_id=module_id or "local.graph."+uuid.uuid4().hex,version=version,name=name,
             description="",author="",visibility="private",license="UNLICENSED",capabilities=sorted(caps),
             dependencies=[dict(ref=k,sha256=v) for k,v in sorted(deps.items())],parameters=params,bindings=bindings,
             steps=steps,edges=internal,inputs=inputs,outputs=outputs)
    raw["sha256"]=digest(raw)
    manifests=list(graph.composites)+[raw];newreg=Registry(manifests)
    instance=newreg.instance(raw["module_id"]+"@"+version)
    instance=ModuleInstance(instance.id,instance.ref,actual)
    replacement=GraphNode(instance,min(n.x for n in chosen.values()),min(n.y for n in chosen.values()))
    mapped_out={(p["source"][0],p["source"][1]):p["name"] for p in outputs}
    newedges=[]
    for edge in graph.edges:
        if edge.source in chosen:
            if edge.target not in chosen:newedges.append(Edge(instance.id,mapped_out[(ids[edge.source],edge.output)],edge.target,edge.input).document())
        elif edge.target not in chosen:newedges.append(edge.document())
    for group,p in groups.items():
        if group[0]=="connected":newedges.append(Edge(group[1],group[2],instance.id,p["name"]).document())
    result=GraphWorkflow.parse(dict(schema=2,name=graph.name,nodes=[n.document() for n in graph.nodes if n.id not in chosen]+[replacement.document()],edges=newedges,composites=manifests))
    return raw,result


def parameter_leaves(reg,ref,key,stack=()):
    """Resolve a formal parameter to its primitive targets without execution."""
    spec=reg.get(ref)
    if not any(p.key==key for p in spec.parameters):raise ValidationError("Unknown module parameter")
    if isinstance(spec,ModuleSpec):
        return ((spec,next(p for p in spec.parameters if p.key==key)),)
    if ref in stack or len(stack)>=MAX_DEPTH:raise ValidationError("Composite parameter recursion/depth")
    children={step.id:step.ref for step in spec.steps}
    return tuple(leaf for binding in spec.raw["bindings"] if binding["parameter"]==key
                 for leaf in parameter_leaves(reg,children[binding["step_id"]],binding["field"],stack+(ref,)))


def project_composite(reg,instance):
    """Resolve immediate child parameters exactly as execution would.

    No graph/manifest edits: per-instance values are copied through declared
    bindings, including nested composite parameters.
    """
    inst=reg.normalize(instance);spec=reg.get(inst.ref)
    if not isinstance(spec,Composite) or not spec.graph:
        raise ValidationError("Not a graph composite")
    children={step.id:step.document() for step in spec.steps}
    for binding in spec.raw["bindings"]:
        children[binding["step_id"]]["params"][binding["field"]]=copy.deepcopy(inst.params[binding["parameter"]])
    return spec,tuple(reg.normalize(ModuleInstance.parse(row)) for row in children.values())


def expand_instance(graph, ident):
    """Replace one graph instance by its immediate, independently editable children."""
    original = next((node for node in graph.nodes if node.id == ident), None)
    if original is None:
        raise ValidationError("复合节点不存在")
    spec, children = project_composite(Registry(graph.composites), original.instance)
    if not children or len(graph.nodes) - 1 + len(children) > MAX_STEPS:
        raise ValidationError("展开后的节点数超出范围")
    ids = {child.id: "n_" + uuid.uuid4().hex for child in children}
    inputs = {port["name"]: port["targets"] for port in spec.raw["inputs"]}
    outputs = {port["name"]: port["source"] for port in spec.raw["outputs"]}
    edges = [Edge(ids[e["source"]], e["output"], ids[e["target"]], e["input"]).document()
             for e in spec.raw["edges"]]
    for e in graph.edges:
        if e.target == ident:
            edges.extend(Edge(e.source, e.output, ids[n], p).document() for n, p in inputs[e.input])
        elif e.source == ident:
            n, p = outputs[e.output]
            edges.append(Edge(ids[n], p, e.target, e.input).document())
        else:
            edges.append(e.document())
    cols = min(4, len(children))
    x = min(original.x, 100000 - (cols - 1) * 320)
    y = min(original.y, 100000 - ((len(children) - 1) // cols) * 240)
    items = [dict(child.document(), id=ids[child.id], x=x+(i % cols)*320, y=y+(i // cols)*240)
             for i, child in enumerate(children)]
    nodes = [item for n in graph.nodes for item in (items if n.id == ident else [n.document()])]
    result = GraphWorkflow.parse(dict(graph.document(), nodes=nodes, edges=edges))
    return result, list(ids.values())


def flatten_graph(graph):
    """Inline graph composites to fully explicit leaf graph edges; map diagnostics to paths."""
    reg=Registry(graph.composites);leaves=[];edges=[];paths={}
    def expand_node(instance,path,stack):
        inst=reg.normalize(instance);spec=reg.get(inst.ref)
        if isinstance(spec,Composite) and spec.graph:
            if inst.ref in stack or len(stack)>=MAX_DEPTH:raise ValidationError("Graph composite recursion/depth")
            _,children=project_composite(reg,inst)
            maps={child.id:expand_node(child,path+(child.id,),stack+(inst.ref,)) for child in children}
            for edge in spec.raw["edges"]:wire(maps,Edge(**edge))
            inputs={p["name"]:[dest for ident,port in p["targets"] for dest in maps[ident][0][port]] for p in spec.raw["inputs"]}
            outputs={p["name"]:maps[p["source"][0]][1][p["source"][1]] for p in spec.raw["outputs"]}
            return inputs,outputs
        # Preserve old sequential composites as opaque nodes; their own planner retains receipts.
        ident="g_"+hashlib.sha256("/".join(path).encode()).hexdigest()[:32]
        if ident in paths:raise ValidationError("Expanded graph ID collision")
        paths[ident]=path
        leaf=ModuleInstance(ident,inst.ref,inst.params)
        leaves.append(GraphNode(leaf,0,0).document())
        if len(leaves)>MAX_STEPS:raise ValidationError("Expanded graph exceeds step limit")
        return ({p.name:[(ident,p.name)] for p in ports(spec)[0]},{p.name:(ident,p.name) for p in ports(spec)[1]})
    def wire(maps,edge):
        a=maps[edge.source][1][edge.output]
        for b in maps[edge.target][0][edge.input]:
            edges.append(Edge(a[0],a[1],b[0],b[1]).document())
            if len(edges)>MAX_STEPS*8:raise ValidationError("Expanded graph exceeds edge limit")
    maps={n.id:expand_node(n.instance,(n.id,),()) for n in graph.nodes}
    for edge in graph.edges:wire(maps,edge)
    used=[ModuleInstance.parse({k:n[k] for k in ("id","ref","params")}) for n in leaves]
    flat=GraphWorkflow.parse(dict(schema=2,name=graph.name,nodes=leaves,edges=edges,composites=reg.manifests_for(used)))
    return flat,paths


def upgrade_graph_instance(graph,ident,target_ref,installed):
    """Explicit compatible upgrade; old manifest remains pinned elsewhere."""
    graph=GraphWorkflow.parse(graph.document() if isinstance(graph,GraphWorkflow) else graph)
    merged={}
    for raw in list(graph.composites)+list(installed):
        ref=raw["module_id"]+"@"+raw["version"]
        if ref in merged and merged[ref]["sha256"]!=raw["sha256"]:raise ValidationError("Immutable module digest conflict")
        merged[ref]=raw
    reg=Registry(list(merged.values()))
    node=next((n for n in graph.nodes if n.id==ident),None)
    if node is None:raise ValidationError("Select graph composite instance")
    old=reg.get(node.instance.ref);new=reg.get(target_ref)
    if not isinstance(old,Composite) or not old.graph or not isinstance(new,Composite) or not new.graph or old.raw["module_id"]!=new.raw["module_id"] or old.ref==new.ref:
        raise ValidationError("Choose another version of the same graph module")
    if tuple(map(int,new.raw["version"].split(".")))<=tuple(map(int,old.raw["version"].split("."))):raise ValidationError("Choose a newer version")
    if reg.dcc_tags(old.ref)!=reg.dcc_tags(new.ref) or set(new.capabilities)-set(old.capabilities):raise ValidationError("DCC or capabilities changed; add new instance explicitly")
    if ports(old)!=ports(new) or tuple((p.key,p.kind) for p in old.parameters)!=tuple((p.key,p.kind) for p in new.parameters):
        raise ValidationError("Module interface changed; add new instance and reconnect explicitly")
    replacement=reg.normalize(ModuleInstance(ident,new.ref,node.instance.params))
    nodes=[GraphNode(replacement,n.x,n.y).document() if n.id==ident else n.document() for n in graph.nodes]
    instances=[ModuleInstance.parse({k:n[k] for k in ("id","ref","params")}) for n in nodes]
    return GraphWorkflow.parse(dict(schema=2,name=graph.name,nodes=nodes,edges=[e.document() for e in graph.edges],composites=reg.manifests_for(instances)))
