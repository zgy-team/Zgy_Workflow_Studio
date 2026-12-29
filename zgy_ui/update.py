# -*- coding: utf-8 -*-
"""Host-neutral, credential-free Zgy UI Kit release verification and portable cache.

No Qt/DCC imports, network at import, or execution of downloaded code.
This file can also be copied as a standalone bootstrap/CLI by a host.
"""
import argparse
import ast
from contextlib import contextmanager
import importlib.util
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
API_BASE = "https://api.github.com/repos/" + REPO + "/releases"
API = API_BASE + "/latest"
LATEST_MANIFEST = "https://github.com/" + REPO + "/releases/latest/download/zgy-ui-manifest.json"
TAG_MANIFEST = re.compile(r"https://github\.com/"+re.escape(REPO)+r"/releases/download/(v1\.(?:0|[1-9][0-9]{0,3})\.(?:0|[1-9][0-9]{0,3}))/zgy-ui-manifest\.json\Z")


class ReleaseUnavailable(RuntimeError):
    """Only an explicit transient transport/rate-limit failure may fall back."""

MIN_RELEASE = (1,5,0)
BINDINGS = ("PySide2", "PySide6")
MAX_ARCHIVE = 10 * 1024 * 1024
MAX_EXPANDED = 32 * 1024 * 1024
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
    if result < MIN_RELEASE:
        raise ValueError("UI Kit 版本低于 1.5.0")
    return result


def installed_ver(value):
    """Installed version may predate API1 (or be newer); never use it as a download tag."""
    if not isinstance(value,str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}",value):
        raise ValueError("Current version must be x.y.z")
    return tuple(map(int,value.split(".")))


def python_target(value=None):
    """Validate a caller's target runtime without importing it."""
    if value is None:
        return tuple(sys.version_info[:2])
    if isinstance(value, str) and re.fullmatch(r"3\.[0-9]{1,2}", value):
        value = tuple(map(int, value.split(".")))
    if not isinstance(value, (tuple, list)) or len(value) < 2:
        raise ValueError("Python target must be 3.x")
    result=tuple(value[:2])
    if any(type(v) is not int for v in result) or result[0]!=3 or not 0<=result[1]<=99:
        raise ValueError("Python target must be 3.x")
    return result


# Mirrored in _qt_binding.py so this file can remain standalone.
def detect_qt():
    """Find the existing PySide binding without importing Qt or starting UI.

    A loaded binding wins. Mixed Qt processes and unsupported PyQt hosts
    return None instead of attempting another binding.
    """
    loaded=[name for name in (*BINDINGS, "PyQt5", "PyQt6")
            if name in sys.modules or any(k.startswith(name+".") for k in tuple(sys.modules))]
    if loaded:
        return loaded[0] if len(loaded)==1 and loaded[0] in BINDINGS else None
    for name in BINDINGS:
        try:
            if importlib.util.find_spec(name) is not None:
                return name
        except (ImportError, ValueError):
            continue
    return None


def _require_qt(qt):
    if qt not in BINDINGS:
        raise ValueError("Specify target PySide2/PySide6; no supported Qt binding detected")
    return qt


def _api_url(version=None):
    if version is None:return API
    ver(version)
    return API_BASE+"/tags/v"+version


def _tag_url(version, name):
    ver(version)
    if name not in ("zgy-ui-manifest.json","zgy_ui-"+version+".zip"):
        raise ValueError("Invalid release asset name")
    return "https://github.com/"+REPO+"/releases/download/v"+version+"/"+name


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
    if not isinstance(value.get("qt"),list) or not value["qt"] or not all(x in BINDINGS for x in value["qt"]) or len(set(value["qt"]))!=len(value["qt"]) or (qt is not None and qt not in value["qt"]):
        raise ValueError("当前 Qt 绑定不兼容")
    minimum=value.get("python_min")
    if not isinstance(minimum,str) or not re.fullmatch(r"3\.[0-9]{1,2}", minimum):
        raise ValueError("无效 Python 兼容要求")
    if tuple(map(int,minimum.split("."))) > python_target(py):
        raise ValueError("当前 Python 版本不兼容")
    return {k:value[k] for k in ("schema","api","version","archive","sha256","commit","size","qt","python_min")}


def _is_api(url):
    if url==API:return True
    match=re.fullmatch(re.escape(API_BASE)+r"/tags/v(1\.[0-9]{1,4}\.[0-9]{1,4})",url)
    if not match:return False
    try:ver(match.group(1));return True
    except ValueError:return False


