"""Pure bounded work-copy model for a verified immutable template snapshot.

Only reviewed direct primitive defaults can be overridden. The candidate
manifest is transient validation data, never a new installed/published
module version, executable workflow or replacement for the source snapshot.
"""
import copy
import hashlib
import re

from workflow_studio.catalog import ModuleSpec, canonical, digest
from workflow_studio.graph import GraphWorkflow, GraphNode
from workflow_studio.graph_composite import _private, project_composite
from workflow_studio.host_context import require_host
from workflow_studio.model import Registry, ModuleInstance, ValidationError
from workflow_studio.runtime.task_profile import MAX_DOCUMENT, _bytes
from .template_draft import restore_template_draft

MAX_WORK_OVERRIDES = 384
MAX_WORK_HISTORY = 40
MAX_WORK_BYTES = MAX_DOCUMENT
_GENERATION = re.compile(r"[a-f0-9]{32}\Z")
_STATE_FIELDS = {"schema", "base", "generation", "overrides", "undo", "redo"}
_SET_FIELDS = {"kind", "stepId", "field", "value"}

# Deliberately pinned, same-host primitives only. Future built-in versions
# cannot inherit permission by name. No path/options/formal/module edits.
_EXPORT_ZIP = {
    "builtin.maya.export.abc@1.0.0": "95083ea9e68dbe81119ac97a349e29f0db5b46caaed459b9c6a58d96fba69650",
    "builtin.blender.export.abc@1.0.0": "bf441202e4af11d453986f1d12f37448b545a4e2d9dc0646798e8278d5c680d9",
    "builtin.blender.export.fbx@1.0.0": "4802e592069a2ebbab8f1be3866366134c9fcd77e1f73d8ee67f0b8250e851ef",
    "builtin.maya.export.hair-fbx@1.0.0": "45200ef83c4294f53fcdd07e1cf2252bfa3f6f26f129d43eff46941f49df0907",
    "builtin.maya.export.csv@1.0.0": "9bac02f588d46e848acf839ce3ddf93e185e973e951adf37ebd342f3278f7363",
    "builtin.maya.export.fbx@1.0.0": "ea224a03d6d1763967f52fcedb066b9e285ecc8ee4028231323811ad4bd4edb8",
    "builtin.maya.export.selection-fbx@1.0.0": "94996943c8cb22d27e3ac914bed2a0a9eb5f78ee2854089994ff1db8f58d9099",
}
_CAMERA = {
    "builtin.maya.capture.camera-preview@1.0.0": "f3a9b10ab0c90a49a72855a422ce5737baa4aece46f63a424db0d24b2252f6c1",
    "builtin.blender.capture.camera-preview@1.0.0": "799b39a56813c448e73159e3675cb0e298131b97cf0ab21867e7e89ac6136c66",
}
_CAMERA_FIELDS = {"width": (64, 1920), "height": (64, 1080), "fps": (0, 240)}


def _value_ok(row, value):
    if row["kind"] == "boolean":
        return type(value) is bool
    return (type(value) is int and row["min"] <= value <= row["max"]
            and (not row["even"] or value % 2 == 0))


def _same(a, b):
    return type(a) is type(b) and a == b


def _key(row):
    return row["stepId"], row["field"]


def bounded_work_bytes(value):
    try:
        return _bytes(value)
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise ValidationError("Template working draft exceeds its JSON/size limit") from exc


