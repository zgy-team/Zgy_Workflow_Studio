"""Private, unexposed template-draft snapshot contract. No storage or execution.

This envelope freezes a selected local definition, not an editable instance.
The expected origin is independently captured by a trusted caller; an envelope
cannot establish its own provenance. A later editor must recheck the source
and implement its own authorized save/version semantics.
"""
import copy
import re

from workflow_studio import templates
from workflow_studio.graph import GraphWorkflow, GraphNode
from workflow_studio.host_context import require_host
from workflow_studio.model import Composite, ModuleInstance, Registry, ValidationError, MAX_DEPTH, MAX_COMPOSITES, INSTANCE_ID
from workflow_studio.module_paths import decode_json, ref_parts, SHA256
from workflow_studio.runtime.task_profile import _bytes, MAX_DOCUMENT

MAX_TEMPLATE_DRAFT_BYTES = MAX_DOCUMENT
_ORIGIN_FIELDS = {"workspace", "host", "revision", "path", "ref", "sha256"}
_ENVELOPE_FIELDS = {"schema", "origin", "definition", "dependencies"}
_STORED = re.compile(r"stored:[a-f0-9]{64}\Z")


def _shape(value, fields):
    if type(value) is not dict or set(value) != fields:
        raise ValidationError("Invalid template draft fields")


def _origin(value):
    _shape(value, _ORIGIN_FIELDS)
    workspace, host = value["workspace"], value["host"]
    if host not in ("maya", "blender") or type(workspace) is not str or not (
            workspace == host + "-blank" or any(
                t.id == workspace and t.host == host for t in templates.available())):
        raise ValidationError("Invalid template draft workspace or host")
    revision = value["revision"]
    if type(revision) is not str or not _STORED.fullmatch(revision):
        raise ValidationError("Template draft requires a stored source revision")
    path = value["path"]
    if type(path) is not list or not 1 <= len(path) <= MAX_DEPTH or any(
            type(part) is not str or not INSTANCE_ID.fullmatch(part) for part in path):
        raise ValidationError("Invalid template draft instance path")
    module_id, _ = ref_parts(value["ref"])
    if not module_id.startswith("local.graph.") or module_id == "local.graph.":
        raise ValidationError("Only private local graph definitions are eligible")
    if type(value["sha256"]) is not str or not SHA256.fullmatch(value["sha256"]):
        raise ValidationError("Invalid template draft definition pin")
    return copy.deepcopy(value)


def _bounded_bytes(value):
    try:
        return _bytes(value)
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise ValidationError("Invalid or oversized template draft JSON (1 MiB limit)") from exc


def _closure(registry, selected):
    # Registry checks exact direct dependency digests, type mappings and every
    # transitive manifest. Built-in pins are retained in those raw definitions;
    # no redundant built-in declarations or unrelated graph manifests.
    manifests = registry.manifests_for([ModuleInstance("template", selected.ref, {})])
    return sorted((raw for raw in manifests if raw["module_id"] + "@" + raw["version"] != selected.ref),
                  key=lambda raw: raw["module_id"] + "@" + raw["version"])


def _eligible(registry, origin):
    selected = registry.composites.get(origin["ref"])
    if (selected is None or not selected.graph or selected.raw["visibility"] != "private"
            or selected.sha256 != origin["sha256"]):
        raise ValidationError("Private graph definition or pin has changed")
    if not registry.enabled(selected.ref) or not registry.dcc_tags(selected.ref) <= {origin["host"], "common"}:
        raise ValidationError("Template definition is not available for the source DCC")
    return selected