def _is_asset(url):
    match=re.fullmatch(r"https://github\.com/"+re.escape(REPO)+
       r"/releases/download/v(1\.[0-9]{1,4}\.[0-9]{1,4})/(zgy-ui-manifest\.json|zgy_ui-1\.[0-9]{1,4}\.[0-9]{1,4}\.zip)",url)
    if not match:return False
    try:return url==_tag_url(match.group(1),match.group(2))
    except ValueError:return False


def _url_allowed(url, initial=None):
    if not isinstance(url,str):return False
    try:
        u=urllib.parse.urlsplit(url)
        if u.scheme!="https" or u.username is not None or u.password is not None or u.port not in (None,443) or u.fragment:
            return False
    except ValueError:
        return False
    # No redirects between API and asset endpoints, or to another repo/tag.
    if _is_api(url):
        return initial in (None,url)
    if _is_asset(url):
        return bool(initial and url==initial)
    return u.hostname in ("release-assets.githubusercontent.com","objects.githubusercontent.com") and bool(initial and _is_asset(initial))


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
    req=urllib.request.Request(url,headers={"User-Agent":"Zgy-UI-Kit-Updater/1","Accept":"application/vnd.github+json" if _is_api(url) else "application/octet-stream"})
    try:
        with opener.open(req,timeout=15) as response:
            if not allowed(response.geturl()):
                raise ValueError("拒绝未授权响应来源")
            length=response.headers.get("Content-Length")
            if length is not None and (not length.isdigit() or int(length)>limit):
                raise ValueError("HTTP 响应超过大小限制")
            result=response.read(limit+1)
            if len(result)>limit or (length is not None and len(result)!=int(length)):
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
    except (urllib.error.URLError,TimeoutError,ConnectionError,http.client.IncompleteRead,ssl.SSLError) as exc:
        if isinstance(exc,ssl.SSLError) or isinstance(getattr(exc,"reason",None),ssl.SSLError):
            raise RuntimeError("GitHub TLS 安全校验失败，已停止更新。") from None
        raise ReleaseUnavailable("无法连接 GitHub 或请求超时。现有版本仍可离线使用，请稍后手动检查。") from None


def fetch(url,limit):
    if type(limit) is not int or not 0<limit<=MAX_ARCHIVE:raise ValueError("Invalid response bound")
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


def check_release(qt=None,getter=fetch,latest_getter=fetch_latest_manifest, *,
                  version=None, py=None, expected_commit=None):
    """Check latest stable or an exact public release tag (never main).

    qt=None permits metadata-only discovery without a Qt installation. An
    explicit target binding is mandatory when staging or activating a cache.
    """
    if qt is not None:_require_qt(qt)
    if expected_commit is not None and (not isinstance(expected_commit,str) or not COMMIT.fullmatch(expected_commit)):
        raise ValueError("Expected commit must be a full lowercase SHA")
    endpoint=_api_url(version)

    def compatible(m,tag):
        if tag!="v"+m["version"] or (version is not None and m["version"]!=version):
            raise ValueError("Release tag/manifest version mismatch")
        if expected_commit is not None and m["commit"]!=expected_commit:
            raise ValueError("Release commit mismatch")
        return m

    try:
        raw_release=getter(endpoint,MAX_JSON)
    except ReleaseUnavailable as primary:
        # The first REST lookup alone failed transiently. Never fallback after
        # malformed metadata, incompatible version, digest or security errors.
        try:
            if version is None:
                raw,tag=latest_getter()
            else:
                tag="v"+version
                raw=getter(_tag_url(version,"zgy-ui-manifest.json"),MAX_JSON)
            if not isinstance(tag,str) or not tag.startswith("v"):
                raise ValueError("备用发布标签无效")
            ver(tag[1:])
            m=compatible(manifest(json.loads(raw),qt,py),tag)
            if "v"+m["version"]!=tag:
                raise ValueError("备用发布标签与清单版本不一致")
            notes="已使用 GitHub 公开发布兼容清单（备用模式）。REST 发布说明及 API 资产摘要暂不可用；下载时仍核验清单 SHA256、长度、静态接口。\n发布说明：https://github.com/"+REPO+"/releases/tag/"+tag
            return {"manifest":m,"tag":tag,"notes":notes,"source":"manifest","primary_error":str(primary)}
        except Exception as alternate:
            raise RuntimeError(str(primary)+"\n备用清单检查未完成："+str(alternate)) from None
    release=json.loads(raw_release)
    if not isinstance(release,dict) or release.get("draft") is not False or release.get("prerelease") is not False:
        raise ValueError("没有稳定发布")
    tag=release.get("tag_name","")
    if not isinstance(tag,str):raise ValueError("无效发布标签")
    v=tag[1:] if tag.startswith("v") else ""
    ver(v)
    if version is not None and v!=version:raise ValueError("Pinned release tag mismatch")
    prefix="https://github.com/"+REPO+"/releases/download/"+tag+"/"
    names=("zgy-ui-manifest.json","zgy_ui-"+v+".zip")
    assets={}
    if not isinstance(release.get("assets"),list):raise ValueError("Invalid release assets")
    for a in release["assets"]:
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
    m=compatible(manifest(json.loads(raw),qt,py),tag)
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


