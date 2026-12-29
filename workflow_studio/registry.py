"""Public, data-only module catalog and explicit immutable version updates.

The default catalog is maintained in the official project repository. Nothing
is downloaded at import or at host startup. Downloaded manifests have no
Python, shell, plugin binary, or executable payload: only references to
locally registered executors, typed parameters and locked dependencies.
"""
from dataclasses import dataclass
import copy
import json
from pathlib import Path
import re
import urllib.error
import urllib.request
from .catalog import ModuleSpec
from .model import Composite, Registry, Workflow, ModuleInstance, REF, HASH, ValidationError, MAX_COMPOSITES

OFFICIAL_ROOT="https://raw.githubusercontent.com/zgy-team/Zgy_Export_Workbench/main/registry/"
MAX_INDEX=256*1024
MAX_MANIFEST=256*1024
MAX_ENTRIES=512
DCCS={"maya","blender","common","multi"}
FIELDS={"ref","sha256","name","description","author","dcc"}
PRIVATE_PATTERN=re.compile(r"(?i)(?:[a-z]:[\\/]|(?:^|\s)(?:\\\\|/home/|/users/|/mnt/)|github_pat_|gh[pousr]_[a-z0-9]{8,}|sk-proj-[a-z0-9_-]{8,})")


def _pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValidationError("Duplicate catalog JSON key")
        result[key]=value
    return result


def decode_document(raw,limit):
    if not isinstance(raw,bytes) or len(raw)>limit:
        raise ValidationError("Catalog document exceeds size limit")
    try:return json.loads(raw.decode("utf-8"),object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValidationError("Invalid JSON constant")))
    except (UnicodeError,ValueError,RecursionError) as exc:
        raise ValidationError("Invalid catalog JSON") from exc


def _ref(ref):
    if not isinstance(ref,str) or len(ref)>128 or not REF.fullmatch(ref) or ref.startswith(("builtin.","local.")):
        raise ValidationError("Invalid public module reference")
    ident,version=ref.rsplit("@",1)
    if any(len(part)>6 for part in version.split(".")):
        raise ValidationError("Invalid module version")
    return ident,tuple(int(part) for part in version.split("."))


def relative_manifest(ref):
    ident,version=_ref(ref)
    return "modules/"+ident+"/"+ ".".join(str(x) for x in version)+".json"


def metadata_text(value,limit,blank=False):
    if (not isinstance(value,str) or len(value)>limit or "\x00" in value or
        (not blank and not value.strip()) or PRIVATE_PATTERN.search(value)):
        raise ValidationError("Public metadata is malformed or contains a private path/credential")
    return value


@dataclass(frozen=True)
class Entry:
    ref:str
    sha256:str
    name:str
    description:str
    author:str
    dcc:str

    @property
    def module_id(self):return _ref(self.ref)[0]

    @property
    def version(self):return _ref(self.ref)[1]


def parse_index(raw):
    if not isinstance(raw,dict) or set(raw)!={"schema","entries"} or type(raw["schema"]) is not int or raw["schema"]!=1:
        raise ValidationError("Unsupported module index schema")
    if not isinstance(raw["entries"],list) or len(raw["entries"])>MAX_ENTRIES:raise ValidationError("Invalid module index entries")
    result={}
    for item in raw["entries"]:
        if not isinstance(item,dict) or set(item)!=FIELDS:raise ValidationError("Invalid module entry")
        ref=item["ref"];_ref(ref)
        if ref in result:raise ValidationError("Duplicate module version")
        if not isinstance(item["sha256"],str) or not HASH.fullmatch(item["sha256"]):raise ValidationError("Invalid module digest")
        if not isinstance(item["dcc"],str) or item["dcc"] not in DCCS:raise ValidationError("Invalid DCC declaration")
        metadata_text(item["name"],100);metadata_text(item["description"],1000,True);metadata_text(item["author"],100)
        result[ref]=Entry(**item)
    return result


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise urllib.error.HTTPError(req.full_url,code,"Catalog redirects are not allowed",headers,fp)


