"""Shared Chinese parameter presentation; immutable manifest keys stay unchanged."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.liquid import LiquidComboBox
from zgy_ui.widgets import label,button
import copy

def parameter_title(spec,param):
    key=param.key;executor=getattr(spec,"executor","")
    if not executor:return param.label
    if key=="name":
        return "文件名前缀" if executor=="context.output" else "自定义输出文件名"
    if key=="source" and executor=="context.scene":return "源场景文件"
    return {"host":"适用软件","frames":"时间来源","targets":"对象清单",
            "options":"高级宿主参数","zip":"同时打包 ZIP","width":"画面宽度",
            "height":"画面高度","fps":"播放帧率（FPS）","mp4":"同时生成 MP4"}.get(key,param.label)

def parameter_help(spec,param):
    key=param.key;executor=getattr(spec,"executor","")
    if not executor:return param.description
    if key=="name":
        return "留空使用源场景文件名（不含扩展名）。" if executor=="context.output" else "留空使用输出位置的文件名前缀及本命令后缀；不需要填写扩展名。"
    if key=="source" and executor=="context.scene":
        return "后台运行读取此已保存场景；当前场景模式忽略此路径。"
    if key=="targets":
        return "每行一个对象的精确名称；Maya 建议使用完整 DAG 路径。当前场景留空使用当前选择（仅支持的命令）。"
    if key=="frames":
        return "场景模式不保存固定帧数；自定义模式包含起止帧，支持负帧和单帧。下游命令可能要求明确帧范围。"
    return param.description or {
        "host":"此节点支持的 DCC 软件。","directory":"选择已有输出目录；不覆盖已有文件。",
        "options":"一般保持空对象即可。仅接受对应宿主及命令支持的高级参数。",
        "zip":"导出后额外生成 ZIP，不替代原始文件。当前场景模式不支持 ZIP。",
        "camera":"填写相机精确名称，Maya 可从当前已保存场景拾取。",
        "width":"输出图像宽度，单位：像素。","height":"输出图像高度，单位：像素。",
        "mp4":"验证图像序列后额外编码 MP4，需要 FFmpeg。"
    }.get(key,"")

def parameter_placeholder(spec,param):
    if param.key=="name":return "留空自动命名"
    if param.key=="ffmpeg":return "留空使用系统 PATH"
    if param.key=="camera":return "相机的精确名称"
    if param.kind=="source":return "请选择场景文件"
    if param.kind=="directory":return "请选择输出目录"
    return "请输入"+parameter_title(spec,param)

def frame_hint(refs=(),live=False):
    refs=tuple(refs);messages=[]
    if not refs or any(".export." in ref and "obj-snapshot" not in ref for ref in refs):
        messages.append("运行时读取当前场景播放范围。" if live else "后台按源场景保存的播放范围执行，不使用当前打开的其他场景。")
    if any("obj-snapshot" in ref for ref in refs):
        messages.append("OBJ：当前场景使用当前整数帧。" if live else "OBJ：后台必须自定义同一个起止帧。")
    if any("inspect.transform" in ref for ref in refs):
        messages.append("变换采样：当前场景使用当前整数帧。" if live else "变换采样：后台必须自定义采样范围。")
    if any("capture." in ref for ref in refs):
        messages.append("镜头预览仅支持后台；必须指定 1–500 帧。")
    if any("inspect.timing" in ref for ref in refs):
        messages.append("动画范围检查：不指定时与场景播放范围对比。")
    return "\n".join(messages) or "实际帧范围由下游命令决定；预检会检查是否需要自定义。"

def downstream_refs(nodes,edges,ident):
    """Read only direct consumers; composite inputs keep their own execution contract."""
    return tuple(nodes[e["target"]]["ref"] for e in edges if e["source"]==ident and e["target"] in nodes)

def validate_frame_value(value):
    if value is not None and isinstance(value,(list,tuple)) and len(value)==2 and all(type(x) is int for x in value) and value[0]>value[1]:
        raise ValueError("结束帧不能小于起始帧。")

class FrameRangeEditor(w.QWidget):
    """One shared implementation for the inspector and quick-run parameters.

    None stays a scene-resolved value; two integers stay an explicit interval.
    No hidden snapshot of the scene, and no mutation of saved workflow data.
    """
    valueChanged=c.Signal(object)
    def __init__(self,value,refs=(),live=False,parent=None):
        super().__init__(parent);self.refs=tuple(refs);self.live=live
        lay=w.QVBoxLayout(self);lay.setContentsMargins(0,0,0,0);lay.setSpacing(5)
        self.mode=LiquidComboBox();self.mode.setObjectName("frameRangeMode")
        self.mode.addItem("使用场景时间范围","scene");self.mode.addItem("自定义帧范围","custom");lay.addWidget(self.mode)
        self.custom=w.QWidget();row=w.QHBoxLayout(self.custom);row.setContentsMargins(0,0,0,0);row.setSpacing(5)
        self.start=w.QSpinBox();self.end=w.QSpinBox()
        for spin,title,name,val in zip((self.start,self.end),("起始帧","结束帧"),("frameStart","frameEnd"),value if value is not None else (1,120)):
            col=w.QVBoxLayout();col.setContentsMargins(0,0,0,0);col.setSpacing(2)
            col.addWidget(label(title,"muted",False));spin.setObjectName(name);spin.setAccessibleName(title);spin.setRange(-1000000,1000000);spin.setValue(val);col.addWidget(spin);row.addLayout(col,1)
        lay.addWidget(self.custom)
        self.hint=label("","muted");self.hint.setMinimumWidth(0);lay.addWidget(self.hint)
        self.mode.setCurrentIndex(self.mode.findData("custom" if value is not None else "scene"))
        self.mode.currentIndexChanged.connect(self._changed)
        self.start.valueChanged.connect(self._changed);self.end.valueChanged.connect(self._changed);self._refresh()
    def value(self):
        return [self.start.value(),self.end.value()] if self.mode.currentData()=="custom" else None
    def set_custom(self,start,end):
        self.start.setValue(start);self.end.setValue(end);self.mode.setCurrentIndex(self.mode.findData("custom"))
    def set_live_mode(self,on):
        self.live=on;self._refresh()
    def set_consumers(self,refs):
        self.refs=tuple(refs);self._refresh()
    def _refresh(self):
        v=self.value();self.custom.setVisible(v is not None)
        self.start.setEnabled(v is not None);self.end.setEnabled(v is not None)
        if v is None:self.hint.setText(frame_hint(self.refs,self.live))
        elif v[0]>v[1]:self.hint.setText("结束帧不能小于起始帧")
        else:self.hint.setText("共 %s 帧（包含起止帧）"%format(v[1]-v[0]+1,","))
    def _changed(self,*_):
        self._refresh();self.valueChanged.emit(self.value())

def node_help(spec):
    executor=getattr(spec,"executor","");fmt=getattr(spec,"format_id","")
    context={"context.scene":"后台读取已保存场景；当前场景模式使用当前内存场景。",
             "context.output":"设置已有输出目录和文件名前缀。",
             "context.selection":"设置下游命令处理的精确对象清单。",
             "context.frames":"设置下游命令处理动画的时间区间。"}
    if executor in context:return context[executor]
    if executor=="capture.cli":return "后台渲染相机图像序列，可选 MP4；不是交互视口拍屏。"
    if executor=="export.cli":
        return {"abc":"导出精确选中的几何缓存（ABC），不递归导出未选子模型。",
                "fbx":"导出场景动画 FBX。" if getattr(spec,"hosts",())==("maya",) else "导出选中对象的动画 FBX。",
                "selection-fbx":"仅导出精确选中的对象及必要依赖。",
                "hair-fbx":"后台烘焙 Hair 控制器并导出 FBX，需设置约束目标与控制器清单。",
                "csv":"逐帧记录指定节点的自定义属性。",
                "obj-snapshot":"导出指定单帧的选中网格（几何、UV、法线）。",
                "scene-report":"读取场景信息，生成 JSON 检查报告。",
                "timing-report":"检查播放范围、帧率及动画曲线时间范围。",
                "transform-report":"逐帧读取选中对象的通道与世界矩阵。",
                "mesh-budget-report":"读取 Blender 基础网格数量，非修改器求值或实际导出。",
                "armature-action-report":"Blender 4.3 活动 Action 骨骼变换已存关键帧统计；非最终动画求值。",
                "skin-coverage-report":"按对象检查基础变形骨骼正权重覆盖，仅供蒙皮检查参考。",
                "mesh-material-report":"按对象检查基础面材质与空槽、越界，仅供检查参考。",
                "mesh-topology-report":"基础 Mesh 孤立顶点和边-面角引用次数，仅供拓扑检查参考。"
                }.get(fmt,getattr(spec,"description",""))
    return getattr(spec,"description","")

def number_bounds(spec,key):
    if getattr(spec,"executor","")=="capture.cli" and key in ("width","height","fps"):
        from .runtime.capture import OPTIONS
        option=next(o for o in OPTIONS if o.key=="capture_"+key)
        return int(option.minimum),int(option.maximum)
    return -1000000,1000000

def host_options(spec):
    """Only expose capabilities declared by this exact single-host command."""
    from .runtime.task_profile import host_specs
    hosts=getattr(spec,"hosts",());fmt=getattr(spec,"format_id","")
    if len(hosts)!=1 or not fmt:return ()
    return tuple(o for o in host_specs()[hosts[0]]["options"] if fmt in o["formats"] and o["key"]!="space_allow_risk")

def bound_option_spec(reg,spec,param):
    """Show the exact leaf's option controls through a composite parameter.

    If one formal object maps to different command contracts, keep the raw
    JSON editor rather than guessing incompatible defaults.
    """
    if param.kind!="options":return None
    from .graph_composite import parameter_leaves
    leaves=parameter_leaves(reg,spec.ref,param.key)
    if not leaves or any(p.key!="options" for _,p in leaves):return None
    first=leaves[0][0]
    if any(target.ref!=first.ref for target,_ in leaves):return None
    return first if host_options(first) else None


class HostOptionsEditor(w.QWidget):
    """Optional overrides are absent until enabled; preserve other JSON keys."""
    optionEdited=c.Signal(str,object,bool)
    def __init__(self,spec,value,live=False,parent=None):
        super().__init__(parent)
        from .runtime.task_profile import validate_draft,new_draft
        self.original=copy.deepcopy(value);self.fields={};self.required=False;self.edited=set()
        lay=w.QVBoxLayout(self);lay.setContentsMargins(0,0,0,0);lay.setSpacing(4)
        self.toggle=button("展开宿主参数",lambda:None);self.toggle.setCheckable(True);lay.addWidget(self.toggle)
        self.body=w.QWidget();form=w.QVBoxLayout(self.body);form.setContentsMargins(0,0,0,0);form.setSpacing(5);lay.addWidget(self.body)
        for option in host_options(spec):
            key=option["key"];kind=option["kind"];present=key in value
            required=spec.format_id in option["required_for"];self.required|=required
            if present:
                try:
                    draft=new_draft(spec.hosts[0]);draft["options"]={key:value[key]};validate_draft(draft)
                except (ValueError,TypeError):continue  # preserve invalid advanced value verbatim; preflight rejects
            initial=value.get(key,option["default"])
            header=w.QHBoxLayout();header.setContentsMargins(0,0,0,0)
            title=label(option["label"]+("（必填）" if required else ""),"fieldLabel");title.setToolTip(option["description"]);header.addWidget(title,1)
            override=w.QCheckBox("自定义");override.setChecked(present);override.setToolTip("未勾选时由宿主使用默认设置")
            if not required:header.addWidget(override)
            form.addLayout(header)
            if kind=="boolean":
                field=w.QCheckBox("启用");field.setChecked(bool(initial));getter=field.isChecked;signal=field.toggled
            elif kind=="strings":
                field=w.QPlainTextEdit("\n".join(initial or []));field.setMaximumHeight(65);field.setPlaceholderText("每行一个精确对象名称")
                getter=lambda f=field:[line.strip() for line in f.toPlainText().splitlines() if line.strip()];signal=field.textChanged
            elif kind in ("integer","number"):
                field=w.QSpinBox() if kind=="integer" else w.QDoubleSpinBox()
                if kind=="number":field.setDecimals(6)
                field.setRange(option["minimum"],option["maximum"]);field.setValue(initial if initial is not None else option["minimum"])
                getter=field.value;signal=field.valueChanged
            else:
                field=w.QLineEdit(initial or "");field.setPlaceholderText("请输入"+option["label"]);getter=field.text;signal=field.textChanged
            field.setToolTip(option["description"]);field.setObjectName("hostOption_"+key);field.setAccessibleName(option["label"]);form.addWidget(field)
            field.setEnabled(required or present)
            self.fields[key]=(override,field,getter,required)
            signal.connect(lambda *_,k=key:self._field_changed(k))
            override.toggled.connect(lambda on,k=key,f=field:(f.setEnabled(on),self._field_changed(k)))
        extra=set(value)-set(self.fields)
        if extra:form.addWidget(label("另有高级 JSON 参数未显示，保持原值；请在画布高级 JSON 中核对。","muted"))
        if not self.fields:
            self.toggle.hide();form.addWidget(label("此命令没有可直接调整的宿主参数。","muted"))
        self.toggle.toggled.connect(self.body.setVisible);self.toggle.toggled.connect(lambda on:self.toggle.setText("收起宿主参数" if on else "展开宿主参数"))
        expanded=bool(value) or self.required or not self.fields
        self.toggle.setChecked(expanded);self.body.setVisible(expanded)
        self.notice=label("当前场景模式不支持高级宿主参数；已有设置不会自动清除。","muted");lay.addWidget(self.notice)
        self.set_live_mode(live)
    def _field_changed(self,key):
        self.edited.add(key);override,field,getter,required=self.fields[key];value=getter()
        enabled=override.isChecked() if not required else bool(value)
        self.optionEdited.emit(key,value,enabled)
    def value(self):
        result=copy.deepcopy(self.original)
        for key in self.edited:
            override,field,getter,required=self.fields[key];value=getter()
            if (required and bool(value)) or (not required and override.isChecked()):result[key]=value
            else:result.pop(key,None)
        return result
    def set_live_mode(self,on):
        self.toggle.setEnabled(not on);self.body.setEnabled(not on);self.notice.setVisible(on and bool(self.fields or self.original))
