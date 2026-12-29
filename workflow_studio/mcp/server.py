"""Bounded dual-era MCP JSON-RPC stdio transport; no network listener."""
import argparse,json,sys
from .tools import Toolset
from ..version import __version__

MODERN="2026-07-28"
LEGACY=("2025-11-25","2025-06-18","2024-11-05")
SUPPORTED=(MODERN,)+LEGACY
INFO={"name":"zgy-workflow-studio","version":__version__}
CAPS={"tools":{"listChanged":False}}
MAX_LINE=1024*1024+131072

class RpcError(Exception):
    def __init__(self,code,message,data=None):super().__init__(message);self.code=code;self.data=data
def error(id,code,message,data=None):
    result={"code":code,"message":message}
    if data is not None:result["data"]=data
    return {"jsonrpc":"2.0","id":id,"error":result}
def response(id,result,modern=False):
    if modern:result=dict(result,resultType="complete",_meta={"io.modelcontextprotocol/serverInfo":INFO})
    return {"jsonrpc":"2.0","id":id,"result":result}
def tool_result(value,failed=False):
    text=json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    return {"content":[{"type":"text","text":text}],"structuredContent":value,"isError":failed}
def strict_pairs(pairs):
    value={}
    for key,item in pairs:
        if key in value:raise ValueError("Duplicate JSON key")
        value[key]=item
    return value

class Server:
    def __init__(self,tools):self.tools=tools;self.legacy=None
    def dispatch(self,request):
        if not isinstance(request,dict) or request.get("jsonrpc")!="2.0" or not isinstance(request.get("method"),str):
            return error(None,-32600,"Invalid request")
        method=request["method"];ident=request.get("id")
        if "id" not in request:return None
        if type(ident) not in (str,int):return error(None,-32600,"Invalid request ID")
        params=request.get("params",{})
        if not isinstance(params,dict):return error(ident,-32602,"Invalid params")
        meta=params.get("_meta",{})
        if not isinstance(meta,dict):return error(ident,-32602,"Invalid metadata")
        version=meta.get("io.modelcontextprotocol/protocolVersion")
        modern=version is not None or method=="server/discover"
        try:
            if method=="server/discover":
                if version is not None and version not in SUPPORTED:raise RpcError(-32022,"Unsupported protocol version",{"supported":list(SUPPORTED),"requested":version})
                return response(ident,{"supportedVersions":list(SUPPORTED),"capabilities":CAPS},True)
            if method=="initialize":
                requested=params.get("protocolVersion")
                if not isinstance(requested,str):raise RpcError(-32602,"Invalid protocol version")
                self.legacy=requested if requested in LEGACY else LEGACY[0]
                return response(ident,{"protocolVersion":self.legacy,"capabilities":CAPS,"serverInfo":INFO})
            if modern:
                if version!=MODERN:raise RpcError(-32022,"Unsupported protocol version",{"supported":list(SUPPORTED),"requested":version})
                if not isinstance(meta.get("io.modelcontextprotocol/clientCapabilities"),dict):raise RpcError(-32602,"Missing client capabilities")
            elif self.legacy is None:
                raise RpcError(-32602,"Initialize the legacy client or provide modern request metadata")
            if method=="ping" and not modern:return response(ident,{})
            if method=="tools/list":
                if params.get("cursor") is not None:raise RpcError(-32602,"Unexpected cursor")
                result={"tools":self.tools.descriptors}
                if modern:result.update(cacheScope="private",ttlMs=0)
                return response(ident,result,modern)
            if method=="tools/call":
                name=params.get("name");handler=self.tools.handlers.get(name) if isinstance(name,str) else None
                if handler is None:raise RpcError(-32602,"Unknown tool")
                try:
                    result=tool_result(handler(params.get("arguments",{})))
                except (ValueError,KeyError,TypeError,OSError,RuntimeError,RecursionError) as exc:
                    result=tool_result({"error":str(exc)[:1200]},True)
                if not modern and self.legacy=="2024-11-05":result.pop("structuredContent",None)
                return response(ident,result,modern)
            raise RpcError(-32601,"Method not found")
        except RpcError as exc:return error(ident,exc.code,str(exc),exc.data)

def serve(stdin,stdout,server):
    while True:
        raw=stdin.readline(MAX_LINE+1)
        if not raw:break
        if len(raw)>MAX_LINE:
            while raw and not raw.endswith(b"\n"):raw=stdin.readline(MAX_LINE+1)
            reply=error(None,-32600,"Request exceeds size limit")
        else:
            try:
                message=json.loads(raw.decode("utf-8"),object_pairs_hook=strict_pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("Non-finite JSON")))
            except (UnicodeError,ValueError,RecursionError):reply=error(None,-32700,"Parse error")
            else:reply=server.dispatch(message)
        if reply is not None:
            try:encoded=json.dumps(reply,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf8")
            except (ValueError,TypeError,UnicodeError):encoded=json.dumps(error(reply.get("id"),-32603,"Serialization error")).encode("utf8")
            stdout.write(encoded+b"\n");stdout.flush()

def main():
    parser=argparse.ArgumentParser(description="Zgy Workflow Studio MCP stdio")
    parser.add_argument("--enable-draft-inbox",action="store_true",help="Allow content-addressed draft staging in the fixed project inbox")
    args=parser.parse_args()
    serve(sys.stdin.buffer,sys.stdout.buffer,Server(Toolset(args.enable_draft_inbox)))