def fetch_official(relative,limit):
    if relative!="index.json":
        # Only normalized public module paths can be fetched, not arbitrary URLs.
        parts=relative.split("/")
        if len(parts)!=3 or parts[0]!="modules" or not parts[2].endswith(".json"):
            raise ValidationError("Invalid catalog request")
        if relative_manifest(parts[1]+"@"+parts[2][:-5])!=relative:
            raise ValidationError("Invalid catalog request")
    url=OFFICIAL_ROOT+relative
    opener=urllib.request.build_opener(NoRedirect())
    request=urllib.request.Request(url,headers={"User-Agent":"Zgy-Workflow-Studio/1","Accept":"application/json"})
    try:
        with opener.open(request,timeout=10) as response:
            if response.geturl()!=url:raise ValidationError("Unexpected catalog origin")
            data=response.read(limit+1)
            if len(data)>limit:raise ValidationError("Catalog response exceeds limit")
            return data
    except (urllib.error.URLError,TimeoutError,OSError) as exc:
        raise ValidationError("Official catalog unavailable; installed versions remain usable") from exc


def _scope(registry,ref):
    tags=registry.dcc_tags(ref)
    if tags=={"common"}:return "common"
    if tags=={"maya"}:return "maya"
    if tags=={"blender"}:return "blender"
    return "multi"


def validate_public_template(registry,ref,entry):
    """Remote templates are data only. Require all private bindings neutral."""
    spec=registry.get(ref)
    if not isinstance(spec,Composite) or spec.raw["visibility"]!="public":
        raise ValidationError("Only reviewed public templates can be installed")
    if spec.sha256!=entry.sha256 or (spec.label,spec.description,spec.raw["author"])!=(entry.name,entry.description,entry.author):
        raise ValidationError("Catalog metadata or digest mismatch")
    if _scope(registry,ref)!=entry.dcc:raise ValidationError("Catalog DCC declaration mismatch")
    # A publisher cannot embed local object/scene/output names or private option
    # dictionaries in executable template fields. They must be formal bindings.
    neutral={"source":"","directory":"","string":"","strings":[],"frames":None,"options":{}}
    for param in spec.parameters:
        if not param.parameterize:raise ValidationError("Public template parameters must be explicit local bindings")
        if param.kind in neutral and param.default!=neutral[param.kind]:
            raise ValidationError("Public template contains a non-neutral local parameter")
        metadata_text(param.label,150);metadata_text(param.description,500,True)
    bound={(b["step_id"],b["field"]) for b in spec.raw["bindings"]}
    expected=set()
    for step in spec.steps:
        if spec.graph and not re.fullmatch(r"n[1-9][0-9]*",step.id):raise ValidationError("Public graph node IDs must be neutral generated IDs")
        child=registry.get(step.ref)
        if isinstance(child,ModuleSpec) and not registry.visible(step.ref):
            raise ValidationError("Public templates must use current DCC-specific module IDs")
        normalized=registry.normalize(step)
        for param in child.parameters:
            from .graph_composite import _private,_neutral
            if (_private(param) if spec.graph else param.parameterize):
                expected.add((step.id,param.key))
                if normalized.params[param.key]!=(_neutral(param) if spec.graph else param.default):
                    raise ValidationError("Public template embeds a local parameter value")
    if bound!=expected:
        raise ValidationError("Public template does not expose all required local bindings")
    # Validate depth and capability compatibility. Planned modules cannot be
    # distributed as executable public templates.
    if not registry.enabled(ref):raise ValidationError("Public template depends on unavailable modules")
    return spec