def validate_template_draft(value, expected_origin):
    """Validate and return a detached copy, never infer authority from value."""
    expected = _origin(expected_origin)
    _shape(value, _ENVELOPE_FIELDS)
    if type(value["schema"]) is not int or value["schema"] != 1 or _origin(value["origin"]) != expected:
        raise ValidationError("Template draft origin has changed")
    # Bound before Registry or digest validation; JSON decoding also refuses
    # non-JSON wire values. Return newly owned data to avoid mutable aliases.
    encoded = _bounded_bytes(value)
    checked = decode_json(encoded)
    if checked != value:
        raise ValidationError("Template draft requires JSON values")
    dependencies = checked["dependencies"]
    if type(dependencies) is not list or len(dependencies) >= MAX_COMPOSITES:
        raise ValidationError("Invalid template draft dependency closure")
    definition = Composite.parse(checked["definition"])
    if definition.ref != expected["ref"] or definition.sha256 != expected["sha256"]:
        raise ValidationError("Template draft definition does not match its origin")
    registry = Registry([checked["definition"]] + dependencies)
    selected = _eligible(registry, expected)
    if _closure(registry, selected) != dependencies:
        raise ValidationError("Template draft dependency closure must be exact and canonically ordered")
    # Host verification uses only the definition's own normalized defaults,
    # not the original instance or projected leaves at its runtime values.
    try:
        template = GraphWorkflow("Template definition", (GraphNode(registry.normalize(ModuleInstance("template", selected.ref, {})), 0, 0),), (),
                                 tuple([selected.raw] + dependencies))
        require_host(template, expected["host"])
    except ValueError as exc:
        raise ValidationError("Template defaults are not valid for the source DCC") from exc
    return checked


def serialize_template_draft(value, expected_origin):
    """Serialize a validated envelope to bounded bytes; no file handling."""
    return _bounded_bytes(validate_template_draft(value, expected_origin))


def restore_template_draft(data, expected_origin):
    """Restore bounded JSON bytes only in an independently trusted origin."""
    if type(data) is not bytes or not data or len(data) > MAX_TEMPLATE_DRAFT_BYTES:
        raise ValidationError("Invalid or oversized template draft bytes")
    return validate_template_draft(decode_json(data), expected_origin)


def capture_template_draft(*, workspace, host, stored_revision, expected_revision, doc, graph, path, ref, sha256):
    """Capture from trusted loaded authoring data, with separate caller intent.

    The caller supplies GraphAuthoring._load's actual document/parsed graph
    and stored-byte revision, not the expected revision as proof of storage.
    Resolve the path through immutable definition steps rather than projecting
    or accessing source instance parameters. The workspace identity and
    immutable root identity must agree with the independently loaded graph.
    """
    if type(expected_revision) is not str or expected_revision != stored_revision:
        raise ValidationError("Template draft source revision has changed")
    origin = _origin(dict(workspace=workspace, host=host, revision=stored_revision,
                          path=path, ref=ref, sha256=sha256))
    if not isinstance(graph, GraphWorkflow) or type(doc) is not dict or "pending" not in doc or doc["pending"] is not None:
        raise ValidationError("Template draft requires a saved source without pending parameters")
    source = doc.get("graph")
    if type(source) is not dict or source.get("schema") != 2 or type(source.get("nodes")) is not list or (
            source.get("name") != graph.name or source.get("edges") != [edge.document() for edge in graph.edges]
            or source.get("composites") != list(graph.composites)
            or any(type(row) is not dict for row in source["nodes"])):
        raise ValidationError("Loaded template source graph has changed")
    root_identity = [(n.id, n.instance.ref) for n in graph.nodes]
    if [(row.get("id"), row.get("ref")) for row in source["nodes"]] != root_identity:
        raise ValidationError("Loaded template source node identities have changed")
    registry = Registry(graph.composites)
    if any(not registry.dcc_tags(node_ref) <= {host, "common"} for _,node_ref in root_identity):
        raise ValidationError("Loaded template source belongs to another DCC")
    candidates = root_identity
    selected = None
    for part in origin["path"]:
        matches = [node_ref for ident, node_ref in candidates if ident == part]
        if len(matches) != 1:
            raise ValidationError("Unknown or ambiguous template instance path")
        selected = registry.composites.get(matches[0])
        if selected is None or not selected.graph:
            raise ValidationError("Template draft path must traverse graph composites")
        candidates = [(step.id, step.ref) for step in selected.steps]
    if selected.ref != origin["ref"] or selected.sha256 != origin["sha256"]:
        raise ValidationError("Template draft does not match the selected definition")
    selected = _eligible(registry, origin)
    value = dict(schema=1, origin=origin, definition=copy.deepcopy(selected.raw),
                 dependencies=_closure(registry, selected))
    return validate_template_draft(value, origin)
