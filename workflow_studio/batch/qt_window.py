"""Persistent batch queue window, shared by both Qt workspaces."""
import os
from pathlib import Path
import sys
import time
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from workflow_studio.compact_status import CompactStatusLabel
from zgy_ui.widgets import GlassCard,label,button
from zgy_ui.theme import apply_theme,theme_for
from workflow_studio.presentation import inherited_theme
from .store import QueueStore
from .runner import BatchRunner,estimate

WINDOWS={}
STATE={"queued":"等待","running":"执行中","paused":"已暂停","failed":"失败","unknown":"待核对","succeeded":"已验证","archived":"人工归档"}

def _key(config,host):
    return str(Path(config).resolve()).casefold(),host

def busy(config,host):
    window=WINDOWS.get(_key(config,host))
    return bool(window and window.runner.busy)

def open_queue(owner):
    key=_key(owner.config,owner.host_filter)
    win=WINDOWS.get(key)
    if win is None:
        win=BatchQueueWindow(owner)
        WINDOWS[key]=win
        win.destroyed.connect(lambda *_:WINDOWS.pop(key,None))
    else:win.owner=owner
    current=inherited_theme(owner)
    if win.property("dqTheme")!=current:apply_theme(win,current);win.style_table()
    if not win.timer.isActive():win.timer.start()
    win.show();win.raise_();win.activateWindow();win.refresh(True)
    return win

def fmt_time(value):
    if value is None:return "—"
    n=max(0,int(value+.5))
    return f"{n//3600:02d}:{n//60%60:02d}:{n%60:02d}" if n>=3600 else f"{n//60:02d}:{n%60:02d}"

