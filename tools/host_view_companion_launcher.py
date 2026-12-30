"""Offline-only source launcher for the independent Windows host-view companion."""
import argparse,hashlib,json,os,platform,re,shutil,struct,subprocess,sys,tempfile
from contextlib import contextmanager
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.version import __version__
from workflow_studio.module_paths import safe_path
from tools.companion_status import status

NAME="host-view-companion"
EXE_REL="desktop/native/target/release/examples/host-view-companion.exe"
STAMP_REL="desktop/native/target/release/examples/host-view-companion.build.json"
LOCK_REL="desktop/native/target/release/examples/host-view-companion.use.lock"
INPUTS=(
    "desktop/native/Cargo.toml","desktop/native/Cargo.lock","desktop/native/build.rs",
    "desktop/native/tauri.conf.json","desktop/native/capabilities/studio-window.json",
    "desktop/native/examples/host_view_companion.rs","desktop/native/examples/host_view_owner/transport.rs",
    "desktop/native/host_view_companion/tauri.conf.json","desktop/native/host_view_companion/frontend/index.html",
    "desktop/native/host_view_companion/frontend/view.css","desktop/native/host_view_companion/frontend/view.js",
    "desktop/native/icons/icon.ico","desktop/native/icons/icon.png","desktop/native/protocol/Cargo.toml",
    "desktop/native/protocol/src/lib.rs","desktop/native/protocol/src/broker.rs","desktop/native/protocol/src/owner.rs",
    "workflow_studio/version.py","workflow_studio/runtime/bridge/view_projection.py",
    "workflow_studio/runtime/bridge/terminal_input.py","workflow_studio/runtime/bridge/owner.py",
    "workflow_studio/runtime/bridge/protocol.py","workflow_studio/runtime/bridge/client.py","workflow_studio/runtime/bridge/connections.py",
    "tools/host_view_companion_launcher.py","tools/launch_host_view_companion.py","tools/companion_status.py",
    "launchers/windows/StartHostViewCompanion.cmd",
)
HASH=re.compile(r"[0-9a-f]{64}\Z")
TOOLCHAIN=re.compile(r"(?:stable|beta|nightly(?:-\d{4}-\d{2}-\d{2})?|\d+\.\d+(?:\.\d+)?)-(?:x86_64|aarch64|i686)-pc-windows-msvc\Z")

class LaunchError(RuntimeError):
    def __init__(self,message,english=None):
        super().__init__(message)
        self.english=english


def _check_path(root,rel):
    try:return safe_path(Path(root)/rel)
    except (OSError,ValueError):raise LaunchError("源码或构建目录路径不安全。","Unsafe source or build directory path.") from None


def hash_file(path,limit):
    digest=hashlib.sha256();size=0
    with path.open("rb") as f:
        while True:
            chunk=f.read(1024*1024)
            if not chunk:break
            size+=len(chunk)
            if size>limit:raise LaunchError("本地构建文件过大。","Local build file exceeds the permitted size.")
            digest.update(chunk)
    return digest.hexdigest(),size


def source_sha(root):
    digest=hashlib.sha256()
    for rel in INPUTS:
        path=_check_path(root,rel)
        if not path.is_file():raise LaunchError("缺少独立查看器构建源文件。","Companion build source file is missing.")
        sha,size=hash_file(path,16*1024*1024)
        digest.update((rel+":"+str(size)+":"+sha+"\n").encode("ascii"))
    # Explicit mutual core/companion version binding in startup/ready pipe.
    manifest=_check_path(root,"desktop/native/Cargo.toml").read_text(encoding="utf8")
    section=manifest.split("[package]",1)[-1].split("\n[",1)[0]
    version=re.search(r'^version\s*=\s*"([^"]+)"\s*$',section,re.M)
    if not version or version.group(1)!=__version__:raise LaunchError("当前 Python 核心与 Native 源码版本不同，无法启动。","Python core and native source versions differ; cannot start.")
    digest.update(__version__.encode("ascii"))
    return digest.hexdigest()


def verify_pe(exe):
    # Freshness/integrity guard, not an authenticity signature.
    with exe.open("rb") as f:
        dos=f.read(64)
        if len(dos)!=64 or dos[:2]!=b"MZ":raise LaunchError("独立查看器不是 Windows EXE。","Companion is not a Windows EXE.")
        offset=struct.unpack_from("<I",dos,60)[0]
        if not 64<=offset<=16*1024*1024:raise LaunchError("独立查看器 PE 头无效。","Companion has an invalid PE header.")
        f.seek(offset);pe=f.read(26)
    if len(pe)!=26 or pe[:4]!=b"PE\0\0":raise LaunchError("独立查看器 PE 头无效。","Companion has an invalid PE header.")
    machine,sections=struct.unpack_from("<HH",pe,4)
    optional,flags,magic=struct.unpack_from("<HHH",pe,20)
    wanted={"amd64":0x8664,"x86_64":0x8664,"arm64":0xaa64,"aarch64":0xaa64,"x86":0x14c,"i386":0x14c,"i686":0x14c}.get(platform.machine().lower())
    if (machine not in (0x8664,0xaa64,0x14c) or (wanted is not None and wanted!=machine) or not sections
        or optional<2 or not flags&0x2 or flags&0x2000 or magic!=(0x10b if machine==0x14c else 0x20b)):
        raise LaunchError("独立查看器不是匹配架构的 Windows EXE。","Companion EXE does not match the Windows architecture.")


