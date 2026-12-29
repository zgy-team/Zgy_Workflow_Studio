"""Compile explicit DAG branches to the same verified execution plan."""
from dataclasses import replace
import os
from pathlib import Path
from .graph import GraphWorkflow, ports
from .model import Registry, Workflow, Composite
from .compiler import compile_workflow, WorkflowPlan, PlannedNode, PlanError, SourceIdentity
from workflow_studio.runtime.task_profile import host_specs

def compile_graph(graph):
    g=GraphWorkflow.parse(graph.document() if isinstance(graph,GraphWorkflow) else graph)
    reg=Registry(g.composites)
    if any(isinstance(reg.get(n.instance.ref),Composite) and reg.get(n.instance.ref).graph for n in g.nodes):
        from .graph_composite import flatten_graph
        flat,paths=flatten_graph(g)
        plan=compile_graph(flat)
        return replace(plan,nodes=tuple(replace(n,path=paths[n.path[0]]+n.path[1:]) for n in plan.nodes))
    nodes={n.id:n for n in g.nodes}
    incoming={(e.target,e.input):e for e in g.edges}
    values={};branches={};plan_nodes=[];outputs=[];conflicts=[];seen=set();used_transforms=set();transforms=set()
    def publish(plan):
        for art in plan.outputs:
            key=os.path.normcase(str(art.path)).casefold()
            if key in seen:raise PlanError("Graph output collision: "+str(art.path))
            seen.add(key);outputs.append(art)
        conflicts.extend(plan.conflicts)
    for ident in g.order():
        inst=nodes[ident].instance;spec=reg.get(inst.ref)
        try:
            if not reg.enabled(inst.ref):raise PlanError("Module is planned, not executable")
            if isinstance(spec,Composite):
                wf=Workflow.parse(dict(schema=1,name=g.name,steps=[inst.document()],composites=reg.manifests_for([inst])))
                plan=compile_workflow(wf)
                publish(plan);plan_nodes.extend(plan.nodes);continue
            connected={}
            for port in spec.inputs:
                edge=incoming.get((ident,port.name))
                if edge is None:
                    if port.required:raise PlanError("Missing required input "+port.name)
                    continue
                key=(edge.source,edge.output)
                if key not in values:raise PlanError("Input is not a supported context artifact")
                connected[port.artifact]=values[key]
            if spec.executor=="context.scene":
                host=inst.params["host"];source=SourceIdentity.read(inst.params["source"])
                if host not in spec.hosts or source.path.suffix.lower() not in host_specs()[host]["scene_extensions"]:
                    raise PlanError("Source does not match DCC")
                branches[ident]=(inst,[])
                values[(ident,spec.outputs[0].name)]=(ident,inst)
                plan_nodes.append(PlannedNode((ident,),inst.ref,spec.label,spec.executor,source=source))
                continue
            if "Scene" not in connected:raise PlanError("A scene connection is required")
            origin,_=connected["Scene"]
            scene,transform_steps=branches[origin]
            host=scene.params["host"]
            if host not in spec.hosts:raise PlanError("Cross-DCC node")
            if any(other!=origin for other,_ in connected.values()):raise PlanError("Inputs originate from different scene branches")
            if spec.executor=="context.reference":
                if host!="maya" or transform_steps:raise PlanError("One Maya reference replacement per scene branch is supported")
                from workflow_studio.runtime.reference import prepare
                prepare(inst.params,scene.params["source"])
                branches[ident]=(scene,[inst]);transforms.add(ident)
                values[(ident,spec.outputs[0].name)]=(ident,inst)
                plan_nodes.append(PlannedNode((ident,),inst.ref,spec.label,spec.executor))
            elif spec.executor in {"context.output","context.selection","context.frames"}:
                if spec.executor=="context.output":
                    location=Path(inst.params["directory"])
                    if not location.is_absolute() or not location.is_dir():raise PlanError("Output must be an existing absolute directory")
                elif spec.executor=="context.selection" and len(set(inst.params["targets"]))!=len(inst.params["targets"]):
                    raise PlanError("Duplicate selection target")
                elif spec.executor=="context.frames" and inst.params["frames"] is not None and inst.params["frames"][0]>inst.params["frames"][1]:
                    raise PlanError("Start frame exceeds end frame")
                values[(ident,spec.outputs[0].name)]=(origin,inst)
                plan_nodes.append(PlannedNode((ident,),inst.ref,spec.label,spec.executor))
            elif spec.executor in {"export.cli","capture.cli"}:
                branch=[scene]+transform_steps+[connected[k][1] for k in ("OutputLocation","Selection","FrameRange") if k in connected]+[inst]
                wf=Workflow.parse(dict(schema=1,name=g.name,steps=[s.document() for s in branch],composites=[]))
                plan=compile_workflow(wf)
                publish(plan);plan_nodes.append(plan.tasks[0]);used_transforms.update(t.id for t in transform_steps)
            else:raise PlanError("No graph executor registered")
        except (ValueError,OSError,KeyError,TypeError) as exc:raise PlanError(ident+" ("+spec.label+"): "+str(exc)) from exc
    if transforms-used_transforms:raise PlanError("Reference replacement must feed an export task")
    if not any(n.draft is not None for n in plan_nodes):raise PlanError("Add an executable module")
    return WorkflowPlan(g.name,tuple(plan_nodes),tuple(outputs),tuple(conflicts))
