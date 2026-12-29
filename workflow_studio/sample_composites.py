
"""Code-pinned, data-only composite examples for graph authoring.

Samples are part of the application, not installed user modules. Saved
workflows embed exact used manifests and remain portable without this catalog.
"""
import copy
from functools import lru_cache
from pathlib import Path
from .catalog import BUILTIN_ROOT,digest
from .model import Composite,Registry,MAX_COMPOSITES,ValidationError
from .module_paths import SHA256,ref_parts,manifest_path,read_bytes,decode_json,dcc_scope

SAMPLE_INDEX_SHA256="822e13cbfa0202bf93afed9e9cd73774201052b34757431e4ae4c1aab94853e4"

def load_sample_catalog(root=BUILTIN_ROOT,*,expected_sha=SAMPLE_INDEX_SHA256):
    index=decode_json(read_bytes(Path(root)/"samples-index.json",64*1024))
    if (not isinstance(index,dict) or set(index)!={"schema","entries"} or type(index["schema"]) is not int
            or index["schema"]!=1 or not isinstance(index["entries"],list) or not 0<len(index["entries"])<=MAX_COMPOSITES
            or digest(index)!=expected_sha):
        raise ValidationError("内置复合节点目录摘要无效")
    manifests=[];seen=set()
    for entry in index["entries"]:
        if not isinstance(entry,dict) or set(entry)!={"ref","dcc","sha256"}:
            raise ValidationError("内置复合节点索引无效")
        module_id,_=ref_parts(entry["ref"])
        if (not module_id.startswith("zgy.sample.") or entry["ref"] in seen or entry["dcc"] not in ("maya","blender","common","multi")
                or not isinstance(entry["sha256"],str) or not SHA256.fullmatch(entry["sha256"])):
            raise ValidationError("内置复合节点身份无效")
        manifest=decode_json(read_bytes(manifest_path(root,entry["dcc"],entry["ref"]),256*1024))
        comp=Composite.parse(manifest)
        if not comp.graph or comp.ref!=entry["ref"] or comp.sha256!=entry["sha256"] or manifest["visibility"]!="private" or manifest["license"]!="AGPL-3.0-only":
            raise ValidationError("内置复合节点清单摘要或身份不匹配")
        seen.add(comp.ref);manifests.append(manifest)
    reg=Registry(manifests)
    for entry in index["entries"]:
        if dcc_scope(reg,entry["ref"])!=entry["dcc"] or not reg.enabled(entry["ref"]):
            raise ValidationError("内置复合节点宿主或执行能力不匹配")
    return manifests

@lru_cache(maxsize=1)
def _snapshot():return load_sample_catalog()

def sample_manifests():return copy.deepcopy(_snapshot())

def is_sample(ref,sha):
    return any(m["module_id"]+"@"+m["version"]==ref and m["sha256"]==sha for m in _snapshot())

def authoring_registry(composites=()):
    """Merge bundled, installed and embedded graph manifests without writes."""
    supplied=list(composites);samples=sample_manifests()
    if len({raw["module_id"]+"@"+raw["version"] for raw in supplied})>MAX_COMPOSITES:
        raise ValidationError("组合模块数量超限")
    merged={}
    for raw in samples+supplied:
        ref=raw["module_id"]+"@"+raw["version"]
        if ref in merged and merged[ref]["sha256"]!=raw["sha256"]:
            raise ValidationError("不可变模块版本冲突: "+ref)
        merged[ref]=raw
    return Registry(list(merged.values()),_authoring_extra=len(samples))
