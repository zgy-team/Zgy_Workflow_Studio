## Unreleased

当前开发版：0.1.129-dev。项目仍在框架打磨期；每次提交推送仅递增修订号，当前仅正常推送修订号，暂停 Tag 与 Release。以下历史版本仅记录开发测试快照。

- P1 Web 适应画布：依据当前真实节点与注释的保守包围范围，不再将空白世界原点计入；远距离工作流的主动定位、加载及复合层共享同一公式，最低缩放时对称居中。不增加逐帧工作、API 或写入，保留缩放范围、父级视角与编辑权限。
- P1 Web 只读复合子画布 F 聚焦：精确核对当前已确认层和实际画布/子节点焦点，复用视图相机计算；普通子节点点击恢复画布焦点，父视角、原选区及全部编辑权限保持。
- P1 Web 连线捕获所有权：普通及 Alt 手势仅在源端口真实连接且拥有当前指针捕获时开始、移动和释放；早期异常丢失或捕获失败立即取消，保护预览、原图及历史；键盘点选与真实快速释放维持原行为。
- P1 Web 普通节点拖动取消：同一画布和确切手势仍持有选区时恢复原多选及焦点；核对原指针、真实释放坐标与节点本体的尾随点击，保留正常点击、复合节点双击、原图和历史，不新增写入或逐帧工作。
- P0 Web 普通节点文本参数：未保存或无效输入阻止旧值预检、JSON 导出及新后台任务；有效原生失焦仍只提交该字段，切换选区和其他有效提交保留邻字段，精确 Esc 恢复未提交内容，已提交未知只核对实际权威值、不自动重发。已有冻结队列不受影响。
- P1 Web 复合模板已核对本地副本可显式替换原顶层实例：保留节点 ID、公开参数现值、位置、全部外部连接、分组注释、其他实例和原固定闭包；一次 CAS 与一次撤销，独立实际保存及最新撤销证明，不接受自洽但伪造回执或自动重发。
- P1 Web 快速节点拖动：捕获中尚未启动的可信普通鼠标释放达到原阈值时，通过既有选区和事务链路提交一次真实终点；保护尾随原生点击与混合双击、视口变化及历史，不重复普通 Kit 手势，吸附回原零写。
- P1 Web 从真实启用节点端口中键平移：严格核对当前画布和固定端口身份，先取得确切指针捕获再进入普通相机actor，失败不误吞或保留手势；原左键连线、右键、Space、禁用端口、失捕获及原图/历史/权限保持。
- P1 Web 画布快速平移：普通可信鼠标释放采用真实终点，原始5px阈值先于选区清除、滚轮重定位后保持原始分类；失捕获/取消及既有 Space、触控、笔规则不变，不新增每帧布局读取或草稿写入。
- P1 Web 复合节点草稿另存为独立本地私有模块：固定来源与已确认白名单覆盖决定新身份，严格索引追加与依赖证明，相同配置幂等，独立未知核对不重发；可手动刷新并复用，不改变原模板、工作副本、原图或安装版本，不发布或执行。
- P1 Web 独立草稿的内部默认配置编辑：首批九个固定模块的安全 ZIP/宽高/FPS 字段，独立工作副本精确 CAS 与撤销重做；不会修改原始定义、父工作流或安装/执行。
- P1 Web 复合模板草稿：私有精确固定来源显式创建、独立按需列表与只读加载；实际索引与快照原始字节校验、精确追加回执、逐来源未知只核对不重发，保护普通编辑与关闭，原图/历史/执行权限不改变。
- P1 独立复合模板草稿存储：精确来源的不可变独立快照、索引唯一提交点、原始字节修订 CAS、严格有界读取和来源核对；重启回读、拒绝损坏/非普通文件及重复写，失败保留不可见孤立快照仅可显式同源精确复用。原工作流、模块库、历史与执行权限不变；用户界面及编辑入口待接入。
- P1 内部复合模板草稿合同：由真实已保存工作区读取精确私有 Schema2 定义及固定依赖闭包，与当前实例私有参数、布局、历史分离；校验来源/修订/完整摘要/路径、二次原始字节核对、独立可信 origin、严格有界 JSON 与回读，不写工作流/库/锁，未开放编辑、持久化、安装、替换、发布或执行入口。
- CI 专项：慢环境预算填满回归只合并重复浏览器状态轮询并复用同一真实落点；保留16/12秒滚动限制、真实HTTP/鼠标和撤销零写断言，不改生产逻辑。
- P1 Web 复合模块定义对照：只读模块接口默认收起，显示确切固定定义 formal 默认值、当前实例值和共享字段绑定；逐层核对 ref、摘要及实际父层投影，类型/Unicode 原样，16条分页、长值按需查看、原生复制，不修改原实例/图/历史，不新增 API 或执行权限。
- 独立 Windows 固定 EXE 研究：上一轮确认 24 次零监听、自有 WebView 正常存在；一次性只读进程完整性等级与实际 WebView2 Runtime 主版本探针，不启用调试或改变安全策略，不等同真实手感测量。
- P1 Web 批量输出目录：同一 Maya / Blender 工作流中固定内置输出节点 2–64，混合值显式编辑或清空，一次原子保存与撤销，文件名/非选区/布局/连线不变；原始粘贴换行或 NUL 拒绝且保留提案。自动保留未确认状态及当前视图，不读写目录或增加宿主执行权限。原时间范围批量共用精确参数合同。
- 固定 EXE 手感研究：隔离 Windows CI 未确认自有回环监听器，细分匿名失败原因并保留主失败，原启动/超时/安全约束不变。
- P0 Web 复合节点只读检查：精确区分实例、固定清单、图、版本、父层输入与页面/选择/相机生命周期；迟到或非确切投影不覆盖新视图，保留父层输入、禁误切换和写入，不新增权限。
- 独立 Windows 固定 EXE 与 Edge 真实渲染交互诊断（研究）：验证进程归属、回环调试端口和精确合成图，配对采样，不改生产 EXE、不等同物理输入延迟或正式发布验收。
- P1 Web 移动连接目标：Alt+鼠标左键拖动已连接输入端到不同兼容空闲输入，旧原始连接保留至确切确认，一次原子 disconnect/connect、一次撤销与重做；占用、自环、循环、无效、取消、过期及未知结果不误写/重放。读回与被动切页保留新视图。
- CI 拖库插线：测试跟踪真实浏览器兼容读取时钟，必要时仅在预期下一次读取之前等待滚动窗口恢复；新增16/12秒额度耗尽/零写/恢复实测，生产限额与原断言不变。
- P1 Web 注释手势：窗体变化、DPR 变化或真实失捕获时退役本次指针手势，不写入；准确抑制取消后的同按钮鼠标 click，键盘和新按下不吞。两种局部渲染候选因普通节点拖动退化未合入，保留原 native note DOM。
- P0 Web 后台独立 Blender FBX/OBJ：父进程独占预留本次暂存，确认真实宿主退出及原回执后才清理；保留未知、路径/文件身份异常、旧暂存和全部最终产物。原队列、旧 Qt/CLI、durable batch、其他格式权限不变，未开放 ABC。
- P0 独立 Qt 宿主只读核对：采用选区世代、确切配对身份、当前场景绑定及完整工作流语义检查迟到回执；保留新选择，拒绝混合 DCC 与过期对象结果。原协议、执行权限及图数据不变。
- P1 Web 端口信息：连接一览按需切换「连接 / 端口」，查看全部真实输入输出与中文类型、完整原 ID/artifact、输入必需/可选及全图连接数；不受可见线筛选影响，不修改图或权限。
- P1 Web 专注画布：会话内可显式隐藏/恢复侧栏且保留组件状态，精确相机前后视野中心、缩放和选区；未知结果允许恢复侧栏但禁止未经确认的写入，窄屏工具条改为可达横向滚动。
- P1 Web 按需显示选区连线：默认全部，无节点选区或封装时仍显示全部；仅过滤实际绘制 SVG，保留选中/正在连接/替换的确切边，真实端口占用和工作流不变，隐藏边不能命中插入/断线，跨视图在途库拖取消。
- P1 Web 连接一览：默认收起，按需显示当前节点上下游直连端口、名称及完整 ID；各方向前三条、按需16条分页，单选可以保持缩放定位对端，保护未应用/未知状态和多选，无图写入、撤销、作者 API；原插入/断开入口不变。
- P0 独立 Qt 只读宿主面板：Maya 场景 FBX 加入按真实画布连线的场景/自定义帧范围、含首尾帧数及播放时长预览。按连接身份和图语义复核，迟到结果不覆盖新选择；不新增协议、对象检查、输出或执行权限。Blender 负帧限制保持，Maya 负帧仅静态时间规则。
- CI 跨平台测试：Windows 小地图剪贴板回归的审计文件使用明确 LF/CRLF 生成，断言精确写入序列及原始换行，增加高像素密度强制 CRLF 真浏览器测试；不修改小地图或剪贴板业务逻辑。
- P1 Web 可折叠小地图：固定当前图节点边界，开启时才从现有投影采集实际尺寸，静态轮廓与独立视野标记；可信点击或键盘居中仅平移相机，不修改选区/连线/草稿。狭窄视口自动收起，真实失捕获取消，隔离库拖入与剪贴板锚点。
- P1 Web 可选坐标吸附：本次会话默认关闭，以按下节点或组左上坐标为锚、20 世界单位同一位移；保留组内间距、真实松手与原 FIFO/undo，回原点零写及越界整笔恢复。独立研究动态世界网格导致相机帧表现变慢，未合入背景渲染。
- CI 跨平台测试：批量时间范围写盘审计同时支持 LF/CRLF，增加强制 CRLF 真实回归，保留原确切 CAS、磁盘写入次数及数据断言；业务逻辑不变。
- P1 Web 同宿主固定内置时间范围节点批量设置：2–64 节点同精确模块版本，混合值留空、显式应用、取消不写、全相等不写；一个精确 CAS 与一次撤销，未知权威读回及原单节点、排列、输出护栏保持。后端拒未应用草稿及撤销容量不足批次。
- P1 Web 选区拓扑排列：显式多选 2–64 节点，按连接方向分层、孤立组件分区，实际外框两次一致后原子批量移动；碰撞/循环/过期不写，未确认回执必须显式读回。历史空间不足整笔拒绝，保留既有六项排列及帧范围保护。
- P1 Web 时间范围类型化：场景来源与整数起止帧、实时计数、有效组合离开/回车自动保存、Esc 仅放弃本字段；同草稿精确回执及冲突读取核对，不自动重播，保留其它字段输入，原只读与关闭边界不放宽；未提交或未知帧阻止旧图预检、导出和新后台任务，已有任务管理不受影响。
- P1 Web 节点右键上下游链选择：当前层有界按方向遍历，支持分叉/汇合、多种子并集，含原选区，当前选区没有新增关联节点时禁用；保留键盘焦点、不自动改图或移动视角。
- P1 Web 分组标题拖动：实际标题按下后跨越阈值移动确切组成员，复用原画布 translate actor，一次撤销；保留点击编辑、键盘、重叠组及注释，取消与旧 ACK 竞争保护。
- P1 Web 多分组边框局部更新：稳定成员索引、独立分组几何，节点移动只触发受影响分组，未变化组和注释保持稳定；保留动态高度、原标签、选择、事务及撤销。
- P1 Web Shift 框选预览独立渲染：稳定局部矩形状态与单独框选开关，避免每次移动触发父插槽及工具条更新，保留物理命中、选区并集、撤销/取消与普通平移。
- P1 Web 库拖线兼容读取可取消：离开、换目标、取消手势时立即退役旧客户端读取，迟到结果隔离；每手势八次、每页面十二秒十六次实际发起预算，独立服务最多两项兼容计算，断开不重复回包。写入、确认预览、撤销及原生关闭真实活动保护保持不变。
- P1 Web 模块库拖动预览独立渲染：稳定状态盒、高亮及手势边界拆分，避免每帧重复更新整套界面；100/150 普通预览真实对照确认改善。
- P1 Web 从模块库拖拽节点到连线：唯一原生命中、短暂停留读取兼容组合、固定来源与版本，确认高亮后释放一次原子插入；歧义、未确认、遮挡、失效与取消不写入，不自动降级普通添加。
- P1 Web 插入节点与检查器断线：插入前只读规范化预览，严格确认当前图、来源版本、默认值、依赖闭包、布局与单次可撤销写入；检查器断开复用 Del 精确回执，未应用输入不丢失，预览失败不写、未知回执不重播。
- P1 Web 连线选择：真实单击连接、Del 精确断开、Esc 取消，和节点选择互斥；保留一次撤销/重做、已有双击和右键插线入口，未知断线结果不重播；服务端历史不足无法撤销时拒绝保存。
- P1 Web 结构连线一致性：在结构图替换与恢复时同步当前节点及连线，避免撤销/重做后紧接拖动导致旧线持续滞留；保持正常手势、原子保存与工具栏，新增真实受控调度回归。
- P1 Web 画布查找：Ctrl+F 搜索当前层已有节点（名称/ID/分类/分组），本地索引与键盘/鼠标定位；不读路径、参数，不修改草稿/历史，不抢原生输入或正在操作的手势。
- P1 Web 节点菜单：复制到工作流剪贴板（Ctrl+C）与立即克隆选区（Ctrl+D）明确区分，并支持菜单内键盘快捷操作；沿用真实选区与剪贴板回执保护。
- P1 Web 工作流内部剪贴板：Ctrl+C 只捕获已确认节点快照，Ctrl+V 在同 DCC 工作流鼠标位置/视口中心原子粘贴，保留内部连线、参数及精确模块版本。独立于现有 Ctrl+D，不接系统剪贴板；未应用参数、未知写入、冲突、不可新增模块明确拒绝。
- P1 Web 画布交互：新增 Space + 左键临时平移，保留中键/普通节点编辑与原生键盘激活；取消、冻结、捕获丢失不触碰图数据。
- CI：为隔离外观测试准备锁定的官方 UI Kit 运行时，不跳过真实 Windows Edge 验证。

