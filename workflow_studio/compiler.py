"""Compile typed sequential workflows to validated independent host tasks."""
from dataclasses import dataclass, field
from pathlib import Path
import copy
import os
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.task_profile import host_specs, new_draft, preflight
from .model import Registry, Workflow, expand


class PlanError(ValidationError):
    pass


@dataclass(frozen=True)
class SourceIdentity:
    path: Path
    identity: tuple

    @classmethod
    def read(cls, path):
        p=Path(path)
        if not p.is_absolute() or not p.is_file():
            raise ValidationError("Source must be an existing absolute file")
        p=p.resolve()
        s=p.stat()
        return cls(p,(s.st_size,s.st_mtime_ns,s.st_dev,s.st_ino))

    def unchanged(self):
        try:
            return SourceIdentity.read(self.path)==self
        except (OSError, ValueError):
            return False


@dataclass(frozen=True)
class ArtifactRef:
    type: str
    path: Path


@dataclass
class ExecutionContext:
    host: str = ""
    source: object = None
    output_dir: object = None
    name: str = ""
    targets: object = None
    frames: object = None
    reference: object = None
    reference_used: bool = False


@dataclass(frozen=True)
class PlannedNode:
    path: tuple
    ref: str
    label: str
    executor: str
    draft: object = None
    source: object = None
    artifacts: tuple = ()

    @property
    def top_id(self):
        return self.path[0]


@dataclass(frozen=True)
class WorkflowPlan:
    name: str
    nodes: tuple
    outputs: tuple
    conflicts: tuple

    @property
    def tasks(self):
        return tuple(n for n in self.nodes if n.draft is not None)


def compile_workflow(workflow):
    from .graph import GraphWorkflow
    if isinstance(workflow,GraphWorkflow) or (isinstance(workflow,dict) and workflow.get("schema")==2):
        from .graph_compiler import compile_graph
        return compile_graph(workflow)
    # Reparse to protect callers against mutating shallow frozen records.
    wf=Workflow.parse(workflow.document() if isinstance(workflow,Workflow) else workflow)
    registry=Registry(wf.composites)
    ctx=ExecutionContext()
    nodes=[];outputs=[];conflicts=[];seen=set()
    suffixes={".abc":"GeometryCache",".fbx":"FBX",".csv":"CSV",".txt":"Report",".json":"Report",".zip":"FileSet",".mp4":"Video"}
    for expanded in expand(wf.steps,registry):
        instance=expanded.instance
        spec=registry.get(instance.ref)
        p=instance.params
        try:
            if not spec.implemented:
                raise ValidationError("Module is planned, not executable")
            draft=None;identity=None;artifacts=()
            if spec.executor=="context.scene":
                if ctx.reference is not None and not ctx.reference_used:raise ValidationError("Reference replacement must feed an export task")
                if p.get("host") not in spec.hosts:
                    raise ValidationError("Scene source module does not match DCC")
                identity=SourceIdentity.read(p["source"])
                cap=host_specs()[p["host"]]
                if identity.path.suffix.lower() not in cap["scene_extensions"]:
                    raise ValidationError("Source extension does not match host")
                ctx=ExecutionContext(host=p["host"],source=identity)
            else:
                if ctx.source is None:
                    raise ValidationError("Add Scene Source before this module")
                if ctx.host not in spec.hosts:
                    raise ValidationError("Host does not support this module")
                if spec.executor=="context.reference":
                    if ctx.host!="maya" or ctx.reference is not None:
                        raise ValidationError("One Maya reference replacement per scene branch is supported")
                    from workflow_studio.runtime.reference import prepare
                    ctx.reference=prepare(p,ctx.source.path)
                    # Context from the old geometry branch must not leak into the new one.
                    ctx.targets=ctx.frames=ctx.output_dir=None;ctx.name=""
                elif spec.executor=="context.output":
                    path=Path(p["directory"])
                    if not path.is_absolute() or not path.is_dir():
                        raise ValidationError("Output must be an existing absolute directory")
                    ctx.output_dir=path.resolve()
                    ctx.name=p["name"] or ctx.source.path.stem
                elif spec.executor=="context.selection":
                    if len(set(p["targets"]))!=len(p["targets"]):
                        raise ValidationError("Duplicate selection target")
                    ctx.targets=copy.deepcopy(p["targets"])
                elif spec.executor=="context.frames":
                    if p["frames"] is not None and p["frames"][0]>p["frames"][1]:
                        raise ValidationError("Start frame exceeds end frame")
                    ctx.frames=copy.deepcopy(p["frames"])
                elif spec.executor in {"export.cli","capture.cli"}:
                    if ctx.output_dir is None:
                        raise ValidationError("Add Output Location before export")
                    draft=new_draft(ctx.host)
                    draft.update(source=str(ctx.source.path),output_dir=str(ctx.output_dir),
                                 name=p["name"] or ctx.name+spec.suffix,
                                 formats=[spec.format_id]+(["zip"] if p.get("zip") else []),
                                 targets=copy.deepcopy(ctx.targets or []) if spec.executor=="export.cli" else [],frames=copy.deepcopy(ctx.frames),
                                 options=copy.deepcopy(p["options"]) if spec.executor=="export.cli" else dict(capture_camera=p["camera"],capture_width=p["width"],capture_height=p["height"],capture_fps=p["fps"],capture_mp4=p["mp4"],capture_ffmpeg=p["ffmpeg"]))
                    if "reference_swap" in draft["options"]:
                        raise ValidationError("Use the dedicated reference replacement module, not advanced export options")
                    if ctx.reference is not None:
                        if spec.executor!="export.cli":
                            raise ValidationError("Reference replacement currently supports export modules only")
                        draft["options"]["reference_swap"]=copy.deepcopy(ctx.reference)
                        ctx.reference_used=True
                    preview=preflight(draft)
                    identity=ctx.source
                    artifacts=tuple(ArtifactRef(suffixes.get(path.suffix.lower(),"FileSet"),path)
                                    for path in preview.outputs)
                    for artifact in artifacts:
                        key=os.path.normcase(str(artifact.path)).casefold()
                        if key in seen:
                            raise ValidationError("Two modules target the same output: "+str(artifact.path))
                        seen.add(key)
                        outputs.append(artifact)
                    conflicts.extend(preview.conflicts)
                else:
                    raise ValidationError("No trusted executor registered")
            nodes.append(PlannedNode(expanded.path,spec.ref,spec.label,spec.executor,draft,identity,artifacts))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise PlanError(" / ".join(expanded.path)+" ("+spec.label+"): "+str(exc)) from exc
    if ctx.reference is not None and not ctx.reference_used:raise PlanError("Reference replacement must feed an export task")
    if not any(n.draft is not None for n in nodes):
        raise PlanError("Add an executable module")
    return WorkflowPlan(wf.name,tuple(nodes),tuple(outputs),tuple(conflicts))
