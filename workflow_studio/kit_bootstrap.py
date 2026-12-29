"""Per-project UI Kit selection before GUI import; never hot-reload a live host."""
from pathlib import Path
import importlib.abc
import importlib.machinery
import importlib.util
import sys

ROOT=Path(__file__).resolve().parents[1]
BUNDLED=ROOT/"zgy_ui"
def cache_directory(config=None):
    base=Path(config) if config is not None else ROOT/"config"/"workflow_studio"
    return base/"ui_kit_cache"

def trusted_updater():
    path=BUNDLED/"update.py"
    spec=importlib.util.spec_from_file_location("zgy_studio_trusted_kit_update",str(path))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

class _ReadOnlyLoader(importlib.machinery.SourceFileLoader):
    """Use verified source; do not read or write .pyc in immutable cache."""
    def get_code(self,fullname):
        return self.source_to_code(self.get_data(self.path),self.path)
    def set_data(self,path,data,*args,**kwargs):return None

class _KitFinder(importlib.abc.MetaPathFinder):
    def __init__(self,package):self.package=Path(package).resolve()
    def find_spec(self,fullname,path=None,target=None):
        if fullname!="zgy_ui" and not fullname.startswith("zgy_ui."):return None
        parts=fullname.split(".")[1:]
        if not all(p.isidentifier() for p in parts):return None
        base=self.package.joinpath(*parts);init=base/"__init__.py"
        if init.is_file():source=init;locations=[str(base)]
        else:
            source=base.with_suffix(".py");locations=None
            if not source.is_file():return None
        try:source.resolve().relative_to(self.package)
        except ValueError:raise RuntimeError("UI Kit package path invalid")
        loader=_ReadOnlyLoader(fullname,str(source))
        return importlib.util.spec_from_file_location(fullname,str(source),loader=loader,submodule_search_locations=locations)

def prepare_kit(config=None):
    """Return selection; preserve existing process. Cache is immutable.
    
    The official startup selector verifies files without importing them.
    A package-specific loader prevents bytecode writes without changing the
    host's global dont_write_bytecode setting (important inside Maya).
    """
    cache=cache_directory(config)
    loaded=sys.modules.get("zgy_ui")
    if loaded is not None:
        package=Path(getattr(loaded,"__file__","")).resolve().parent
        if package!=BUNDLED.resolve():
            try:package.relative_to(cache.resolve())
            except ValueError:raise RuntimeError("另一套 UI Kit 已在当前进程加载；请重启宿主避免混用。")
        return {"source":"loaded","package":str(package),"reason":"Already loaded; restart to change"}
    updater=trusted_updater()
    choice=updater.startup_selection(cache,BUNDLED)
    if choice["source"]=="none":raise RuntimeError(choice["reason"])
    package=Path(choice["package"]).resolve()
    for finder in sys.meta_path:
        if isinstance(finder,_KitFinder):
            if finder.package!=package:raise RuntimeError("Restart before changing active UI Kit")
            return choice
    # Only our own names are affected, never unrelated Maya or Blender imports.
    sys.meta_path.insert(0,_KitFinder(package))
    return choice