class TemplateDraftWork:
    """The read-only frozen source plus a narrowly scoped editing contract."""

    def __init__(self, entry, snapshot_bytes):
        # The independently verified committed index is the authority, not
        # any client state/override or the JSON envelope's own origin.
        if (type(entry) is not dict or set(entry) != {"id", "origin", "snapshot_sha256", "size", "label"}
                or type(snapshot_bytes) is not bytes
                or len(snapshot_bytes) != entry["size"]
                or hashlib.sha256(snapshot_bytes).hexdigest() != entry["snapshot_sha256"]
                or hashlib.sha256(canonical(entry["origin"])).hexdigest() != entry["id"]):
            raise ValidationError("Invalid working draft snapshot authority")
        envelope = restore_template_draft(snapshot_bytes, entry["origin"])
        if envelope["definition"]["name"] != entry["label"]:
            raise ValidationError("Working draft snapshot label differs")
        self.base = dict(id=entry["id"], snapshot_sha256=entry["snapshot_sha256"])
        self.host = entry["origin"]["host"]
        self.ref = entry["origin"]["ref"]
        self.definition = envelope["definition"]
        self.dependencies = envelope["dependencies"]
        registry = Registry([self.definition] + self.dependencies)
        selected, children = project_composite(registry, ModuleInstance("template", self.ref, {}))
        actual = {child.id: child for child in children}
        pins = {dep["ref"]:dep["sha256"] for dep in selected.raw["dependencies"]}
        bound = {(b["step_id"], b["field"]) for b in selected.raw["bindings"]}
        eligible = []
        self.primitives = {}
        self._primitive_defaults = {}
        self._validated_candidates = set()
        for raw_step in selected.raw["steps"]:
            ident, ref = raw_step["id"], raw_step["ref"]
            pin = _EXPORT_ZIP.get(ref, _CAMERA.get(ref))
            if pin is None:
                continue
            spec = registry.get(ref)
            if (not isinstance(spec, ModuleSpec) or spec.sha256 != pin or pins.get(ref) != pin
                    or tuple(spec.hosts) != (self.host,) or not registry.visible(ref) or not registry.enabled(ref)):
                continue
            params = actual[ident].params
            if ref in _CAMERA:
                if type(params.get("mp4")) is not bool:
                    raise ValidationError("Invalid effective camera MP4 default")
                effective_mp4 = params["mp4"]
                fields = {field: ("integer", bounds[0], bounds[1], effective_mp4 and field in ("width", "height"))
                          for field,bounds in _CAMERA_FIELDS.items()}
            else:
                effective_mp4 = None
                fields = {"zip": ("boolean", None, None, False)}
            self.primitives[ident] = (ref, fields, effective_mp4)
            self._primitive_defaults[ident] = {field:params.get(field) for field in fields}
            declarations = {p.key:p for p in spec.parameters}
            for field, (kind, minimum, maximum, even) in fields.items():
                p = declarations.get(field)
                if p is None or p.kind != kind or _private(p) or (ident,field) in bound or field not in raw_step["params"]:
                    continue
                base = raw_step["params"][field]
                row = dict(stepId=ident, ref=ref, field=field, kind=kind, baseValue=base,
                           min=minimum, max=maximum, even=even)
                if not _same(base,params.get(field)) or not _value_ok(row,base):
                    raise ValidationError("Unconfirmed or invalid primitive template default")
                eligible.append(row)
        self.eligible = sorted(eligible,key=_key)
        if len(self.eligible)>MAX_WORK_OVERRIDES:
            raise ValidationError("Too many editable template defaults")
        self._fields = {_key(row):row for row in self.eligible}
        # Validate the frozen primitive defaults, including bound camera fields.
        # Malformed originals are still inspectable in the immutable .118 view.
        self._check_candidate([])

    def _check_candidate(self, overrides):
        # A request-scoped proof only. Identical immutable base and override
        # bytes in the same request need not rebuild Registry repeatedly.
        signature=canonical(overrides)
        if signature in self._validated_candidates:
            return
        raw = copy.deepcopy(self.definition)
        steps = {s["id"]:s for s in raw["steps"]}
        for op in overrides:
            steps[op["stepId"]]["params"][op["field"]] = op["value"]
        # This rehash exists only for Registry's transient candidate validation.
        # It is never exported, installed or substituted for the immutable ref.
        raw["sha256"] = digest({k:v for k,v in raw.items() if k!="sha256"})
        registry = Registry([raw] + self.dependencies)
        instance = registry.normalize(ModuleInstance("template",self.ref,{}))
        try:
            require_host(GraphWorkflow("Template working validation",(GraphNode(instance,0,0),),(),
                                      tuple([raw]+self.dependencies)),self.host)
        except ValueError as exc:
            raise ValidationError("Working template defaults are not valid for this DCC") from exc
        _, children = project_composite(registry,instance)
        actual = {child.id:child for child in children}
        for ident,(ref,fields,effective_mp4) in self.primitives.items():
            child = actual.get(ident)
            if child is None or child.ref != ref:
                raise ValidationError("Working template primitive identity changed")
            if effective_mp4 is not None and not _same(child.params.get("mp4"),effective_mp4):
                raise ValidationError("Working template MP4 default changed")
            for field,(kind,minimum,maximum,even) in fields.items():
                if not _value_ok(dict(kind=kind,min=minimum,max=maximum,even=even),child.params.get(field)):
                    raise ValidationError("Working template primitive default is outside its allowed range")
        for op in overrides:
            if not _same(actual[op["stepId"]].params.get(op["field"]),op["value"]):
                raise ValidationError("Working template override is not the effective primitive default")
        self._validated_candidates.add(signature)

    def _check_history_projection(self, overrides):
        # Every row has been admitted against the fixed direct unbound field
        # contract. Apply it to original effective primitive defaults and
        # check the combined range/parity of the whole history state. This
        # cannot change refs/bindings/formals/host. The current or selected
        # undo/redo state additionally gets full Registry/host projection.
        values={ident:dict(fields) for ident,fields in self._primitive_defaults.items()}
        for op in overrides:
            values[op["stepId"]][op["field"]]=op["value"]
        for ident,(_,fields,mp4) in self.primitives.items():
            for field,(kind,minimum,maximum,even) in fields.items():
                if not _value_ok(dict(kind=kind,min=minimum,max=maximum,even=even),values[ident][field]):
                    raise ValidationError("Historical template default is outside its allowed range")
            if mp4 is True and (values[ident]["width"]%2 or values[ident]["height"]%2):
                raise ValidationError("Historical MP4 defaults require even dimensions")

    def _set_row(self, value):
        if (type(value) is not dict or set(value) != _SET_FIELDS or value["kind"] != "set-step-default"
                or type(value["stepId"]) is not str or type(value["field"]) is not str):
            raise ValidationError("Invalid template default operation")
        row = self._fields.get(_key(value))
        if row is None or not _value_ok(row,value["value"]):
            raise ValidationError("Template step default is not editable or outside its allowed range")
        return row

    def _validate_overrides(self, rows, already_validated):
        if type(rows) is not list or len(rows)>MAX_WORK_OVERRIDES:
            raise ValidationError("Invalid template default override list")
        previous = None
        for op in rows:
            row = self._set_row(op)
            key = _key(op)
            if (previous is not None and key<=previous) or _same(op["value"],row["baseValue"]):
                raise ValidationError("Overrides must be canonical unique non-base values")
            previous = key
        signature = canonical(rows)
        if signature not in already_validated:
            self._check_history_projection(rows)
            already_validated.add(signature)

    def validate(self, value):
        if (type(value) is not dict or set(value) != _STATE_FIELDS
                or type(value["schema"]) is not int or value["schema"] != 1
                or type(value["base"]) is not dict or value["base"] != self.base
                or type(value["generation"]) is not str or not _GENERATION.fullmatch(value["generation"])
                or type(value["undo"]) is not list or type(value["redo"]) is not list
                or len(value["undo"])+len(value["redo"])>MAX_WORK_HISTORY):
            raise ValidationError("Invalid working template draft state")
        bounded_work_bytes(value)
        timeline=value["undo"]+[value["overrides"]]+list(reversed(value["redo"]))
        checked={canonical([])}
        for i,rows in enumerate(timeline):
            self._validate_overrides(rows,checked)
            if i and rows==timeline[i-1]:
                raise ValidationError("Adjacent working history states must differ")
        self._check_candidate(value["overrides"])
        return copy.deepcopy(value)

    def transition(self, state, operation):
        """Return changed override/history payload, or None for same-value."""
        current=copy.deepcopy(state["overrides"]) if state is not None else []
        undo=copy.deepcopy(state["undo"]) if state is not None else []
        redo=copy.deepcopy(state["redo"]) if state is not None else []
        if type(operation) is not dict or type(operation.get("kind")) is not str:
            raise ValidationError("Invalid working template operation")
        kind=operation["kind"]
        if kind=="set-step-default":
            row=self._set_row(operation)
            mapped={_key(op):op for op in current}
            key=_key(operation)
            old=mapped[key]["value"] if key in mapped else row["baseValue"]
            if _same(old,operation["value"]):
                return None
            if _same(operation["value"],row["baseValue"]):
                mapped.pop(key,None)
            else:
                mapped[key]=dict(kind="set-step-default",stepId=key[0],field=key[1],value=operation["value"])
            updated=[mapped[key] for key in sorted(mapped)]
            self._check_candidate(updated)
            undo=(undo+[current])[-MAX_WORK_HISTORY:]
            redo=[]
        elif kind in ("undo","redo") and set(operation)=={"kind"}:
            source,destination=(undo,redo) if kind=="undo" else (redo,undo)
            if not source:
                raise ValidationError("No working template history in this direction")
            updated=source.pop()
            self._check_candidate(updated)
            destination.append(current)
        else:
            raise ValidationError("Unsupported working template operation")
        return dict(overrides=updated,undo=undo,redo=redo)

    def document(self, payload, generation):
        value=dict(schema=1,base=copy.deepcopy(self.base),generation=generation,**payload)
        return self.validate(value)