- P1 Web 外观偏好：保持默认液态玻璃/完整效果，可选官方 UI Kit 流畅优先；主题与画质分别保存在本机项目，确认后切换、失败保留当前效果和原文件，不改变工作流草稿。
- P1 Web 节点右键快捷菜单：选中节点保留多选，未选节点切换选区；聚焦、复制、分组、删除及可用的复合节点入口复用现有控制器。支持 Shift+F10、方向键、Enter、Esc，保持输入框与连线菜单行为。
- P1 Web 画布 Delete 与删除选区操作：单选/多选至128节点在一个草稿事务删除关联线，单次撤销；拒绝输入框、只读与在途手势误操作。
- P1 Web 模块库拖拽到画布定位；轻量落点预览、确认后单次草稿事务，非有效落点或取消不写入。
- P1 Web 画布模块库添加节点保留当前缩放、优先附近无碰撞位置，拥挤时只平移揭示；新增真实浏览器和有界定位合同。
- 修复 Windows 子进程私有回执/运行记录目录的等价路径拼写误拒：限可信固定证据文件，原始与规范路径、打开句柄身份和原内容严格核对，产物路径不放宽；新增实际 Windows 别名 HTTP/重启/队列回归。
- 修复 Windows 产物校验的路径与打开句柄身份表示不一致，统一原生文件标识、卷和时间校验；仅已知本地驱动器，完整链接和 SHA 校验不放宽。
- 新增 Windows 文件身份专项与真实浏览器请求失败诊断。
- P2 受控产物链首段：已授权 Web Blender FBX/OBJ 运行结果及历史显式校验本次主文件身份与 SHA-256，不重跑、不改文件，旧无凭据及超预算等拒绝。跨节点执行仍未启用。
- P2 骨骼 Action 关键帧覆盖检查：Blender 4.3 非分层活动 Action 的只读存储关键帧通道覆盖，并标注 NLA/驱动/约束不求值及新版层/slot 不适用。
- P0 独立单窗口本机宿主控制面板：显式启动、掩码配对、只读场景/Blender统计与当前选集资格、过期清屏、真实工作线程收尾；不改正式 EXE 或原终端入口。
- P2 Blender 基础蒙皮权重覆盖检查：可适用绑定逐对象统计正权重覆盖、权重和与影响骨骼数；不适用原因单列，保留源场景与固定回执。
- P2 新增跨节点产物处理路线文档，现有规划模块仍未启用。
- 修正独立进程退出回归的端口取证，需真实 TCP 新连接明确被拒绝而非 HTTP 截断，原业务及超时不变。
- 修复 Windows CP1252 输出环境中独立宿主查看器检查、显式构建与错误提示的中文编码异常；可兼容终端保持中文，不兼容输出采用可读反馈，保留实际失败原因且不改变私有协议。
- P0 独立只读宿主开发版：check/离线build/run，当前源码、PE与私有协议版本核对；终端等待可取消，查看器正常关窗与异常区分，清理自己拥有的连接。
- P0 独立源码安全关闭开发版：明确 check/build/run、可选离线构建、真实本地版本与生成资源一致性核对，不改固定 EXE 与普通前端。
- P0 更新管理区分实际 UI Kit、查询到的上游正式版本与刷新失败的旧记录；不把组件库清单当作可安装工作台更新。
- P2 Blender 基础网格材质分配检查：对象级材质槽、空槽、无槽及越界索引、未使用槽的有界 JSON；真实当前/后台/授权 Web 路径。
- P0 隔离真实页面手势队列排空、私有 P4 checkpoint/封存状态/取消与解冻；仍保持窗口、不启用生产关窗，Windows实际CI待验证。
- P0 独立 developer owner source-safe-close入口，真实项目草稿拒绝、保存后actor drain+独立P4封存、一次许可/保窗/恢复保护；普通P3/固定EXE不变。
- P0 可实际使用的只读 host viewer companion，用户可信终端本机配对、独立固定视图、自动过期清屏、断开与子进程正常退役；Windows源构建待CI。
- P2 Blender 基础拓扑检查报告，边-面角引用/孤立顶点/共享唯一网格、当前/后台/授权Web严格读回，非完整流形验证。
- 修正0.1.70真实Windows CI发现的隔离窗口销毁后监听退役判定、合成静态host空闲连接EOF收尾、Qt分类及DCC节点卡片精确测试。既有production P3/固定EXE/真实模块不变，Windows复验待CI。
- P2 Blender 基础网格规模检查：有界精确对象、base 数据/共享去重/材质槽与修改器数，实际 current/background、Web 受限执行与只读摘要，强回读/防覆盖；非最终导出预算。
- P0 独立真实 WebView2 宿主视图试验与实际同机 synthetic owner；严格typed输出和窗/文档/session绑定、过期清屏、无私有数据或普通控制入口。实际 Windows CI 待验。
- P0 独立真实关闭验收，仅 fresh checkpoint、两次独立sealed和一次性permit允许同一测试窗单次close，未知保窗，自有child正常清退。实际 Windows CI 待验。
- P0 B2 私有桌面宿主 owner 与最小Web视图的隔离试验：本机显式配对、窗口与连接绑定、固定只读快照/报告/目标检查，结果不含配对材料与路径；未开放正常 Web/Tauri。
- P0 隔离真实窗口错误 challenge / 过期 checkpoint 拒绝，保持原文档与自有进程；单笔已保存数据验证，不启用生产关窗。
- P0 B2 配对 Blender 的 FBX/OBJ 固定对象资格只读核对，严格场景、连接、图参数与当前视图层；不执行工作流或访问输出路径。
- P1 同 .67 六轮独占 Canvas2D 视口连线对照，实际渲染任务增加55.6%，拒绝候选并留原始证据，不更改画布行为。
- P0 B2 独立 Qt 画布的 Blender FBX 帧范围只读预览：实际连线、场景时间/自定义、首尾帧数、分数 FPS、越界提示、场景或节点参数过期拒绝；不执行导出。
- P0 隔离 Windows WebView2 生命周期验收入口：真实重复 CloseRequested 必须同步保留同一窗口，唯一 P4 arm，不允许没有可信页面 checkpoint 的退出；生产仍 P3，实际 Windows CI 待验。
- P0 B2 Blender 有界只读场景统计：配对、精确上下文绑定、主线程、报告回读，Qt/CLI 显式入口；Maya 保持快照能力。
- P0 P4 受控 owner/sidecar 私有协商、真实签名交错与关闭入场屏障，默认生产仍P3，不启动实际关窗或替换EXE。
- P0 Windows build-only 官方 Kit 固定三资产/七运行文件全部核验，保持源码模式、原Vite锁、用户缓存和正式发行边界。
- P0 私有 HTTP 请求受理与 owner challenge 合同真实隔离子进程回归，不启用原生退出。
- P1 真实负坐标连线截图/命中回归与图层独立候选，100/150 六轮显示退化，已撤回样式。
- P0 独立完整 Web 对应源码 review-only companion，准确资源/源码/许可与 npm SRI 绑定，不增加运行时文件或生产签名。
- P0 私有后台 resource activity lease 覆盖真实 worker 完成和失败；关闭仍未接入原生窗口。
- P1 三主题真实 CDP LayerTree 图层归属、paintCount、合成理由诊断，保留真实图/视觉及原性能边界。
- P0 独立下载实际 Windows 审核产物，五项原包缺原始许可的固定来源补充；旧 EXE/内置 Web 与对应源码身份核对，不宣称正式分发批准。
- P0 原生关闭前置合同：在途操作拒绝、精确关闭保留/取消、不可变页面状态与 B/C 队列屏障，仍未接入 Native CloseRequested。
- P1 真实 CDP 画布追踪和六轮对照；剔除无性能改善的候选，不改变现有 UI。
- P0 修订旧 Windows 请求提前关闭的不可靠边界：拒绝请求按严格长度有界丢弃已发送正文，原鉴权和错误码不变，实际 Windows 2022/Python 3.8 合同 264 项运行、9 skip、零错误。
- P1 平移位置每帧合并、结束同步应用末点，取消失捕获旧帧，轮缩放重定位、子画布切换和连线取消边界复验。
- P0 C 实验成功图提交同日志锁返回完整耐久标记，严格核对后免一次日志读取，丢ACK仍只读回查；默认 B/旧API/逐笔撤销不变。
- 新增独立 Windows review-only 锁定许可库存及实际 WebView2 loader SDK 原文/摘要证据，不上传EXE或宣告许可批准。
- P0 原生签名界面已验签、HTTP 就绪但未完成实际 DOM 时，先销毁旧候选并回收自有进程，以新私有会话回可信项目一次；保留待选及草稿，已就绪窗口不自动关闭。
- P1 固定官方 Web UI Kit 1.19.1，正常 pointerup 才提交拖动，失去捕获取消并还原；真实两版本对照和组件交互回归。
- P0 C 实验手势在同一原子只读图快照核对原回执和完整权威状态，当前收据才前进；仍保留逐笔确认/撤销，默认 B 不变。
- P0 正式分发许可、签名者与对应源码门禁文档，暂不发行或替换 EXE。
- P0 原生私有持续验签协议3与显式可信资源管理，检查/准备/下次启动、本机离线选择、同ID异签名冲突保护；未配置生产公钥，不替换固定 EXE，非热切换。
- P0 C 手势实验客户端按已有待写队列一次追加1–16笔，不拖延首笔，完整快照读回核对、逐笔收据与撤销；默认 B 不变。
- P0 Windows 原生签名启动：修正可信本地盘符的 canonical 路径别名，保留通用缓存拒绝 UNC/重解析点；新增真实跨进程门禁和阶段退出码。0.1.59 普通及签名新壳均已通过真实 Windows WebView2，固定 EXE 不替换。
- P0 C 手势试验后端：一次原子追加最多16笔独立持久意图；严格序号、连续性、容量、CAS与崩溃读回，保留逐笔撤销，尚未接入前端 actor。
- P0 原生私有验签启动的 protocol2 与受控启动身份，保留旧 EXE 和隔离解释器；正式公钥/原生实际升级仍待验证。
- P0 显式浏览器 durable-gestures 试用：连续位置手势写前持久日志和精确回执；恢复查看/导出，无自动重播，不改变默认 B 模式。
- P0 可信浏览器资源管理：签名官方索引、兼容版本下载验证、显式待选及精确启动身份；生产发布和原生热切换尚未启用。
- P0 手势持久恢复日志服务：有界会话、原子校验、写前尝试标记、精确只读收据确认；未接入正常前端持久恢复。
- P0 连续位置手势后台 FIFO，每笔完整原请求收据与权威状态核对，正常无提示；失败保留待确认手势，未实现原生强制关闭持久恢复。
- P0 核心与完整 Web 包资源编号解耦；官方固定包下载验签准备、独立可信本机启动、HTTP 就绪检查及旧资源回退；非正式在线安装。
- P0 位置手势同文件 CAS 持久收据与只读确认；同核心版本可信本机 Web 资源快照服务，实际 UI Kit 1.18.2 消费。
- P0 位置保存短锁与真正禁用视觉分离，不增加提示；修复 Windows 指针捕获在建立前丢失的边界。
- P0 画布注释拖动预览延续至真实保存/冲突回执、减少布局重绘、修复 Windows Kit 工作树根检查。
- P0 Web 消费固定 UI Kit 1.16.0；界面运行版本、核心与上游发布记录分离；新版顶栏与拖拽/点击兼容修复；已准备签名待选状态只读核验，不激活。
- P0 新原生壳源码支持明确本机项目工作台入口与独立版本核对，原有离线界面保底；Windows 版本选择原子替换有界重试。
- P0 已准备前端资源离线待选记录，写入/读取均重新验证，不激活；P1 快捷节点搜索、双向拖线及连线插入收藏筛选。
- P0 任务/固定批次真实进度与日志跟随；P1 键盘微移即时预览、松手一次保存。
- P0 已核对报告结果概要；P1 复合节点展开一层并独立编辑。
- P0 固定对象变换采样 JSON 节点的 Web 后台运行；P1 方向键微移与选区聚焦。
- P0 固定动画范围检查 JSON 节点的 Web 后台运行；P1 多选外框对齐、横纵等距排列。
- P0 固定场景检查 JSON 节点的 Web 后台运行；P1 节点库分类与精确版本收藏。
- P0 失败/取消队列项手动重新预检并独立入队；P1 精确连线标识与拖动预览按帧合并。
- P0 离线候选重验与完整资源准备（不激活），修复 Python 3.8 故障注入测试；P1 单节点与连线独立增量渲染。
- P0 Ed25519 可信签名与独立 Web 资源离线候选暂存（不激活）；P1 基于真实大图画布测量打磨性能。

