"""Portable command interface: Python for plan; a DCC runtime for execution."""
import argparse
import json
import sys

from . import capabilities, load_job, plan, run
from .receipt import validate_request, write_receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description="Zgy Workflow Studio Task Runtime")
    commands = parser.add_subparsers(dest="command", required=True)
    caps = commands.add_parser("capabilities")
    caps.add_argument("--host")
    commands.add_parser("plan").add_argument("job")
    execute = commands.add_parser("run")
    execute.add_argument("job")
    execute.add_argument("--run-id")
    execute.add_argument("--receipt")
    execute.add_argument("--durable-receipt",action="store_true")
    execute.add_argument("--started")
    execute.add_argument("--managed-stage",action="store_true")
    args = parser.parse_args(argv)
    # Machine-readable JSON must survive Windows legacy console/pipe encodings.
    if args.command == "capabilities":
        print(json.dumps(capabilities(args.host), ensure_ascii=True, indent=2))
        return
    job = load_job(args.job)
    if args.command == "plan":
        _, names = plan(job)
        print(json.dumps({"host": job.host, "files": names}, ensure_ascii=True))
        return
    if bool(args.run_id) != bool(args.receipt):
        parser.error("--run-id and --receipt must be supplied together")
    if args.receipt:
        validate_request(args.run_id, args.receipt)
    if args.durable_receipt!=bool(args.started) or (args.durable_receipt and not args.receipt):
        parser.error("Durable receipt requires run id, receipt and start marker")
    if args.managed_stage:
        from .managed_stage import supported
        if not args.receipt or args.durable_receipt or not supported(job):
            parser.error("Managed stage requires a normal receipt and an independent Blender FBX/OBJ job")
    proofs=[] if args.durable_receipt else None
    if args.durable_receipt:
        from . import durable
        durable.write_started(args.run_id,args.receipt,args.started)
    if job.host == "maya":
        import maya.standalone
        maya.standalone.initialize(name="python")
        try:
            paths = run(job,durable_proofs=proofs,batch_token=args.run_id if args.durable_receipt else None,
                        managed_token=args.run_id if args.managed_stage else None)
            if args.durable_receipt:durable.write_receipt(args.run_id,args.receipt,proofs)
        finally:
            maya.standalone.uninitialize()
    else:
        paths = run(job,durable_proofs=proofs,batch_token=args.run_id if args.durable_receipt else None,
                        managed_token=args.run_id if args.managed_stage else None)
        if args.durable_receipt:durable.write_receipt(args.run_id,args.receipt,proofs)
    if args.receipt and not args.durable_receipt:
        write_receipt(args.run_id, args.receipt, paths)
    print(json.dumps({"outputs": [str(p) for p in paths]}, ensure_ascii=True))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)