def archive_files(raw,m,py=None):
    if len(raw)!=m["size"] or hashlib.sha256(raw).hexdigest()!=m["sha256"]:
        raise ValueError("更新包大小或 SHA256 校验失败")
    files={}; seen=set(); directories=set(); prefixes={}; total=0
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
            if stat.S_IFMT(mode)==stat.S_IFDIR and not item.is_dir():raise ValueError("ZIP directory marker mismatch")
            if stat.S_IFMT(mode)==stat.S_IFREG and item.is_dir():raise ValueError("ZIP file marker mismatch")
            if item.is_dir():
                directories.add("/".join(parts[1:]));continue
            if len(parts)<2 or Path(parts[-1]).suffix.lower() not in ALLOWED_EXTENSIONS or "__pycache__" in parts:
                raise ValueError("ZIP 包含非 UI Kit 文件")
            relative="/".join(parts[1:])
            total+=item.file_size
            if total>MAX_EXPANDED or item.file_size>MAX_ARCHIVE:
                raise ValueError("ZIP 解压大小越界")
            files[relative]=archive.read(item)
    if set(files)&directories:raise ValueError("ZIP file/directory conflict")
    if not set(REQUIRED)<=set(files):raise ValueError("UI Kit 缺少必要接口文件")
    for name,content in files.items():
        if name.endswith(".py"):
            tree=ast.parse(content,filename=name,
                           feature_version=(3,min(python_target(py)[1],sys.version_info.minor)))
            if not REQUIRED.get(name,set())<=_defined(tree):
                raise ValueError("UI Kit 接口不兼容："+name)
            if name=="__init__.py":
                versions=[node.value.value for node in tree.body if isinstance(node,ast.Assign) and isinstance(node.value,ast.Constant) and any(isinstance(t,ast.Name) and t.id=="__version__" for t in node.targets)]
                if versions != [m["version"]]:raise ValueError("包内部版本与清单不一致")
    for path in set(files)|directories:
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