- P0 固定本地 Python 编辑侧进程、版本/会话握手及进程回收；P1 双端兼容连线插入及单次事务/撤销。原生 EXE 保底不变。

- P0 仅基于确切终态凭据核对中断队列、只读运行日志尾部；P1 Web 可视分组及纯文本注释，独立布局、持久化与撤销。

- P0 Web 持久导出队列与显式启动串行调度，固定快照、失败暂停及重启待项保留；P1 画布多选、框选、成组移动与复制内部边，单次事务/撤销。修正跨平台搜索回归测试等待目录加载的竞态。

- P0 指定帧 OBJ 受限后台执行及只读运行历史分页，P1 空白快速搜索与已安装模块精确版本兼容连线；修正 Windows 临时目录长短路径同一性测试断言。

- P0 Web 显式启用的基础 FBX 后台运行、源/输出根限定、预检确认票据、单运行回执及取消；P1 ComfyUI 式双向拖线候选、无效释放自动取消及原子替换。原生 EXE 保底不变。

- README 对标 ComfyUI 的开发路线，说明 Qt/Web/Tauri 阶段能力及真实执行、编辑体验、模块生态验收顺序；仅文档与修订号同步。

- Web 草稿复合模块可明确保存到标准本地模块库，固定依赖、摘要、草稿修订及库 CAS，跨工作流复用，撤销不删除已保存模板，不自动发布。

