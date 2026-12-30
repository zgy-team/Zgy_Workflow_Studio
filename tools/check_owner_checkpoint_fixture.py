"""Validate only the disposable fixed P4 checkpoint fixture's on-disk graph."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(root=ROOT):
    if (root / ".p4-owner-window-fixture").read_text(encoding="utf8") not in ("isolated-checkpoint", "isolated-negative-checkpoint", "isolated-successful-close"):
        raise RuntimeError("Expected disposable fixture only")
    snapshot = json.loads((root / "desktop/web/src/snapshot.json").read_text(encoding="utf8"))
    original = next(t["graph"] for t in snapshot["templates"] if t["id"] == "maya-fbx")
    workspace = root / "config/workflow_studio/web_graph/maya-fbx/workspace.json"
    doc = json.loads(workspace.read_text(encoding="utf8"))
    assert doc["schema"] == 4
    assert len(doc["undo"]) == 1 and doc["redo"] == [] and len(doc["receipts"]) == 1
    assert doc["undo"][0]["graph"] == original
    assert doc["layout"] == doc["undo"][0]["layout"] == {"groups": [], "notes": []}
    source = next(n for n in original["nodes"] if n["id"] == "source")
    source["x"] += 17
    source["y"] += 9
    assert doc["graph"] == original
    print("P4 persisted one fixed gesture and its single undo/receipt; no replay")


if __name__ == "__main__":
    check()