def _global_lock(path):
    """Return a context manager for nonblocking, OS-released pointer locks."""
    @contextmanager
    def lock():
        _safe(path)
        with open(path,"a+b") as file:
            file.seek(0,os.SEEK_END)
            if file.tell()==0:
                file.write(b"\0");file.flush()
            file.seek(0)
            if os.name=="nt":
                import msvcrt
                try:msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:raise RuntimeError("Another process is updating this cache") from exc
                try:yield
                finally:
                    file.seek(0)
                    msvcrt.locking(file.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                try:fcntl.flock(file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                except OSError as exc:raise RuntimeError("Another process is updating this cache") from exc
                try:yield
                finally:fcntl.flock(file.fileno(),fcntl.LOCK_UN)
    return lock()


class Store:
    """Explicit per-tool/cache scope. Existing ABC cache layout is unchanged.

    Pass its .ui-kit-cache directory itself (not the project directory).
    py/qt describe the intended runtime, which may differ from this process.
    """
    def __init__(self,cache_dir,qt,*,py=None,current_version=None):
        self.root=Path(cache_dir).expanduser().absolute()
        if self.root==Path(self.root.anchor) or ".." in self.root.parts:
            raise ValueError("Use a dedicated cache directory, not a filesystem root")
        self.qt=_require_qt(qt)
        self.py=python_target(py)
        self.current_version=installed_ver(current_version) if current_version is not None else None

    def _base(self,create=False):
        root=_safe(self.root)
        if create:root.mkdir(parents=True,exist_ok=True)
        return root

    def pointer(self):
        path=_safe(self._base()/"activation.json")
        if not path.exists():return {"active":None,"previous":None}
        if not path.is_file() or not 0<path.stat().st_size<=MAX_JSON:raise ValueError("无效激活记录")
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

    def validate(self,identity,expected_manifest=None):
        folder=_safe(self._base()/self._identity(identity))
        mp=_safe(folder/"manifest.json"); ap=_safe(folder/"archive.zip")
        if not mp.is_file() or not ap.is_file() or not 0<mp.stat().st_size<=MAX_JSON or not 0<ap.stat().st_size<=MAX_ARCHIVE:raise ValueError("缓存大小越界")
        m=manifest(json.loads(mp.read_text(encoding="utf-8")),self.qt,self.py)
        if expected_manifest is not None and m!=expected_manifest:
            raise ValueError("Cached manifest differs from requested release")
        if any(m[k]!=identity[k] for k in identity):raise ValueError("缓存身份不一致")
        files=archive_files(ap.read_bytes(),m,self.py)
        pkg=_safe(folder/"zgy_ui")
        if not pkg.is_dir():raise ValueError("Missing cache package")
        actual=set()
        for path in pkg.rglob("*"):
            _safe(path)
            if path.is_file():
                rel=path.relative_to(pkg).as_posix()
                # Python's bytecode cache is disabled during activation/import.
                actual.add(rel)
                if rel not in files or path.stat().st_size!=len(files[rel]) or path.read_bytes()!=files[rel]:
                    raise ValueError("缓存文件已变化："+rel)
            elif not path.is_dir():raise ValueError("Nonregular cache member")
        if actual!=set(files):raise ValueError("缓存文件缺失")
        return pkg

    def stage(self,candidate,getter=fetch):
        m=manifest(candidate["manifest"],self.qt,self.py)
        tag=candidate["tag"]
        if tag!="v"+m["version"]:raise ValueError("发布标签不一致")
        url=_tag_url(m["version"],m["archive"])
        identity={k:m[k] for k in ("version","sha256")}
        destination=_safe(self._base()/self._identity(identity))
        if destination.exists():
            self.validate(identity,m);return identity
        raw=getter(url,m["size"])
        files=archive_files(raw,m,self.py)
        base=self._base(True)
        temp=Path(tempfile.mkdtemp(prefix=".stage-",dir=base))
        try:
            pkg=temp/"zgy_ui";pkg.mkdir()
            for name,content in files.items():
                path=pkg/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content)
            (temp/"archive.zip").write_bytes(raw)
            _atomic_json(temp/"manifest.json",m)
            # Serialize immutable-directory publication; POSIX rename
            # must not replace another process's just-created directory.
            with _global_lock(_safe(base/".activation.lock")):
                if not destination.exists():
                    os.rename(temp,destination)
                self.validate(identity,m)
        finally:
            if temp.exists():shutil.rmtree(temp)
        return identity

    def activate(self,identity):
        """Choose a staged identity for the next process; no hot reload."""
        with _global_lock(_safe(self._base(True)/".activation.lock")):
            self.validate(identity)
            state=self.pointer()
            if state["active"]==identity:return
            old=state["active"]
            baseline=max(ver(old["version"]),self.current_version or ()) if old is not None else self.current_version
            if baseline is not None and ver(identity["version"])<baseline:
                raise ValueError("Use rollback rather than implicit downgrade")
            # Reject a mutated/replaced formal asset even when version matches.
            if old is not None and old["version"]==identity["version"] and old!=identity:
                raise ValueError("Same release version has a different archive digest")
            _atomic_json(self._base(True)/"activation.json",{"active":identity,"previous":old})

    def rollback(self,builtin=False):
        with _global_lock(_safe(self._base(True)/".activation.lock")):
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

    def staged(self):
        """Discover exact cache identities offline, including invalid entries."""
        base=self._base()
        if not base.exists():return []
        result=[]
        for path in sorted(base.iterdir()):
            match=re.fullmatch(r"(1\.[0-9]{1,4}\.[0-9]{1,4})-([0-9a-f]{64})",path.name)
            if not match:continue
            identity={"version":match.group(1),"sha256":match.group(2)}
            item={"identity":identity,"valid":False,"package":None}
            try:
                item["package"]=str(self.validate(identity));item["valid"]=True
            except (OSError,ValueError,RuntimeError,SyntaxError,zipfile.BadZipFile) as exc:
                item["error"]=str(exc)
            result.append(item)
        return result



def startup_selection(cache_dir, builtin_package=None, *, qt=None, py=None):
    """Resolve a next-process package without importing or executing it.

    An unavailable/incompatible Qt binding disables this PySide UI entirely.
    A corrupt/unavailable active cache falls back only to a caller-supplied
    bundled package. The pointer is never silently rewritten.
    """
    detected=detect_qt()
    binding=qt if qt is not None else detected
    if binding not in BINDINGS or binding!=detected:
        return {"source":"none","package":None,"reason":"No matching supported PySide binding in this process"}
    if python_target(py)!=python_target():
        return {"source":"none","package":None,"reason":"Target Python differs from this process"}
    bundled=Path(builtin_package).expanduser().absolute() if builtin_package is not None else None
    fallback=None
    if bundled is not None:
        try:
            if _safe(bundled).is_dir() and _safe(bundled/"__init__.py").is_file():
                fallback=str(bundled)
        except (OSError,ValueError):pass
    try:
        pkg=Store(cache_dir,binding,py=py).selected()
        if pkg is not None:return {"source":"cache","package":str(pkg),"reason":None}
        reason="No active update"
    except (OSError,RuntimeError,ValueError,SyntaxError,zipfile.BadZipFile) as exc:
        reason="Active cache unavailable or invalid: "+str(exc)
    return {"source":"bundled" if fallback else "none","package":fallback,"reason":reason}


def prepare_startup(cache_dir, builtin_package=None, *, qt=None):
    """For a standalone bootstrap before importing zgy_ui.

    The host explicitly chooses -B / PYTHONDONTWRITEBYTECODE=1 before
    loading a verified immutable cache. No sys.path or interpreter-wide
    attributes are mutated by the updater. The host chooses whether and
    how to insert the returned package parent before import.
    """
    if any(name=="zgy_ui" or name.startswith("zgy_ui.") for name in tuple(sys.modules)):
        raise RuntimeError("UI package already imported; restart rather than switch it")
    selection=startup_selection(cache_dir,builtin_package,qt=qt)
    if selection["source"]=="cache" and not sys.dont_write_bytecode:
        raise RuntimeError("Start the target interpreter with -B or PYTHONDONTWRITEBYTECODE=1 before loading a verified cache")
    return selection


def _cli_parser():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,help="Explicit dedicated cache directory (required for cache actions)")
    parser.add_argument("--qt",choices=("auto",*BINDINGS),default="auto",help="Target host binding; no Qt imported")
    parser.add_argument("--python",dest="py",help="Target Python 3.x (defaults to this interpreter)")
    parser.add_argument("--current",help="Current installed/bundled API-1 version for downgrade protection")
    sub=parser.add_subparsers(dest="action",required=True)
    for name in ("check","stage","install"):
        q=sub.add_parser(name)
        q.add_argument("--version",help="Exact release version; omitted = stable latest")
        q.add_argument("--commit",help="Require exact full Git commit from manifest")
    q=sub.add_parser("activate")
    q.add_argument("--version",required=True)
    q.add_argument("--sha256",required=True)
    sub.add_parser("status")
    sub.add_parser("list")
    q=sub.add_parser("select")
    q.add_argument("--builtin-package",type=Path,help="Trusted bundled zgy_ui directory")
    q=sub.add_parser("rollback")
    q.add_argument("--builtin",action="store_true",help="Clear active update; use the bundled version")
    sub.add_parser("host")
    return parser


