"""Web-only canvas annotations. No layout field enters a runnable graph."""
from copy import deepcopy
import re

from workflow_studio.model import MAX_STEPS, ValidationError

IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
LIMIT = 64


def empty_layout():
    return {"groups": [], "notes": []}


def _keys(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValidationError("画布标注字段无效")


def _text(value, limit, multiline=False):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(
        (ord(c) < 32 and (not multiline or c not in "\n\t")) or ord(c) == 127
        or 0xd800 <= ord(c) <= 0xdfff for c in value
    ):
        raise ValidationError("请输入有效的标注文字")


def validate_layout(layout, nodes):
    _keys(layout, ("groups", "notes"))
    known = set(nodes)
    ids = set()
    for key in ("groups", "notes"):
        rows = layout[key]
        if not isinstance(rows, list) or len(rows) > LIMIT:
            raise ValidationError("画布分组或注释过多")
        for row in rows:
            group = key == "groups"
            _keys(row, ("id", "title", "nodeIds") if group else ("id", "text", "x", "y"))
            ident = row["id"]
            if not isinstance(ident, str) or not IDENT.fullmatch(ident) or ident in ids:
                raise ValidationError("画布标注标识无效或重复")
            ids.add(ident)
            if group:
                _text(row["title"], 80)
                members = row["nodeIds"]
                if (not isinstance(members, list) or not 1 <= len(members) <= MAX_STEPS
                        or not all(isinstance(i, str) and i in known for i in members)
                        or len(set(members)) != len(members)):
                    raise ValidationError("分组包含重复或不存在的节点")
            else:
                _text(row["text"], 1000, True)
                if any(type(row[k]) not in (int, float) or not -100000 <= row[k] <= 100000 for k in ("x", "y")):
                    raise ValidationError("注释坐标超出画布范围")
    return layout


def prune_layout(layout, graph):
    """Run only after an explicitly accepted graph edit, never on corrupt input."""
    known = {n["id"] for n in graph["nodes"]}
    groups = []
    for group in layout["groups"]:
        members = [i for i in group["nodeIds"] if i in known]
        if members:
            groups.append(dict(group, nodeIds=members))
    return {"groups": groups, "notes": layout["notes"]}


def edit_layout(layout, operation, graph):
    fields = {"add-group": ("title", "nodeIds"), "rename-group": ("title",), "remove-group": (),
              "add-note": ("text", "x", "y"), "edit-note": ("text",), "move-note": ("x", "y"), "remove-note": ()}
    kind = operation.get("kind") if isinstance(operation, dict) else None
    if not isinstance(kind, str) or kind not in fields:
        raise ValidationError("未知的画布标注操作")
    _keys(operation, ("kind", "id") + fields[kind])
    result = deepcopy(layout)
    rows = result["groups" if kind.endswith("group") else "notes"]
    payload = {k: operation[k] for k in fields[kind]}
    if kind.startswith("add-"):
        rows.append(dict(payload, id=operation["id"]))
    else:
        row = next((r for r in rows if r["id"] == operation["id"]), None)
        if row is None:
            raise ValidationError("画布标注已不存在")
        if kind.startswith("remove-"):
            rows.remove(row)
        else:
            row.update(payload)
    return validate_layout(result, (n["id"] for n in graph["nodes"]))