class BatchQueueWindow(w.QDialog):
    def __init__(self,owner):
        super().__init__(owner,c.Qt.Window)
        self.owner=owner;self.store=QueueStore(owner.config,owner.host_filter)
        self.runner=BatchRunner(self.store);self.rows=[];self.last_rows=None;self.last_log="";self.next_refresh=0
        self.setWindowTitle("Zgy Workflow Studio · 批量队列");self.resize(1040,660);self.setMinimumSize(550,440)
        self.setAcceptDrops(True)
        outer=w.QVBoxLayout(self);outer.setContentsMargins(12,12,12,12)
        header=GlassCard("批量生产队列");outer.addWidget(header)
        intro=label("拖入多个场景批量执行；回执本地保存，重启可续跑，不覆盖已有输出。","muted")
        intro.setWordWrap(True);header.content.addWidget(intro)
        metric=w.QHBoxLayout();header.content.addLayout(metric)
        self.summary=label("已验证 0 / 0");self.summary.setStyleSheet("font-size:16px;font-weight:600");metric.addWidget(self.summary)
        self.eta_label=label("队列预计剩余：学习中","muted");self.eta_label.setAlignment(c.Qt.AlignRight|c.Qt.AlignVCenter);metric.addWidget(self.eta_label,1)
        self.overall=w.QProgressBar();self.overall.setRange(0,1);self.overall.setValue(0);self.overall.setFormat("%v / %m");self.overall.setFixedHeight(18);header.content.addWidget(self.overall)
        self.details=label("等待开始","muted");self.details.setWordWrap(True);header.content.addWidget(self.details)
        self.phase=w.QProgressBar();self.phase.setRange(0,1);self.phase.setValue(0);self.phase.setFormat("等待测量");self.phase.setFixedHeight(18);header.content.addWidget(self.phase)
        row=w.QHBoxLayout();outer.addLayout(row)
        self.add_current=button("加入当前流程",self.enqueue_current)
        self.add_files=button("批量场景…",self.choose_files)
        self.add_folder=button("文件夹",self.choose_folder)
        self.move_up=button("上移组",lambda:self.move_group(-1))
        self.move_down=button("下移组",lambda:self.move_group(1))
        self.remove_button=button("移除未完成",self.remove)
        for b in (self.add_current,self.add_files,self.add_folder,self.move_up,self.move_down,self.remove_button):row.addWidget(b)
        self.table=w.QTableWidget(0,6);self.table.setHorizontalHeaderLabels(["场景 / 流程","DCC","模块","状态","耗时","说明"])
        self.table.setSelectionBehavior(w.QAbstractItemView.SelectRows);self.table.setSelectionMode(w.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(w.QAbstractItemView.NoEditTriggers);self.table.setAcceptDrops(False)
        self.table.verticalHeader().hide();self.table.verticalHeader().setDefaultSectionSize(29);self.table.setAlternatingRowColors(True);self.table.setShowGrid(False);self.table.setMinimumHeight(126);hdr=self.table.horizontalHeader()
        hdr.setSectionResizeMode(0,w.QHeaderView.Stretch);hdr.setSectionResizeMode(1,w.QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2,w.QHeaderView.ResizeToContents);hdr.setSectionResizeMode(3,w.QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4,w.QHeaderView.ResizeToContents);hdr.setSectionResizeMode(5,w.QHeaderView.Stretch)
        outer.addWidget(self.table,3)
        exe=w.QHBoxLayout();outer.addLayout(exe)
        self.program_fields={};saved=self.store.programs()
        for host in ("maya","blender"):
            if owner.host_filter and host!=owner.host_filter:continue
            exe.addWidget(label(host.capitalize(),"muted"));field=w.QLineEdit(saved.get(host,"") or (owner.executables[host].text() if host in owner.executables else ""))
            field.setPlaceholderText("mayapy.exe" if host=="maya" else "blender.exe")
            exe.addWidget(field,1);self.program_fields[host]=field
            exe.addWidget(button("…",lambda h=host:self.choose_program(h)))
            field.editingFinished.connect(lambda:self.safe(lambda:self.store.save_programs(self.programs())))
        row2=w.QHBoxLayout();outer.addLayout(row2)
        self.start_button=button("开始 / 继续",self.start,"primary")
        self.pause_button=button("暂停队列",self.pause);self.pause_button.setToolTip("完成当前任务后暂停，保留所有已验证输出")
        self.cancel_button=button("取消当前",self.cancel);self.cancel_button.setToolTip("终止当前后台任务并暂停后续任务")
        self.archive_button=button("归档待核对",self.archive)
        self.log_button=button("日志目录",self.open_log)
        self.clear_button=button("隐藏完成",self.clear_verified)
        for b in (self.start_button,self.pause_button,self.cancel_button,self.archive_button,self.log_button,self.clear_button):row2.addWidget(b)
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMinimumHeight(48);self.log.setMaximumHeight(90);self.log.setMaximumBlockCount(650)
        outer.addWidget(self.log,1)
        self.status=CompactStatusLabel("准备就绪");self.status.setWordWrap(True);footer=w.QHBoxLayout();outer.addLayout(footer);footer.addWidget(self.status,1)
        self.hide_button=button("关闭 / 隐藏",self.close);footer.addWidget(self.hide_button)
        self.timer=c.QTimer(self);self.timer.setInterval(200);self.timer.timeout.connect(self.tick);self.timer.start()
        apply_theme(self, inherited_theme(self.parentWidget()));self.style_table();self.refresh(True)

    def style_table(self):
        t=theme_for(self)
        self.table.setStyleSheet(
            "QTableWidget{background:"+t["input"]+";alternate-background-color:"+t["surface"]+
            ";color:"+t["text"]+";border:1px solid "+t["border"]+";border-radius:7px;padding:2px;selection-background-color:"+t["selected"]+";selection-color:"+t["text"]+";}"
            "QTableWidget::item{padding:3px 6px;border:0px;}QTableWidget::item:selected{background:"+t["selected"]+";color:"+t["text"]+";}"
            "QHeaderView{background:"+t["panel"]+";color:"+t["muted"]+";}QHeaderView::section{background:"+t["panel"]+
            ";color:"+t["muted"]+";font-weight:600;padding:5px 6px;border:0px;border-bottom:1px solid "+t["border"]+";}"
        )
        palette=self.table.palette()
        for role,key in ((g.QPalette.Base,"input"),(g.QPalette.AlternateBase,"surface"),(g.QPalette.Text,"text"),(g.QPalette.Highlight,"selected"),(g.QPalette.HighlightedText,"text")):
            palette.setColor(role,g.QColor(t[key]))
        self.table.setPalette(palette)
        for bar in (self.overall,self.phase):
            bar.setStyleSheet("QProgressBar{background:"+t["input"]+";border:1px solid "+t["border"]+";border-radius:6px;color:"+t["text"]+";text-align:center;font-size:11px;}QProgressBar::chunk{background:"+t["selected"]+";border-radius:5px;}")

    def selected(self):
        item=self.table.item(self.table.currentRow(),0)
        return item.data(c.Qt.UserRole) if item else None

    def safe(self,fn):
        try:result=fn();self.refresh(True);return result
        except Exception as exc:self.status.setText("错误 · "+str(exc));return None

    def enqueue_current(self):
        def action():
            ids=self.store.add_workflow(self.owner.document());self.status.setText(f"已添加 {len(ids)} 个任务");return ids
        return self.safe(action)

    def enqueue_paths(self,paths):
        def action():
            ids,ignored=self.store.add_scenes(self.owner.document(),paths)
            self.status.setText(f"已添加 {len(ids)} 个任务"+(f"；忽略 {len(ignored)} 个非目标文件" if ignored else ""));return ids
        return self.safe(action)

    def choose_files(self):
        host=self.owner.host_filter
        filters="Maya (*.ma *.mb)" if host=="maya" else "Blender (*.blend)" if host=="blender" else "Scene (*.ma *.mb *.blend)"
        files,_=w.QFileDialog.getOpenFileNames(self,"选择批量场景","",filters)
        if files:self.enqueue_paths(files)

    def choose_folder(self):
        folder=w.QFileDialog.getExistingDirectory(self,"选择包含场景的文件夹")
        if folder:self.enqueue_paths([folder])

    def choose_program(self,host):
        f=self.program_fields[host]
        path,_=w.QFileDialog.getOpenFileName(self,"选择宿主可执行文件",f.text(),"Executable (*.exe);;All files (*)")
        if path:f.setText(path);self.safe(lambda:self.store.save_programs(self.programs()))

    def clear_verified(self):
        if self.runner.busy:return
        if w.QMessageBox.question(self,"隐藏已验证历史","仅隐藏完成的任务记录，保留原回执和输出文件。继续？",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)==w.QMessageBox.Yes:
            self.safe(self.store.clear_verified)

    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):event.acceptProposedAction()
        else:event.ignore()

    def dropEvent(self,event):
        paths=[u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths and self.enqueue_paths(paths):event.acceptProposedAction()
        else:event.ignore()

    def programs(self):
        values={key:v.text() for key,v in self.program_fields.items()}
        if self.owner.host_filter=="maya" and not values.get("maya"):
            exe=Path(sys.executable)
            fallback=exe.with_name("mayapy.exe" if os.name=="nt" else "mayapy")
            if exe.name.lower().startswith(("maya","mayapy")) and fallback.is_file():values["maya"]=str(fallback)
        return values

    def start(self):
        def action():
            for win in w.QApplication.topLevelWidgets():
                active=getattr(win,"_active_run",None)
                running=bool(active() is not None) if callable(active) else getattr(getattr(win,"process",None),"busy",False)
                if getattr(win,"config",None)==self.owner.config and getattr(win,"host_filter",None)==self.owner.host_filter and running:
                    raise RuntimeError("请等待当前普通流程结束")
            self.runner.start(self.programs())
        return self.safe(action)

    def pause(self):self.runner.pause();self.refresh(True)
    def cancel(self):self.runner.cancel();self.refresh(True)
    def move_group(self,delta):
        ident=self.selected()
        if ident is not None:self.safe(lambda:self.store.move_group(ident,delta))
    def remove(self):
        ident=self.selected()
        if ident is not None:self.safe(lambda:self.store.remove(ident))
    def archive(self):
        ident=self.selected()
        if ident is None:return
        if w.QMessageBox.question(self,"归档待核对任务","仅确认后台已退出才可归档。该任务不会被标为成功，保留现有文件和输出保留记录。继续？",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)==w.QMessageBox.Yes:
            self.safe(lambda:self.store.archive_unknown(ident))
    def open_log(self):
        row=next((r for r in self.rows if r["id"]==self.selected()),None)
        dest=self.store.attempt_path(row["attempt"]) if row and row["attempt"] else self.store.directory
        g.QDesktopServices.openUrl(c.QUrl.fromLocalFile(str(dest)))

    def refresh(self,force=False):
        now=time.monotonic()
        if not force and now<self.next_refresh:return
        self.next_refresh=now+.7
        try:
            rows=self.store.rows()
            records=[(r["id"],r["state"],r["message"],r["elapsed"],r["attempt"]) for r in rows]
            if records!=self.last_rows:
                previous=self.last_rows or []
                same_order=[x[0] for x in previous]==[x[0] for x in records]
                old=self.selected()
                self.table.setUpdatesEnabled(False)
                if not same_order:self.table.setRowCount(len(rows))
                try:
                    for i,r in enumerate(rows):
                        if same_order and previous[i]==records[i]:continue
                        self._update_row(i,r)
                        if r["id"]==old:self.table.selectRow(i)
                finally:self.table.setUpdatesEnabled(True)
                self.last_rows=records;self.rows=rows
            else:self.rows=rows
            verified=sum(r["state"]=="succeeded" for r in rows);archived=sum(r["state"]=="archived" for r in rows)
            self.overall.setRange(0,max(1,len(rows)));self.overall.setValue(verified+archived)
            self.overall.setFormat(f"已验证 {verified} / {len(rows)}"+(f" · 归档 {archived}" if archived else ""))
            timing=estimate(rows,self.runner.current["id"] if self.runner.current else None,self.runner.elapsed,history_rows=self.store.timing_history())
            eta=fmt_time(timing["seconds"]) if timing["seconds"] is not None else f"学习中（{timing['covered']}/{timing['remaining']} 有历史样本）"
            self.summary.setText(f"已验证 {verified} / {len(rows)}");self.eta_label.setText("队列预计剩余："+eta)
            self.start_button.setEnabled(not self.runner.busy)
            self.pause_button.setEnabled(self.runner.busy and not self.runner.pause_requested)
            self.cancel_button.setEnabled(self.runner.busy and not self.runner.cancel_requested)
            self.archive_button.setEnabled(not self.runner.busy);self.clear_button.setEnabled(not self.runner.busy)
            for field in self.program_fields.values():field.setEnabled(not self.runner.busy)
        except (ValueError,OSError,RuntimeError) as exc:self.status.setText(str(exc))

    def _update_row(self,i,r):
        values=(Path(r["draft"]["source"]).name+" / "+r["workflow"],r["draft"]["host"].capitalize(),
                r["label"],STATE.get(r["state"],r["state"]),fmt_time(r["elapsed"]),r["message"])
        for j,text in enumerate(values):
            item=w.QTableWidgetItem(str(text));item.setToolTip(str(text))
            if j==0:item.setData(c.Qt.UserRole,r["id"]);item.setToolTip(r["draft"]["source"]+"\n"+r["workflow"])
            if j==3:
                key={"succeeded":"good","running":"accent","paused":"warn","failed":"danger","unknown":"warn","archived":"muted"}.get(r["state"],"muted")
                item.setForeground(g.QBrush(g.QColor(theme_for(self)[key])))
            self.table.setItem(i,j,item)

    def tick(self):
        if self.runner.busy:
            self.runner.poll()
            self.status.setText(self.runner.state+" · "+self.runner.message)
        if not self.isVisible() and not self.runner.busy:self.timer.stop();return
        self.refresh()
        e=self.runner.progress;done=e.get("done");total=e.get("total")
        stage=e.get("stage","等待" if not self.runner.busy else "宿主处理中")
        stage_eta=self.runner.stage_eta
        self.details.setText(stage+" · "+str(e.get("detail",""))+" · 当前耗时 "+fmt_time(self.runner.elapsed)+(f" · 阶段剩余 {fmt_time(stage_eta)}" if stage_eta is not None else ""))
        if isinstance(total,(int,float)) and isinstance(done,(int,float)) and total>0 and 0<=done<=total:
            self.phase.setRange(0,1000);self.phase.setValue(int(done/total*1000))
            if stage in ("校验产物","复核历史产物"):
                unit=1024**3 if total>=1024**3 else 1024**2
                text=f"{done/unit:.2f} / {total/unit:.2f} "+("GiB" if unit==1024**3 else "MiB")
            else:text=f"{done:,} / {total:,}"
            self.phase.setFormat(text+f" · {done/total:.1%}")
        elif self.runner.busy:self.phase.setRange(0,0);self.phase.setFormat("未提供可量化进度")
        else:self.phase.setRange(0,1);self.phase.setValue(0);self.phase.setFormat("等待")
        if self.last_log!=self.runner.log_tail:
            self.last_log=self.runner.log_tail;self.log.setPlainText(self.last_log);self.log.moveCursor(g.QTextCursor.End)
        # When terminal state arrives, buttons must refresh immediately.
        if not self.runner.busy and not self.start_button.isEnabled():self.refresh(True)

    def closeEvent(self,event):
        # Explicitly hide the modeless queue while active; parent cannot be
        # destroyed until the runner pauses. Unlike a modal, this never traps user.
        event.accept();self.hide()
        if not self.runner.busy:self.timer.stop()
