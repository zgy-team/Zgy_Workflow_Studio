"""Prepare a sanitized graph-template PR draft; no network or upload."""
import argparse,json,sys
from pathlib import Path
from dataclasses import asdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.model import Registry
from workflow_studio.storage import ModuleLibrary
from workflow_studio.registry import prepare_graph_submission,relative_manifest,share_link
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--library",required=True,help="Local Studio configuration directory (module_library)")
    p.add_argument("--local-ref",required=True)
    p.add_argument("--public-ref",required=True,help="Public namespace.module@version")
    p.add_argument("--author",required=True);p.add_argument("--name",required=True);p.add_argument("--description",default="")
    from workflow_studio.model import GRAPH_LICENSES
    p.add_argument("--license",required=True,choices=GRAPH_LICENSES)
    p.add_argument("--output",required=True,help="New directory for PR candidate")
    args=p.parse_args()
    reg=Registry(ModuleLibrary(args.library).load())
    manifest,entry=prepare_graph_submission(reg,args.local_ref,args.public_ref,args.author,args.name,args.description,args.license)
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    path=out/relative_manifest(entry.ref);path.parent.mkdir(parents=True)
    path.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    (out/"index-entry.json").write_text(json.dumps(asdict(entry),indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print("Review metadata, dependencies and permissions; submit a GitHub PR to registry/. Link becomes installable only after approval:")
    print(share_link(entry))
if __name__=="__main__":main()