def main(argv=None):
    options=_cli_parser().parse_args(argv)
    detected=detect_qt()
    qt=detected if options.qt=="auto" else options.qt
    try:
        py=python_target(options.py)
        if options.action=="host":
            result={"qt":detected,"target_qt":qt,"python":".".join(map(str,python_target())),
                    "target_python":".".join(map(str,py)),
                    "rendering_supported":detected is not None and detected==qt and py==python_target()}
        elif options.action in ("check","stage","install"):
            if options.action!="check" and (options.cache is None or qt is None):
                raise ValueError("Stage/install requires --cache and --qt PySide2/PySide6")
            candidate=check_release(qt,version=options.version,py=py,expected_commit=options.commit)
            known=installed_ver(options.current) if options.current is not None else None
            result=dict(candidate,qt=qt,python=".".join(map(str,py)),
                        update_available=None if known is None else ver(candidate["manifest"]["version"])>known)
            if options.action!="check":
                store=Store(options.cache,qt,py=py,current_version=options.current)
                identity=store.stage(candidate)
                if options.action=="install":store.activate(identity)
                result["identity"]=identity
                result["restart_required"]=options.action=="install"
                result["active"]=store.pointer()["active"]
        elif options.action=="select":
            if options.cache is None:raise ValueError("--cache is required")
            result=startup_selection(options.cache,options.builtin_package,qt=qt,py=py)
        else:
            if options.cache is None:raise ValueError("--cache is required")
            store=Store(options.cache,qt,py=py,current_version=options.current)
            if options.action=="activate":
                store.activate({"version":options.version,"sha256":options.sha256})
            elif options.action=="rollback":
                store.rollback(options.builtin)
            if options.action=="list":result={"staged":store.staged()}
            else:result={"pointer":store.pointer(),"package":str(store.selected() or "") or None,
                         "restart_required":options.action!="status"}
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (OSError,ValueError,RuntimeError,SyntaxError,zipfile.BadZipFile) as exc:
        print("Zgy UI Kit: "+str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