@contextmanager
def companion_lock(root,*,create=False):
    """OS-level Windows file lock releases on process exit; no stale PID takeover."""
    if os.name!="nt":raise LaunchError("独立原生查看器锁仅供 Windows。","Native companion locking is Windows-only.")
    import msvcrt
    lock=_check_path(root,LOCK_REL)
    if create:lock.parent.mkdir(parents=True,exist_ok=True)
    if not lock.parent.is_dir():raise LaunchError("尚未构建独立查看器。","Companion is not built; run explicit build.")
    with lock.open("a+b") as f:
        if f.seek(0,os.SEEK_END)==0:f.write(b"0");f.flush()
        f.seek(0)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise LaunchError("独立查看器正在运行或构建，请关闭后再试。","Companion is running or building; close it before retrying.") from None
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


@contextmanager
def local_run_lock(root):
    with companion_lock(root):
        validate_build(root)
        yield


def binary_identity(root):
    exe=_check_path(root,EXE_REL)
    if not exe.is_file():raise LaunchError("本地尚未构建独立查看器。","Companion has not been built locally; run explicit build.")
    verify_pe(exe)
    sha,size=hash_file(exe,256*1024*1024)
    return dict(schema=1,example=NAME,version=__version__,source_sha256=source_sha(root),binary_sha256=sha,binary_size=size)


def validate_build(root):
    identity=binary_identity(root);stamp=_check_path(root,STAMP_REL)
    if not stamp.is_file():raise LaunchError("独立查看器缺少本地构建验证记录，请显式 build。","Companion build validation record is missing; run explicit build.")
    with stamp.open("rb") as f:
        raw=f.read(4097)
    if len(raw)>4096:raise LaunchError("独立查看器构建记录无效。","Companion build record is invalid.")
    try:
        def pairs(entries):
            result={}
            for key,value in entries:
                if key in result:raise ValueError("duplicate")
                result[key]=value
            return result
        stored=json.loads(raw,object_pairs_hook=pairs)
    except (ValueError,UnicodeError):raise LaunchError("独立查看器构建记录无效。","Companion build record is invalid.") from None
    if (not isinstance(stored,dict) or set(stored)!=set(identity) or type(stored.get("schema")) is not int or
        type(stored.get("binary_size")) is not int or not all(isinstance(stored.get(k),str) and HASH.fullmatch(stored[k]) for k in ("source_sha256","binary_sha256")) or
        stored!=identity):
        raise LaunchError("独立查看器构建已陈旧或文件改变，请显式 build。","Companion build is stale or changed; run explicit build.")
    return identity


def stamp_build(root,source_before):
    identity=binary_identity(root)
    if identity["source_sha256"]!=source_before:raise LaunchError("构建过程中源码发生变化，请重新 build。","Source changed during build; run explicit build again.")
    dest=_check_path(root,STAMP_REL);parent=dest.parent
    # Atomically replace only the developer build record, not any executable.
    fd,temp=tempfile.mkstemp(prefix=".host-view-build-",dir=str(parent))
    try:
        with os.fdopen(fd,"w",encoding="utf8") as f:
            json.dump(identity,f,sort_keys=True);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(temp,dest)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    return validate_build(root)


def installed_cargo():
    rustup=shutil.which("rustup.exe")
    if rustup:
        # Only list installed toolchains. Never invoke install/default/update;
        # rustup run targets an explicitly already installed MSVC toolchain.
        result=subprocess.run([rustup,"toolchain","list"],capture_output=True,text=True,timeout=10)
        if result.returncode:raise LaunchError("无法读取本机已安装 Rust 工具链。","Cannot read locally installed Rust toolchains.")
        rows=[]
        for line in result.stdout.splitlines():
            fields=line.split()
            if fields and TOOLCHAIN.fullmatch(fields[0]):rows.append((fields[0],line))
        if not rows:raise LaunchError("请先手动安装 Rust Windows MSVC 工具链，再显式 build。","Install the Rust Windows MSVC toolchain manually before explicit build.")
        arch={"AMD64":"x86_64","x86_64":"x86_64","ARM64":"aarch64","aarch64":"aarch64","x86":"i686"}.get(platform.machine())
        matching=[row for row in rows if "-"+arch+"-pc-windows-msvc" in row[0]] if arch else rows
        if not matching:raise LaunchError("未找到匹配当前 Windows 架构的 Rust MSVC 工具链。","No installed Rust MSVC toolchain matches the Windows architecture.")
        preferred=next((name for name,row in matching if "(active" in row or "(default" in row),None)
        preferred=preferred or next((name for name,row in matching if name.startswith("stable-")),None) or matching[0][0]
        return [rustup,"run",preferred,"cargo"]
    cargo=shutil.which("cargo.exe")
    if not cargo:raise LaunchError("未找到已安装 Cargo。请手动配置 Rust/C++ 构建环境。","Installed Cargo not found; configure Rust/C++ locally.")
    return [cargo]


