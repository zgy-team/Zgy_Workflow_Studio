"""Run-time inputs for copied graphs. No mutation of the saved workflow."""
import copy,json
from pathlib import Path
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.widgets import label,button
from .bounded_scroll import BoundedScrollArea
from .graph import GraphWorkflow
from .model import Registry
from .templates import current_maya_context
from .parameter_ui import FrameRangeEditor,HostOptionsEditor,host_options,bound_option_spec,number_bounds,parameter_title,parameter_help,parameter_placeholder,downstream_refs,validate_frame_value

class QuickParameters(w.QWidget):
    def __init__(self,host,on_status,parent=None):
        super().__init__(parent);self.host=host;self.on_status=on_status;self.base=None;self.fields={};self._basic={};self.live_mode=False
        outer=w.QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(5)
        top=w.QHBoxLayout();outer.addLayout(top)
        top.addWidget(label("本次运行参数","heading"),1)
        self.bind_button=button("绑定已保存场景",self.pick_current) if host=="maya" else None
        if self.bind_button:top.addWidget(self.bind_button)
        self.more=button("全部参数",lambda:None);self.more.setCheckable(True);top.addWidget(self.more)
        self.more.toggled.connect(self._toggle)
        self.scroll=BoundedScrollArea(preferred=(450,300),minimum=(60,70));outer.addWidget(self.scroll,1)
        self.body=w.QWidget();self.form=w.QFormLayout(self.body);self.form.setContentsMargins(4,4,4,4);self.form.setSpacing(6);self.form.setRowWrapPolicy(w.QFormLayout.WrapLongRows);self.scroll.setWidget(self.body)
        self._advanced=[];self._advanced_sections=[]

    def _toggle(self,on):
        for title,widget in self._advanced:title.setVisible(on);widget.setVisible(on)
        for section in self._advanced_sections:section.setVisible(on)

    def set_graph(self,graph):
        self.base=graph;self.fields={};self._basic={};self._advanced=[];self._advanced_sections=[]
        while self.form.rowCount():self.form.removeRow(0)
        if graph is None:self.form.addRow(label("请选择内置或已保存的工作流。","muted"));return
        reg=Registry(graph.composites);document=graph.document();nodes={n['id']:n for n in document['nodes']}
        for node in graph.nodes:
            spec=reg.get(node.instance.ref)
            if not spec.parameters:continue
            section=label(spec.label,"heading",False);section.setToolTip(node.id);self.form.addRow(section)
            visible_count=0
            for param in spec.parameters:
                k=param.key;v=node.instance.params[k];kind=param.kind
                if kind=="host":continue
                row=self._field(spec,param,v,node.id,downstream_refs(nodes,document["edges"],node.id),reg)
                if row is None:continue
                title=label(parameter_title(spec,param),"fieldLabel");title.setToolTip(parameter_help(spec,param));row.setToolTip(parameter_help(spec,param))
                if kind in ("frames","options","strings"):
                    self.form.addRow(title);self.form.addRow(row)
                else:self.form.addRow(title,row)
                if kind=="options" and isinstance(row,HostOptionsEditor) and row.required:visible_count+=1
                elif kind=="options" or k in ("zip","ffmpeg","fps") or (k=="name" and getattr(spec,"executor","")=="export.cli"):
                    self._advanced.append((title,row))
                else:visible_count+=1
            if not visible_count:self._advanced_sections.append(section)
            # Each node remains visually identifiable without nested cards.
        self._toggle(self.more.isChecked());self.set_live_mode(self.live_mode)

    def set_live_mode(self,on):
        self.live_mode=on
        if self.bind_button:self.bind_button.setEnabled(not on)
        for (ident,key),(_,field) in self.fields.items():
            if isinstance(field,(FrameRangeEditor,HostOptionsEditor)):field.set_live_mode(on)
            if key=="source":
                field.setEnabled(not on);field.setToolTip("当前场景模式忽略此路径" if on else "后台模式读取此路径")

    def _field(self,spec,param,value,ident,refs,reg):
        k=param.key;kind=param.kind;key=(ident,k)
        if kind=="boolean":
            widget=w.QCheckBox();widget.setChecked(value);getter=widget.isChecked
        elif kind=="strings":
            widget=w.QPlainTextEdit("\n".join(value));widget.setMaximumHeight(62)
            getter=lambda f=widget:[x for x in f.toPlainText().splitlines() if x.strip()]
        elif kind=="frames":
            widget=FrameRangeEditor(value,refs,self.live_mode);getter=widget.value;self._basic[key]=widget
        elif kind=="integer":
            widget=w.QSpinBox();widget.setRange(*number_bounds(spec,k))
            if getattr(spec,"executor","")=="capture.cli":
                if k=="fps":widget.setSpecialValueText("跟随场景")
                elif k in ("width","height"):widget.setSuffix(" px")
            widget.setValue(value);getter=widget.value
        elif kind=="number":
            widget=w.QLineEdit(str(value))
            def getter(f=widget,original=value):
                text=f.text().strip()
                return original if text==str(original) else float(text)
        elif kind=="options":
            target=bound_option_spec(reg,spec,param)
            if target is not None:
                widget=HostOptionsEditor(target,value,self.live_mode);getter=widget.value
            else:
                widget=w.QPlainTextEdit(json.dumps(value,ensure_ascii=False,indent=2));widget.setMaximumHeight(90)
                def getter(f=widget):
                    obj=json.loads(f.toPlainText())
                    if not isinstance(obj,dict):raise ValueError("高级参数必须为 JSON 对象")
                    return obj
        else:
            edit=w.QLineEdit(value);edit.setCursorPosition(0);edit.setPlaceholderText(parameter_placeholder(spec,param))
            getter=edit.text;widget=edit;self._basic[key]=edit
            if kind in ("source","directory") or k=="ffmpeg":
                widget=w.QWidget();row=w.QHBoxLayout(widget);row.setContentsMargins(0,0,0,0);row.addWidget(edit,1)
                def choose(f=edit,kind=kind,k=k):
                    if kind=="directory":path=w.QFileDialog.getExistingDirectory(self,"选择输出目录",f.text())
                    else:path=w.QFileDialog.getOpenFileName(self,"选择场景文件" if k!="ffmpeg" else "选择 FFmpeg",f.text(),"场景文件 (*.ma *.mb *.blend)" if k!="ffmpeg" else "可执行文件 (*)")[0]
                    if path:f.setText(path)
                row.addWidget(button("…",choose))
        self.fields[key]=(getter,widget)
        return widget

    def pick_current(self):
        if self.base is None:return
        from .model import expand
        refs=[row.instance.ref for row in expand(tuple(n.instance for n in self.base.nodes),Registry(self.base.composites))]
        kind="maya-transforms" if any("inspect.transform" in ref for ref in refs) else "maya-obj" if any("export.obj-snapshot" in ref for ref in refs) else "maya-camera" if any("capture.camera-preview" in ref for ref in refs) else "maya-abc" if any("context.selection" in ref for ref in refs) else "maya-fbx"
        ctx,msg=current_maya_context(kind);self.on_status(msg)
        if not ctx:return
        sources=[n.id for n in self.base.nodes if n.instance.ref.startswith("builtin.maya.scene.source@")]
        if len(sources)!=1:self.on_status("包含多个或封装的源场景，请明确填写各节点路径。");return
        source=self._basic.get((sources[0],"source"))
        if source:source.setText(ctx["source"])
        for (ident,k),widget in self._basic.items():
            if k=="directory" and isinstance(widget,w.QLineEdit) and not widget.text():widget.setText(ctx["directory"])
            elif k=="camera" and isinstance(widget,w.QLineEdit) and not widget.text() and ctx.get("camera"):widget.setText(ctx["camera"])
            elif k=="frames" and isinstance(widget,FrameRangeEditor) and widget.value() is None and ctx.get("frames"):
                widget.set_custom(*ctx["frames"])
        if ctx.get("targets"):
            for (ident,k),(getter,widget) in self.fields.items():
                if k=="targets" and isinstance(widget,w.QPlainTextEdit) and not widget.toPlainText():widget.setPlainText("\n".join(ctx["targets"]))

    def graph(self):
        if self.base is None:raise ValueError("请选择工作流")
        raw=self.base.document()
        for node in raw["nodes"]:
            for k in node["params"]:
                field=self.fields.get((node["id"],k))
                if field:
                    try:
                        value=field[0]()
                        if isinstance(field[1],FrameRangeEditor):validate_frame_value(value)
                        node["params"][k]=value
                    except (ValueError,TypeError) as exc:
                        spec=Registry(self.base.composites).get(node["ref"])
                        param=next(p for p in spec.parameters if p.key==k)
                        raise ValueError(spec.label+" · "+parameter_title(spec,param)+"："+str(exc)) from exc
        return GraphWorkflow.parse(raw)

    def check_required(self,graph):
        reg=Registry(graph.composites);issues=[]
        for node in graph.nodes:
            spec=reg.get(node.instance.ref);p=node.instance.params
            for key,kind in (("source","文件"),("directory","目录")):
                if key not in p:continue
                value=p[key]
                if not value or not Path(value).is_absolute() or not (Path(value).is_file() if key=="source" else Path(value).is_dir()):
                    issues.append((node.id,key,spec.label+"：请选择有效"+kind))
            for parameter in spec.parameters:
                target=bound_option_spec(reg,spec,parameter)
                if target is not None:
                    for option in host_options(target):
                        if target.format_id in option["required_for"] and not p.get(parameter.key,{}).get(option["key"]):
                            issues.append((node.id,parameter.key,spec.label+"：请填写"+option["label"]))
            if getattr(spec,"executor","")=="context.selection" and not p.get("targets"):
                required=any(edge.source==node.id and edge.output=="selection" for edge in graph.edges)
                if required:issues.append((node.id,"targets","选取对象：请填写模型/对象清单"))
            if getattr(spec,"format_id","")=="obj-snapshot":
                timeline=next((edge.source for edge in graph.edges if edge.target==node.id and edge.input=="timeline"),None)
                source=next((n for n in graph.nodes if n.id==timeline),None)
                frames=source.instance.params.get("frames") if source else None
                if frames is None or frames[0]!=frames[1]:issues.append((timeline or node.id,"frames","OBJ：请明确同一个起止帧"))
            if getattr(spec,"format_id","")=="transform-report":
                timeline=next((edge.source for edge in graph.edges if edge.target==node.id and edge.input=="timeline"),None)
                source=next((n for n in graph.nodes if n.id==timeline),None)
                frames=source.instance.params.get("frames") if source else None
                if frames is None or frames[0]>frames[1]:issues.append((timeline or node.id,"frames","对象变换采样：请指定有效帧范围"))
            if getattr(spec,"executor","")=="capture.cli":
                if not p.get("camera"):issues.append((node.id,"camera","镜头预览：请填写精确相机名"))
                timeline=next((edge.source for edge in graph.edges if edge.target==node.id and edge.input=="timeline"),None)
                source=next((n for n in graph.nodes if n.id==timeline),None)
                if source and "frames" in source.instance.params:
                    frames=source.instance.params["frames"]
                    if frames is None or not 1<=frames[1]-frames[0]+1<=500:
                        issues.append((timeline,"frames","镜头拍屏：请指定 1–500 帧的范围"))
        if issues:
            ident,key,msg=issues[0];field=self.fields.get((ident,key))
            if field:
                widget=field[1];self.scroll.ensureWidgetVisible(widget)
                focus=self._basic.get((ident,key))
                if isinstance(focus,w.QWidget):focus.setFocus()
                elif isinstance(focus,tuple):focus[0].setFocus()
                else:widget.setFocus()
            raise ValueError(msg)
