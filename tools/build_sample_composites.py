
"""Generate deterministic, portable bundled composite examples; never rewrite an existing version."""
from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.catalog import BUILTIN_ROOT,digest
from workflow_studio.graph import GraphWorkflow,GraphNode,Edge
from workflow_studio.graph_composite import compose_graph
from workflow_studio.model import Registry,ModuleInstance
from workflow_studio.module_paths import manifest_path,read_bytes,decode_json

SAMPLES=(
    ("maya","animation-delivery","动画交付 · FBX + 动画范围报告",
     "完整场景 FBX 和动画范围检查共享时间及输出位置；适用于动画交付前核对。",False,
     ("export.fbx@1.0.0","inspect.timing@1.0.0")),
    ("maya","exact-cache","精确缓存 · ABC + 场景报告",
     "只导出清单中的精确几何模型，并同时输出场景信息报告。不会自动递归选入其他模型。",True,
     ("export.abc@1.0.0","inspect.scene@1.1.0")),
    ("maya","hair-data","Hair 数据交付 · FBX + CSV",
     "生成 Hair 控制器 FBX 与逐帧属性 CSV；分别设置约束目标、控制器清单和 CSV 源节点。仅后台执行。",False,
     ("export.hair-fbx@1.0.0","export.csv@1.0.0")),
    ("blender","geometry-delivery","选中对象交付 · ABC + FBX",
     "同一精确对象清单与动画范围，同时导出 Alembic 缓存和动画 FBX。",True,
     ("export.abc@1.0.0","export.fbx@1.0.0")),
)
PREFIX={"fbx":("fbx","FBX"),"abc":("abc","ABC"),"hair-fbx":("hair","Hair FBX"),"csv":("csv","CSV"),
        "scene-report":("scene","场景报告"),"timing-report":("timing","动画范围报告")}

def build_sample(host,slug,title,description,selection,commands):
    reg=Registry();rows=[];edges=[]
    def add(ident,ref):
        spec=reg.get(ref)
        rows.append(GraphNode(ModuleInstance(ident,ref,spec.defaults()),0,0).document())
        return spec
    def edge(a,out,b,inp):edges.append(Edge(a,out,b,inp).document())
    add("source","builtin."+host+".scene.source@1.0.0")
    add("output","builtin.context.output@1.0.0");edge("source","scene","output","scene")
    add("frames","builtin."+host+".context.frames@1.0.0");edge("source","scene","frames","scene")
    if selection:
        add("selection","builtin."+host+".context.selection@1.0.0");edge("source","scene","selection","scene")
    for i,cmd in enumerate(commands):
        ident="result%d"%i;spec=add(ident,"builtin."+host+"."+cmd)
        for port in spec.inputs:
            if port.name=="scene":edge("source","scene",ident,"scene")
            elif port.name=="timeline":edge("frames","timeline",ident,"timeline")
            elif port.name=="destination":edge("output","destination",ident,"destination")
            elif port.name=="selection" and selection:edge("selection","selection",ident,"selection")
    graph=GraphWorkflow.parse(dict(schema=2,name=title,nodes=rows,edges=edges,composites=[]))
    raw,_=compose_graph(graph,{n.id for n in graph.nodes if n.id!="source"},title,"zgy.sample."+host+"."+slug,"1.0.0")
    raw.update(description=description,author="zgy-team",visibility="private",license="AGPL-3.0-only")
    steps={s["id"]:reg.get(s["ref"]) for s in raw["steps"]}
    params={p["key"]:p for p in raw["parameters"]}
    for binding in raw["bindings"]:
        p=params[binding["parameter"]];spec=steps[binding["step_id"]];field=binding["field"]
        if spec.executor=="context.output":
            key,label=("directory","输出目录") if field=="directory" else ("basename","输出文件名前缀")
        elif spec.executor=="context.frames":key,label="frames","时间范围"
        elif spec.executor=="context.selection":key,label="targets","精确对象清单"
        else:
            prefix,kind=PREFIX[spec.format_id];key=prefix+"_"+field
            label=kind+(" · 自定义文件名" if field=="name" else " · 高级宿主参数")
        p.update(key=key,label=label,description=next(q.description for q in spec.parameters if q.key==field))
        binding["parameter"]=key
    # One archive toggle for file exports, off by default and explicit.
    zip_steps=[step for step in raw["steps"] if "zip" in step["params"]]
    if zip_steps:
        raw["parameters"].append(dict(key="zip",kind="boolean",label="同时生成 ZIP（仅后台）",default=False,
            description="各文件导出任务额外生成独立 ZIP；当前场景模式请保持关闭。",parameterize=True))
        raw["bindings"].extend(dict(parameter="zip",step_id=step["id"],field="zip") for step in zip_steps)
    preferred={"directory":0,"basename":1,"targets":2,"frames":3,"zip":4}
    raw["parameters"].sort(key=lambda p:(preferred.get(p["key"],10),p["key"]))
    # Only expose the common external Scene. Unbound optional selection on
    # Hair/CSV is intentionally absent; their actual targets are options.
    raw["inputs"]=[dict(p,name="scene") for p in raw["inputs"] if p["artifact"]=="Scene"]
    assert len(raw["inputs"])==1 and raw["inputs"][0]["required"]
    for out in raw["outputs"]:
        spec=steps[out["source"][0]]
        prefix,_=PREFIX[spec.format_id]
        out["name"]=prefix+"_"+{"file":"file","attached":"files","report":"report"}[out["source"][1]]
    raw["sha256"]=digest({k:v for k,v in raw.items() if k!="sha256"})
    Registry([raw]);return raw

def stable_bytes(value):
    return (json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode("utf8")
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--write",action="store_true");args=parser.parse_args()
    entries=[];assets=[]
    for spec in SAMPLES:
        raw=build_sample(*spec);ref=raw["module_id"]+"@"+raw["version"]
        entry=dict(ref=ref,dcc=spec[0],sha256=raw["sha256"]);entries.append(entry)
        assets.append((manifest_path(BUILTIN_ROOT,spec[0],ref),raw))
    index=dict(schema=1,entries=entries)
    assets.append((BUILTIN_ROOT/"samples-index.json",index))
    for path,raw in assets:
        data=stable_bytes(raw)
        if path.exists():
            previous=decode_json(read_bytes(path,1024*1024))
            if previous!=raw:
                if (args.write and path.name=="samples-index.json" and isinstance(previous,dict)
                        and previous.get("schema")==1 and isinstance(previous.get("entries"),list)
                        and raw["entries"][:len(previous["entries"])]==previous["entries"]):
                    # Only append new identities; update the code-pinned digest
                    # explicitly after independent validation.
                    from workflow_studio.runtime.task_profile import _replace
                    _replace(path,data)
                else:raise SystemExit("Refusing to overwrite changed immutable asset: "+str(path))
        elif args.write:
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        else:raise SystemExit("Missing asset: "+str(path))
    print("Sample composite index SHA256:",digest(index))
    for e in entries:print(e["ref"],e["sha256"])
if __name__=="__main__":main()
