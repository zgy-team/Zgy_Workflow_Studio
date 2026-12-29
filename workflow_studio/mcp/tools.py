"""Pure workflow design tools and an explicitly opted-in local draft inbox."""
import copy,json,os,tempfile
from dataclasses import asdict
from pathlib import Path
from ..catalog import digest,ModuleSpec,EXECUTORS,IMPLEMENTED_EXECUTORS,ARTIFACT_TYPES,MAX_MODULES
from ..graph import GraphWorkflow,ports
from ..host_context import require_host
from ..model import Registry,ModuleInstance,Composite,expand
from ..sample_composites import authoring_registry
from ..module_paths import safe_path,read_bytes
from ..paths import CONFIG_ROOT
from ..templates import available,build
from ..runtime.task_profile import _bytes

INBOX=CONFIG_ROOT/"ai_drafts"
HOST={"type":"string","enum":["maya","blender"]}
TEXT={"type":"string"}
GRAPH={"type":"object","description":"Studio schema=2 typed graph, including nodes, edges and pinned composites"}
def schema(properties,required=()):
    return {"type":"object","properties":properties,"required":list(required),"additionalProperties":False}
def descriptor(name,description,properties,required=(),write=False):
    return dict(name=name,description=description,inputSchema=schema(properties,required),
                annotations=dict(readOnlyHint=not write,destructiveHint=False,idempotentHint=True,openWorldHint=False))
def require_args(args,required=(),optional=()):
    if not isinstance(args,dict) or set(required)-set(args) or set(args)-set(required)-set(optional):raise ValueError("Tool arguments do not match the published schema")
def host(value,optional=True):
    if optional and value is None:return None
    if value not in ("maya","blender"):raise ValueError("DCC must be maya or blender")
    return value

