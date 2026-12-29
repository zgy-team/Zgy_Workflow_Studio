# -*- coding: utf-8 -*-
"""Explicit, credential-free UI kit release verification and portable cache.

No Qt/Maya imports, network at import, or execution of downloaded code.
"""
import ast
from datetime import datetime, timezone
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import ssl
import sys
import tempfile
import urllib.parse
import urllib.error
import urllib.request
import zipfile

REPO = "zgy-team/Zgy_UI_Kit"
API = "https://api.github.com/repos/" + REPO + "/releases/latest"
LATEST_MANIFEST = "https://github.com/" + REPO + "/releases/latest/download/zgy-ui-manifest.json"
TAG_MANIFEST = re.compile(r"https://github\.com/"+re.escape(REPO)+r"/releases/download/(v1\.(?:0|[1-9][0-9]{0,3})\.(?:0|[1-9][0-9]{0,3}))/zgy-ui-manifest\.json\Z")


class ReleaseUnavailable(RuntimeError):
    """Only an explicit transient transport/rate-limit failure may fall back."""

BUILTIN = "1.5.4"
MAX_ARCHIVE = 16 * 1024 * 1024
MAX_EXPANDED = 48 * 1024 * 1024
MAX_JSON = 512 * 1024
MAX_FILES = 512
REQUIRED = {
    "__init__.py": {"__version__"},
    "qt.py": set(),
    "theme.py": {"THEME_IDS","THEMES","apply_theme","theme_for","theme","status_colors"},
    "widgets.py": {"role","label","button","row","GlassCard","scroll_page","SidebarPages","GlassCheckBox"},
    "material.py": {"GlassSurface"},
    "liquid.py": {"LiquidComboBox"},
    "components.py": set(), "interaction.py": set(), "motion.py": set(),
    "resources/daiqing_palette.json": set(), "resources/glass.qss": set(),
    **{"resources/"+n: set() for n in ("check-dark.svg","check-light.svg","arrow-dark.svg","arrow-light.svg")},
}
ALLOWED_EXTENSIONS = {".py", ".json", ".qss", ".svg", ".png", ".webp", ".txt", ".md"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
VERSION = re.compile(r"1\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\Z")
COMPONENT = re.compile(r"[A-Za-z0-9_.-]+\Z")
RESERVED = re.compile(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?\Z",re.I)


def ver(value):
    if not isinstance(value,str) or not VERSION.fullmatch(value):
        raise ValueError("不支持此 UI Kit 版本")
    result=tuple(map(int,value.split(".")))
    if result < (1,5,0):
        raise ValueError("UI Kit 版本低于 1.5.0")
    return result


def manifest(value, qt, py=None):
    if not isinstance(value,dict) or type(value.get("schema")) is not int or value["schema"]!=1 or type(value.get("api")) is not int or value["api"]!=1:
        raise ValueError("UI Kit 更新协议不兼容")
    version=value.get("version"); ver(version)
    if value.get("archive") != "zgy_ui-"+version+".zip":
        raise ValueError("更新包名称不一致")
    if not isinstance(value.get("sha256"),str) or not HEX.fullmatch(value["sha256"]):
        raise ValueError("无效 SHA256")
    if not isinstance(value.get("commit"),str) or not COMMIT.fullmatch(value["commit"]):
        raise ValueError("无效提交 SHA")
    if type(value.get("size")) is not int or not 0<value["size"]<=MAX_ARCHIVE:
        raise ValueError("更新包大小越界")
    if not isinstance(value.get("qt"),list) or not all(x in ("PySide2","PySide6") for x in value["qt"]) or qt not in value["qt"]:
        raise ValueError("当前 Qt 绑定不兼容")
    minimum=value.get("python_min")
    if not isinstance(minimum,str) or not re.fullmatch(r"3\.[0-9]{1,2}", minimum):
        raise ValueError("无效 Python 兼容要求")
    if tuple(map(int,minimum.split("."))) > tuple((py or sys.version_info)[:2]):
        raise ValueError("当前 Python 版本不兼容")
    return {k:value[k] for k in ("schema","api","version","archive","sha256","commit","size","qt","python_min")}


def _url_allowed(url, initial=None):
    u=urllib.parse.urlsplit(url)
    if u.scheme!="https" or u.username or u.password or u.port not in (None,443) or u.fragment:
        return False
    if u.hostname=="api.github.com":
        return url==API
    if u.hostname=="github.com":
        return bool(initial and url==initial and re.fullmatch(r"/"+REPO+r"/releases/download/v?1\.[0-9]{1,4}\.[0-9]{1,4}/(?:zgy-ui-manifest\.json|zgy_ui-1\.[0-9]{1,4}\.[0-9]{1,4}\.zip)",u.path) and not u.query)
    return u.hostname in ("release-assets.githubusercontent.com","objects.githubusercontent.com") and bool(initial and initial.startswith("https://github.com/"+REPO+"/releases/download/"))


class _Redirect(urllib.request.HTTPRedirectHandler):
    def __init__(self,initial):
        self.initial=initial
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _url_allowed(newurl,self.initial):
            raise ValueError("拒绝非 GitHub 发布资源跳转")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


class _LatestManifestRedirect(urllib.request.HTTPRedirectHandler):
    """Track the tag before accepting GitHub's signed CDN redirect."""
    def __init__(self):
        self.tag=None
        self.pinned=None

    def permit(self, oldurl, newurl):
        match=TAG_MANIFEST.fullmatch(newurl)
        if oldurl==LATEST_MANIFEST and self.tag is None and match:
            self.tag=match.group(1)
            ver(self.tag[1:])
            self.pinned=newurl
            return True
        if self.pinned and oldurl!=LATEST_MANIFEST and _url_allowed(oldurl,self.pinned):
            return _url_allowed(newurl,self.pinned)
        return False

    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not self.permit(req.full_url,newurl):
            raise ValueError("拒绝未绑定版本的备用发布资源跳转")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def _read_response(url,limit,handler,allowed):
    opener=urllib.request.build_opener(handler)
    req=urllib.request.Request(url,headers={"User-Agent":"ABC-Hair-Exporter/1.11.0","Accept":"application/vnd.github+json" if url==API else "application/octet-stream"})
    try:
        with opener.open(req,timeout=15) as response:
            if not allowed(response.geturl()):
                raise ValueError("拒绝未授权响应来源")
            length=response.headers.get("Content-Length")
            if length is not None and int(length)>limit:
                raise ValueError("HTTP 响应超过大小限制")
            result=response.read(limit+1)
            if len(result)>limit:
                raise ValueError("HTTP 响应超过大小限制")
            return result
    except urllib.error.HTTPError as exc:
        remaining=exc.headers.get("X-RateLimit-Remaining","")
        retry=exc.headers.get("Retry-After","")
        reset=exc.headers.get("X-RateLimit-Reset","")
        if exc.code==429 or (exc.code==403 and (remaining=="0" or retry)):
            detail=""
            if retry.isdigit():detail="；建议 "+str(int(retry))+" 秒后再手动检查"
            elif retry:detail="；服务器建议稍后重试"
            elif reset.isdigit():
                try:detail="；预计 "+datetime.fromtimestamp(int(reset),timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")+" 后可重试"
                except (ValueError,OSError,OverflowError):pass
            raise ReleaseUnavailable("GitHub 匿名请求已限流"+detail+"。现有版本仍可离线使用。") from None
        message="GitHub 无法访问（HTTP "+str(exc.code)+"）。现有版本仍可离线使用。"
        if exc.code in (502,503,504):raise ReleaseUnavailable(message) from None
        raise RuntimeError(message) from None
    except (urllib.error.URLError,TimeoutError,ConnectionError,http.client.IncompleteRead) as exc:
        if isinstance(getattr(exc,"reason",None),ssl.SSLError):
            raise RuntimeError("GitHub TLS 安全校验失败，已停止更新。") from None
        raise ReleaseUnavailable("无法连接 GitHub 或请求超时。现有版本仍可离线使用，请稍后手动检查。") from None


def fetch(url,limit):
    if not _url_allowed(url,url):
        raise ValueError("拒绝未授权下载地址")
    return _read_response(url,limit,_Redirect(url),lambda final:_url_allowed(final,url))


def fetch_latest_manifest():
    handler=_LatestManifestRedirect()
    raw=_read_response(LATEST_MANIFEST,MAX_JSON,handler,
        lambda final:bool(handler.tag and handler.pinned and _url_allowed(final,handler.pinned)))
    if not handler.tag:
        raise ValueError("备用清单未绑定固定发布版本")
    return raw,handler.tag


def check_release(qt,getter=fetch,latest_getter=fetch_latest_manifest):
    try:
        raw_release=getter(API,MAX_JSON)
    except ReleaseUnavailable as primary:
        # The first REST lookup alone failed transiently. Never fallback after
        # malformed metadata, incompatible version, digest or security errors.
        try:
            raw,tag=latest_getter()
            if not isinstance(tag,str) or not tag.startswith("v"):
                raise ValueError("备用发布标签无效")
            ver(tag[1:])
            m=manifest(json.loads(raw),qt)
            if "v"+m["version"]!=tag:
                raise ValueError("备用发布标签与清单版本不一致")
            notes="已使用 GitHub 公开发布兼容清单（备用模式）。REST 发布说明及 API 资产摘要暂不可用；下载时仍核验清单 SHA256、长度、静态接口。\n发布说明：https://github.com/"+REPO+"/releases/tag/"+tag
            return {"manifest":m,"tag":tag,"notes":notes,"source":"manifest","primary_error":str(primary)}
        except Exception as alternate:
            raise RuntimeError(str(primary)+"\n备用清单检查未完成："+str(alternate)) from None
    release=json.loads(raw_release)
    if not isinstance(release,dict) or release.get("draft") or release.get("prerelease"):
        raise ValueError("没有稳定发布")
    tag=release.get("tag_name","")
    if not isinstance(tag,str):raise ValueError("无效发布标签")
    v=tag[1:] if tag.startswith("v") else tag
    ver(v)
    prefix="https://github.com/"+REPO+"/releases/download/"+tag+"/"
    names=("zgy-ui-manifest.json","zgy_ui-"+v+".zip")
    assets={}
    for a in release.get("assets",[]):
        if not isinstance(a,dict) or a.get("name") not in names:continue
        name=a["name"]
        if name in assets or a.get("browser_download_url")!=prefix+name:
            raise ValueError("发布资源地址或名称不一致")
        if type(a.get("size")) is not int or not 0<a["size"]<=(MAX_JSON if name==names[0] else MAX_ARCHIVE):
            raise ValueError("发布资源大小越界")
        assets[name]=a
    if set(assets)!=set(names):raise ValueError("发布缺少更新包或兼容清单")
    raw=getter(prefix+names[0],MAX_JSON)
    if len(raw)!=assets[names[0]]["size"]:raise ValueError("兼容清单大小不一致")
    declared=assets[names[0]].get("digest")
    if declared is not None and declared!="sha256:"+hashlib.sha256(raw).hexdigest():
        raise ValueError("GitHub 兼容清单资产摘要不一致")
    m=manifest(json.loads(raw),qt)
    declared=assets[names[1]].get("digest")
    if declared is not None and declared!="sha256:"+m["sha256"]:
        raise ValueError("GitHub 更新包资产摘要与清单不一致")
    if m["version"]!=v or m["size"]!=assets[names[1]]["size"]:
        raise ValueError("发布版本或资源大小不一致")
    notes=release.get("body") or ""
    return {"manifest":m,"tag":tag,"notes":str(notes)[:20000],"source":"api"}


def _safe_parts(name):
    if not isinstance(name,str) or "\\" in name or "\x00" in name or name.startswith("/"):
        raise ValueError("ZIP 包含危险路径")
    parts=name.rstrip("/").split("/")
    if not parts or parts[0]!="zgy_ui" or any(not COMPONENT.fullmatch(p) or p in (".","..") or p.endswith(".") or RESERVED.fullmatch(p) for p in parts):
        raise ValueError("ZIP 包含危险路径")
    return parts


def _defined(tree):
    names=set()
    for statement in tree.body:
        if isinstance(statement,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):names.add(statement.name)
        elif isinstance(statement,(ast.Assign,ast.AnnAssign)):
            for target in getattr(statement,"targets",[getattr(statement,"target",None)]):
                if isinstance(target,ast.Name):names.add(target.id)
        elif isinstance(statement,(ast.Import,ast.ImportFrom)):
            names.update(a.asname or a.name for a in statement.names)
    return names


def archive_files(raw,m):
    if len(raw)!=m["size"] or hashlib.sha256(raw).hexdigest()!=m["sha256"]:
        raise ValueError("更新包大小或 SHA256 校验失败")
    files={}; seen=set(); prefixes={}; total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos=archive.infolist()
        if len(infos)>MAX_FILES:raise ValueError("ZIP 条目过多")
        for item in infos:
            parts=_safe_parts(item.orig_filename)
            key="/".join(parts).casefold()
            if key in seen:raise ValueError("ZIP 包含重复路径")
            seen.add(key)
            for i in range(1,len(parts)+1):
                p="/".join(parts[:i])
                if p.casefold() in prefixes and prefixes[p.casefold()]!=p:
                    raise ValueError("ZIP 含大小写冲突")
                prefixes[p.casefold()]=p
            mode=(item.external_attr>>16)&0xffff
            if stat.S_IFMT(mode) not in (0,stat.S_IFREG,stat.S_IFDIR) or item.flag_bits&1 or item.external_attr&0x400:
                raise ValueError("ZIP 含链接、特殊文件或加密条目")
            if item.is_dir():continue
            if len(parts)<2 or Path(parts[-1]).suffix.lower() not in ALLOWED_EXTENSIONS or "__pycache__" in parts:
                raise ValueError("ZIP 包含非 UI Kit 文件")
            relative="/".join(parts[1:])
            total+=item.file_size
            if total>MAX_EXPANDED or item.file_size>MAX_ARCHIVE:
                raise ValueError("ZIP 解压大小越界")
            files[relative]=archive.read(item)
    if not set(REQUIRED)<=set(files):raise ValueError("UI Kit 缺少必要接口文件")
    for name,content in files.items():
        if name.endswith(".py"):
            tree=ast.parse(content,filename=name)
            if not REQUIRED.get(name,set())<=_defined(tree):
                raise ValueError("UI Kit 接口不兼容："+name)
            if name=="__init__.py":
                versions=[node.value.value for node in tree.body if isinstance(node,ast.Assign) and isinstance(node.value,ast.Constant) and any(isinstance(t,ast.Name) and t.id=="__version__" for t in node.targets)]
                if versions != [m["version"]]:raise ValueError("包内部版本与清单不一致")
    for path in files:
        parent=Path(path).parent
        while parent!=Path("."):
            if parent.as_posix() in files:raise ValueError("ZIP 文件与目录冲突")
            parent=parent.parent
    return files


def _safe(path):
    path=Path(path)
    for p in [path,*path.parents]:
        try:s=p.lstat()
        except FileNotFoundError:continue
        if stat.S_ISLNK(s.st_mode) or getattr(s,"st_file_attributes",0)&0x400:
            raise ValueError("拒绝缓存路径链接或重解析点")
    return path


def _atomic_json(path,value):
    _safe(path)
    fd,temp=tempfile.mkstemp(prefix=".new-",dir=str(path.parent))
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as file:
            json.dump(value,file,ensure_ascii=False);file.flush();os.fsync(file.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)


class Store:
    def __init__(self,project,qt):
        self.root=Path(project)/".ui-kit-cache"
        self.qt=qt

    def _base(self,create=False):
        root=_safe(self.root)
        if create:root.mkdir(exist_ok=True)
        return root

    def pointer(self):
        path=_safe(self._base()/"activation.json")
        if not path.exists():return {"active":None,"previous":None}
        if path.stat().st_size>MAX_JSON:raise ValueError("无效激活记录")
        value=json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value,dict) or set(value)!={"active","previous"}:raise ValueError("无效激活记录")
        for key in value:
            if value[key] is not None:self._identity(value[key])
        return value

    def _identity(self,identity):
        if not isinstance(identity,dict) or set(identity)!={"version","sha256"}:
            raise ValueError("无效缓存身份")
        ver(identity["version"])
        digest=identity["sha256"]
        if not isinstance(digest,str) or not HEX.fullmatch(digest):raise ValueError("无效缓存摘要")
        return identity["version"]+"-"+digest

    def validate(self,identity):
        folder=_safe(self._base()/self._identity(identity))
        mp=_safe(folder/"manifest.json"); ap=_safe(folder/"archive.zip")
        if mp.stat().st_size>MAX_JSON or ap.stat().st_size>MAX_ARCHIVE:raise ValueError("缓存大小越界")
        m=manifest(json.loads(mp.read_text(encoding="utf-8")),self.qt)
        if any(m[k]!=identity[k] for k in identity):raise ValueError("缓存身份不一致")
        files=archive_files(ap.read_bytes(),m)
        pkg=_safe(folder/"zgy_ui")
        actual=set()
        for path in pkg.rglob("*"):
            _safe(path)
            if path.is_file():
                rel=path.relative_to(pkg).as_posix()
                # Python's bytecode cache is disabled during activation/import.
                actual.add(rel)
                if rel not in files or path.stat().st_size!=len(files[rel]) or path.read_bytes()!=files[rel]:
                    raise ValueError("缓存文件已变化："+rel)
        if actual!=set(files):raise ValueError("缓存文件缺失")
        return pkg

    def stage(self,candidate,getter=fetch):
        m=manifest(candidate["manifest"],self.qt)
        tag=candidate["tag"]
        if tag not in (m["version"],"v"+m["version"]):raise ValueError("发布标签不一致")
        url="https://github.com/"+REPO+"/releases/download/"+tag+"/"+m["archive"]
        raw=getter(url,m["size"])
        files=archive_files(raw,m)
        identity={k:m[k] for k in ("version","sha256")}
        base=self._base(True)
        destination=_safe(base/self._identity(identity))
        if destination.exists():
            self.validate(identity);return identity
        temp=Path(tempfile.mkdtemp(prefix=".stage-",dir=base))
        try:
            pkg=temp/"zgy_ui";pkg.mkdir()
            for name,content in files.items():
                path=pkg/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content)
            (temp/"archive.zip").write_bytes(raw)
            _atomic_json(temp/"manifest.json",m)
            os.rename(temp,destination)
            self.validate(identity)
        finally:
            if temp.exists():shutil.rmtree(temp)
        return identity

    def activate(self,identity):
        self.validate(identity)
        state=self.pointer()
        if state["active"]==identity:return
        old=state["active"]
        if old is not None and ver(identity["version"])<ver(old["version"]):
            raise ValueError("请使用回退功能，不直接降级")
        _atomic_json(self._base(True)/"activation.json",{"active":identity,"previous":old})

    def rollback(self,builtin=False):
        try:state=self.pointer()
        except (ValueError,OSError):
            if not builtin:raise
            _atomic_json(self._base(True)/"activation.json",{"active":None,"previous":None})
            return
        target=None if builtin else state["previous"]
        if target is not None:self.validate(target)
        if state["active"]==target:return
        _atomic_json(self._base(True)/"activation.json",{"active":target,"previous":state["active"]})

    def selected(self):
        state=self.pointer()
        return None if state["active"] is None else self.validate(state["active"])
