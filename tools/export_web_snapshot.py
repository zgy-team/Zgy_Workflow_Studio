"""Export trusted bundled graph catalog for the Web renderer; no user state."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workflow_studio import templates
from workflow_studio.graph import ports
from workflow_studio.module_paths import dcc_scope
from workflow_studio.sample_composites import authoring_registry
from workflow_studio.version import __version__


def snapshot():
    registry = authoring_registry()
    modules = []
    for ref, spec in {**registry.entries, **registry.composites}.items():
        inputs, outputs = ports(spec)
        raw = getattr(spec, "raw", {})
        modules.append(dict(
            ref=ref, pinSha256=spec.sha256, label=getattr(spec, "label", raw.get("name", ref)),
            description=getattr(spec, "description", raw.get("description", "")),
            category=getattr(spec, "category", "复合节点"),
            visible=registry.visible(ref), enabled=registry.enabled(ref),
            hosts=list(getattr(spec, "hosts", ())) or ([dcc_scope(registry, ref)] if dcc_scope(registry, ref) in ("maya", "blender") else ["maya", "blender"]),
            inputs=[asdict(p) for p in inputs], outputs=[asdict(p) for p in outputs],
            parameters=[asdict(p) for p in spec.parameters],
        ))
    return dict(schema=1, productVersion=__version__, modules=modules,
                templates=[dict(**asdict(t), graph=templates.build(t.id).document())
                           for t in templates.available()])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=2), encoding="utf8")
