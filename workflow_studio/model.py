"""Immutable module references, JSON workflow/composite validation and expansion."""
from dataclasses import dataclass
import copy
import math
import re
import uuid
from workflow_studio.runtime.model import ValidationError, read_document
from workflow_studio.runtime.task_profile import host_specs
from .catalog import MODULE_KINDS, ParameterSpec, ModuleSpec, builtins, digest, COMMON_IDS, legacy_spec

MAX_STEPS=128
MAX_DEPTH=8
MAX_COMPOSITES=64
REF=re.compile(r"[a-z][a-z0-9.-]{0,90}@(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
INSTANCE_ID=re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
PARAM_KEY=re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
HASH=re.compile(r"[0-9a-f]{64}\Z")
GRAPH_FIELDS={"edges","inputs","outputs","license"}
GRAPH_LICENSES=("AGPL-3.0-only","Apache-2.0","MIT","CC-BY-4.0","CC0-1.0")
MANIFEST_KEYS={"schema","module_id","version","name","description","author","visibility",
               "capabilities","dependencies","parameters","bindings","steps","sha256"}


def _text(value,name,limit,blank=False):
    if not isinstance(value,str) or len(value)>limit or "\x00" in value or (not blank and not value.strip()):
        raise ValidationError("无效 "+name)
    return value


def _kind_valid(kind,value):
    if kind=="host":
        return isinstance(value,str) and value in host_specs()
    if kind in ("source","directory","string"):
        return isinstance(value,str) and "\x00" not in value and "\n" not in value and "\r" not in value
    if kind=="strings":
        return isinstance(value,list) and all(isinstance(s,str) and s.strip() and "\x00" not in s and "\n" not in s and "\r" not in s for s in value)
    if kind=="frames":
        return value is None or (isinstance(value,list) and len(value)==2 and all(type(v)is int and abs(v)<=1000000 for v in value))
    if kind=="boolean":
        return type(value)is bool
    if kind=="options":
        return isinstance(value,dict) and all(isinstance(k,str) for k in value)
    if kind=="integer":
        return type(value)is int and abs(value)<=1000000
    if kind=="number":
        return type(value) in (int,float) and abs(value)<=1000000 and math.isfinite(value)
    return False


@dataclass(frozen=True)
class ModuleInstance:
    id: str
    ref: str
    params: dict

    @classmethod
    def parse(cls,raw):
        if not isinstance(raw,dict) or set(raw)!={"id","ref","params"}:
            raise ValidationError("模块实例必须包含 id/ref/params")
        if not isinstance(raw["id"],str) or not INSTANCE_ID.fullmatch(raw["id"]):
            raise ValidationError("无效模块实例 ID")
        if not isinstance(raw["ref"],str) or not REF.fullmatch(raw["ref"]):
            raise ValidationError("无效不可变模块引用")
        if not isinstance(raw["params"],dict):
            raise ValidationError("模块参数须为对象")
        return cls(raw["id"],raw["ref"],copy.deepcopy(raw["params"]))

    def document(self):
        return dict(id=self.id,ref=self.ref,params=copy.deepcopy(self.params))


def _steps(raw,allow_empty=False):
    if not isinstance(raw,list) or len(raw)>MAX_STEPS or (not raw and not allow_empty):
        raise ValidationError("无效模块步骤数量")
    steps=tuple(ModuleInstance.parse(row) for row in raw)
    if len({step.id for step in steps})!=len(steps):
        raise ValidationError("模块实例 ID 重复")
    return steps


def _strings(raw,name):
    if not isinstance(raw,list) or any(not isinstance(x,str) or not x for x in raw) or len(raw)!=len(set(raw)):
        raise ValidationError("无效 "+name)
    return tuple(raw)


@dataclass(frozen=True)
class Composite:
    raw: dict
    steps: tuple
    parameters: tuple

    @property
    def graph(self):return self.raw["schema"]==2

    @property
    def ref(self):
        return self.raw["module_id"]+"@"+self.raw["version"]

    @property
    def sha256(self):
        return self.raw["sha256"]

    @property
    def label(self):
        return self.raw["name"]

    @property
    def category(self):
        return "组合"

    @property
    def description(self):
        return self.raw["description"]

    @property
    def capabilities(self):
        return tuple(self.raw["capabilities"])

    def defaults(self):
        return {p.key:copy.deepcopy(p.default) for p in self.parameters}

    @classmethod
    def parse(cls,raw):
        if (not isinstance(raw,dict) or type(raw.get("schema")) is not int or raw["schema"] not in (1,2) or
                set(raw)!=(MANIFEST_KEYS if raw["schema"]==1 else MANIFEST_KEYS|GRAPH_FIELDS)):
            raise ValidationError("组合模块清单 schema 不兼容")
        ref=_text(raw["module_id"],"模块ID",90)+"@"+_text(raw["version"],"版本",32)
        if not REF.fullmatch(ref) or ref.startswith("builtin."):
            raise ValidationError("组合模块ID或版本无效")
        for key,limit,blank in (("name",100,False),("description",1000,True),("author",100,True)):
            _text(raw[key],key,limit,blank)
        if raw["visibility"] not in ("private","unlisted","public"):
            raise ValidationError("组合模块可见性无效")
        if raw["schema"]==2:
            license_id=raw["license"]
            if not isinstance(license_id,str) or (license_id not in GRAPH_LICENSES and license_id!="UNLICENSED"):
                raise ValidationError("Unknown graph template license")
            if raw["visibility"]=="public" and license_id not in GRAPH_LICENSES:
                raise ValidationError("Public graph templates must declare an explicit license")
        _strings(raw["capabilities"],"模块能力")
        if not isinstance(raw["sha256"],str) or not HASH.fullmatch(raw["sha256"]) or digest({k:v for k,v in raw.items() if k!="sha256"})!=raw["sha256"]:
            raise ValidationError("组合模块清单摘要不匹配")
        steps=_steps(raw["steps"])
        if not isinstance(raw["parameters"],list) or len(raw["parameters"])>MAX_STEPS:
            raise ValidationError("组合参数定义无效")
        params=[]
        for spec in raw["parameters"]:
            if not isinstance(spec,dict) or set(spec)!={"key","kind","label","default","description","parameterize"}:
                raise ValidationError("组合参数 schema 无效")
            if (not isinstance(spec["key"],str) or not PARAM_KEY.fullmatch(spec["key"]) or spec["kind"] not in MODULE_KINDS
                    or type(spec["parameterize"]) is not bool or not _kind_valid(spec["kind"],spec["default"])):
                raise ValidationError("组合参数类型或默认值无效")
            _text(spec["label"],"参数名称",150);_text(spec["description"],"参数说明",500,True)
            params.append(ParameterSpec(**copy.deepcopy(spec)))
        if len({p.key for p in params})!=len(params):
            raise ValidationError("组合参数重复")
        return cls(copy.deepcopy(raw),steps,tuple(params))


class Registry:
    def __init__(self,composites=(),*,_authoring_extra=0):
        self.entries=builtins()
        self.composites={}
        if type(_authoring_extra) is not int or not 0<=_authoring_extra<=MAX_COMPOSITES or len(composites)>MAX_COMPOSITES+_authoring_extra:
            raise ValidationError("组合模块数量超限")
        for raw in composites:
            comp=Composite.parse(raw)
            if comp.ref in self.entries:
                raise ValidationError("模块引用重复: "+comp.ref)
            self.entries[comp.ref]=comp
            self.composites[comp.ref]=comp
        for comp in self.composites.values():
            self._validate_composite(comp)
        for comp in self.composites.values():
            self.enabled(comp.ref)

    def get(self,ref):
        if ref not in self.entries:
            raise ValidationError("缺少已固定的模块: "+str(ref))
        return self.entries[ref]

    def instance(self,ref):
        spec=self.get(ref)
        return ModuleInstance("n_"+uuid.uuid4().hex,ref,spec.defaults())

    def dcc_tags(self,ref,stack=(),budget=None):
        """Display real host dependencies, not speculative portability."""
        if budget is None:budget=[MAX_STEPS*(MAX_DEPTH+1)+1]
        budget[0]-=1
        if budget[0]<0:raise ValidationError("Expanded module visit limit")
        if ref in stack or len(stack)>MAX_DEPTH:
            raise ValidationError("组合模块递归循环或深度超限")
        spec=self.get(ref)
        if isinstance(spec,ModuleSpec):
            return {"common"} if spec.module_id in COMMON_IDS else set(spec.hosts)
        result=set()
        for step in spec.steps:result.update(self.dcc_tags(step.ref,stack+(ref,),budget))
        if len(result)>1:result.discard("common")
        return result or {"common"}

    def dcc_label(self,ref):
        tags=self.dcc_tags(ref)
        label="通用" if tags=={"common"} else "Maya" if tags=={"maya"} else "Blender" if tags=={"blender"} else "多宿主"
        if legacy_spec(self.get(ref)):
            label+=" · 旧版"
        return label

    def visible(self,ref):
        spec=self.get(ref)
        if legacy_spec(spec):return False
        if isinstance(spec,ModuleSpec) and not spec.implemented:
            # Preserve the old immutable manifest for reopening pinned workflows,
            # but do not advertise a superseded planned module in the library.
            if any(isinstance(other,ModuleSpec) and other.module_id==spec.module_id and other.implemented for other in self.entries.values()):
                return False
        return True

    def normalize(self,instance):
        spec=self.get(instance.ref)
        params={p.key:p for p in spec.parameters}
        if set(instance.params)-set(params):
            raise ValidationError("模块存在未知参数: "+spec.label)
        values=spec.defaults()
        values.update(copy.deepcopy(instance.params))
        for key,value in values.items():
            if not _kind_valid(params[key].kind,value):
                raise ValidationError("无效模块参数: "+params[key].label)
        if isinstance(spec,ModuleSpec) and spec.executor=="context.scene" and values.get("host") not in spec.hosts:
            raise ValidationError("场景模块与指定 DCC 不一致")
        return ModuleInstance(instance.id,instance.ref,values)

    def _validate_composite(self,comp):
        raw=comp.raw
        deps=raw["dependencies"]
        if not isinstance(deps,list) or any(not isinstance(d,dict) or set(d)!={"ref","sha256"} for d in deps):
            raise ValidationError("组合依赖无效")
        mapping={}
        for dep in deps:
            ref=dep["ref"]
            if not isinstance(ref,str) or ref in mapping or self.get(ref).sha256!=dep["sha256"]:
                raise ValidationError("组合依赖不存在或摘要不匹配")
            mapping[ref]=dep["sha256"]
        if set(mapping)!={step.ref for step in comp.steps}:
            raise ValidationError("组合依赖必须与直接步骤完全一致")
        expected_caps=set()
        for step in comp.steps:
            self.normalize(step)
            expected_caps.update(self.get(step.ref).capabilities)
        if set(comp.capabilities)!=expected_caps:
            raise ValidationError("组合能力声明与依赖不一致")
        bindings=raw["bindings"]
        if not isinstance(bindings,list) or len(bindings)>MAX_STEPS*8:
            raise ValidationError("组合参数绑定无效")
        formal={p.key:p for p in comp.parameters}
        steps={step.id:step for step in comp.steps}
        covered=set();bound=set()
        for binding in bindings:
            if not isinstance(binding,dict) or set(binding)!={"parameter","step_id","field"}:
                raise ValidationError("组合字段绑定格式无效")
            key,step_id,field=(binding[k] for k in ("parameter","step_id","field"))
            if not all(isinstance(x,str) for x in (key,step_id,field)) or key not in formal or step_id not in steps or (step_id,field) in bound:
                raise ValidationError("未知/重复的组合字段绑定")
            target={p.key:p for p in self.get(steps[step_id].ref).parameters}.get(field)
            if target is None or target.kind!=formal[key].kind:
                raise ValidationError("组合参数绑定类型不匹配")
            covered.add(key);bound.add((step_id,field))
        if comp.graph:
            from .graph_composite import validate_graph_manifest
            validate_graph_manifest(comp,self)
        elif any(isinstance(self.get(step.ref),Composite) and self.get(step.ref).graph for step in comp.steps):
            raise ValidationError("Graph composites require graph workflow")
        if covered!=set(formal):
            raise ValidationError("组合存在未使用的形式参数")

    def enabled(self,ref,stack=(),budget=None):
        if budget is None:budget=[MAX_STEPS*(MAX_DEPTH+1)+1]
        budget[0]-=1
        if budget[0]<0:raise ValidationError("Expanded module visit limit")
        if ref in stack or len(stack)>MAX_DEPTH:
            raise ValidationError("组合模块递归循环或深度超限")
        spec=self.get(ref)
        if isinstance(spec,ModuleSpec):
            return spec.implemented
        return all([self.enabled(step.ref,stack+(ref,),budget) for step in spec.steps])

    def manifests_for(self,steps):
        found={}
        def visit(ref,active):
            spec=self.get(ref)
            if isinstance(spec,Composite):
                if ref in active or len(active)>=MAX_DEPTH:
                    raise ValidationError("组合模块递归循环或深度超限")
                if ref in found:return
                for step in spec.steps:
                    visit(step.ref,active+(ref,))
                found[ref]=copy.deepcopy(spec.raw)
        for step in steps:
            visit(step.ref,())
        return list(found.values())


@dataclass(frozen=True)
class Workflow:
    name: str
    steps: tuple
    composites: tuple

    @classmethod
    def parse(cls,raw):
        if not isinstance(raw,dict) or set(raw)!={"schema","name","steps","composites"} or type(raw["schema"]) is not int or raw["schema"]!=1:
            raise ValidationError("工作流 schema 不兼容")
        name=_text(raw["name"],"工作流名称",100,True)
        steps=_steps(raw["steps"],allow_empty=True)
        if not isinstance(raw["composites"],list):
            raise ValidationError("组合定义必须为数组")
        registry=Registry(raw["composites"])
        normalized=tuple(registry.normalize(step) for step in steps)
        if any(isinstance(registry.get(step.ref),Composite) and registry.get(step.ref).graph for step in normalized):
            raise ValidationError("Graph composites require graph workflow")
        for ref in registry.composites:
            registry.enabled(ref)
        tuple(expand(normalized,registry))
        return cls(name,normalized,tuple(copy.deepcopy(raw["composites"])))

    def document(self):
        return dict(schema=1,name=self.name,steps=[s.document() for s in self.steps],composites=copy.deepcopy(list(self.composites)))


def load_workflow(path):
    return Workflow.parse(read_document(path))


@dataclass(frozen=True)
class Expanded:
    path: tuple
    instance: ModuleInstance


def expand(steps,registry):
    count=0
    def visit(instance,path,stack):
        nonlocal count
        instance=registry.normalize(instance)
        spec=registry.get(instance.ref)
        if isinstance(spec,ModuleSpec):
            count+=1
            if count>MAX_STEPS:
                raise ValidationError("组合展开步骤数量超限")
            yield Expanded(path,instance)
            return
        if instance.ref in stack or len(stack)>=MAX_DEPTH:
            raise ValidationError("组合模块递归循环或深度超限")
        mapped={step.id:step.document() for step in spec.steps}
        for binding in spec.raw["bindings"]:
            mapped[binding["step_id"]]["params"][binding["field"]]=copy.deepcopy(instance.params[binding["parameter"]])
        for child in spec.steps:
            nested=ModuleInstance.parse(mapped[child.id])
            yield from visit(nested,path+(nested.id,),stack+(instance.ref,))
    for step in steps:
        yield from visit(step,(step.id,),())


def compose(steps,registry,name,description="",author=""):
    """Create private manifest; portable values become formal parameters."""
    if not steps:
        raise ValidationError("请选择需要封装的步骤")
    name=_text(name,"组合名称",100)
    steps=tuple(registry.normalize(step) for step in steps)
    parameters=[];bindings=[];children=[];dependencies={};caps=set()
    for idx,step in enumerate(steps,1):
        spec=registry.get(step.ref)
        dependencies[spec.ref]=spec.sha256
        caps.update(spec.capabilities)
        child=step.document()
        for p in spec.parameters:
            if not p.parameterize:continue
            key="s%d_%s"%(idx,p.key)
            if len(key)>64:key="s%d_%s"%(idx,digest(p.key)[:32])
            parameters.append(dict(key=key,kind=p.kind,label="%s / %s"%(spec.label,p.label),
                                   default=copy.deepcopy(p.default),description=p.description,parameterize=True))
            bindings.append(dict(parameter=key,step_id=step.id,field=p.key))
            child["params"][p.key]=copy.deepcopy(p.default)
        children.append(child)
    raw=dict(schema=1,module_id="local."+uuid.uuid4().hex,version="1.0.0",
             name=name,description=description,author=author,visibility="private",
             capabilities=sorted(caps),dependencies=[dict(ref=ref,sha256=hash_) for ref,hash_ in sorted(dependencies.items())],
             parameters=parameters,bindings=bindings,steps=children)
    raw["sha256"]=digest(raw)
    Registry(list(registry.composites[ref].raw for ref in registry.composites)+[raw])
    return raw
