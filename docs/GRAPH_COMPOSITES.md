# Reusable typed graph modules and GitHub sharing

## Compose locally

In Graph Studio, select one or more nodes and choose **封装子图**. Enter the
name of a new module (starts at version 1.0.0), or choose an existing local
graph module identity and a new version. The selection is replaced with a
single instance. Internal edges become the module's graph; edges crossing
the selection boundary are reconnected automatically. An upstream output
that feeds multiple selected inputs becomes one exposed input with multiple
typed destinations. Unconnected inputs are exposed as required or optional;
external or terminal outputs are exposed as typed output ports. A
non-convex selection that would introduce a cycle after encapsulation is
rejected, leaving the original graph intact.

The template contains no scene path, destination directory, object selection,
output name, frame interval or private option dictionary. Such values are
neutralized into formal parameters; the replacement instance preserves the
original values only in the local workflow. The local module is immutable
and version-pinned by ID, content SHA256 and exact dependency hashes.
Graph-composite manifests use schema 2; schema-1 sequential composites and
schema-1/2 workflow documents remain supported. Old sequential modules can
still execute unchanged; migrate their steps to a graph before nesting them
inside a new graph composite.

The new module appears in the local graph library. Drag another instance and
bind its ports/parameters. **更新模块版本** explicitly selects an installed newer
version of the same module for only the current instance. Changed port shape,
parameter types, DCC or added capabilities refuse automatic upgrade; add and
wire a new instance instead. Other workflows and old versions stay pinned.
The ordered editor keeps its old module ecosystem and does not accept graph
composites because sequential semantics cannot represent their ports.

## 在主画布中查看子图

- 在工作流编排框选多个节点，点击「封装节点」，原选择变为一个组合模块节点；外部连线自动映射，封装可单步撤销（保存的模块本身仍在库中）。拖入新的实例或与其他组合模块再次封装。
- 双击组合节点（或属性里的「进入模块内部」），在同一工作区查看子节点、实际运行参数与虚线输入/输出映射；支持继续双击子模块、逐级返回、保留上一级视图。子图预览是只读的，不保存、运行或改写父工作流。
- 修改当前使用值请在外层实例属性操作；修改模块内部结构则点击「编辑模块版本」，在模块封装页打开模板副本，保存为新的本地版本或新模块。原版本、实例、依赖与公开清单均不会静默变更。

## Execution

Graph composites are recursively inlined into the same validated DAG prior
to execution. Leaf routes retain the parent/child path in run diagnostics.
Boundary connections are real: a scene or selection emitted by one composite
can feed another branch, while mixed scene origins, missing required ports,
bad types, duplicate input bindings, cycles, recursion/depth/visit and
expanded-step/edge limits are rejected. Both Qt and Blender native runners
use the existing compile_workflow entry and per-task receipts. Whole-graph
output conflict detection occurs after expansion, before any host launches.
No arbitrary code or external executable is embedded in a module. Artifact
consumer modules that are not yet implemented remain unavailable.

## Share without renting a server

The existing official GitHub repository is the static reviewed catalog:
`registry/index.json` lists immutable module references, exact digests and
metadata; `registry/modules/<namespace.module>/<version>.json` contains
the data-only template. A public module must pass PR review and validation
before it can be installed. The reviewer must inspect free-text metadata
for private information; automatic path/credential heuristics are not a
substitute for review. No user account backend or community upload service
is implemented.

Use the graph's Official Catalog to browse and install reviewed modules. The two project-owned dual-branch graph examples are already prepared for the 1.13 release. For an already reviewed public version, select it in the graph library and
click **复制已审核版本链接**. The resulting GitHub link opens the versioned
manifest in a browser and carries its precise SHA256 query. Another user
pastes the link in **通过分享链接安装**. The app accepts only the fixed official
GitHub repository/path format, checks the reviewed index for that exact
version and digest, then downloads from its fixed official raw HTTPS endpoint.
It does not follow arbitrary links or execute downloaded code. No startup
network requests. Network checks/install run off the GUI thread and leave
existing module versions/instances untouched. Local-only modules cannot
produce an installable public link until reviewed.

Use **发布准备** in the card library to choose a public ID, author, description and explicit template license, then save a sanitized PR candidate. Developers can also prepare a public PR candidate locally with:

```sh
python tools/prepare_graph_module_submission.py --library <Studio-config> \
 --local-ref <local.graph.id@version> --public-ref <namespace.module@version> \
 --author "<author>" --name "<display name>" --license CC-BY-4.0 --output <new-folder>
```

This writes only a sanitized manifest candidate and its index entry to a new
folder. It does not upload or create a PR. The link printed by the command is
not installable until review and index inclusion. Public template license is recorded in the graph manifest and bound by its SHA256. Dependencies retain their own licenses. Nested local dependencies
must be published and replaced by exact reviewed references first; automated
publication/remapping of an entire local dependency graph is not implemented.
Existing official schema-1 catalog entries remain supported.

## Verified isolation

Pure tests cover extracted interface and private-value neutralization, nested
context routing, version pin/upgrade, inconsistent required ports and digest
tampering, non-convex selections, official share URL checks and a synthetic
reviewed catalog install. Real Qt5/6 tests cover actual canvas drag/connect,
selection encapsulation, local library and workspace re-open, typed form
edits, pending-value retention, and explicit catalog worker delivery on the GUI
thread. Actual Maya2024+Blender5.2 and Maya2025+Blender5.0 runs each execute four
independent real host exports through composed graph branches, then reimport
and verify the exact selected geometry, unchanged original scene hashes and
no-overwrite behavior. Blender native 5.0 and 5.2 each run a graph-composite
workflow with two verified outputs. No actual user scene, host installation,
production viewport, or real public/community submission was used.

## Official graph examples (1.13.0+)

These reviewed project-owned templates can be installed by pasting their
exact links in the graph's **链接安装** dialog. They require an external scene
port and supply two independent output branches; fill in your local frame
range, output directory and selection. No scene or local settings are in the
template. Each manifest declares AGPL-3.0-only for this project-owned example.

- [Maya dual ABC graph](https://github.com/zgy-team/Zgy_Workflow_Studio/blob/main/registry/modules/zgy.maya.dual-graph/1.0.0.json?sha256=dc5a885c610e6782327467a527334358b0b772c70cd668277ddef724877e41b0)
- [Blender ABC + FBX graph](https://github.com/zgy-team/Zgy_Workflow_Studio/blob/main/registry/modules/zgy.blender.dual-graph/1.0.0.json?sha256=ec3c577aca85e1cc3a0196701417b83e67b6d0eff20ee1ac07859cc2e2d102f0)

Both editors now use one responsive card gallery: 1/2/3 columns, grouped
categories, typed DCC labels and original pictograms, keyboard and double-click
activation, Qt-native drag MIME, bounded shared motion and disabled planned
features. The final gallery and catalog smoke test passed on Maya2024/PySide2
and Maya2025/PySide6 across all five themes. The final integrated code ran 269
unit tests three times per Maya environment. Both host-pair graph-composite
reimport tests and both Blender native schema-2/legacy catalog smoke tests
passed. Real production scenes and native interactive viewport appearance
remain to be accepted.
