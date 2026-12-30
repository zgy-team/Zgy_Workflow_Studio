
"""Strict, local-only read bridge data contract; no executable payloads."""
from dataclasses import dataclass,field
import hashlib,hmac,json,math,re,secrets,uuid

PROTOCOL=1
HOSTS=frozenset(("maya","blender"))
CAPABILITIES=("scene.snapshot","connection.ping")
REPORT_CAPABILITY="scene.report"
REPORT_CAPABILITIES=CAPABILITIES+(REPORT_CAPABILITY,)
TARGET_CAPABILITY="scene.target-check"
TARGET_CAPABILITIES=REPORT_CAPABILITIES+(TARGET_CAPABILITY,)
MAX_TARGET_CHECKS=128
MAX_TARGET_BYTES=32*1024
TARGET_FORMATS=frozenset(("fbx","obj-snapshot"))
TARGET_STATUSES=frozenset(("eligible","missing","hidden","unselectable","not_mesh"))
MAX_FRAME=128*1024
MAX_NAMES=256
MAX_NAME_BYTES=2048
MAX_SELECTION_BYTES=64*1024
_ID=re.compile(r"[0-9a-f]{32}\Z")
_MAC=re.compile(r"[0-9a-f]{64}\Z")
_CODE=re.compile(r"ZGY1-([1-9][0-9]{0,4})-([A-Za-z0-9_-]{43})\Z")
_ERRORS={"bad_request","protocol","session","duplicate","busy","host_read","closed","scene_changed","report_limit"}

class BridgeError(RuntimeError):
    def __init__(self,code,message):
        self.code=code;super().__init__(message)

def _invalid(message="Invalid bridge message"):
    return BridgeError("bad_request",message)

def new_id():return uuid.uuid4().hex

def canonical(value):
    try:
        data=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf8")
    except (TypeError,ValueError,UnicodeError,RecursionError) as exc:raise _invalid() from exc
    if not 0<len(data)<=MAX_FRAME:raise _invalid("Bridge message size limit")
    return data

def _pairs(items):
    result={}
    for key,value in items:
        if key in result:raise _invalid("Duplicate JSON key")
        result[key]=value
    return result

def _integer(text):
    if len(text)>12:raise _invalid("Bridge integer size limit")
    return int(text)

