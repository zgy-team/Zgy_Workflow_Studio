"""Verify the code-pinned builtin index and exact ModuleSpec digests (read-only)."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.catalog import BUILTIN_INDEX_SHA256, load_builtin_catalog, read_builtin_index, BUILTIN_ROOT
from workflow_studio.sample_composites import SAMPLE_INDEX_SHA256,load_sample_catalog

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--refs",action="store_true",help="Print locked reference and SHA256 for every module")
    a=p.parse_args()
    specs=load_builtin_catalog();index=read_builtin_index(BUILTIN_ROOT)
    print("Builtin index SHA256:",BUILTIN_INDEX_SHA256)
    print("Verified:",len(specs),"modules")
    for dcc in ("maya","blender","common","legacy"):
        print(dcc,sum(e["dcc"]==dcc for e in index["entries"]))
    samples=load_sample_catalog();print("Bundled composite index SHA256:",SAMPLE_INDEX_SHA256);print("Verified:",len(samples),"bundled composites")
    if a.refs:
        for ref,spec in specs.items():print(ref,spec.sha256)
        for raw in samples:print(raw["module_id"]+"@"+raw["version"],raw["sha256"])
if __name__=="__main__":main()