- Web 画布复合节点封装：一次事务保留外部连线、实例参数及固定清单，草稿模块可独立复用、嵌套检查和撤销重做；不写模块库或执行 DCC。

- Web 真实已安装模块目录：DCC 隔离、固定 ref/SHA 添加、仅嵌入所用依赖，损坏目录不影响已保存草稿；可手动刷新，不写模块库。

- Web composite drilldown with real pinned instance parameters, interface mappings, nested read-only canvas and lossless parent navigation; preserve uncommitted inspector text across canvas redraws.

- Web draft undo/redo: atomic bounded history persists across restart, no-op edits preserve redo, and unique generations prevent stale revision reuse after undo/redo.

- Local Web authoring application boundary reusing Python graph validation, draft CAS, structural edits and compiler preflight. No DCC execution or native shell rebuild.

- Deterministic complete Web resources archive and manifest, compatibility and integrity regression tests; native dependency lock and Windows launcher test path identity.

- Tauri native desktop host, embedded frontend and native WebView smoke gate.

- Web/Vue migration preview: pinned UI Kit, real built-in catalog, graph layout and release selector; no execution or Web asset hot-switch yet.

- Windows 轻量 GUI EXE 启动器、解释器探测、隔离启动测试与本地运行时选择；不内置解释器，不自动下载依赖。

