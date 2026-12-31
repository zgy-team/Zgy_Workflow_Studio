"""Bounded server-session clipboard of validated graph fragments only."""
import collections
import json
import math
import re
import secrets
import threading
import time

from workflow_studio.graph import GraphWorkflow
from workflow_studio.host_context import require_host
from workflow_studio.model import Registry, ValidationError, MAX_STEPS, INSTANCE_ID
from workflow_studio.runtime.task_profile import _bytes
from workflow_studio.sample_composites import authoring_registry

TOKEN = re.compile(r"[0-9a-f]{64}\Z")
MAX_ENTRIES = 16
MAX_TOTAL_BYTES = 4 * 1024 * 1024
TTL_SECONDS = 30 * 60


def _ids(ids):
    if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_STEPS or
            not all(isinstance(i, str) and INSTANCE_ID.fullmatch(i) for i in ids) or
            len(ids) != len(set(ids))):
        raise ValidationError("请选择有效且不重复的节点")
    return ids


class GraphClipboard:
    def __init__(self):
        self._lock = threading.Lock()
        self._entries = collections.OrderedDict()
        self._size = 0

    def _drop(self, token):
        _, data = self._entries.pop(token)
        self._size -= len(data)

    def _expire(self, now):
        for token, (deadline, _) in list(self._entries.items()):
            if deadline <= now:
                self._drop(token)

    def copy(self, graph, host, ids):
        ids = _ids(ids)
        by_id = {n.id: n for n in graph.nodes}
        if any(i not in by_id for i in ids):
            raise ValidationError("复制选区包含不存在的节点")
        selected = [by_id[i] for i in ids]
        origin_x, origin_y = min(n.x for n in selected), min(n.y for n in selected)
        chosen = set(ids)
        registry = Registry(graph.composites)
        manifests = registry.manifests_for([n.instance for n in selected])
        # Owned immutable bytes; no graph, execution settings, history, or
        # references to mutable GraphWorkflow objects escape into the cache.
        payload = _bytes(dict(host=host,
            nodes=[dict(n.document(), x=n.x-origin_x, y=n.y-origin_y) for n in selected],
            edges=[e.document() for e in graph.edges if e.source in chosen and e.target in chosen],
            composites=manifests))
        if len(payload) > MAX_TOTAL_BYTES:
            raise ValidationError("复制选区超过剪贴板容量")
        with self._lock:
            now = time.monotonic()
            self._expire(now)
            while self._entries and (len(self._entries) >= MAX_ENTRIES or
                    self._size + len(payload) > MAX_TOTAL_BYTES):
                self._drop(next(iter(self._entries)))
            token = secrets.token_hex(32)
            while token in self._entries:
                token = secrets.token_hex(32)
            self._entries[token] = (now + TTL_SECONDS, payload)
            self._size += len(payload)
        return token, len(ids)

    def _snapshot(self, token):
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise ValidationError("复制选区标识无效，请重新复制")
        with self._lock:
            self._expire(time.monotonic())
            entry = self._entries.get(token)
            if entry is None:
                raise ValidationError("复制选区已过期或不存在，请重新复制")
            self._entries.move_to_end(token)
            data = entry[1]
        # Decode server-owned data only, outside the lock. TTL checked at
        # admission; no reuse after service restart, no auto-repeat on error.
        return json.loads(data)

    def paste(self, graph, host, token, new_ids, x, y):
        new_ids = _ids(new_ids)
        if any(type(c) not in (int, float) or not -100000 <= c <= 100000 or not math.isfinite(c) for c in (x, y)):
            raise ValidationError("粘贴位置无效")
        fragment = self._snapshot(token)
        if fragment['host'] != host:
            raise ValidationError("不能跨 Maya / Blender 粘贴节点")
        nodes = fragment['nodes']
        occupied = {n.id for n in graph.nodes}
        if (len(nodes) != len(new_ids) or len(occupied)+len(nodes) > MAX_STEPS or
                occupied.intersection(new_ids)):
            raise ValidationError("粘贴节点数量或新标识无效")
        raw = graph.document()
        known = {m['module_id']+'@'+m['version']: m['sha256'] for m in raw['composites']}
        for manifest in fragment['composites']:
            ref = manifest['module_id']+'@'+manifest['version']
            if ref in known:
                if known[ref] != manifest['sha256']:
                    raise ValidationError("节点版本摘要冲突："+ref)
            else:
                known[ref] = manifest['sha256']
                raw['composites'].append(manifest)
        # Also enforce code-pinned bundled sample identities as ordinary add.
        registry = authoring_registry(raw['composites'])
        for node in nodes:
            if not registry.visible(node['ref']) or not registry.enabled(node['ref']):
                raise ValidationError("无法粘贴当前不可新增或未实现的模块："+node['ref'])
        mapping = dict(zip((n['id'] for n in nodes), new_ids))
        raw['nodes'].extend(dict(n, id=mapping[n['id']], x=x+n['x'], y=y+n['y']) for n in nodes)
        raw['edges'].extend(dict(e, source=mapping[e['source']], target=mapping[e['target']])
                            for e in fragment['edges'])
        return require_host(GraphWorkflow.parse(raw), host)