class Toolset:
    def __init__(self,enable_drafts=False,inbox=None):
        self.inbox=Path(inbox) if inbox is not None else INBOX
        self.registry=authoring_registry()
        rows=[
          descriptor("studio_list_commands","查询内置基础命令、DCC、精确版本和可执行状态。",{"host":HOST,"query":TEXT,"include_planned":{"type":"boolean"}}),
          descriptor("studio_describe_command","取得命令的完整固定版本契约、端口、参数、能力与 SHA256。",{"ref":TEXT},("ref",)),
          descriptor("studio_list_workflows","查询按 DCC 分类的标准内置工作流。",{"host":HOST}),
          descriptor("studio_get_workflow","读取指定内置工作流为独立 JSON；参数值可由调用者显式提供，不读取磁盘场景。",{"id":TEXT,"context":{"type":"object","properties":{"source":TEXT,"directory":TEXT,"frames":{"type":"array","items":{"type":"integer"},"minItems":2,"maxItems":2},"targets":{"type":"array","items":TEXT},"camera":TEXT},"additionalProperties":False}},("id",)),
          descriptor("studio_build_workflow","使用真实内置命令 ref、参数和类型端口组合可导入的工作流；未指定坐标时自动排列。不会执行或写入场景。",{"host":HOST,"name":TEXT,"nodes":{"type":"array","maxItems":128,"items":{"type":"object","properties":{"id":TEXT,"ref":TEXT,"params":{"type":"object"},"x":{"type":"number"},"y":{"type":"number"}},"required":["id","ref"],"additionalProperties":False}},"edges":{"type":"array","maxItems":1024,"items":{"type":"object","properties":{"source":TEXT,"output":TEXT,"target":TEXT,"input":TEXT},"required":["source","output","target","input"],"additionalProperties":False}}},("host","name","nodes","edges")),
          descriptor("studio_validate_workflow","静态验证 Schema、类型、DCC、循环和必填输入，列出配置缺口；不检查任意本地文件、不运行宿主。",{"workflow":GRAPH,"host":HOST,"execution_mode":{"type":"string","enum":["background","current_scene"]}},("workflow",)),
          descriptor("studio_development_contract","模块开发规范、内置执行器限制与工作流接口说明。",{})
        ]
        self.handlers={row["name"]:getattr(self,row["name"][7:]) for row in rows}
        if enable_drafts:
            row=descriptor("studio_stage_workflow","仅保存到固定的 AI 草稿收件箱，按内容摘要去重，不覆盖用户工作流、不执行。用户在 Studio 导入。",{"workflow":GRAPH,"host":HOST},("workflow",),True)
            rows.append(row);self.handlers[row["name"]]=self.stage_workflow
        self.descriptors=sorted(rows,key=lambda x:x["name"])

    def _commands(self,h=None,query="",include_planned=False):
        reg=self.registry;result=[]
        for ref,spec in reg.entries.items():
            if not reg.visible(ref):continue
            if h and not reg.dcc_tags(ref)<={h,"common"}:continue
            enabled=reg.enabled(ref)
            if not include_planned and not enabled:continue
            if query.casefold() not in (spec.label+" "+spec.description+" "+ref).casefold():continue
            result.append(dict(ref=ref,name=spec.label,category=spec.category,dcc=reg.dcc_label(ref),implemented=enabled,
                               inputs=[asdict(x) for x in ports(spec)[0]],outputs=[asdict(x) for x in ports(spec)[1]]))
        return sorted(result,key=lambda x:(x["dcc"],x["category"],x["name"],x["ref"]))

    def list_commands(self,args):
        require_args(args,optional=("host","query","include_planned"));h=host(args.get("host"));query=args.get("query","");planned=args.get("include_planned",False)
        if not isinstance(query,str) or len(query)>200 or type(planned)is not bool:raise ValueError("Invalid search parameters")
        return {"commands":self._commands(h,query,planned)}

    def describe_command(self,args):
        require_args(args,("ref",));ref=args["ref"];spec=self.registry.get(ref)
        return {"ref":ref,"sha256":spec.sha256,"spec":asdict(spec) if isinstance(spec,ModuleSpec) else copy.deepcopy(spec.raw),"visible":self.registry.visible(ref),"enabled":self.registry.enabled(ref)}

    def list_workflows(self,args):
        require_args(args,optional=("host",));return {"workflows":[asdict(t) for t in available(host(args.get("host")))]}

    def get_workflow(self,args):
        require_args(args,("id",),("context",));ctx=args.get("context",{})
        require_args(ctx,optional=("source","directory","frames","targets","camera"))
        value=build(args["id"],ctx);return {"workflow":value.document(),"validation":self._check(value)}

    def build_workflow(self,args):
        require_args(args,("host","name","nodes","edges"))
        h=host(args["host"],False);rows=args["nodes"];edges=args["edges"]
        if not isinstance(rows,list) or not 0<len(rows)<=128 or not isinstance(edges,list) or len(edges)>1024:raise ValueError("Invalid graph size")
        nodes=[];auto=set()
        for row in rows:
            require_args(row,("id","ref"),("params","x","y"))
            ref=row["ref"]
            if not self.registry.visible(ref) or not self.registry.enabled(ref):raise ValueError("Unavailable current command: "+str(ref))
            inst=self.registry.normalize(ModuleInstance.parse(dict(id=row["id"],ref=ref,params=row.get("params",{}))))
            if ("x" in row)!=("y" in row):raise ValueError("Provide both x and y, or neither")
            if "x" not in row:auto.add(inst.id)
            nodes.append(dict(inst.document(),x=row.get("x",0),y=row.get("y",0)))
        manifests=self.registry.manifests_for(ModuleInstance.parse({k:n[k] for k in ("id","ref","params")}) for n in nodes)
        value=require_host(GraphWorkflow.parse(dict(schema=2,name=args["name"],nodes=nodes,edges=edges,composites=manifests)),h)
        depth={n.id:0 for n in value.nodes};placed={};outs={}
        for e in value.edges:outs.setdefault(e.source,[]).append(e.target)
        for ident in value.order():
            if ident in auto:
                col=depth[ident];y=placed.get(col,0);placed[col]=y+175
                next(n for n in nodes if n["id"]==ident).update(x=col*310,y=y)
            for target in outs.get(ident,[]):depth[target]=max(depth[target],depth[ident]+1)
        value=require_host(GraphWorkflow.parse(dict(schema=2,name=args["name"],nodes=nodes,edges=edges,composites=manifests)),h)
        return {"workflow":value.document(),"validation":self._check(value)}

    def _check(self,graph,live=False):
        from ..live import LIVE_FORMATS
        original=graph;reg=Registry(graph.composites);paths={}
        if any(isinstance(reg.get(n.instance.ref),Composite) and reg.get(n.instance.ref).graph for n in graph.nodes):
            from ..graph_composite import flatten_graph
            graph,paths=flatten_graph(graph);reg=Registry(graph.composites)
        bindings={(e.target,e.input) for e in graph.edges};issues=[]
        if live and sum(getattr(reg.get(n.instance.ref),"executor","")=="context.scene" for n in graph.nodes)!=1:
            issues.append(dict(kind="scene_source",message="Current scene mode requires exactly one scene source"))
        for node in graph.nodes:
            instance=node.instance;spec=reg.get(instance.ref);executor=getattr(spec,"executor","composite")
            if live and (executor not in {"context.scene","context.output","context.selection","context.frames","export.cli"} or (executor=="export.cli" and (getattr(spec,"format_id","") not in LIVE_FORMATS or instance.params.get("zip") or instance.params.get("options")))):
                issues.append(dict(node=node.id,kind="unsupported_current_scene",message="Node requires background execution or unsupported options"))
            if not reg.enabled(instance.ref):issues.append(dict(node=node.id,kind="unavailable",message="命令未实现"))
            for p in ports(spec)[0]:
                if p.required and (node.id,p.name) not in bindings:issues.append(dict(node=node.id,kind="port",port=p.name,message="必填输入尚未连接"))
            for key in ("source","directory"):
                if key in instance.params and not instance.params[key] and not (live and key=="source"):issues.append(dict(node=node.id,kind="parameter",parameter=key,message="需要用户填写路径"))
            if executor=="context.selection" and not instance.params.get("targets") and not live:
                issues.append(dict(node=node.id,kind="parameter",parameter="targets",message="需要用户填写对象清单"))
            if isinstance(spec,ModuleSpec) and len(spec.hosts)==1:
                from ..runtime.task_profile import host_specs
                for option in host_specs()[spec.hosts[0]]["options"]:
                    if spec.format_id in option["required_for"] and not instance.params.get("options",{}).get(option["key"]):
                        issues.append(dict(node=node.id,kind="parameter",parameter="options."+option["key"],message="需要填写"+option["label"]))
            if getattr(spec,"format_id","")=="obj-snapshot":
                edge=next((e for e in graph.edges if e.target==node.id and e.input=="timeline"),None)
                parent=next((n for n in graph.nodes if edge and n.id==edge.source),None)
                frames=parent.instance.params.get("frames") if parent else None
                if (frames is None and not live) or (frames is not None and frames[0]!=frames[1]):issues.append(dict(node=parent.id if parent else node.id,kind="parameter",parameter="frames",message="OBJ 需要明确同一个起止帧"))
            if getattr(spec,"format_id","")=="transform-report":
                parents={edge.input:next(n for n in graph.nodes if n.id==edge.source) for edge in graph.edges if edge.target==node.id}
                frames=parents["timeline"].instance.params.get("frames") if "timeline" in parents else None
                targets=parents["selection"].instance.params.get("targets") if "selection" in parents else None
                if frames is None and not live or frames is not None and (frames[0]>frames[1] or (frames[1]-frames[0]+1)*max(1,len(targets or []))>20000):
                    issues.append(dict(node=node.id,kind="parameter",parameter="frames",message="对象变换采样需要明确帧范围，最多 20000 对象帧"))
            if executor=="capture.cli":
                if not instance.params.get("camera"):issues.append(dict(node=node.id,kind="parameter",parameter="camera",message="需要明确相机"))
                edge=next((e for e in graph.edges if e.target==node.id and e.input=="timeline"),None)
                if edge:
                    parent=next(n for n in graph.nodes if n.id==edge.source)
                    frames=parent.instance.params.get("frames")
                    if "frames" in parent.instance.params and (frames is None or not 1<=frames[1]-frames[0]+1<=500):
                        issues.append(dict(node=parent.id,kind="parameter",parameter="frames",message="镜头预览需要明确 1–500 帧"))
        if not graph.nodes:issues.append(dict(kind="empty",message="工作流没有节点"))
        if not any(reg.get(row.instance.ref).executor in {"export.cli","capture.cli"} for row in expand(tuple(n.instance for n in graph.nodes),reg)):
            issues.append(dict(kind="no_executor",message="No executable export, capture or report command"))
        for issue in issues:
            if issue.get("node") in paths:
                path=paths[issue["node"]];issue["node"]=path[0]
                if len(path)>1:issue["node_path"]=list(path)
        return dict(structure_valid=True,ready_for_local_preflight=not issues,issues=issues,
                    nodes=len(original.nodes),edges=len(original.edges),requires_studio_preflight=True,execution_mode="current_scene" if live else "background",requires_current_scene_preflight=live,
                    note="静态检查不读源文件、不检查实际 DCC、磁盘空间或输出重名；请在 Studio 预检。")

    def validate_workflow(self,args):
        require_args(args,("workflow",),("host","execution_mode"));value=GraphWorkflow.parse(args["workflow"])
        h=host(args.get("host"));mode=args.get("execution_mode","background")
        if mode not in ("background","current_scene"):raise ValueError("Unknown execution mode")
        if mode=="current_scene" and h is None:raise ValueError("Current scene design validation requires DCC")
        if h:require_host(value,h)
        return self._check(value,live=mode=="current_scene")

    def development_contract(self,args):
        require_args(args)
        from ..live import LIVE_FORMATS
        return {"workflow_schema":2,"module_schema":1,"artifact_types":list(ARTIFACT_TYPES),
                "execution_modes":["background","current_scene"],"current_scene_formats":sorted(LIVE_FORMATS),
                "executors":sorted(EXECUTORS),"implemented_executors":sorted(IMPLEMENTED_EXECUTORS),
                "module_standard":"docs/MODULE_STANDARD.md","graph_guide":"docs/WORKFLOW_GRAPH.md","mcp_guide":"docs/MCP.md",
                "note":"新增执行器必须由项目维护者在 DCC adapter 实现并测试；MCP 不执行任意 Python 或 Shell。内置已有版本摘要不可改。"}

    def stage_workflow(self,args):
        require_args(args,("workflow",),("host",));graph=GraphWorkflow.parse(args["workflow"]);h=host(args.get("host"))
        if h:require_host(graph,h)
        if not graph.nodes:raise ValueError("Cannot stage empty workflow")
        raw=_bytes(graph.document());key=digest(graph.document())
        directory=safe_path(self.inbox);directory.mkdir(parents=True,exist_ok=True);path=safe_path(directory/(key+".json"))
        if path.exists():
            if read_bytes(path,1024*1024)!=raw:raise ValueError("Draft identity conflict; original preserved")
        else:
            fd,tmp=tempfile.mkstemp(prefix=".ai-draft-",suffix=".tmp",dir=str(directory))
            try:
                with os.fdopen(fd,"wb") as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
                try:os.link(tmp,path)
                except FileExistsError:
                    if read_bytes(path,1024*1024)!=raw:raise ValueError("Draft identity conflict; original preserved")
            finally:
                try:os.unlink(tmp)
                except FileNotFoundError:pass
        return {"draft_id":key,"filename":path.name,"destination":"config/workflow_studio/ai_drafts","validation":self._check(graph),
                "note":"已保存独立 AI 草稿；Studio「更多 → 导入 AI 草稿」可打开。未执行、未覆盖已保存工作流。"}