- 独立端增加本机只读宿主连接：短生命周期配对码、环回限定、请求/响应认证、限长结构化消息与精确会话 ID，分别读取 Maya / Blender 当前场景、选择、时间和帧率。没有任意脚本、写操作或静默后台执行；主线程读取有超时和清晰断线状态。
- 纯 runtime/bridge 分为 protocol、transport、service、client、connections，DCC 回调与轻量入口分离；新增独立 Qt 连接面板和 CLI 探针、Maya 拖拽入口、Blender 原生连接面板/打包；热重载前须停止本机桥接以保证回调生命周期。
- 热重载比较当前实际加载包的版本及下一次启动验证选择，不再要求在线缓存与内置回退包版本相同；实际切换版本/路径、缓存污染或源版本不符仍拒绝，保持 Qt/UI Kit 完全不热重载。
- 随应用提供 4 套固定摘要的可执行组合节点（Maya FBX+动画范围、精确 ABC+场景报告、Hair FBX+CSV；Blender ABC+FBX）。独立清单索引、模块库直接可用、工作流仅嵌入所用清单，不隐式安装用户模块。
- 基于复合绑定解析真实叶命令参数，Hair/CSV 必填配置与高级宿主选项在画布和快速运行中使用相同表单；MCP 可发现、构建和展开验证示例，保留实际子节点路径。
- 框选子图封装成单个节点，保留未改动的图元且可单步撤销；双击复合模块进入只读内部画布，展示输入/输出映射、实际实例参数和多层返回；可转入模块封装编辑结构副本，保存新版本，不覆盖原实例。
- 拖线释放在画布空白处可搜索相反方向、匹配产物类型及宿主范围的可执行节点，支持嵌套模块实际端口范围；选中后原子化创建并连线，反向拖线可替换原输入，取消/失效/冲突不修改原图。
- 输入/输出端口均可发起拖线；空闲输入使用原类型色，已有输入替换使用金色提示，原线保留直到有效释放。原线不一致、同连接、类型错配、循环及取消均不修改图，替换一次可撤销/重做。
- 修复打开或追加工作流后布局延迟造成的画布裁切：初始适配覆盖首次布局与短暂尺寸变化，手动缩放/拖动后不再自动跳转。
- 节点属性停止输入 250ms 自动应用，切换节点、连线、复制、运行、保存等操作即时提交有效值；连续输入合并单步撤销，不重建普通输入控件。无效输入局部提示，保留最后有效值并允许恢复；本地草稿自动保存，已保存工作流/模块不自动覆盖。
- 时间范围节点与快速运行使用统一中文模式选择：使用场景时间范围 / 自定义起止帧，显示包含起止帧的总帧数，禁止倒序，节点显示已应用的范围；保留原 JSON null/整数区间契约。
- 属性检查器补充中文标题、用途、占位和保存反馈；按实际 DCC/格式声明显示可选宿主参数（ABC 预热、Hair 控制器、CSV 步长、Blender 缩放等），显式覆盖才写值，不注入默认选项。

