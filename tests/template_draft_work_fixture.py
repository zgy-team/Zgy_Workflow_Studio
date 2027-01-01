"""Real authoring fixture for .119 work-state server and Chromium QA.

Every snapshot comes from actual local GraphAuthoring add/compose/capture,
not directly constructed work-state JSON. Only synthetic graph metadata.
"""
import copy
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import Registry

EXPORTS={
    "maya":("abc","fbx","selection-fbx","hair-fbx","csv"),
    "blender":("abc","fbx"),
}

PINS={
    "builtin.maya.export.abc@1.0.0":"95083ea9e68dbe81119ac97a349e29f0db5b46caaed459b9c6a58d96fba69650",
    "builtin.maya.export.fbx@1.0.0":"ea224a03d6d1763967f52fcedb066b9e285ecc8ee4028231323811ad4bd4edb8",
    "builtin.maya.export.selection-fbx@1.0.0":"94996943c8cb22d27e3ac914bed2a0a9eb5f78ee2854089994ff1db8f58d9099",
    "builtin.maya.export.hair-fbx@1.0.0":"45200ef83c4294f53fcdd07e1cf2252bfa3f6f26f129d43eff46941f49df0907",
    "builtin.maya.export.csv@1.0.0":"9bac02f588d46e848acf839ce3ddf93e185e973e951adf37ebd342f3278f7363",
    "builtin.blender.export.abc@1.0.0":"bf441202e4af11d453986f1d12f37448b545a4e2d9dc0646798e8278d5c680d9",
    "builtin.blender.export.fbx@1.0.0":"4802e592069a2ebbab8f1be3866366134c9fcd77e1f73d8ee67f0b8250e851ef",
    "builtin.maya.capture.camera-preview@1.0.0":"f3a9b10ab0c90a49a72855a422ce5737baa4aece46f63a424db0d24b2252f6c1",
    "builtin.blender.capture.camera-preview@1.0.0":"799b39a56813c448e73159e3675cb0e298131b97cf0ab21867e7e89ac6136c66",
}

def ref_of(raw):
    return raw["module_id"]+"@"+raw["version"]

