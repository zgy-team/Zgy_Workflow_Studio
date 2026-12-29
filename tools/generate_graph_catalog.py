"""Reviewed project-owned graph examples: deterministic, anonymous, data only."""
from pathlib import Path
from dataclasses import asdict
import sys,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.model import Registry,ModuleInstance
from workflow_studio.graph import GraphWorkflow,GraphNode
from workflow_studio.graph_composite import compose_graph
from workflow_studio.registry import prepare_graph_submission,relative_manifest,parse_index,share_link

def example(host):
    reg=Registry();nodes=[];edges=[]
    def node(i,kind,params=None):
        inst=reg.normalize(ModuleInstance(i,"builtin."+kind+"@1.0.0",params or {}))
        nodes.append(GraphNode(inst,0,0).document())
    def edge(a,o,b,i):edges.append(dict(source=a,output=o,target=b,input=i))
    node("source",host+".scene.source",{"host":host})
    for branch,fmt in (("a","abc"),("b","abc" if host=="maya" else "fbx")):
        node(branch+"_dest","context.output")
        node(branch+"_selection",host+".context.selection")
        node(branch+"_frames",host+".context.frames")
        node(branch+"_export",host+".export."+fmt)
        for n in (branch+"_dest",branch+"_selection",branch+"_frames",branch+"_export"):edge("source","scene",n,"scene")
        edge(branch+"_dest","destination",branch+"_export","destination")
        edge(branch+"_selection","selection",branch+"_export","selection")
        edge(branch+"_frames","timeline",branch+"_export","timeline")
    graph=GraphWorkflow.parse(dict(schema=2,name="Two independent branches",nodes=nodes,edges=edges,composites=[]))
    raw,_=compose_graph(graph,{n.id for n in graph.nodes if n.id!="source"},
                        ("Maya" if host=="maya" else "Blender")+" Dual Export",
                        "local.graph."+host+"-dual-export")
    ref=raw["module_id"]+"@"+raw["version"]
    name=("Maya · 双分支 ABC" if host=="maya" else "Blender · ABC 与 FBX")
    desc="One external scene input; two independent output, selection and frame branches. Bind local data at execution time. Requires Workflow Studio 1.13.0+. License: AGPL-3.0-only."
    manifest,entry=prepare_graph_submission(Registry([raw]),ref,"zgy."+host+".dual-graph@1.0.0","ZGY Team",name,desc,license_id="AGPL-3.0-only")
    return manifest,entry

def main():
    path=ROOT/"registry/index.json";index=json.loads(path.read_bytes())
    entries={x["ref"]:x for x in index["entries"]}
    for host in ("maya","blender"):
        manifest,entry=example(host)
        value=(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
        out=ROOT/"registry"/relative_manifest(entry.ref);out.parent.mkdir(parents=True,exist_ok=True)
        if out.exists() and out.read_bytes()!=value:raise RuntimeError("Immutable public version differs")
        if not out.exists():out.write_bytes(value)
        row=asdict(entry)
        if entry.ref in entries and row!=entries[entry.ref]:raise RuntimeError("Immutable index version differs")
        entries[entry.ref]=row
        print(share_link(entry))
    index["entries"]=list(entries.values());parse_index(index)
    path.write_bytes((json.dumps(index,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())
if __name__=="__main__":main()