def decode(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_FRAME:raise _invalid("Bridge message size limit")
    try:return json.loads(raw.decode("utf8"),object_pairs_hook=_pairs,parse_int=_integer,parse_constant=lambda _:(_ for _ in ()).throw(_invalid()))
    except (ValueError,UnicodeError,RecursionError) as exc:raise _invalid() from exc

def _shape(value,keys):
    if not isinstance(value,dict) or set(value)!=set(keys):raise _invalid("Bridge message fields invalid")
    return value

def _id(value):
    if not isinstance(value,str) or not _ID.fullmatch(value):raise _invalid("Bridge identifier invalid")
    return value

def _text(value,limit,empty=False):
    if not isinstance(value,str) or "\x00" in value or (not empty and not value):raise _invalid("Bridge text invalid")
    try:size=len(value.encode("utf8"))
    except UnicodeError as exc:raise _invalid("Bridge text invalid") from exc
    if size>limit:raise _invalid("Bridge text size limit")
    return value

def _num(value):
    if type(value) not in (int,float) or abs(value)>1e9 or not math.isfinite(value):raise _invalid("Bridge frame value invalid")
    return float(value)

@dataclass(frozen=True)
class Pairing:
    port:int
    secret:str=field(repr=False)
    def code(self):return "ZGY1-%d-%s"%(self.port,self.secret)
    @classmethod
    def parse(cls,text):
        match=_CODE.fullmatch(text.strip()) if isinstance(text,str) else None
        if not match or not 1<=int(match.group(1))<=65535:raise _invalid("Invalid local pairing code")
        return cls(int(match.group(1)),match.group(2))

def make_pairing(port):return Pairing(port,secrets.token_urlsafe(32))

def challenge():return secrets.token_hex(32)

def auth_wrap(secret,nonce,kind,body):
    if not isinstance(nonce,str) or not _MAC.fullmatch(nonce) or kind not in ("request","response"):raise _invalid()
    mac=hmac.new(secret.encode("ascii"),nonce.encode("ascii")+b"|"+kind.encode("ascii")+b"|"+canonical(body),hashlib.sha256).hexdigest()
    return {"body":body,"mac":mac}

def auth_unwrap(secret,nonce,kind,envelope):
    _shape(envelope,("body","mac"))
    supplied=envelope["mac"]
    if not isinstance(supplied,str) or not _MAC.fullmatch(supplied):raise BridgeError("auth","Local pairing authorization failed")
    if not hmac.compare_digest(supplied,auth_wrap(secret,nonce,kind,envelope["body"])["mac"]):
        raise BridgeError("auth","Local pairing authorization failed")
    return envelope["body"]

def request(request_id,op,session=None,binding=None,checks=None):
    value={"protocol":PROTOCOL,"request_id":request_id,"op":op,"session_id":session}
    if binding is not None:value["binding"]=binding
    if checks is not None:value["checks"]=checks
    return parse_request(value)

def parse_request(value):
    fields=("protocol","request_id","op","session_id")
    if isinstance(value,dict):
        if value.get("op")=="inspect":fields+=("binding",)
        elif value.get("op")=="check_targets":fields+=("binding","checks")
    _shape(value,fields)
    if type(value["protocol"]) is not int or value["protocol"]!=PROTOCOL:raise BridgeError("protocol","Bridge protocol mismatch")
    _id(value["request_id"])
    op=value["op"]
    if not isinstance(op,str) or op not in ("hello","ping","snapshot","inspect","check_targets"):raise _invalid("Unsupported read-only bridge operation")
    if op=="hello":
        if value["session_id"] is not None:raise _invalid("Hello must not reuse a session")
    else:_id(value["session_id"])
    if op in ("inspect","check_targets"):parse_report_binding(value["binding"])
    if op=="check_targets":parse_target_checks(value["checks"])
    return value

def success(request_id,session,result):
    return dict(protocol=PROTOCOL,request_id=request_id,session_id=session,ok=True,result=result,error=None)

def failure(request_id,session,code,message):
    if code not in _ERRORS:code="host_read"
    return dict(protocol=PROTOCOL,request_id=request_id,session_id=session,ok=False,result=None,error=dict(code=code,message=message))

def parse_response(value,request_id,session=None):
    _shape(value,("protocol","request_id","session_id","ok","result","error"))
    if type(value["protocol"]) is not int or value["protocol"]!=PROTOCOL:raise BridgeError("protocol","Bridge protocol mismatch")
    if value["request_id"]!=request_id or type(value["ok"]) is not bool:raise _invalid("Unexpected bridge response")
    if value["session_id"] is not None:_id(value["session_id"])
    if session is not None and value["session_id"]!=session:raise BridgeError("session","Bridge session expired; pair again")
    if not value["ok"]:
        if value["result"] is not None:raise _invalid()
        e=_shape(value["error"],("code","message"))
        if not isinstance(e["code"],str) or e["code"] not in _ERRORS:raise _invalid()
        raise BridgeError(e["code"],_text(e["message"],512))
    if value["error"] is not None or not isinstance(value["result"],dict):raise _invalid()
    return value

def parse_hello(value):
    _shape(value,("host","dcc_version","capabilities","endpoint_id"))
    if not isinstance(value["host"],str) or value["host"] not in HOSTS or value["capabilities"] not in (list(CAPABILITIES),list(REPORT_CAPABILITIES),list(TARGET_CAPABILITIES)):raise BridgeError("protocol","Unexpected host capabilities")
    if value["capabilities"]!=list(CAPABILITIES) and value["host"]!="blender":raise BridgeError("protocol","Unexpected host report capability")
    _text(value["dcc_version"],128);_id(value["endpoint_id"])
    return value

@dataclass(frozen=True)
class SceneSnapshot:
    scene_id:str
    name:str
    path:str
    dirty:object
    mode:str
    frame:float
    playback:tuple
    fps:float
    selection:tuple
    selection_count:int
    selection_truncated:bool
    @classmethod
    def parse(cls,value):
        _shape(value,("scene_id","name","path","dirty","mode","frame","playback","fps","selection","selection_count","selection_truncated"))
        _id(value["scene_id"]);_text(value["name"],1024);_text(value["path"],8192,True);_text(value["mode"],128)
        if value["dirty"] is not None and type(value["dirty"]) is not bool:raise _invalid()
        frame=_num(value["frame"]);fps=_num(value["fps"])
        playback=value["playback"]
        if not isinstance(playback,list) or len(playback)!=2:raise _invalid()
        playback=tuple(_num(v) for v in playback)
        if playback[0]>playback[1] or not 0<fps<=1000000:raise _invalid()
        selection=value["selection"]
        if not isinstance(selection,list) or len(selection)>MAX_NAMES:raise _invalid()
        for item in selection:_text(item,MAX_NAME_BYTES)
        if sum(len(item.encode("utf8")) for item in selection)>MAX_SELECTION_BYTES or len(set(selection))!=len(selection):raise _invalid()
        count=value["selection_count"];truncated=value["selection_truncated"]
        if type(count) is not int or not len(selection)<=count<=100000000 or type(truncated) is not bool or truncated!=(count>len(selection)):raise _invalid()
        return cls(value["scene_id"],value["name"],value["path"],value["dirty"],value["mode"],frame,playback,fps,tuple(selection),count,truncated)
    def document(self):
        return dict(scene_id=self.scene_id,name=self.name,path=self.path,dirty=self.dirty,mode=self.mode,frame=self.frame,
                    playback=list(self.playback),fps=self.fps,selection=list(self.selection),selection_count=self.selection_count,selection_truncated=self.selection_truncated)

def make_snapshot(scene_id,name,path,dirty,mode,frame,playback,fps,selected):
    """Preserve exact names. Omit oversized entries rather than abbreviating."""
    names=[];seen=set();count=0;total=0
    for item in selected:
        count+=1
        if len(names)>=MAX_NAMES:continue
        try:
            _text(item,MAX_NAME_BYTES);size=len(item.encode("utf8"))
        except BridgeError:continue
        if item in seen or total+size>MAX_SELECTION_BYTES:continue
        seen.add(item);names.append(item);total+=size
    return SceneSnapshot.parse(dict(scene_id=scene_id,name=name,path=path,dirty=dirty,mode=mode,frame=frame,
                playback=list(playback),fps=fps,selection=names,selection_count=count,selection_truncated=count>len(names)))


def snapshot_identity(snapshot):
    if not isinstance(snapshot,SceneSnapshot):raise _invalid("Expected a previously read scene snapshot")
    return hashlib.sha256(canonical(SceneSnapshot.parse(snapshot.document()).document())).hexdigest()


def report_binding(snapshot,host,endpoint_id):
    if not isinstance(snapshot,SceneSnapshot):raise _invalid("Expected a previously read scene snapshot")
    return parse_report_binding(dict(host=host,endpoint_id=endpoint_id,scene_id=snapshot.scene_id,
                                     snapshot_sha256=snapshot_identity(snapshot)))


def parse_report_binding(value):
    _shape(value,("host","endpoint_id","scene_id","snapshot_sha256"))
    if value["host"]!="blender":raise _invalid("Scene inspection capability is unavailable for this host")
    _id(value["endpoint_id"]);_id(value["scene_id"])
    if not isinstance(value["snapshot_sha256"],str) or not _MAC.fullmatch(value["snapshot_sha256"]):
        raise _invalid("Scene snapshot identity invalid")
    return value


def parse_scene_report(value,binding,snapshot=None):
    parse_report_binding(binding)
    _shape(value,("schema","host","endpoint_id","scene_id","snapshot_sha256",
                  "meshes","cameras","armatures","libraries","fps","playback"))
    if type(value["schema"]) is not int or value["schema"]!=1 or any(value[key]!=binding[key] for key in binding):
        raise _invalid("Scene report identity mismatch")
    for field in ("meshes","cameras","armatures","libraries"):
        if type(value[field]) is not int or not 0<=value[field]<=100000:
            raise _invalid("Scene report count invalid")
    fps=_num(value["fps"]);playback=value["playback"]
    if not isinstance(playback,list) or len(playback)!=2:raise _invalid("Scene report playback invalid")
    times=[_num(item) for item in playback]
    if times[0]>times[1] or not 0<fps<=1000000:raise _invalid("Scene report timing invalid")
    if snapshot is not None and (fps!=snapshot.fps or times!=list(snapshot.playback)):
        raise _invalid("Report timing differs from bound snapshot")
    return dict(value,fps=fps,playback=times)


def parse_target_checks(value):
    """Only fixed format and exact Blender object name; no path/operation payload."""
    if not isinstance(value,list) or not 1<=len(value)<=MAX_TARGET_CHECKS:
        raise _invalid("Target check count exceeds limit")
    seen=set();total=0
    for row in value:
        _shape(row,("format","name"))
        if not isinstance(row["format"],str) or row["format"] not in TARGET_FORMATS:
            raise _invalid("Unsupported target format")
        name=_text(row["name"],MAX_NAME_BYTES)
        if any(ord(c)<32 for c in name):raise _invalid("Invalid object name")
        total+=len(name.encode("utf8"))
        key=(row["format"],name)
        if key in seen:raise _invalid("Duplicate target check")
        seen.add(key)
    if total>MAX_TARGET_BYTES:raise _invalid("Target check names exceed byte limit")
    return value

def parse_target_report(value,binding,checks):
    parse_report_binding(binding);parse_target_checks(checks)
    _shape(value,("schema","host","endpoint_id","scene_id","snapshot_sha256","checks"))
    if type(value["schema"]) is not int or value["schema"]!=1 or any(value[key]!=binding[key] for key in binding):
        raise _invalid("Target report identity mismatch")
    rows=value["checks"]
    if not isinstance(rows,list) or len(rows)!=len(checks):raise _invalid("Target report count mismatch")
    for row,expected in zip(rows,checks):
        _shape(row,("format","name","status"))
        if any(row[k]!=expected[k] for k in expected):raise _invalid("Target report identity mismatch")
        if not isinstance(row["status"],str) or row["status"] not in TARGET_STATUSES:
            raise _invalid("Target report status invalid")
        if row["status"]=="not_mesh" and row["format"]!="obj-snapshot":
            raise _invalid("Unexpected mesh-only status")
    return value
