"""Explicit, reviewed module catalog for the graph library (no server required)."""
from pathlib import Path
from dataclasses import asdict
import json
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from zgy_ui.theme import apply_theme
from workflow_studio.presentation import inherited_theme
from .module_gallery import ModuleGallery,META_ROLE
from .module_center import CatalogWorker
from .registry import CatalogClient,prepare_graph_submission,relative_manifest,share_link
from .storage import ModuleLibrary

def write_submission(root,manifest,entry):
    """Create a new PR candidate directory; never upload or overwrite anything."""
    root=Path(root)
    root.mkdir(parents=True,exist_ok=False)
    path=root/relative_manifest(entry.ref);path.parent.mkdir(parents=True,exist_ok=False)
    path.write_bytes((json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())
    (root/"index-entry.json").write_bytes((json.dumps(asdict(entry),ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())
    (root/"REVIEW.txt").write_text("Review all metadata and module rights. Merge the manifest to registry/"+
        relative_manifest(entry.ref)+" and append index-entry.json to registry/index.json. Submit a GitHub pull request. The following link is NOT installable until the reviewed catalog contains this exact version and digest:\n"+share_link(entry)+"\n",encoding="utf-8")
    return root

class GraphCatalog(w.QDialog):
    def __init__(self,directory,host=None,client=None,parent=None):
        super().__init__(parent)
        self.directory=directory;self.host=host;self.client=client or CatalogClient()
        self.worker=None;self.last_installed=None;self.entries=[]
        self.setWindowTitle("官方模块中心 · GitHub");self.resize(720,600)
        layout=w.QVBoxLayout(self)
        title=w.QLabel("官方模块中心");font=title.font();font.setPointSize(15);font.setBold(True);title.setFont(font);layout.addWidget(title)
        intro=w.QLabel("无需服务器。仅提供经过审核的固定版本；不会自动更改已有工作流。");intro.setWordWrap(True);layout.addWidget(intro)
        self.gallery=ModuleGallery();self.gallery.category_bar.hide();layout.addWidget(self.gallery,1)
        self.info=w.QLabel("点击检查目录以获取公开模块。");self.info.setWordWrap(True);layout.addWidget(self.info)
        row=w.QHBoxLayout();layout.addLayout(row)
        self.check=w.QPushButton("检查目录");self.install=w.QPushButton("安装选中版本");self.copy=w.QPushButton("复制分享链接");self.finish=w.QPushButton("关闭")
        for b in (self.check,self.install,self.copy,self.finish):row.addWidget(b)
        self.check.clicked.connect(self.refresh);self.install.clicked.connect(self.install_selected);self.copy.clicked.connect(self.copy_selected);self.finish.clicked.connect(self.accept)
        self.gallery.currentItemChanged.connect(lambda *_:self.selection());self.gallery.itemDoubleClicked.connect(lambda _:self.install_selected())
        apply_theme(self, inherited_theme(self.parentWidget()));self.buttons()
    def selected(self):
        item=self.gallery.currentItem()
        return item.data(c.Qt.UserRole) if item else None
    def selection(self):
        ref=self.selected()
        if ref and self.client.entries and ref in self.client.entries:
            e=self.client.entries[ref];self.info.setText(e.ref+" · "+e.description)
        self.buttons()
    def buttons(self):
        busy=self.worker is not None;selected=self.selected()
        self.check.setEnabled(not busy);self.finish.setEnabled(not busy);self.install.setEnabled(not busy and bool(selected));self.copy.setEnabled(not busy and bool(selected))
    def _start(self,fn,then):
        if self.worker is not None:return
        self.worker=CatalogWorker(fn,self);self._then=then
        self.worker.result.connect(self._result,c.Qt.QueuedConnection);self.worker.finished.connect(self._finished)
        self.info.setText("正在处理固定版本…");self.buttons();self.worker.start()
    @c.Slot(object,str)
    def _result(self,value,error):
        if error:self.info.setText(error)
        else:
            try:self._then(value)
            except (ValueError,OSError,RuntimeError,TypeError) as exc:self.info.setText(str(exc))
    @c.Slot()
    def _finished(self):
        worker=self.worker;self.worker=None;worker.deleteLater();self.buttons()
    def refresh(self):
        self._start(self.client.refresh,self.display)
    def display(self,entries):
        self.entries=[e for e in entries if not self.host or e.dcc in (self.host,"common")]
        installed={m["module_id"]+"@"+m["version"] for m in ModuleLibrary(self.directory).load()}
        self.gallery.clear()
        for entry in self.entries:
            item=w.QListWidgetItem(entry.name);item.setData(c.Qt.UserRole,entry.ref)
            tags={"maya":["maya"],"blender":["blender"],"common":["common"],"multi":["maya","blender"]}[entry.dcc]
            label={"maya":"Maya","blender":"Blender","common":"通用","multi":"跨 DCC"}[entry.dcc]
            subtitle=("已安装" if entry.ref in installed else "可安装")+" · "+entry.ref.rsplit("@",1)[1]
            item.setData(META_ROLE,dict(title=entry.name,dcc=label,category="组合",description=entry.description,
                                        subtitle=subtitle,glyph="layers",tags=tags))
            item.setToolTip(entry.ref+"\n"+entry.description)
            self.gallery.addItem(item)
        self.info.setText("已检查 %d 个审核版本。单击查看说明，双击或按安装。" % len(self.entries));self.buttons()
    def install_selected(self):
        ref=self.selected()
        if not ref or self.worker is not None:return
        entry=self.client.entries.get(ref)
        if not entry or (self.host and entry.dcc not in (self.host,"common")):return
        self._start(lambda:self.client.install(ref,ModuleLibrary(self.directory)),lambda _:self._installed(ref))
    def _installed(self,ref):
        self.last_installed=ref;self.display(list(self.client.entries.values()));self.info.setText("已安装 "+ref+"，原有工作流保持原版本。")
    def copy_selected(self):
        ref=self.selected()
        if ref and self.client.entries and ref in self.client.entries:
            w.QApplication.clipboard().setText(share_link(self.client.entries[ref]));self.info.setText("已复制精确版本 + SHA256 分享链接。")
    def reject(self):
        if self.worker is None:super().reject()
    def closeEvent(self,event):
        if self.worker is not None:event.ignore();return
        super().closeEvent(event)