- 新增工作区编辑历史（最多 40 步，拖动一次合并为一步）、复制选中子图与内部连线、Ctrl+A 全选、F 聚焦；导入或打开新工作流时清空历史，无效参数不切换到其他节点。
- 新增/删除/复制节点、连接/删除连线和撤销/重做复用未改变的 Qt 图元与缓存；未编辑的节点和连线不再全部销毁重建。

- 修正快速运行搜索的固定模板数量断言，按真实目录验收；运行行为未变化。

- 工作区节点、模块卡片、搜索、工作流库及工具栏使用统一原生矢量图标；补充 Maya/Blender 对象变换采样命令和两套内置工作流（46 项模块声明、15 套工作流）。

- 当前场景新增 Maya/Blender 精确 ABC 导出，使用原生选择与播放范围，后台预热/引用替换仍独立。

- 新增当前场景执行模式：Maya 画布/快速运行与 Blender 原生侧栏独立入口，支持当前未保存场景的检查、OBJ、FBX；后台模式与队列不变。
- 原生导出成功或失败时恢复选择/时间/播放范围和 Maya FBX 设置；当前场景多任务先暂存再排他发布，不覆盖输出。
- 新增独立 Maya/Blender 指定帧 OBJ 和动画范围检查命令；44 项内置版本清单，源场景不改动，输出不覆盖。
- 新增 7 套内置工作流（共 13 套）、工作流搜索、快速运行与 MCP 单帧配置诊断。
- Windows 临时目录的 8.3 短路径与规范路径一致性测试修正，不改变真实导出行为。
- 新增 Maya 选中对象 FBX 与 Maya/Blender 场景检查报告，独立执行适配器与 40 项内置版本清单。
- 新增本地 stdio MCP（默认只读）、明确授权的草稿暂存、客户端配置复制与画布导入。
- 区分工作流静态预检与实际宿主执行。未安装 Maya/Blender 时仍能检查参数及计划输出，明确提示缺少宿主，执行保持严格拦截。
- 画布优先布局：顶部统一运行/预检/停止、双击空白搜索节点、双击节点展开属性、资源栏/属性栏/宿主设置/日志按需显示；执行节点状态与计数反馈。
- 快速运行允许内置工作流直接填参，已保存工作流本次运行参数为独立副本，缺项和输出冲突明确提示，自动发现当前 Maya 同目录的 mayapy；不静默覆盖工作流或源文件。
- 工作流改为按 DCC / 版本存放的只读 JSON 内置资源，编排与快速运行共用工作流库。支持打开已保存快照、复制追加独立子图；内置配置后保存运行。统一项目确认/信息弹窗为中文主题，删除临时示例弹窗。
- 画布节点拖动改用连线邻接索引、缓存背景与静态节点文字，拖动期间不扫描端口或写草稿，释放后保存。
- 主窗口显示产品版本；工具、编辑、更多和模块管理菜单统一为中线矢量箭头，保留主题反馈；修正新模板适应视图裁切。
- 新增 Maya/Blender 共六个示例工作流，独立于用户保存库；Maya 场景 FBX 使用真实后台 FBX 插件而不是 Hair Ctrl；拍屏示例连接相机预览和时间范围。当前场景仅在已保存且无未保存修改时绑定。
- 画布视觉与交互精修：中键平移、滚轮锚点缩放、拖线吸附与可用/不可用反馈、拖空自动取消；端口鼠标事件集中至视图层，节点按输入输出双列布局。新增缩放与状态栏；画布绘制和手势独立模块。
- 修复垂直窗口约束：模块库、属性滚动区与画布尺寸隔离；正常窗口超出屏幕高度时限高，提供恢复窗口大小及复制诊断。
- 连线预览不再使用易失的 QGraphicsPathItem；持久连线/节点重建前清除陈旧引用，迟到鼠标事件安全失效。
- 新增 Maya 开发者拖拽热重载：关闭旧窗口、拒绝执行中任务、仅重新加载工作台核心，保留同一 UI Kit；切换目录或 Kit 仍要求重启。
- 三层编排：模块封装、工作流画布和快速运行库；可编辑模块内部、自动布局、分组查找与本地保存快照。
- 修复原生窗口 move API 被排序覆盖、隐藏页面最小尺寸传播及长状态文本撑大窗体的问题。
- 合并顺序与节点编辑器为单窗口，默认节点画布；统一主题，精简工具栏、折叠日志与高级 JSON，移除默认装饰背景。
- 固化 0.1.x-dev 修订号规则；任务 JSON 支持 Windows 非 UTF-8 控制台。