class CatalogClient:
    def __init__(self,fetch=fetch_official):
        self.fetch=fetch
        self.entries=None

    def refresh(self):
        # Explicit check only; the previous snapshot survives a failed check.
        candidate=parse_index(decode_document(self.fetch("index.json",MAX_INDEX),MAX_INDEX))
        self.entries=candidate
        return sorted(candidate.values(),key=lambda e:(e.dcc,e.module_id,e.version),reverse=True)

    def updates(self,installed):
        if self.entries is None:raise ValidationError("Check the catalog explicitly first")
        latest={}
        for raw in installed:
            spec=Composite.parse(raw);ref=spec.ref
            if ref.startswith("local."):continue
            ident,version=_ref(ref)
            if ident not in latest or version>latest[ident][0]:
                latest[ident]=(version,ref)
        result=[]
        for ident,(version,ref) in latest.items():
            choices=[e for e in self.entries.values() if e.module_id==ident and e.version>version]
            if choices:
                result.append({"installed":ref,"available":max(choices,key=lambda e:e.version).ref})
        return sorted(result,key=lambda item:item["installed"])

    def install(self,ref,library):
        """Install an exact version and locked closure in one local transaction.

        Existing immutable versions stay in the library; no active workflow is
        changed. The library performs a compare-and-swap under a local lock.
        """
        if self.entries is None:raise ValidationError("Check the catalog explicitly first")
        if ref not in self.entries:raise ValidationError("Module version is absent from the catalog")
        current=library.load()
        existing=Registry(current)
        fetched={};checked=set();active=set()
        def visit(target,depth):
            if target in active or depth>8:raise ValidationError("Module dependency cycle/depth limit")
            if target in checked:return
            entry=self.entries.get(target)
            if entry is None:raise ValidationError("Public dependency is missing from the catalog")
            if len(checked)+len(active)>=MAX_COMPOSITES:raise ValidationError("Module dependency limit")
            active.add(target)
            if target in existing.composites:
                spec=existing.get(target)
                if spec.sha256!=entry.sha256:raise ValidationError("Existing immutable module digest conflict")
            else:
                raw=decode_document(self.fetch(relative_manifest(target),MAX_MANIFEST),MAX_MANIFEST)
                spec=Composite.parse(raw)
                if spec.ref!=target or spec.sha256!=entry.sha256:
                    raise ValidationError("Downloaded module reference or digest mismatch")
                fetched[target]=raw
            deps=spec.raw["dependencies"]
            if not isinstance(deps,list) or any(not isinstance(d,dict) or set(d)!={"ref","sha256"} or not isinstance(d["ref"],str) or not isinstance(d["sha256"],str) or not HASH.fullmatch(d["sha256"]) for d in deps):
                raise ValidationError("Invalid dependency lock")
            for dep in deps:
                dref=dep["ref"]
                if dref.startswith("builtin."):
                    if existing.get(dref).sha256!=dep["sha256"]:
                        raise ValidationError("Installed trusted executor version is incompatible")
                else:
                    e=self.entries.get(dref)
                    if not e or e.sha256!=dep["sha256"]:raise ValidationError("Public dependency digest mismatch")
                    visit(dref,depth+1)
            active.remove(target);checked.add(target)
        visit(ref,0)
        merged=current+list(fetched.values())
        registry=Registry(merged)
        for target in checked:validate_public_template(registry,target,self.entries[target])
        if fetched:library.save(merged)
        return merged


def upgrade_instance(workflow,instance_id,target_ref,installed):
    """Explicit upgrade of ONE top-level instance, never mutate pinned flows.

    Interface or DCC/capability changes require adding/configuring a new module
    manually. The caller must preview the resulting workflow before execution.
    """
    wf=Workflow.parse(workflow.document() if isinstance(workflow,Workflow) else workflow)
    merged={}
    for raw in list(wf.composites)+list(installed):
        comp=Composite.parse(raw)
        if comp.ref in merged and merged[comp.ref]["sha256"]!=comp.sha256:
            raise ValidationError("Immutable module digest conflict")
        merged[comp.ref]=comp.raw
    reg=Registry(list(merged.values()))
    old=next((step for step in wf.steps if step.id==instance_id),None)
    if old is None:raise ValidationError("Selected module instance does not exist")
    if target_ref not in {Composite.parse(raw).ref for raw in installed}:
        raise ValidationError("Install this module version first")
    new=reg.get(target_ref);previous=reg.get(old.ref)
    oid,ov=_ref(old.ref);nid,nv=_ref(target_ref)
    if oid!=nid or nv<=ov:raise ValidationError("Select a newer version of the same module")
    if not isinstance(previous,Composite) or not isinstance(new,Composite) or previous.graph or new.graph:
        raise ValidationError("Only declarative composite module versions can be upgraded")
    if {p.key:p.kind for p in previous.parameters}!={p.key:p.kind for p in new.parameters}:
        raise ValidationError("Module parameter interface changed; add the new version and bind parameters manually")
    if reg.dcc_tags(old.ref)!=reg.dcc_tags(target_ref) or set(new.capabilities)-set(previous.capabilities):
        raise ValidationError("Module DCC or capability permissions changed; review and add manually")
    replacement=reg.normalize(ModuleInstance(old.id,target_ref,copy.deepcopy(old.params)))
    steps=[replacement if step.id==instance_id else step for step in wf.steps]
    return Workflow.parse(dict(schema=1,name=wf.name,steps=[step.document() for step in steps],composites=reg.manifests_for(steps)))