def build(root=ROOT):
    root=Path(root);before=source_sha(root);expected=_check_path(root,EXE_REL)
    target=_check_path(root,"desktop/native/target")
    command=installed_cargo()+["build","--manifest-path",str(_check_path(root,"desktop/native/Cargo.toml")),
        "--target-dir",str(target),"--release","--locked","--offline","--example",NAME,
        "--features","custom-protocol,host-view-companion","--message-format=json-render-diagnostics"]
    status("显式离线构建独立查看器，不下载依赖、不替换正式 EXE。","Explicit offline companion build; no downloads or replacement of the release EXE.",flush=True)
    env=dict(os.environ,CARGO_NET_OFFLINE="true")
    proc=subprocess.Popen(command,cwd=str(root),stdout=subprocess.PIPE,text=True,encoding="utf8",errors="replace",env=env)
    found=False
    try:
        for line in proc.stdout:
            try:event=json.loads(line)
            except ValueError:continue
            if event.get("reason")=="compiler-message":
                rendered=event.get("message",{}).get("rendered")
                if rendered:status(rendered,stream=sys.stderr,end="")
            elif event.get("reason")=="compiler-artifact":
                target_info=event.get("target",{});exe=event.get("executable")
                if target_info.get("name")==NAME and target_info.get("kind")==["example"] and exe:
                    if Path(exe).resolve()!=expected.resolve():raise LaunchError("独立构建产物路径与固定位置不一致。","Companion build artifact did not match the fixed destination.")
                    found=True
        if proc.wait()!=0 or not found:
            raise LaunchError("离线构建失败；请手动准备已锁定依赖和 C++ 工具链，本启动器不会下载。","Offline build failed; prepare the locked dependencies and C++ toolchain manually. No download was attempted.")
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
        proc.stdout.close()
    return stamp_build(root,before)


def main(argv=None):
    default_interactive=argv is None and len(sys.argv)==1 and sys.stdin.isatty() and sys.stderr.isatty()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",nargs="?",choices=("check","build","run","panel"),default="check")
    args=parser.parse_args(argv)
    if args.mode=="panel":
        # This is source Python + installed Tk only. Do not inspect, build or
        # start the separate WebView2 companion EXE.
        from tools.host_view_native_panel import main as native_panel
        return native_panel([])
    if os.name!="nt":
        status("此独立启动器仅供 Windows source-native 开发版。其他系统请使用 --browser。","This source-native launcher is Windows-only. On other systems use --browser.",stream=sys.stderr);return 2
    try:
        if args.mode=="build":
            with companion_lock(ROOT,create=True):result=build(ROOT)
        else:result=validate_build(ROOT)
        status("独立宿主查看器构建检查通过： "+result["version"],"Companion build check passed: "+result["version"],flush=True)
        if args.mode=="run":
            from tools.launch_host_view_companion import main as launch
            return launch([])
        status("显式离线构建：launchers\\windows\\StartHostViewCompanion.cmd build","Explicit offline build: launchers\\windows\\StartHostViewCompanion.cmd build")
        status("启动：launchers\\windows\\StartHostViewCompanion.cmd run","Run: launchers\\windows\\StartHostViewCompanion.cmd run")
        status("独立原生面板：StartHostViewCompanion.cmd panel（无需构建 EXE）",
               "Native panel: StartHostViewCompanion.cmd panel (no EXE build needed)")
        return 0
    except (LaunchError,OSError,ValueError,subprocess.SubprocessError):
        exc=sys.exc_info()[1]
        if isinstance(exc,LaunchError):
            status(str(exc),exc.english,stream=sys.stderr)
        else:
            # No private paths or input; keep the actual exception category.
            status("独立查看器检查或构建失败："+type(exc).__name__,
                   "Companion check or build failed: "+type(exc).__name__,stream=sys.stderr)
        status("检查：StartHostViewCompanion.cmd check；显式离线构建：StartHostViewCompanion.cmd build；启动：StartHostViewCompanion.cmd run。","Check: StartHostViewCompanion.cmd check; explicit offline build: StartHostViewCompanion.cmd build; run: StartHostViewCompanion.cmd run.",stream=sys.stderr)
        return 2
    finally:
        if default_interactive:
            from workflow_studio.runtime.bridge.terminal_input import read_terminal
            try:read_terminal("按 Enter 关闭检查窗口。")
            except (RuntimeError,EOFError,KeyboardInterrupt):pass

if __name__=="__main__":raise SystemExit(main())
