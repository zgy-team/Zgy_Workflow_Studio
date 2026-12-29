"""Explicit public module control for any host; standard library only."""
import argparse,json
from pathlib import Path
from .storage import ModuleLibrary,save_workflow
from .registry import CatalogClient,upgrade_instance
from .model import load_workflow

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=None)
    parser.add_argument("--dcc",choices=["maya","blender","common","multi","all"],default="all")
    actions=parser.add_subparsers(dest="action",required=True)
    for name in ("list","installed","updates"):actions.add_parser(name)
    p=actions.add_parser("install");p.add_argument("ref")
    p=actions.add_parser("upgrade");p.add_argument("workflow",type=Path);p.add_argument("instance");p.add_argument("ref");p.add_argument("output",type=Path)
    args=parser.parse_args(argv)
    library=ModuleLibrary(args.cache);client=CatalogClient()
    try:
        installed=library.load()
        def allows(e):return args.dcc=="all" or e.dcc in (args.dcc,"common")
        if args.action=="installed":
            from .model import Registry
            reg=Registry(installed)
            result=[{"ref":m["module_id"]+"@"+m["version"],"dcc":sorted(reg.dcc_tags(m["module_id"]+"@"+m["version"]))} for m in installed]
        elif args.action=="upgrade":
            result=upgrade_instance(load_workflow(args.workflow),args.instance,args.ref,installed).document()
            save_workflow(args.output,result)
            result={"saved":str(args.output),"ref":args.ref}
        else:
            entries=client.refresh()
            if args.action=="list":result=[e.__dict__ for e in entries if allows(e)]
            elif args.action=="updates":result=[u for u in client.updates(installed) if allows(client.entries[u["available"]])]
            else:
                if args.ref not in client.entries or not allows(client.entries[args.ref]):raise ValueError("Module does not belong to selected DCC or is absent")
                client.install(args.ref,library);result={"installed":args.ref}
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError) as exc:
        parser.exit(2,str(exc)+"\n")

if __name__=="__main__":raise SystemExit(main())