- 将旧根目录后台引擎迁入 workflow_studio/runtime，统一任务入口、任务配置命名及独立 Qt 子进程桥接；开发打包与模板审核工具移入 tools。
- 移除旧 CLI 转发入口和旧运行时包；Maya、Blender 使用统一当前任务入口。
- 统一产品版本、项目根路径、测试和许可证路径；36 项内置清单、已有模块版本锁、流程与批量数据库格式保持不变。

## 2.2.0

- 在独立、Maya Qt 工作台和 Blender 原生入口加入持久化批量队列；多文件/文件夹拖入与同名场景隔离，任务级快照、排序、暂停、取消、续跑。
- 本地独立 SQLite 队列、OS 执行锁和输出保留记录；独立后台工作进程提供持久 SHA-256 完成回执，重启时重新校验已完成产物，未确认任务默认阻断。
- 基于实际任务历史耗时估算剩余时间，展示真实进度；取消后只清理本次有所有权标记的暂存目录，不删除已验证输出。
- 保留 36 个已有内置清单、所有配置及模块分享契约；当前续跑粒度是独立导出任务，不是单个 ABC 文件内部帧或字节断点。

## 2.1.0

- 新增 Maya 引用替换模块 1.1.0，原 1.0.0 规划清单不变。精确原 Rig、命名空间与引用节点，支持在 Maya 中拾取并选择渲染 Rig，精确模型清单也可从当前选择拾取/追加。
- 严格隔离分支、在后台独立内存场景中替换，检查引用编辑与导出目标，禁止改写源场景；支持 Maya ABC、Hair FBX、CSV，暂不支持后台镜头预览接入。
- 保存工作流时保留本地参数，公开模板不包含私有路径；源 Rig 和渲染 Rig 的大小及修改时间在启动前、后台验证。
- Maya 自动帧范围统一从主场景自有的保存记录解析，不执行脚本节点，也不会将被引用 Rig 或宿主默认时间轴误作源动画范围；无法唯一确定时要求显式帧范围。

