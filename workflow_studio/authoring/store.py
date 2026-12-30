"""Bounded, atomic history for Web authoring drafts; independent of Qt storage."""
from contextlib import contextmanager
from hashlib import sha256
from uuid import uuid4

from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_storage import GraphStore
from workflow_studio.host_context import require_host
from workflow_studio.model import ValidationError
from workflow_studio.runtime.task_profile import _bytes
from workflow_studio.storage import _module_lock

from .layout import empty_layout, validate_layout, prune_layout
from .gesture_receipts import append_receipt, validate_receipts

HISTORY_LIMIT = 40


class AuthoringStore(GraphStore):
    """Reuse the same atomic CAS writer, retaining schema-1 read compatibility."""

    @contextmanager
    def locked_snapshot(self):
        """Pin the previously loaded revision against cooperating graph writers."""
        with _module_lock(self.directory):
            raw = self._raw()
            signature = sha256(raw).digest() if raw is not None else None
            yield self.loaded and signature == self.signature

    @staticmethod
    def validate(doc):
        if isinstance(doc, dict) and doc.get("schema") in (2, 3, 4) and type(doc["schema"]) is int:
            v4 = doc["schema"] == 4
            v3 = doc["schema"] >= 3
            keys = {"schema", "graph", "executables", "pending", "generation", "undo", "redo"}
            if set(doc) != keys | ({"layout"} if v3 else set()) | ({"receipts"} if v4 else set()):
                raise ValidationError("Invalid authoring workspace")
            if v4:
                validate_receipts(doc["receipts"])
            generation = doc["generation"]
            if not isinstance(generation, str) or len(generation) != 32 or any(c not in "0123456789abcdef" for c in generation):
                raise ValidationError("Invalid authoring generation")
            for key in ("undo", "redo"):
                entries = doc[key]
                if not isinstance(entries, list) or len(entries) > HISTORY_LIMIT or any(not isinstance(entry, dict) for entry in entries):
                    raise ValidationError("Invalid authoring history")
                if v3:
                    for entry in entries:
                        if set(entry) != {"graph", "layout"} or not isinstance(entry["graph"], dict):
                            raise ValidationError("Invalid layout snapshot")
                        rows = entry["graph"].get("nodes")
                        if not isinstance(rows, list) or any(not isinstance(n, dict) or not isinstance(n.get("id"), str) for n in rows):
                            raise ValidationError("Invalid layout snapshot nodes")
                        validate_layout(entry["layout"], (n["id"] for n in rows))
            graph = GraphStore.validate(dict(schema=1, graph=doc["graph"], executables=doc["executables"], pending=doc["pending"]))
            if v3:
                validate_layout(doc["layout"], (n.id for n in graph.nodes))
            return graph
        return GraphStore.validate(doc)

    @staticmethod
    def transition(doc, host, *, edited=None, layout=None, action="edit", gesture=None):
        """Create a new envelope in memory. Never write partial history."""
        undo = list(doc.get("undo", []))
        redo = list(doc.get("redo", []))
        # Ordinary schema-1/2 drafts keep their old representation until the
        # first explicit annotation edit. Promotion and history are a single CAS.
        v4 = doc.get("schema") == 4 or gesture is not None
        v3 = v4 or doc.get("schema") == 3 or layout is not None
        if gesture is not None and action != "edit":
            raise ValidationError("手势回执仅用于新编辑")
        current_graph = doc["graph"]
        current_layout = doc.get("layout", empty_layout())
        if v3 and doc.get("schema") not in (3, 4):
            undo = [dict(graph=g, layout=empty_layout()) for g in undo]
            redo = [dict(graph=g, layout=empty_layout()) for g in redo]
        current = dict(graph=current_graph, layout=current_layout) if v3 else current_graph
        if action == "edit":
            target = edited
            if v3:
                target = dict(graph=edited, layout=prune_layout(current_layout, edited) if layout is None else layout)
            if target == current:
                if gesture is not None:
                    raise ValidationError("手势没有实际修改")
                return doc
            undo.append(current)
            redo.clear()
        elif action in ("undo", "redo"):
            source, destination = (undo, redo) if action == "undo" else (redo, undo)
            if not source:
                raise ValidationError("没有可撤销或重做的操作")
            target = source.pop()
            checked = require_host(GraphWorkflow.parse(target["graph"] if v3 else target), host)
            if not v3:
                target = checked.document()
            destination.append(current)
        else:
            raise ValidationError("Invalid authoring history action")
        target_graph = target["graph"] if v3 else target
        # A change to canvas furniture must not clear unapplied parameters.
        pending = doc["pending"] if target_graph == current_graph else None
        result = dict(schema=4 if v4 else 3 if v3 else 2, graph=target_graph, executables=doc["executables"], pending=pending,
                      generation=uuid4().hex, undo=undo[-HISTORY_LIMIT:], redo=redo[-HISTORY_LIMIT:])
        if v3:
            result["layout"] = target["layout"]
        if v4:
            result["receipts"] = (append_receipt(doc, gesture, result["generation"]) if gesture is not None
                                  else [dict(row) for row in doc["receipts"]])
        # The atomic workspace writer and reader both enforce a 1 MiB limit.
        # Trim oldest snapshots instead of losing the user's new graph.
        while True:
            try:
                _bytes(result)
                return result
            except ValidationError:
                # Preserve the newest durable receipt and the newly created
                # undo/redo step. Evict only old receipt evidence or history;
                # if the current edit cannot fit with both, reject atomically.
                if v4 and len(result["receipts"]) > 1:
                    result["receipts"].pop(0)
                    continue
                histories = (result["undo"], result["redo"])
                protected = result["redo"] if action == "undo" else result["undo"]
                candidates = [history for history in histories
                              if len(history) > (1 if v4 and history is protected else 0)]
                if not candidates:
                    raise
                max(candidates, key=len).pop(0)
