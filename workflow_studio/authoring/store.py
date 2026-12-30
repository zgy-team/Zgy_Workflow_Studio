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
        if isinstance(doc, dict) and doc.get("schema") == 2 and type(doc["schema"]) is int:
            if set(doc) != {"schema", "graph", "executables", "pending", "generation", "undo", "redo"}:
                raise ValidationError("Invalid authoring workspace")
            generation = doc["generation"]
            if not isinstance(generation, str) or len(generation) != 32 or any(c not in "0123456789abcdef" for c in generation):
                raise ValidationError("Invalid authoring generation")
            for key in ("undo", "redo"):
                entries = doc[key]
                if not isinstance(entries, list) or len(entries) > HISTORY_LIMIT or any(not isinstance(entry, dict) for entry in entries):
                    raise ValidationError("Invalid authoring history")
            return GraphStore.validate(dict(schema=1, graph=doc["graph"], executables=doc["executables"], pending=doc["pending"]))
        return GraphStore.validate(doc)

    @staticmethod
    def transition(doc, host, *, edited=None, action="edit"):
        """Create a new envelope in memory. Never write partial history."""
        undo = list(doc.get("undo", []))
        redo = list(doc.get("redo", []))
        current = doc["graph"]
        if action == "edit":
            if edited == current:
                return doc
            undo.append(current)
            redo.clear()
            target = edited
        elif action in ("undo", "redo"):
            source, destination = (undo, redo) if action == "undo" else (redo, undo)
            if not source:
                raise ValidationError("没有可撤销或重做的操作")
            target = require_host(GraphWorkflow.parse(source.pop()), host).document()
            destination.append(current)
        else:
            raise ValidationError("Invalid authoring history action")
        result = dict(schema=2, graph=target, executables=doc["executables"], pending=None,
                      generation=uuid4().hex, undo=undo[-HISTORY_LIMIT:], redo=redo[-HISTORY_LIMIT:])
        # The atomic workspace writer and reader both enforce a 1 MiB limit.
        # Trim oldest snapshots instead of losing the user's new graph.
        while True:
            try:
                _bytes(result)
                return result
            except ValidationError:
                histories = (result["undo"], result["redo"])
                candidates = [history for history in histories if history]
                if not candidates:
                    raise
                max(candidates, key=len).pop(0)