## 2.0.2

- 修复模块中心异步回调覆盖 Qt QDialog.done(int) 导致关闭时误清空列表、报 TypeError 并无法退出模态窗口。
- 增加真实 Qt 模态入口回归：检查目录、安装、关闭按钮、标题栏关闭及 Esc；离线失败仍可关闭。

## 2.0.1

- 仓库更名为 Zgy_Workflow_Studio，官方目录和新分享链接统一使用新地址。
- 新客户端接受旧仓库分享链接，仍以官方目录、固定版本和摘要校验；旧模块与流程数据不变。
- README 精简为面向用户的安装、使用、模块管理与开发目标。

## 2.0.0
- Repository restructuring: retire standalone legacy ABC GUI, launchers, old installer and UI resources; retain tested Maya ABC/Hair/CSV algorithms in isolated execution engine.
- Trusted built-ins now use 35 independently versioned manifest files and explicit index, DCC-specific folders, cached validated snapshot. Published 33 module locks unchanged.
- Project-local immutable installed modules by DCC/ID/version; safe first-write legacy migration, byte-exact backup, atomic index and concurrency/tamper fail-closed checks.
- Independent Maya OGS and Blender Workbench camera-preview modules; exact PNG ordinal/frame manifest, optional verified silent H.264 MP4, source FPS or explicit playback override, cancellation and no-overwrite.
- New Studio drag installer, dedicated shelf icon and standalone UI Kit 1.6.0 update manager/cache; no copying old user installations. Legacy releases remain intact.
- Standalone legacy FIFO/resume/ETA UI is retired; reintroducing its advanced capabilities as workflow nodes is future work. Native interactive viewport capture remains pending.

## 1.13.0
- Responsive group/card module library in both editors, DCC labels, original category glyphs, theme-aware glass material, search and interaction states.
- Typed graph composites with inferred boundary ports, private parameter bindings, immutable version/dependency digests, explicit compatible upgrades and nested graph compilation.
- Reviewed official GitHub catalog and exact version/SHA share links, user-facing browse/install/copy and sanitized publication preparation with explicit template license. Two new official graph templates.
- Legacy ordered flows/old composites, separate DCC host checks, original ABC exporter, local data and license packaging retained.
- No dedicated server; public submission still requires GitHub PR review. Capture feasibility verified separately, capture executors remain disabled.

## 1.12.0
- Typed free-node canvas, mouse drag/ports, branch-specific scene/selection/frame/destination, deterministic graph compiler.
- Graph schema 2 and explicit schema 1 snapshot migration; independent per-host local workspace and unsaved parameter preservation.
- Structured parameter form, immutable module versions, original sequential UI and module center remain available.
- Native Blender schema 2 preflight/execute; Maya embedded Studio graph entry. All applicable licenses included in new packages.
- Parallel scheduling, graph-level reusable typed subgraphs and capture modules are not implemented.

## 1.11.0
- Zgy Workflow Studio foundation: typed sequential steps, versioned composite modules, persistent workspace, process receipts and cancellation.
- Distinct Maya/Blender module identities, Common classification and native host guards.
- Official data-only catalog, exact dependency hashes, atomic install and explicit single-instance version upgrade.
- Maya embedded Qt entry and Blender native saved-workflow sidebar; separate addon ZIP.
- Original ABC/Hair interface and built-in UI Kit 1.5.4 retained.
\n# 更新日志

## 1.10.0
- 正式产品名 Zgy Export Workbench，建立独立公开项目。
- 保留 ABC / Hair Ctrl Exporter 1.9.19 完整 Maya 兼容包、配置及原有业务链路；版本化拖拽安装与原启动器继续支持。
- 新增宿主无关任务 schema、能力检查、任务预检、适配器接口及独占输出发布；提供 Maya 通用 ABC/Hair FBX/CSV/ZIP 和 Blender 后台 ABC/动画 FBX/ZIP 入口。
- 内置 Zgy UI Kit 1.5.4，原独立在线更新、离线、重启激活和回退机制保留。
- 新增契约测试和真实 Maya/Blender 合成场景验证；目前 Blender 原生界面与跨宿主队列、续传为后续工作，详见架构和验证记录。

## 1.9.19（原 ABC / Hair Ctrl Exporter 基线）
- 保留精确模型导出、预热、Hair FBX、CSV、参考替换、后台队列、取消/续传、磁盘保护、ETA 与持久化。
- UI Kit 公开清单备用路径处理 GitHub API 限流或暂时故障；校验固定版本、大小、SHA256 与接口。

### 许可说明（2026-12-29）
- 核心 AGPL-3.0-only、Blender 专属适配器 GPL-3.0-or-later、内置 UI Kit Apache-2.0；下一发行包携带完整许可文本和声明。历史发布资产不修改。
