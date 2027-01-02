"""Synthetic connected same-definition instance fixture, via actual authoring."""
import copy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow

def ref_of(raw):return raw["module_id"]+"@"+raw["version"]

def seed(drafts,modules,host,*,promote=True,bound_mp4=False):
    api=GraphAuthoring(drafts,module_directory=modules);workspace=host+"-fbx"
    def call(action,state=None,**extra):
        return api.dispatch(dict(api=1,action=action,workspace=workspace,**({"revision":state["revision"]} if state is not None else {}),**extra))
    def add(ident,ref,params,x,y):return dict(kind="add",id=ident,ref=ref,params=params,x=x,y=y)
    def link(source,output,target,input):return dict(kind="connect",source=source,output=output,target=target,input=input,replace=False)
    state=call("load");preview="builtin.%s.capture.camera-preview@1.0.0"%host
    # Actual source/consumers remain outside, chosen output/frames/preview
    # share scene input, and an independently pinned nested module remains.
    state=call("edit",state,operations=[
        dict(kind="params",id="output",values={"directory":"  QA/目录_原实例 ","name":"owner"}),
        add("qa_capture",preview,{"camera":"QA_CAMERA","width":1280,"height":720,"fps":0,"mp4":host=="maya" and not bound_mp4},480,555),
        add("qa_nested_leaf","builtin.context.output@1.0.0",{"directory":"QA/NESTED","name":"nested"},775,555),
        link("source","scene","qa_capture","scene")])
    state=call("compose",state,ids=["qa_nested_leaf"],name="原嵌套 "+host);inner=state["graph"]["composites"][-1]
    inner_id=next(n["id"] for n in state["graph"]["nodes"] if n["ref"]==ref_of(inner))
    state=call("compose",state,ids=["output","frames","qa_capture",inner_id],name="QA源复合 "+host)
    original=state["graph"]["composites"][-1];owner=next(n for n in state["graph"]["nodes"] if n["ref"]==ref_of(original))
    if bound_mp4:
        # Valid source graph augmentation: formal default false, instance true.
        raw=copy.deepcopy(state["graph"]);definition=raw["composites"][-1]
        camera_step=next(s for s in definition["steps"] if s["ref"]==preview)
        assert camera_step["params"]["mp4"] is False
        definition["parameters"].append(dict(key="qa_mp4",kind="boolean",label="生成 MP4",default=False,description="",parameterize=True))
        definition["bindings"].append(dict(parameter="qa_mp4",step_id=camera_step["id"],field="mp4"))
        definition.pop("sha256");definition["sha256"]=digest(definition)
        next(n for n in raw["nodes"] if n["id"]==owner["id"])["params"]["qa_mp4"]=True
        checked=GraphWorkflow.parse(raw).document()
        store=AuthoringStore(Path(drafts)/workspace);doc=store.load();store.save(store.transition(doc,host,edited=checked));state=call("load")
        original=state["graph"]["composites"][-1];owner=next(n for n in state["graph"]["nodes"] if n["id"]==owner["id"])
    assert max(len(p["targets"]) for p in original["inputs"] if p["artifact"]=="Scene")>=2
    in_edges=[e for e in state["graph"]["edges"] if e["target"]==owner["id"]]
    out_edges=[e for e in state["graph"]["edges"] if e["source"]==owner["id"]]
    assert in_edges and len(out_edges)>=2
    peer_params=copy.deepcopy(owner["params"]);formal=next(p for p in original["parameters"] if p["kind"]=="directory")
    peer_params[formal["key"]]="QA/不同实例";result=next(n for n in state["graph"]["nodes"] if n["id"]=="result")
    state=call("edit",state,operations=[add("qa_peer",ref_of(original),peer_params,825,660),add("qa_peer_result",result["ref"],result["params"],1180,660),
        link("source","scene","qa_peer_result","scene"),*[link(e["source"],e["output"],"qa_peer",e["input"]) for e in in_edges],
        *[link("qa_peer",e["output"],"qa_peer_result",e["input"]) for e in out_edges]])
    store=AuthoringStore(Path(drafts)/workspace);doc=store.load()
    layout=dict(groups=[dict(id="qa_group",title="保留组",nodeIds=[owner["id"],"qa_peer"])],notes=[dict(id="qa_note",text="保留注释 <QA>",x=250,y=880)])
    store.save(store.transition(doc,host,edited=doc["graph"],layout=layout));state=call("load")
    assert call("save-embedded",state,ref=ref_of(original),sha256=original["sha256"])["status"] in ("saved","already-saved")
    index=api.dispatch(dict(api=1,action="template-draft-list"))["revision"]
    def capture(path,raw,rev):return api.dispatch(dict(api=1,action="template-draft-create",workspace=workspace,revision=state["revision"],path=path,ref=ref_of(raw),sha256=raw["sha256"],indexRevision=rev))
    item=capture([owner["id"]],original,index);peer_item=capture(["qa_peer"],original,item["revision"])
    nested_step=next(s for s in original["steps"] if s["ref"]==ref_of(inner));nested_item=capture([owner["id"],nested_step["id"]],inner,peer_item["revision"])
    entry=item["entry"];snap=json.loads((Path(drafts)/"module_drafts"/"snapshots"/entry["id"]/"draft.json").read_bytes())
    assert snap["definition"]==original and snap["dependencies"]==[inner]
    camera=next(s["id"] for s in original["steps"] if s["ref"]==preview)
    def work(value,prior,field):
        r=api.dispatch(dict(api=1,action="template-draft-work-edit",id=entry["id"],snapshotSha256=entry["snapshot_sha256"],
                            revision=prior,operation=dict(kind="set-step-default",stepId=camera,field=field,value=value)))
        rows=json.loads((Path(drafts)/"module_drafts"/"workspaces"/entry["id"]/"state.json").read_bytes())["overrides"]
        assert rows==[dict(kind="set-step-default",stepId=camera,field=field,value=value)]
        save=api.dispatch(dict(api=1,action="template-draft-work-save-module",id=entry["id"],snapshotSha256=entry["snapshot_sha256"],revision=r["revision"]))
        proof=api.dispatch(dict(api=1,action="template-draft-work-module-proof",id=entry["id"],snapshotSha256=entry["snapshot_sha256"],overrides=rows))
        assert save["status"]=="saved" and proof["status"]=="available" and save["ref"]==proof["ref"] and save["sha256"]==proof["sha256"]
        return dict(work=r,rows=rows,save=save,proof=proof)
    a=b=None
    if promote:
        field="width" if bound_mp4 else "fps";a=work(64 if bound_mp4 else 24,"new",field);b=work(65 if bound_mp4 else 30,a["work"]["revision"],field)
        assert a["save"]["ref"]!=b["save"]["ref"]
    return dict(host=host,workspace=workspace,state=state,manifest=original,inner=inner,owner=owner["id"],peer="qa_peer",
                entry=entry,peerEntry=peer_item["entry"],nestedEntry=nested_item["entry"],camera=camera,param=formal["key"],a=a,b=b)

if __name__=="__main__":
    drafts,modules,meta=map(Path,sys.argv[1:4]);data={h:seed(drafts,modules,h,promote="--no-promote" not in sys.argv[4:]) for h in ("maya","blender")}
    meta.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
