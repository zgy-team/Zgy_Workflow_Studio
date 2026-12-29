# 画布连线对象生命周期

用户在 Maya 2024 / PySide2 下报告 mouseReleaseEvent → move_wire → QGraphicsPathItem.setPath 抛出 “Internal C++ object ... already deleted”。旧版 0.1.4-dev 合成测试明确销毁临时 C++ 路径项、保留 Python wrapper，三次均复现完全相同的异常。真实用户环境中最先删除项的触发顺序尚未确认。

改为以节点/端口 ID 保存拖线起点，使用值类型 QPainterPath 在场景前景绘制临时路径，不再创建可被场景删除的临时 QGraphicsPathItem。重建和 clear 先清除交互状态及旧索引，再由 Qt 删除项；旧释放、取消、隐藏、Escape 和失效 persistent wire 均安全处理。正式边仍由图模型保存和类型验证。

真实 Qt5/Qt6 回归每套 120 次移动与 hit test、两条真实鼠标点击/拖线、15 次重建后迟到 release、取消、清除与重新构建，未出现 Qt 回调异常。未操作用户生产场景或窗口。