SHARE_ROOT="https://github.com/zgy-team/Zgy_Export_Workbench/blob/main/registry/"
def share_link(entry):
    if not isinstance(entry,Entry):raise ValidationError("Select reviewed catalog entry")
    return SHARE_ROOT+relative_manifest(entry.ref)+"?sha256="+entry.sha256

def parse_share_link(link):
    from urllib.parse import urlsplit
    if not isinstance(link,str) or len(link)>512:raise ValidationError("Invalid share link")
    url=urlsplit(link)
    root=urlsplit(SHARE_ROOT)
    if url.scheme!=root.scheme or url.netloc!=root.netloc or not url.path.startswith(root.path) or url.fragment:
        raise ValidationError("Only the official GitHub registry share links are supported")
    rel=url.path[len(root.path):];parts=rel.split("/")
    if len(parts)!=3 or parts[0]!="modules" or not parts[2].endswith(".json"):raise ValidationError("Invalid share path")
    ref=parts[1]+"@"+parts[2][:-5]
    if relative_manifest(ref)!=rel or not url.query.startswith("sha256=") or not HASH.fullmatch(url.query[7:]):
        raise ValidationError("Share link must contain exact version and digest")
    return ref,url.query[7:]

def install_share_link(client,link,library,host=None):
    ref,sha=parse_share_link(link)
    if client.entries is None:client.refresh()
    entry=client.entries.get(ref)
    if entry is None or entry.sha256!=sha:raise ValidationError("Share link is not in the reviewed catalog or digest changed")
    if host is not None and (host not in ("maya","blender") or entry.dcc not in (host,"common")):raise ValidationError("Module belongs to another DCC")
    return client.install(ref,library)

def prepare_graph_submission(registry,ref,public_ref,author,name,description="",license_id=None):
    """Return public PR draft, never uploads or approves a template."""
    from .model import GRAPH_LICENSES
    if license_id not in GRAPH_LICENSES:raise ValidationError("Choose an explicit public template license")
    _ref(public_ref);metadata_text(author,100);metadata_text(name,100);metadata_text(description,1000,True)
    spec=registry.get(ref)
    if not isinstance(spec,Composite) or not spec.graph:raise ValidationError("Select a graph module")
    raw=copy.deepcopy(spec.raw)
    if any(d["ref"].startswith("local.") for d in raw["dependencies"]):
        raise ValidationError("Publish local dependencies separately and pin their reviewed versions first")
    ident,version=public_ref.rsplit("@",1)
    raw.update(module_id=ident,version=version,visibility="public",author=author,name=name,description=description,license=license_id)
    from .catalog import digest
    raw["sha256"]=digest({k:v for k,v in raw.items() if k!="sha256"})
    deps=registry.manifests_for(spec.steps)
    public_registry=Registry(deps+[raw])
    entry=Entry(public_ref,raw["sha256"],name,description,author,_scope(public_registry,public_ref))
    validate_public_template(public_registry,public_ref,entry)
    return raw,entry
