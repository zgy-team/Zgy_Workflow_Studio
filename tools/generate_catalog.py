"""Build reviewed sample templates for the official catalog (no user data)."""
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.model import Registry, ModuleInstance, compose, Composite
from workflow_studio.catalog import digest
from workflow_studio.registry import Entry, parse_index, validate_public_template, relative_manifest

ROOT=Path(__file__).resolve().parents[1]


def template(host,fmt,version,pack):
    registry=Registry()
    source=registry.instance("builtin."+host+".scene.source@1.0.0")
    output=registry.instance("builtin.context.output@1.0.0")
    selection=registry.instance("builtin."+host+".context.selection@1.0.0")
    frames=registry.instance("builtin."+host+".context.frames@1.0.0")
    export=registry.instance("builtin."+host+".export."+fmt+"@1.0.0")
    steps=[ModuleInstance("source",source.ref,source.params),
           ModuleInstance("output",output.ref,output.params),
           ModuleInstance("selection",selection.ref,selection.params),
           ModuleInstance("frames",frames.ref,frames.params),
           ModuleInstance("export",export.ref,dict(export.params,zip=pack))]
    title={"maya":"Maya","blender":"Blender"}[host]+" "+fmt.upper()+" Delivery"
    description="Bind a local scene, output directory, exact object names and frame range. "+(
        "Version 1.1 adds an archive alongside the verified format output." if pack else "Version 1.0 exports the verified format.")
    raw=compose(steps,registry,title,description,"ZGY Team")
    raw["module_id"]="zgy."+host+"."+fmt+"-delivery"
    raw["version"]=version;raw["visibility"]="public"
    raw["sha256"]=digest({k:v for k,v in raw.items() if k!="sha256"})
    entry=Entry(raw["module_id"]+"@"+version,raw["sha256"],title,description,"ZGY Team",host)
    validate_public_template(Registry([raw]),entry.ref,entry)
    return entry,raw


def main():
    result=[];entries=[]
    for host,fmt in (("maya","abc"),("blender","fbx")):
        for version,pack in (("1.0.0",False),("1.1.0",True)):
            entry,raw=template(host,fmt,version,pack);result.append((entry,raw));entries.append(entry.__dict__)
    root=ROOT/"registry"
    index_file=root/"index.json"
    previous=json.loads(index_file.read_bytes()) if index_file.exists() else {"schema":1,"entries":[]}
    parse_index(previous)
    merged={row["ref"]:row for row in previous["entries"]}
    for row in entries:
        if row["ref"] in merged and merged[row["ref"]]!=row:raise RuntimeError("Immutable catalog version differs")
        merged[row["ref"]]=row
    index={"schema":1,"entries":list(merged.values())}
    parse_index(index)
    for entry,raw in result:
        f=root/relative_manifest(entry.ref);data=(json.dumps(raw,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8")
        f.parent.mkdir(parents=True,exist_ok=True)
        if f.exists() and f.read_bytes()!=data:
            raise RuntimeError("Module versions are immutable; create a new version: "+entry.ref)
        if not f.exists():f.write_bytes(data)
    (root/"index.json").write_bytes((json.dumps(index,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8"))
    print("Official public templates:",len(entries))


if __name__=="__main__":main()
