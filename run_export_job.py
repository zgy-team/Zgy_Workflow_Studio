"""Portable command interface: Python for plan; a DCC runtime for execution."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_workbench import capabilities, load_job, plan, run
from export_workbench.receipt import validate_request, write_receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description="Zgy Export Workbench")
    commands = parser.add_subparsers(dest="command", required=True)
    caps = commands.add_parser("capabilities")
    caps.add_argument("--host")
    commands.add_parser("plan").add_argument("job")
    execute = commands.add_parser("run")
    execute.add_argument("job")
    execute.add_argument("--run-id")
    execute.add_argument("--receipt")
    args = parser.parse_args(argv)
    if args.command == "capabilities":
        print(json.dumps(capabilities(args.host), ensure_ascii=False, indent=2))
        return
    job = load_job(args.job)
    if args.command == "plan":
        _, names = plan(job)
        print(json.dumps({"host": job.host, "files": names}, ensure_ascii=False))
        return
    if bool(args.run_id) != bool(args.receipt):
        parser.error("--run-id and --receipt must be supplied together")
    if args.receipt:
        validate_request(args.run_id, args.receipt)
    if job.host == "maya":
        import maya.standalone
        maya.standalone.initialize(name="python")
        try:
            paths = run(job)
        finally:
            maya.standalone.uninitialize()
    else:
        paths = run(job)
    if args.receipt:
        write_receipt(args.run_id, args.receipt, paths)
    print(json.dumps({"outputs": [str(p) for p in paths]}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)
