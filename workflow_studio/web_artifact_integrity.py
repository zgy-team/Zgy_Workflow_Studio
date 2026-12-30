"""Read-only result/history artifact integrity for the bounded Blender slice."""
import hashlib
import os
import time

from .module_paths import safe_path, decode_json
from .runtime.artifact_binding import (HEX64, MAX_ENTRIES, PRODUCERS, check_entry, identity_length, require, PrivateEvidenceDirectory)
from .runtime.model import ValidationError
from .runtime.task_profile import _bytes
from .web_run_history import _run_id

SEAL = "artifact-integrity.json"
LIMIT = 1024 * 1024
MISSING = "此产物没有可核对的完整性凭据（旧记录或超出预算），不会重新执行"


def _digest(doc):
    return hashlib.sha256(_bytes(doc)).hexdigest()


def _metadata(private, run_id, deadline, *, expected=None):
    # Stronger read than general history browsing: disallow metadata hardlinks
    # and capture/recheck the exact regular-file identity and raw digest.
    records, identities = {}, {}
    for key, filename in (("journal","web.json"), ("ledger","ledger.json")):
        expected_id = expected[key]["identity"] if expected else None
        ident, digest, raw = private.digest(filename, LIMIT, retain=True,
                                            expected=expected_id, deadline=deadline)
        records[key] = decode_json(raw)
        identities[key] = dict(identity=ident, sha256=digest)
    journal, ledger = records["journal"], records["ledger"]
    require(isinstance(journal,dict) and isinstance(ledger,dict) and journal.get("runId") == run_id
            and all(isinstance(journal.get(k),str) and journal[k] for k in ("workspace","revision")))
    keys = set(journal)
    require(keys in ({"runId","workspace","revision"}, {"runId","workspace","revision","queueId","approvalDigest"}))
    if "queueId" in journal:
        require(_run_id(journal["queueId"]) and isinstance(journal["approvalDigest"],str)
                and HEX64.fullmatch(journal["approvalDigest"]))
    require(set(ledger) == {"schema","workflow","state","nodes"} and type(ledger["schema"]) is int
            and ledger["schema"] == 1 and isinstance(ledger["workflow"],str)
            and ledger["state"] == "succeeded" and isinstance(ledger["nodes"],list), MISSING)
    for node in ledger["nodes"]:
        require(isinstance(node,dict) and set(node) == {"path","ref","state","outputs","message"}
                and all(isinstance(node[k],str) for k in ("ref","state","message"))
                and all(isinstance(node[k],list) and all(isinstance(v,str) for v in node[k])
                        for k in ("path","outputs"))
                and bool(node["path"]) and node["state"] == ("succeeded" if node["outputs"] else "validated"), MISSING)
    require(any(n["outputs"] for n in ledger["nodes"]), MISSING)
    require(expected is None or identities == expected, "产物运行凭据已变化")
    return journal, ledger, identities


def seal(history, witness, ledger):
    if not witness or not witness.entries or ledger.get("state") != "succeeded":
        return
    private = PrivateEvidenceDirectory(safe_path(history.directory / witness.run_id))
    journal, observed, metadata = _metadata(private, witness.run_id, time.monotonic() + 3)
    require(journal["workspace"] == witness.workspace and journal["revision"] == witness.revision and observed == ledger)
    payload = dict(runId=witness.run_id, workspace=witness.workspace, revision=witness.revision,
                   journal=_digest(journal), ledger=_digest(ledger), metadata=metadata,
                   outputRoot=str(witness.output_root), artifacts=witness.entries)
    raw = _bytes(dict(schema=1, payload=payload, sha256=_digest(payload)))
    require(len(raw) <= LIMIT)
    target = private.new_seal()
    # No replacement of an earlier local proof. Interrupted writes stay
    # unavailable rather than being inferred from output existence.
    with target.open("x+b" if os.name == "nt" else "xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
        if os.name == "nt":
            from .runtime.windows_artifact_identity import record_fd
            opened, links, directory = record_fd(stream.fileno())
            require(not directory and links == 1, "私有凭据文件身份已变化")
    if os.name == "nt":
        # Windows may update timestamps on closing a writer. Keep the actual
        # new file ID from that writer and validate the final bytes/identity.
        final_id, _, final_raw = private.digest(SEAL, LIMIT, retain=True, deadline=time.monotonic() + 3)
        require(final_id[:2] == opened[:2] and final_raw == raw, "私有凭据文件身份已变化")


def verify(history, run_id, node_index, output_root):
    require(_run_id(run_id) and type(node_index) is int and 0 <= node_index < 65536, "无效产物节点编号")
    try:
        deadline = time.monotonic() + 6
        private = PrivateEvidenceDirectory(safe_path(history.directory / run_id))
        target = safe_path(private.path / SEAL)
        require(target.is_file(), MISSING)
        seal_id, _, raw = private.digest(SEAL, LIMIT, retain=True, deadline=deadline)
        envelope = decode_json(raw)
        require(isinstance(envelope, dict) and set(envelope) == {"schema","payload","sha256"}
                and type(envelope["schema"]) is int and envelope["schema"] == 1)
        proof = envelope["payload"]
        require(isinstance(proof,dict) and envelope["sha256"] == _digest(proof)
                and set(proof) == {"runId","workspace","revision","journal","ledger","metadata","outputRoot","artifacts"}
                and proof["runId"] == run_id and proof["outputRoot"] == str(output_root), "产物运行凭据或授权目录已变化")
        expected = proof["metadata"]
        require(isinstance(expected,dict) and set(expected) == {"journal","ledger"}
                and all(isinstance(item,dict) and set(item) == {"identity","sha256"}
                        and isinstance(item["identity"],list) and len(item["identity"]) == identity_length()
                        and all(type(v) is int for v in item["identity"])
                        and 0 < item["identity"][2] <= LIMIT
                        and isinstance(item["sha256"],str) and HEX64.fullmatch(item["sha256"])
                        for item in expected.values()))
        journal, ledger, metadata = _metadata(private, run_id, deadline, expected=expected)
        workspace, revision = journal["workspace"], journal["revision"]
        nodes = ledger["nodes"]
        require(node_index < len(nodes) and proof["workspace"] == workspace and proof["revision"] == revision
                and proof["ledger"] == _digest(ledger) and proof["journal"] == _digest(journal), MISSING)
        node = nodes[node_index]
        require(node["ref"] in PRODUCERS and node["state"] == "succeeded", "该节点不是支持的已成功导出")
        entries = proof["artifacts"]
        require(isinstance(entries,dict) and 1 <= len(entries) <= MAX_ENTRIES)
        entry = entries.get(str(node_index))
        require(isinstance(entry,dict) and "error" not in entry, MISSING)
        value = check_entry(entry, run_id=run_id, workspace=workspace, revision=revision,
                            index=node_index, node=node, root=output_root, deadline=deadline)
        # Ensure concurrent history mutation has not replaced the local witness
        # or bound state while the selected file was being checked.
        _, _, final = private.digest(SEAL, LIMIT, expected=seal_id, retain=True, deadline=deadline)
        require(final == raw, "验证时运行凭据已变化")
        journal2, ledger2, _ = _metadata(private, run_id, deadline, expected=metadata)
        require(journal2 == journal and ledger2 == ledger, "验证时运行凭据已变化")
        return dict(api=1, ok=True, runId=run_id, nodeIndex=node_index, **value)
    except (KeyError, TypeError, AttributeError, IndexError, OSError, UnicodeError) as exc:
        raise ValidationError("产物凭据或文件不可安全核对") from exc