def seed(directory, host, *, unicode_names=False):
    workspace=host+"-fbx"
    # Browser promotion QA can opt into actual supplementary-plane names.
    # Escape literals keep subprocess command-line arguments entirely ASCII.
    names_suffix=" \U00020bb7 \U0001f680" if unicode_names else ""
    api=GraphAuthoring(directory)
    def call(action,state=None,**extra):
        if state is not None:extra["revision"]=state["revision"]
        return api.dispatch(dict(api=1,action=action,workspace=workspace,**extra))
    state=call("load")
    selected=[];operations=[]
    def add(ident,ref,params):
        selected.append(ident)
        operations.append(dict(kind="add",id=ident,ref=ref,params=params,x=300*(len(selected)%5),y=250+200*(len(selected)//5)))
    for name in EXPORTS[host]:
        add("qa_"+name.replace("-","_"),"builtin.%s.export.%s@1.0.0"%(host,name),{"zip":(host=="maya" and name=="csv") or (host=="blender" and name=="abc"),"name":"PRIVATE_BASE_"+name})
    add("qa_bound","builtin.%s.export.fbx@1.0.0"%host,{"zip":True})
    add("qa_preview","builtin.%s.capture.camera-preview@1.0.0"%host,
        {"width":1280,"height":720,"fps":0,"mp4":host=="maya","camera":"PRIVATE_CAMERA"})
    add("qa_output","builtin.context.output@1.0.0",{"directory":"PRIVATE_DIRECTORY","name":"PRIVATE_NAME"})
    add("qa_source","builtin.%s.scene.source@1.0.0"%host,{"host":host,"source":"PRIVATE_SOURCE"})
    add("qa_obj","builtin.%s.export.obj-snapshot@1.0.0"%host,{"name":"PRIVATE_OBJ"})
    add("qa_nested_leaf","builtin.%s.export.fbx@1.0.0"%host,{"zip":False})
    state=call("edit",state,operations=operations)
    state=call("compose",state,ids=["qa_nested_leaf"],name="Nested blocked "+host+names_suffix)
    inner=state["graph"]["composites"][-1];inner_node=next(n for n in state["graph"]["nodes"] if n["ref"]==ref_of(inner))
    selected.remove("qa_nested_leaf");selected.append(inner_node["id"])
    state=call("compose",state,ids=selected,name="Work defaults "+host+names_suffix)
    graph=copy.deepcopy(state["graph"])
    outer=graph["composites"][-1]
    bound=next(s for s in outer["steps"] if s["ref"]=="builtin.%s.export.fbx@1.0.0"%host and s["params"]["zip"] is True)
    # A legal, public formal bound to a non-private field is not directly
    # editable in .119: its value comes from the enclosing instance.
    outer["parameters"].append(dict(key="qa_bound_zip",kind="boolean",label="绑定 ZIP",default=False,description="",parameterize=True))
    outer["bindings"].append(dict(parameter="qa_bound_zip",step_id=bound["id"],field="zip"))
    outer.pop("sha256");outer["sha256"]=digest(outer)
    owner=next(n for n in graph["nodes"] if n["ref"]==ref_of(outer))
    owner["params"]["qa_bound_zip"]=True
    peer=copy.deepcopy(owner);peer.update(id="qa_peer",x=1050,y=650)
    graph["nodes"].append(peer)
    graph=GraphWorkflow.parse(graph).document()
    store=AuthoringStore(Path(directory)/workspace);doc=store.load()
    layout=dict(groups=[],notes=[dict(id="note_qa",text="PRIVATE_LAYOUT",x=1200,y=880)])
    store.save(store.transition(doc,host,edited=graph,layout=layout))
    state=call("load")
    index=api.dispatch(dict(api=1,action="template-draft-list"))["revision"]
    def snapshot(path,index_revision):
        return api.dispatch(dict(api=1,action="template-draft-create",workspace=workspace,revision=state["revision"],path=[path],
                                 ref=ref_of(outer),sha256=outer["sha256"],indexRevision=index_revision))
    saved=snapshot(owner["id"],index)
    other=snapshot(peer["id"],saved["revision"])
    # Independent expected whitelist projection, grounded in the actual
    # manifest/spec and source fixture IDs. Do not call production work logic.
    registry=Registry(graph["composites"]);mapping={};eligible=[]
    actual_pins={d["ref"]:d["sha256"] for d in outer["dependencies"]}
    for step in outer["steps"]:
        sid,ref=step["id"],step["ref"]
        if ref.startswith("builtin.%s.export."%host) and ref.split("@")[0].rsplit(".",1)[-1] in EXPORTS[host] and sid!=bound["id"]:
            field="zip";mapping[ref]=sid
            eligible.append(dict(stepId=sid,ref=ref,field=field,kind="boolean",baseValue=step["params"][field],min=None,max=None,even=False))
        if ref=="builtin.%s.capture.camera-preview@1.0.0"%host:
            mapping[ref]=sid
            for field,lo,hi in (("width",64,1920),("height",64,1080),("fps",0,240)):
                eligible.append(dict(stepId=sid,ref=ref,field=field,kind="integer",baseValue=step["params"][field],min=lo,max=hi,even=field!="fps" and step["params"]["mp4"]))
    eligible.sort(key=lambda r:(r["stepId"],r["field"]))
    for r in eligible:assert actual_pins[r["ref"]]==PINS[r["ref"]]==registry.get(r["ref"]).sha256
    assert len(eligible)==len(EXPORTS[host])+3
    assert len(mapping)==len(EXPORTS[host])+1
    return dict(host=host,workspace=workspace,state=state,manifest=outer,entry=saved["entry"],peer=other["entry"],
                expected=eligible,bound=bound["id"],nested=next(s["id"] for s in outer["steps"] if s["ref"]==ref_of(inner)),
                camera=mapping["builtin.%s.capture.camera-preview@1.0.0"%host],
                output=next(s["id"] for s in outer["steps"] if s["ref"]=="builtin.context.output@1.0.0"),
                source=next(s["id"] for s in outer["steps"] if ".scene.source@" in s["ref"]),
                obj=next(s["id"] for s in outer["steps"] if ".export.obj-snapshot@" in s["ref"]),
                owner=owner["id"])

if __name__=="__main__":
    directory=Path(sys.argv[1])
    metadata={host:seed(directory,host,unicode_names="--unicode-names" in sys.argv[3:]) for host in ("maya","blender")}
    Path(sys.argv[2]).write_text(json.dumps(metadata,ensure_ascii=False),encoding="utf8")
