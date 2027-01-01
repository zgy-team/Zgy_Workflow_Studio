"""Temporary Qt client for the pure local bridge; no direct DCC API calls."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.widgets import label,button
from zgy_ui.theme import apply_theme
from .runtime.bridge.protocol import BridgeError
from .compact_status import CompactStatusLabel
from .bridge_preview_scope import connection_identity

_KEEP_SELECTION=object()

def _error_text(exc):
    if isinstance(exc,BridgeError):
        return {"disconnected":"宿主连接已断开或不可用，请重新配对。",
                "busy":"宿主暂未响应，请在空闲时重试。",
                "session":"配对会话已失效，请重新配对。",
                "protocol":"宿主类型或连接协议不兼容。",
                "bad_request":"配对码或请求格式无效。",
                "host_read":"当前场景暂不可读取，请检查宿主状态。",
                "scene_changed":"场景状态已变化，请重新读取当前场景后再检查。",
                "unsupported":"此宿主尚不支持场景检查。",
                "report_limit":"当前场景超过只读检查的对象数量上限。",
                "auth":"本机配对验证失败。","closed":"宿主连接已停止。"}.get(exc.code,str(exc))
    return str(exc)


class _BridgeWorker(c.QThread):
    result=c.Signal(object,object)
    def __init__(self,action,parent=None):super().__init__(parent);self.action=action
    def run(self):
        try:self.result.emit(self.action(),None)
        except (BridgeError,OSError,ValueError,RuntimeError) as exc:self.result.emit(None,_error_text(exc))

class BridgeMonitor(w.QDialog):
    def __init__(self,hub,parent=None,*,graph_provider=None):
        super().__init__(parent);self.hub=hub;self.worker=None;self._callback=None
        self._records={};self._snapshot_binding=None;self._snapshot_scope=None;self._graph_provider=graph_provider
        self._selection_epoch=0;self._request_selection=None;self._request_connection=None
        self.setWindowTitle("本机宿主连接 · 只读");self.resize(670,510)
        layout=w.QVBoxLayout(self);layout.setContentsMargins(14,14,14,14);layout.setSpacing(7)
        layout.addWidget(label("Maya / Blender 本机连接","heading"))
        layout.addWidget(label("在目标宿主启用只读连接并复制配对码。连接仅支持明确的只读场景查询，不修改或保存场景。","muted"))
        row=w.QHBoxLayout();layout.addLayout(row)
        self.code=w.QLineEdit();self.code.setPlaceholderText("粘贴宿主配对码");self.code.setEchoMode(w.QLineEdit.Password);row.addWidget(self.code,1)
        self.attach_button=button("连接宿主",self.attach,"primary");row.addWidget(self.attach_button)
        self.code.returnPressed.connect(self.attach)
        split=w.QSplitter();layout.addWidget(split,1)
        left=w.QWidget();v=w.QVBoxLayout(left);v.setContentsMargins(0,0,0,0);v.addWidget(label("已连接宿主","heading"))
        self.hosts=w.QListWidget();v.addWidget(self.hosts,1)
        self.refresh_button=button("读取当前场景",self.refresh);v.addWidget(self.refresh_button)
        self.inspect_button=button("检查当前场景",self.inspect);v.addWidget(self.inspect_button)
        self.frame_preview_button=button("预览画布 FBX 帧范围",self.preview_frames);v.addWidget(self.frame_preview_button)
        self.frame_preview_button.setVisible(graph_provider is not None)
        self.target_preview_button=button("检查画布导出对象",self.preview_targets);v.addWidget(self.target_preview_button)
        self.target_preview_button.setVisible(graph_provider is not None)
        self.disconnect_button=button("断开所选连接",self.disconnect);v.addWidget(self.disconnect_button)
        split.addWidget(left)
        right=w.QWidget();v=w.QVBoxLayout(right);v.setContentsMargins(0,0,0,0);v.addWidget(label("场景状态","heading"))
        self.snapshot=w.QPlainTextEdit();self.snapshot.setReadOnly(True);self.snapshot.setPlaceholderText("连接宿主后读取场景")
        v.addWidget(self.snapshot,1);split.addWidget(right);split.setSizes([235,420])
        row=w.QHBoxLayout();layout.addLayout(row)
        self.status=CompactStatusLabel("就绪");row.addWidget(self.status,1)
        self.close_button=button("关闭",self.close);row.addWidget(self.close_button)
        self.hosts.currentItemChanged.connect(self._selection_changed)
        apply_theme(self,parent.window().property("dqTheme") or "liquid-dark" if parent else "liquid-dark")
        self._list()
    def _current(self):
        item=self.hosts.currentItem();return item.data(c.Qt.UserRole) if item else None
    def _selection_stamp(self):
        return self._current(),self._selection_epoch

    def _connection_scope(self,ident,capability="scene.snapshot",host=None,*,paired=True):
        record=self._records.get(ident,{})
        scope=connection_identity(record)
        if (scope is None or scope[0]!=ident or (host is not None and scope[1]!=host)
                or capability not in scope[-1] or (paired and record.get("state")!="paired")):
            return None
        return scope

    def _list(self,selected=_KEEP_SELECTION,*,pick_first=True,expected_identity=None):
        previous=self._current()
        if selected is _KEEP_SELECTION:selected=previous
        self.hosts.blockSignals(True)
        try:
            self.hosts.clear()
            records=self.hub.list_connections();self._records={record["id"]:record for record in records}
            if expected_identity is not None and connection_identity(self._records.get(selected))!=expected_identity:
                selected=previous
            found=False
            for record in records:
                state={"paired":"已配对","busy":"宿主忙","disconnected":"已断开"}.get(record["state"],"未知")
                item=w.QListWidgetItem(record["host"].capitalize()+" "+record["dcc_version"]+" · "+state)
                item.setData(c.Qt.UserRole,record["id"]);self.hosts.addItem(item)
                if record["id"]==selected:self.hosts.setCurrentItem(item);found=True
            if not found:self.hosts.setCurrentRow(0 if pick_first and self.hosts.count() else -1)
        finally:self.hosts.blockSignals(False)
        if previous!=self._current():self._selection_epoch+=1
        if self._snapshot_binding and not self._bound_snapshot(self._current()):self._clear_snapshot()
        self._enabled()

    def _clear_snapshot(self):
        self._snapshot_binding=None;self._snapshot_scope=None;self.snapshot.clear()

    def _selection_changed(self,*_):
        self._selection_epoch+=1;self._clear_snapshot();self.snapshot.setPlaceholderText("点击「读取当前场景」获取选中宿主的实时状态");self._enabled()

    def _bound_snapshot(self,ident):
        return bool(self._snapshot_binding and self._snapshot_binding[0]==ident and
                    self._snapshot_scope is not None and self._snapshot_scope==self._connection_scope(ident))

    def _capture_read(self,ident,capability="scene.snapshot",host=None,*,paired=True,require_snapshot=False):
        scope=self._connection_scope(ident,capability,host,paired=paired)
        if scope is None or self._current()!=ident or (require_snapshot and not self._bound_snapshot(ident)):
            return None
        return self._selection_stamp(),scope

    def _refresh_read_scope(self,read):
        # Refresh the list with its present selection, not the operation's
        # old ID. A manual away/back selection also invalidates the read.
        self._list(pick_first=False)
        selection,scope=read
        if self._selection_stamp()!=selection:
            self.status.setText("宿主选择已变化，请重新读取当前场景。");return False
        if self._connection_scope(selection[0])!=scope:
            self._clear_snapshot();self.status.setText("宿主连接已变化，请重新读取当前场景。");return False
        return True

    def _readback_bound(self,read,snapshot):
        if not self._refresh_read_scope(read):return False
        if not self._bound_snapshot(read[0][0]) or self._snapshot_binding!=(read[0][0],snapshot):
            self._clear_snapshot();self.status.setText("宿主场景绑定已变化，请重新读取当前场景。");return False
        return True

    def _enabled(self):
        busy=self.worker is not None;selected=self._current() is not None
        self.attach_button.setEnabled(not busy);self.code.setEnabled(not busy);self.hosts.setEnabled(not busy)
        self.refresh_button.setEnabled(not busy and selected);self.disconnect_button.setEnabled(not busy and selected);self.close_button.setEnabled(not busy)
        record=self._records.get(self._current(),{})
        identity=self._connection_scope(self._current(),paired=False)
        caps=identity[-1] if identity else ()
        supported="scene.report" in caps
        bound=self._bound_snapshot(self._current())
        self.frame_preview_button.setEnabled(self._graph_provider is not None and not busy and bound and
            self._connection_scope(self._current()) is not None)
        frame_label="Maya 场景 FBX" if record.get("host")=="maya" else "Blender 动画 FBX"
        self.frame_preview_button.setToolTip("从当前画布的 %s 节点读取帧范围；不会执行导出。" % frame_label)
        supports_targets="scene.target-check" in caps
        self.target_preview_button.setEnabled(self._graph_provider is not None and not busy and bound and
            record.get("host")=="blender" and record.get("state")=="paired" and supports_targets)
        self.target_preview_button.setToolTip("检查 FBX / OBJ 精确对象资格，不执行导出" if supports_targets
            else "此宿主或旧连接版本不支持对象资格检查")
        self.inspect_button.setEnabled(not busy and selected and supported and bound and record.get("state")=="paired")
        self.inspect_button.setToolTip(
            "检查已读取的当前场景，不修改或保存场景" if supported and bound
            else "请先读取当前场景" if supported else "当前宿主/连接版本尚不支持场景检查")
    def _start(self,action,callback,*,read=None):
        if self.worker is not None:return
        self._request_selection=read[0] if read else self._selection_stamp()
        self._request_connection=read[1] if read else None
        self._callback=callback;self.worker=_BridgeWorker(action,self)
        self.worker.result.connect(self._result);self.worker.finished.connect(self._finished)
        self.status.setText("正在连接或读取宿主…");self._enabled();self.worker.start()

    def _result(self,value,error):
        if error:
            self._list(pick_first=False)
            if self._request_selection!=self._selection_stamp():
                self.status.setText("宿主选择已变化，请重新读取当前场景。")
                return
            if (self._request_connection is not None and
                    self._connection_scope(self._current(),paired=False)!=self._request_connection):
                self._clear_snapshot();self.status.setText("宿主连接已变化，请重新读取当前场景。")
                return
            self._clear_snapshot();self.status.setText(error)
        elif self._callback:self._callback(value)

    def _finished(self):
        worker=self.worker;self.worker=None;self._callback=None;self._request_selection=None;self._request_connection=None
        if worker:worker.deleteLater()
        self._enabled()

    def attach(self):
        if self.worker is not None:return
        code=self.code.text().strip()
        if not code:self.status.setText("请粘贴宿主配对码");return
        selection=self._selection_stamp()
        self.code.clear();self._clear_snapshot()

        def action():
            ident=self.hub.attach(code)
            scope=next((connection_identity(record) for record in self.hub.list_connections() if record["id"]==ident),None)
            try:return ident,self.hub.snapshot(ident),None,scope
            except BridgeError as exc:return ident,None,_error_text(exc),scope

        def done(value):
            ident,snapshot,error,scope=value
            if self._selection_stamp()!=selection:
                self._list(pick_first=False);self.status.setText("宿主选择已变化；新连接已登记，请选择后读取场景。");return
            # Only an extant, exact pairing may be selected by this explicit
            # attach completion; a superseding attach must not erase the
            # previous, unrelated host selection.
            if scope is None:
                self._list(pick_first=False);self.status.setText("宿主连接已变化，请重新配对或读取当前场景。");return
            self._list(ident,pick_first=False,expected_identity=scope)
            if self._current()!=ident or self._connection_scope(ident,paired=False)!=scope:
                self.status.setText("宿主连接已变化，请重新配对或读取当前场景。");return
            if error:self._clear_snapshot();self.status.setText("已配对；"+error)
            else:self._show_snapshot(snapshot,scope)
        self._start(action,done)

    def refresh(self):
        ident=self._current()
        if self.worker is not None or not ident:return
        read=self._capture_read(ident,paired=False)
        if read is None:return
        self._clear_snapshot()

        def done(snapshot):
            if self._refresh_read_scope(read):self._show_snapshot(snapshot,read[1])
        self._start(lambda:self.hub.snapshot(ident),done,read=read)

    def inspect(self):
        ident=self._current()
        if self.worker is not None:return
        read=self._capture_read(ident,"scene.report",require_snapshot=True)
        if read is None:
            self.status.setText("请先读取当前场景");return
        snapshot=self._snapshot_binding[1]

        def done(report):
            if self._readback_bound(read,snapshot):self._show_inspection(snapshot,report)
        self.snapshot.setPlainText("\n".join(self._snapshot_lines(snapshot)))
        self._start(lambda:self.hub.inspect_scene(ident,snapshot),done,read=read)
        self.status.setText("正在检查当前场景…")

    def preview_frames(self):
        from .bridge_frame_preview import frame_preview_plan, preview_lines
        ident=self._current()
        if self.worker is not None or self._graph_provider is None:return
        read=self._capture_read(ident,require_snapshot=True)
        if read is None:return
        host=read[1][1];snapshot=self._snapshot_binding[1]
        self.snapshot.setPlainText("\n".join(self._snapshot_lines(snapshot)))
        try:
            requests,basis=frame_preview_plan(self._graph_provider(),host)
            lines=preview_lines(requests,snapshot,host)
        except (ValueError,RuntimeError,OSError) as exc:
            self.status.setText(str(exc));return

        def action():
            fresh=self.hub.snapshot(ident)
            if fresh!=snapshot:raise BridgeError("scene_changed","Read the new scene first")
            return lines

        def done(lines):
            if not self._readback_bound(read,snapshot):return
            try:current=frame_preview_plan(self._graph_provider(),host)
            except (ValueError,RuntimeError,OSError):current=None
            if current!=(requests,basis):
                self.snapshot.setPlainText("\n".join(self._snapshot_lines(snapshot)))
                self.status.setText("画布帧参数已变化，请重新预览");return
            self.snapshot.setPlainText("\n".join(self._snapshot_lines(snapshot)+[""]+lines))
            self.status.setText("已预览画布 FBX 帧范围 · 未执行导出")
        self._start(action,done,read=read)

    def preview_targets(self):
        from .bridge_target_preview import target_preview_plan,target_lines
        ident=self._current()
        if self.worker is not None or self._graph_provider is None:return
        read=self._capture_read(ident,"scene.target-check","blender",require_snapshot=True)
        if read is None:return
        snapshot=self._snapshot_binding[1]
        self.snapshot.setPlainText("\n".join(self._snapshot_lines(snapshot)))
        try:
            requests,checks,basis=target_preview_plan(self._graph_provider(),snapshot)
        except (ValueError,RuntimeError,OSError) as exc:
            self.status.setText(_error_text(exc));return

        def done(report):
            if not self._readback_bound(read,snapshot):return
            try:current=target_preview_plan(self._graph_provider(),snapshot)
            except (ValueError,RuntimeError,OSError):current=None
            if current!=(requests,checks,basis):
                self.status.setText("画布对象参数已变化，请重新检查");return
            self.snapshot.setPlainText("\n".join(self._snapshot_lines(snapshot)+[""]+target_lines(requests,report)))
            self.status.setText("已核对对象资格 · 未执行导出")
        self._start(lambda:self.hub.check_targets(ident,snapshot,checks),done,read=read)

    def disconnect(self):
        if self.worker is not None:return
        ident=self._current()
        if ident:self.hub.disconnect(ident);self._clear_snapshot();self._list();self.status.setText("已断开此客户端连接")
    def _snapshot_lines(self,snapshot):
        dirty="未保存修改" if snapshot.dirty is True else "无修改" if snapshot.dirty is False else "未知"
        lines=["场景："+snapshot.name,"文件："+(snapshot.path or "未保存场景"),"状态："+dirty,"模式："+snapshot.mode,
               "当前帧：%g"%snapshot.frame,"播放范围：%g – %g"%snapshot.playback,"帧率：%g FPS"%snapshot.fps,
               "", "选中对象：%d"%snapshot.selection_count]
        lines.extend(snapshot.selection)
        if snapshot.selection_truncated:lines.append("（仅显示部分精确名称）")
        return lines
    def _show_snapshot(self,snapshot,scope):
        if scope is None or self._connection_scope(self._current())!=scope or (snapshot.mode=="maya")!=(scope[1]=="maya"):
            self._clear_snapshot();self.status.setText("宿主连接或场景已变化，请重新读取当前场景。");return
        self._snapshot_binding=(scope[0],snapshot);self._snapshot_scope=scope
        self.snapshot.setPlainText("\n".join(self._snapshot_lines(snapshot)));self.status.setText("已读取当前场景 · 只读")
    def _show_inspection(self,snapshot,report):
        lines=self._snapshot_lines(snapshot)
        lines.extend(["","当前场景检查 · 全场景对象统计 · 只读",""])
        for key,title in (("meshes","网格对象"),("cameras","相机"),("armatures","骨架"),("libraries","文件外部库"),("joints","关节"),("references","引用")):
            if key in report:lines.append("%s：%d"%(title,report[key]))
        self.snapshot.setPlainText("\n".join(lines));self.status.setText("已检查当前场景 · 只读")
    def reject(self):
        if self.worker is None:super().reject()
    def closeEvent(self,event):
        if self.worker is not None:self.status.setText("请等待本次读取结束");event.ignore();return
        super().closeEvent(event)
