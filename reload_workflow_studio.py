"""Maya developer-only reload: same checkout, unchanged selected UI Kit."""
import ast
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
PREFIX="workflow_studio"
ENTRY="maya_workflow_studio"


class _SourceLoader(importlib.machinery.SourceFileLoader):
    # A development pull may leave a same-size/same-timestamp .pyc. Always use
    # the current source for Studio modules, without changing global Python flags.
    def get_code(self,fullname):
        return self.source_to_code(self.get_data(self.path),self.path)
    def set_data(self,path,data,*args,**kwargs):
        return None


class _StudioSourceFinder(importlib.abc.MetaPathFinder):
    def __init__(self,root):
        self.root=root
        self._zgy_studio_dev_root=str(root)
    def find_spec(self,fullname,path=None,target=None):
        if fullname==ENTRY:
            source=self.root/(ENTRY+".py");locations=None
        elif fullname==PREFIX or fullname.startswith(PREFIX+"."):
            parts=fullname.split(".")
            if not all(part.isidentifier() for part in parts):return None
            base=self.root.joinpath(*parts)
            init=base/"__init__.py"
            if init.is_file():source=init;locations=[str(base)]
            else:source=base.with_suffix(".py");locations=None
        else:return None
        if not source.is_file():return None
        source=source.resolve()
        try:source.relative_to(self.root)
        except ValueError:raise RuntimeError("工作台源码路径无效，停止重载")
        return importlib.util.spec_from_file_location(fullname,str(source),
                    loader=_SourceLoader(fullname,str(source)),submodule_search_locations=locations)


def _version(package):
    tree=ast.parse((package/"__init__.py").read_text(encoding="utf-8-sig"))
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="__version__" for t in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("无法确认 UI Kit 版本，停止重载")


def _verify_origin(root):
    for name,expected in ((PREFIX,root/PREFIX/"__init__.py"),(ENTRY,root/(ENTRY+".py"))):
        loaded=sys.modules.get(name)
        if loaded is not None and Path(loaded.__file__).resolve()!=expected.resolve():
            raise RuntimeError("检测到不同目录的工作台。切换安装目录必须重启 Maya。")


def _verify_kit(root,config):
    kit=sys.modules.get("zgy_ui")
    if kit is None:return
    package=Path(kit.__file__).resolve().parent
    bundled=root/"zgy_ui"
    cache=(Path(config) if config is not None else root/"config"/"workflow_studio")/"ui_kit_cache"
    if package!=bundled.resolve():
        try:package.relative_to(cache.resolve())
        except ValueError:raise RuntimeError("当前 Maya 已加载其他目录的 UI Kit，需要重启。")
    # When a verified cache version is selected, it is intentionally newer
    # than the bundled fallback. Comparing the fallback's version here made
    # every restart into an updated Kit permanently unable to reload Studio.
    # The actual live package and the next startup selection must agree.
    loaded_version=kit.__version__
    disk_version=_version(package)
    if disk_version!=loaded_version:
        raise RuntimeError("当前 UI Kit v%s 的源文件已变为 v%s，需要重启 Maya。"%(loaded_version,disk_version))
    # An explicitly activated cache version must not silently change in a live
    # Maya process. Use the updater in the verified root, no unrelated imports.
    spec=importlib.util.spec_from_file_location("_zgy_studio_reload_update",str(bundled/"update.py"))
    updater=importlib.util.module_from_spec(spec);spec.loader.exec_module(updater)
    choice=updater.startup_selection(cache,bundled)
    if choice["source"]=="none":
        raise RuntimeError("无法确认下一次启动的 UI Kit，需要重启 Maya："+str(choice["reason"]))
    selected=Path(choice["package"]).resolve()
    selected_version=_version(selected)
    if selected!=package or selected_version!=loaded_version:
        raise RuntimeError("当前 UI Kit v%s；下次启动将使用 v%s（%s）。请重启 Maya 一次；不会热重载 Qt 组件库。"%(
            loaded_version,selected_version,"已激活缓存" if choice["source"]=="cache" else "内置版本"))


def _verify_bridge_idle():
    # A native callback or listening worker must not survive a module purge.
    # The light connection is independent of the Qt window lifetime.
    adapter=sys.modules.get(PREFIX+".runtime.adapters.maya.bridge")
    if adapter is not None:
        server=adapter.connection()
        if server is not None:
            raise RuntimeError("请先在 Maya 本机连接窗口断开宿主连接，再热重载工作台。")


def _check_sources(root):
    entry=root/(ENTRY+".py")
    if not entry.is_file() or not (root/PREFIX/"__init__.py").is_file():
        raise RuntimeError("请解压完整工作台，而不是单独复制重载脚本。")
    for path in [entry]+sorted((root/PREFIX).rglob("*.py")):
        compile(path.read_bytes(),str(path),"exec")


def _close_studio():
    host=sys.modules.get(PREFIX+".qt_host")
    if "zgy_ui.qt" not in sys.modules:return
    from zgy_ui.qt import QtCore as c,QtWidgets as w
    window=getattr(host,"_WINDOW",None)
    if window is not None:
        # closeEvent already rejects running child processes, queue and catalog
        # work and explicitly asks about failed draft persistence.
        if not window.close():
            raise RuntimeError("旧工作台未能关闭，请先停止任务、关闭弹窗并保存草稿。")
        if getattr(host,"_WINDOW",None) is not None:
            c.QCoreApplication.sendPostedEvents(window,c.QEvent.DeferredDelete)
        if getattr(host,"_WINDOW",None) is not None:
            raise RuntimeError("旧工作台尚未释放；停止重载，建议重启 Maya。")
    app=w.QApplication.instance()
    if app:
        for widget in app.topLevelWidgets():
            if type(widget).__module__.startswith(PREFIX+"."):
                raise RuntimeError("还有旧工作台子窗口未释放，请关闭后重试或重启 Maya。")


def reload_core(root,launch,config=None):
    """Internal test seam for a real Qt host. Only Studio modules are purged."""
    root=Path(root).resolve()
    _verify_origin(root)
    _verify_bridge_idle()
    if any(getattr(finder,"_zgy_studio_dev_root",None) not in (None,str(root)) for finder in sys.meta_path):
        raise RuntimeError("另一个工作台目录已开启开发重载，请重启 Maya。")
    _check_sources(root)
    _verify_kit(root,config)
    _close_studio()
    # At this point no live Studio widget owns a callback or running process.
    for name in tuple(sys.modules):
        if name==ENTRY or name==PREFIX or name.startswith(PREFIX+"."):
            sys.modules.pop(name,None)
    sys.meta_path[:]=[finder for finder in sys.meta_path
                      if getattr(finder,"_zgy_studio_dev_root",None)!=str(root)]
    sys.meta_path.insert(0,_StudioSourceFinder(root))
    if str(root) not in sys.path:sys.path.insert(0,str(root))
    importlib.invalidate_caches()
    return launch()


def reload_in_maya():
    from maya import cmds
    if cmds.about(batch=True):raise RuntimeError("此重载入口只用于 Maya 交互界面。")
    return reload_core(ROOT,lambda:importlib.import_module(ENTRY).show())


def onMayaDroppedPythonFile(*_):
    return reload_in_maya()
