"""Only the disposable native developer workflow's persisted UI note."""
import json
from pathlib import Path
root = Path(__file__).resolve().parents[1]
assert (root / ".p4-owner-dev").read_bytes() == b"developer-safe-close"
assert (root / ".p4-owner-dev-ci").read_bytes() == b"isolated-ci"
doc = json.loads((root / "config/workflow_studio/web_graph/maya-fbx/workspace.json").read_text("utf8"))
assert len(doc["layout"]["notes"]) == 1 and doc["layout"]["notes"][0]["text"] == "Developer safe close note"
assert len(doc["undo"]) == 1 and doc["undo"][0]["layout"]["notes"] == [] and doc["redo"] == []
print("Developer actual UI note persisted exactly once")
