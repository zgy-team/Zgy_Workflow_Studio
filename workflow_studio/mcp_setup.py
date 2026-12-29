"""User-visible copyable MCP connection settings; no client config mutation."""
import json
from .paths import PROJECT_ROOT
from zgy_ui.qt import QtWidgets as w,QtCore as c
from zgy_ui.theme import apply_theme
from zgy_ui.widgets import label,button

class MCPSetup(w.QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWindowTitle("AI / MCP 接入");self.resize(600,440)
        layout=w.QVBoxLayout(self);layout.setContentsMargins(15,15,15,15)
        layout.addWidget(label("连接 AI 助手","heading"))
        layout.addWidget(label("使用普通 Python 3.8+ 启动本地 stdio 服务，无需启动 Maya、服务器或 API 密钥。AI 可以查询节点、组合和静态验证工作流；不能运行场景或通用脚本。","muted"))
        self.write_drafts=w.QCheckBox("允许 AI 暂存独立工作流草稿（不会覆盖已有工作流）");layout.addWidget(self.write_drafts)
        self.config=w.QPlainTextEdit();self.config.setReadOnly(True);layout.addWidget(self.config,1)
        row=w.QHBoxLayout();layout.addLayout(row)
        row.addWidget(button("复制 JSON 配置",lambda:self.copy_config(False),"primary"))
        row.addWidget(button("复制 Codex TOML",lambda:self.copy_config(True)))
        row.addStretch(1);row.addWidget(button("关闭",self.accept))
        self.status=label("复制到支持 MCP 的 AI 客户端；若启用草稿，在画布「更多 → 导入 AI 草稿」打开。","muted")
        layout.addWidget(self.status)
        self.write_drafts.toggled.connect(self.refresh)
        apply_theme(self,parent.window().property("dqTheme") or "liquid-dark" if parent else "liquid-dark")
        self.refresh()
    def command_args(self):
        args=[str(PROJECT_ROOT/"mcp_workflow_studio.py")]
        if self.write_drafts.isChecked():args.append("--enable-draft-inbox")
        return args
    def refresh(self,*_):
        self.config.setPlainText(json.dumps({"mcpServers":{"zgy_workflow_studio":{"command":"python","args":self.command_args()}}},ensure_ascii=False,indent=2))
    def copy_config(self,toml):
        value='[mcp_servers.zgy_workflow_studio]\ncommand = "python"\nargs = '+json.dumps(self.command_args(),ensure_ascii=False) if toml else self.config.toPlainText()
        w.QApplication.clipboard().setText(value);self.status.setText("配置已复制。未自动修改 AI 客户端设置。")
